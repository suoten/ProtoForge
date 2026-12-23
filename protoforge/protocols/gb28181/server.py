"""GB28181 协议仿真服务器.

本模块实现了 GB/T 28181-2016 安全防范视频监控联网系统传输协议的仿真服务器，
支持以下功能:
    - SIP 信令 (注册/INVITE/BYE)
    - RTP/RTCP 媒体流传输
    - 视频点播与回放
    - PTZ 控制
    - 设备目录查询
    - 报警事件上报

支持与以下真实平台对接:
    - 海康/大华/宇视 NVR
    - GB28181 视频监控平台
    - 任何标准 GB28181 SIP 服务器
"""

import asyncio
import logging
import re
import threading
import time
import uuid
import xml.etree.ElementTree as ET
from typing import Any

from protoforge.models.device import DeviceConfig, PointConfig, PointValue
from protoforge.observability.messages import desc, msg
from protoforge.protocols.behavior import ProtocolServer, ProtocolStatus, StandardDeviceBehavior

logger = logging.getLogger(__name__)


class GB28181Device:
    def __init__(self, device_id: str, server_id: str, host: str, port: int,
                 username: str = "", password: str = "", realm: str = "gb28181"):
        self.device_id = device_id
        self.server_id = server_id
        self.host = host
        self.port = port
        self.username = username or device_id
        self.password = password
        self.realm = realm
        self.sip_uri = f"sip:{device_id}@{host}:{port}"
        self.registered = False
        self.expires = 3600
        self.call_id = ""
        self.cseq = 1
        self.branch_prefix = "z9hG4bK"
        self.rtp_streamer = None
        self._protoforge_device_id = ""
        self._register_interval = 3600
        self._last_register_time = 0.0  # 最近一次 REGISTER（含鉴权重发）时间戳，用于 expires 续注册
        # FIXED(用户实测 wvp-GB28181-pro): 独立的心跳间隔，默认 60s（GB/T 28181 惯例）。
        # 此前心跳节奏取 expires/2（3600→30min），wvp 默认约 3 分钟收不到 Keepalive 即判离线，
        # 设备在平台侧反复"在线→离线"，点播后的通道状态也随之异常。
        self._keepalive_interval = 60
        self._invite_call_id = ""
        self._invite_media_ip = ""
        self._invite_media_port = 0
        self._invite_ssrc = ""  # 平台 INVITE SDP y= 指定的 SSRC（回带用于 RTP 推流）
        self._local_media_port = 0  # FIXED-P0: 记录本地分配的媒体端口，BYE时释放
        self._video_width = 352  # FIXED-P0: 视频流参数，可从模板配置覆盖
        self._video_height = 288
        self._video_fps = 25
        # NVR 多通道：channels=[{device_id,name,status,video_width,...}]；空列表=单通道设备（自身即通道）
        self.channels: list[dict[str, Any]] = []
        self.channel_map: dict[str, dict[str, Any]] = {}
        self.record_hours = 24
        # 回放会话状态（INVITE 时记录，ACK/MANSRTSP 控制时使用）
        self._invite_session = "Play"
        self._invite_channel_id = ""
        self._invite_video: tuple[int, int, int] = (352, 288, 25)

    def make_register_request(self) -> str:
        self.call_id = uuid.uuid4().hex[:16]
        branch = f"{self.branch_prefix}{uuid.uuid4().hex[:12]}"
        self.cseq += 1
        # FIXED: GB28181 REGISTER 请求行必须是完整 URI（sip:{平台ID}@{服务器地址}:{端口}），
        # 缺 @host:port 会被 gosip/WVP 等主流平台判 server id mismatch（403）
        request_uri = f"sip:{self.server_id}@{self.host}:{self.port}"
        return (
            f"REGISTER {request_uri} SIP/2.0\r\n"
            f"Via: SIP/2.0/UDP {self.host}:{self.port};branch={branch};rport\r\n"
            f"From: <sip:{self.device_id}@{self.host}>;tag={uuid.uuid4().hex[:8]}\r\n"
            f"To: <sip:{self.device_id}@{self.host}>\r\n"
            f"Call-ID: {self.call_id}@{self.host}\r\n"
            f"CSeq: {self.cseq} REGISTER\r\n"
            f"Contact: <sip:{self.device_id}@{self.host}:{self.port}>\r\n"
            f"Max-Forwards: 70\r\n"
            f"User-Agent: ProtoForge-GB28181/1.0\r\n"
            f"Expires: {self.expires}\r\n"
            f"Allow: REGISTER, INVITE, ACK, BYE, MESSAGE, NOTIFY, SUBSCRIBE\r\n"
            f"Content-Length: 0\r\n\r\n"
        )

    def setup_channels(self, channels_config: list[dict[str, Any]] | None,
                       channel_count: int | None, domain_code: str = "3402000000") -> None:
        """解析通道配置：显式 channels 列表优先，否则按 channel_count 自动生成。

        自动生成 ID 规则：{域码10位}{类型码132}{7位序号}；域码默认取 server_id 前 10 位。
        """
        self.channels = []
        self.channel_map = {}
        if channels_config:
            for i, ch in enumerate(channels_config, start=1):
                entry = {
                    "device_id": str(ch.get("device_id") or f"{domain_code}132{i:07d}"),
                    "name": str(ch.get("name") or f"Channel-{i}"),
                    "status": str(ch.get("status") or "ON").upper(),
                    "video_width": int(ch.get("video_width") or self._video_width),
                    "video_height": int(ch.get("video_height") or self._video_height),
                    "video_fps": int(ch.get("video_fps") or self._video_fps),
                }
                self.channels.append(entry)
                self.channel_map[entry["device_id"]] = entry
        elif channel_count and channel_count > 0:
            generated = [
                {"device_id": f"{domain_code}132{i:07d}", "name": f"Channel-{i}",
                 "status": "ON", "video_width": self._video_width,
                 "video_height": self._video_height, "video_fps": self._video_fps}
                for i in range(1, channel_count + 1)
            ]
            self.channels = generated
            self.channel_map = {c["device_id"]: c for c in generated}

    def find_channel(self, channel_id: str) -> dict[str, Any] | None:
        return self.channel_map.get(channel_id)

    def make_catalog_response(self, sn: str, device_name: str = "ProtoForge-Camera",
                               manufacturer: str = "ProtoForge", model: str = "PF-CAM-100",
                               civil_code: str = "340200",
                               channels: list[dict[str, Any]] | None = None) -> str:
        if channels:
            # NVR 多通道模式：目录返回全部子通道，条目携带 ParentID 指向本设备
            num = len(channels)
            items = []
            for ch in channels:
                items.append(
                    f'<Item>\r\n'
                    f'<DeviceID>{ch["device_id"]}</DeviceID>\r\n'
                    f'<Name>{ch.get("name", "Channel")}</Name>\r\n'
                    f'<Manufacturer>{manufacturer}</Manufacturer>\r\n'
                    f'<Model>{model}</Model>\r\n'
                    f'<Owner>Owner</Owner>\r\n'
                    f'<CivilCode>{civil_code}</CivilCode>\r\n'
                    f'<Block>Block</Block>\r\n'
                    f'<Address>Address</Address>\r\n'
                    f'<Parental>1</Parental>\r\n'
                    f'<ParentID>{self.device_id}</ParentID>\r\n'
                    f'<SafetyWay>0</SafetyWay>\r\n'
                    f'<RegisterWay>1</RegisterWay>\r\n'
                    f'<Secrecy>0</Secrecy>\r\n'
                    f'<Status>{ch.get("status", "ON")}</Status>\r\n'
                    f'<Longitude>0.0</Longitude>\r\n'
                    f'<Latitude>0.0</Latitude>\r\n'
                    f'</Item>'
                )
            xml_body = (
                f'<?xml version="1.0" encoding="GB2312"?>\r\n'
                f'<Response>\r\n'
                f'<CmdType>Catalog</CmdType>\r\n'
                f'<SN>{sn}</SN>\r\n'
                f'<DeviceID>{self.device_id}</DeviceID>\r\n'
                f'<SumNum>{num}</SumNum>\r\n'
                f'<DeviceList Num="{num}">\r\n' + "\r\n".join(items) + '\r\n</DeviceList>\r\n'
                f'</Response>'
            )
            return xml_body
        # 单通道模式：保持历史行为（目录返回设备自身）
        xml_body = (
            f'<?xml version="1.0" encoding="GB2312"?>\r\n'
            f'<Response>\r\n'
            f'<CmdType>Catalog</CmdType>\r\n'
            f'<SN>{sn}</SN>\r\n'
            f'<DeviceID>{self.device_id}</DeviceID>\r\n'
            f'<SumNum>1</SumNum>\r\n'
            f'<DeviceList Num="1">\r\n'
            f'<Item>\r\n'
            f'<DeviceID>{self.device_id}</DeviceID>\r\n'
            f'<Name>{device_name}</Name>\r\n'
            f'<Manufacturer>{manufacturer}</Manufacturer>\r\n'
            f'<Model>{model}</Model>\r\n'
            f'<Owner>Owner</Owner>\r\n'
            f'<CivilCode>{civil_code}</CivilCode>\r\n'
            f'<Block>Block</Block>\r\n'
            f'<Address>Address</Address>\r\n'
            f'<Parental>0</Parental>\r\n'
            f'<SafetyWay>0</SafetyWay>\r\n'
            f'<RegisterWay>1</RegisterWay>\r\n'
            f'<Secrecy>0</Secrecy>\r\n'
            f'<Status>ON</Status>\r\n'
            f'<Longitude>0.0</Longitude>\r\n'
            f'<Latitude>0.0</Latitude>\r\n'
            f'</Item>\r\n'
            f'</DeviceList>\r\n'
            f'</Response>'
        )
        return xml_body

    def make_heartbeat_response(self, sn: str) -> str:
        xml_body = (
            f'<?xml version="1.0" encoding="GB2312"?>\r\n'
            f'<Response>\r\n'
            f'<CmdType>Keepalive</CmdType>\r\n'
            f'<SN>{sn}</SN>\r\n'
            f'<DeviceID>{self.device_id}</DeviceID>\r\n'
            f'<Status>OK</Status>\r\n'
            f'</Response>'
        )
        return xml_body

    def make_record_info_response(self, sn: str, channel_id: str,
                                   channel_name: str = "Channel",
                                   start: str = "", end: str = "") -> str:
        """生成 RecordInfo 响应：在查询时间范围内返回一段录像（模拟）。

        时间格式遵循 GB/T 28181：YYYY-MM-DDTHH:MM:SS。
        """
        start = start or f"{time.strftime('%Y-%m-%d')}T00:00:00"
        end = end or time.strftime("%Y-%m-%dT%H:%M:%S")
        xml_body = (
            f'<?xml version="1.0" encoding="GB2312"?>\r\n'
            f'<Response>\r\n'
            f'<CmdType>RecordInfo</CmdType>\r\n'
            f'<SN>{sn}</SN>\r\n'
            f'<DeviceID>{channel_id}</DeviceID>\r\n'
            f'<Name>{channel_name}</Name>\r\n'
            f'<SumNum>1</SumNum>\r\n'
            f'<RecordList Num="1">\r\n'
            f'<Item>\r\n'
            f'<DeviceID>{channel_id}</DeviceID>\r\n'
            f'<Name>{channel_name}</Name>\r\n'
            f'<FilePath>{channel_id}/{start}.mp4</FilePath>\r\n'
            f'<Address>ProtoForge</Address>\r\n'
            f'<StartTime>{start}</StartTime>\r\n'
            f'<EndTime>{end}</EndTime>\r\n'
            f'<Secrecy>0</Secrecy>\r\n'
            f'<Type>time</Type>\r\n'
            f'</Item>\r\n'
            f'</RecordList>\r\n'
            f'</Response>'
        )
        return xml_body

    def make_sdp_answer(self, media_ip: str, media_port: int, ssrc: str,
                        stream_type: str = "Play",
                        srtp_enabled: bool = False,
                        srtp_crypto_suite: str = "AES_CM_128_HMAC_SHA1_80",
                        srtp_key_salt: str = "",
                        session: str = "",
                        time_range: tuple[int, int] | None = None) -> str:
        ssrc_full = ssrc if len(ssrc) == 10 else f"0{ssrc}"
        proto = "RTP/SAVP" if srtp_enabled else "RTP/AVP"
        # 回放/下载时 SDP 携带真实时间范围（t=），实时点播保持 t=0 0
        if session and session.lower() in ("playback", "download") and time_range:
            t_line = f"t={time_range[0]} {time_range[1]}\r\n"
        else:
            t_line = "t=0 0\r\n"
        sdp = (
            f"v=0\r\n"
            f"o=- 0 0 IN IP4 {media_ip}\r\n"
            f"s={session or stream_type}\r\n"
            f"c=IN IP4 {media_ip}\r\n"
            f"{t_line}"
            f"m=video {media_port} {proto} 96 97 98\r\n"
        )
        if srtp_enabled and srtp_key_salt:
            sdp += f"a=crypto:1 {srtp_crypto_suite} inline:{srtp_key_salt}\r\n"
        sdp += (
            f"a=sendonly\r\n"
            f"a=rtpmap:96 PS/90000\r\n"
            f"a=rtpmap:97 MPEG4/90000\r\n"
            f"a=rtpmap:98 H264/90000\r\n"
            f"y={ssrc_full}\r\n"
            f"f=v/2/4///a///\r\n"
        )
        return sdp

    def make_control_response(self, sn: str, parsed_ptz: dict | None = None) -> str:
        # FIXED-P0: 解析PTZ命令并返回实际执行结果
        result = "OK"
        if parsed_ptz:
            ptz_cmd = parsed_ptz.get("cmd", "")
            speed = parsed_ptz.get("speed", 0)
            preset = parsed_ptz.get("preset", 0)
            if ptz_cmd:
                result = f"PTZ:{ptz_cmd}(speed={speed})"
                if preset:
                    result += f",preset={preset}"
        xml_body = (
            f'<?xml version="1.0" encoding="GB2312"?>\r\n'
            f'<Response>\r\n'
            f'<CmdType>DeviceControl</CmdType>\r\n'
            f'<SN>{sn}</SN>\r\n'
            f'<DeviceID>{self.device_id}</DeviceID>\r\n'
            f'<Result>{result}</Result>\r\n'
            f'</Response>'
        )
        return xml_body

    def parse_ptz_command(self, body: str) -> dict | None:
        """解析PTZ云台控制命令"""
        try:
            root = ET.fromstring(body)
            ptz_cmd = root.findtext("PTZCmd", "")
            if ptz_cmd and len(ptz_cmd) >= 8:
                # PTZCmd格式: 0x68+命令码+速度+预置位 (每2位hex)
                return {
                    "raw": ptz_cmd,
                    "cmd": ptz_cmd[2:4] if len(ptz_cmd) >= 4 else "",
                    "speed": int(ptz_cmd[4:6], 16) if len(ptz_cmd) >= 6 else 0,
                    "preset": int(ptz_cmd[6:8], 16) if len(ptz_cmd) >= 8 else 0,
                }
            preset_cmd = root.findtext("PresetCmd", "")
            if preset_cmd:
                return {"cmd": "preset", "raw": preset_cmd, "preset": int(preset_cmd) if preset_cmd.isdigit() else 0}
            guard_cmd = root.findtext("GuardCmd", "")
            if guard_cmd:
                return {"cmd": "guard", "raw": guard_cmd}
        except (ET.ParseError, ValueError, IndexError):
            pass
        return None

    def make_device_info_response(self, sn: str) -> str:
        """生成DeviceInfo响应"""
        xml_body = (
            f'<?xml version="1.0" encoding="GB2312"?>\r\n'
            f'<Response>\r\n'
            f'<CmdType>DeviceInfo</CmdType>\r\n'
            f'<SN>{sn}</SN>\r\n'
            f'<DeviceID>{self.device_id}</DeviceID>\r\n'
            f'<DeviceName>ProtoForge-Camera</DeviceName>\r\n'
            f'<Manufacturer>ProtoForge</Manufacturer>\r\n'
            f'<Model>PF-CAM-100</Model>\r\n'
            f'<Firmware>V1.0.0</Firmware>\r\n'
            f'<Channel>1</Channel>\r\n'
            f'<Status>ON</Status>\r\n'
            f'</Response>'
        )
        return xml_body

    def make_config_response(self, sn: str) -> str:
        xml_body = (
            f'<?xml version="1.0" encoding="GB2312"?>\r\n'
            f'<Response>\r\n'
            f'<CmdType>DeviceConfig</CmdType>\r\n'
            f'<SN>{sn}</SN>\r\n'
            f'<DeviceID>{self.device_id}</DeviceID>\r\n'
            f'<Result>OK</Result>\r\n'
            f'</Response>'
        )
        return xml_body

    def make_register_with_auth(self, nonce: str, realm: str = "", qop: str = "") -> str:
        import hashlib
        # FIXED: Digest 鉴权三处修正——① realm 必须用平台 401 challenge 里返回的值；
        # ② 请求行/Authorization uri/ha2 必须与 REGISTER 请求行一致的完整 URI；
        # ③ challenge 带 qop="auth" 时按 RFC 2617 计算（nc/cnonce），老式算法不被部分平台接受。
        realm = realm or self.realm
        request_uri = f"sip:{self.server_id}@{self.host}:{self.port}"
        ha1 = hashlib.md5(f"{self.username}:{realm}:{self.password}".encode()).hexdigest()  # noqa: S324
        ha2 = hashlib.md5(f"REGISTER:{request_uri}".encode()).hexdigest()  # noqa: S324
        cnonce = ""
        nc = ""
        if qop == "auth":
            cnonce = uuid.uuid4().hex[:16]
            nc = "00000001"
            response = hashlib.md5(f"{ha1}:{nonce}:{nc}:{cnonce}:{qop}:{ha2}".encode()).hexdigest()  # noqa: S324
        else:
            response = hashlib.md5(f"{ha1}:{nonce}:{ha2}".encode()).hexdigest()  # noqa: S324

        self.cseq += 1
        branch = f"{self.branch_prefix}{uuid.uuid4().hex[:12]}"
        auth_header = (
            f"Authorization: Digest username=\"{self.username}\", realm=\"{realm}\", "
            f"nonce=\"{nonce}\", uri=\"{request_uri}\", response=\"{response}\""
        )
        if qop == "auth":
            auth_header += f", qop={qop}, nc={nc}, cnonce=\"{cnonce}\""
        return (
            f"REGISTER {request_uri} SIP/2.0\r\n"
            f"Via: SIP/2.0/UDP {self.host}:{self.port};branch={branch};rport\r\n"
            f"From: <sip:{self.device_id}@{self.host}>;tag={uuid.uuid4().hex[:8]}\r\n"
            f"To: <sip:{self.device_id}@{self.host}>\r\n"
            f"Call-ID: {self.call_id}@{self.host}\r\n"
            f"CSeq: {self.cseq} REGISTER\r\n"
            f"Contact: <sip:{self.device_id}@{self.host}:{self.port}>\r\n"
            f"{auth_header}\r\n"
            f"Max-Forwards: 70\r\n"
            f"User-Agent: ProtoForge-GB28181/1.0\r\n"
            f"Expires: {self.expires}\r\n"
            f"Content-Length: 0\r\n\r\n"
        )


class GB28181DeviceBehavior(StandardDeviceBehavior):  # FIXED: 改继承StandardDeviceBehavior，复用_points/_values/_generators初始化
    def __init__(self, points: list[PointConfig]):
        super().__init__(points)  # FIXED: 调用super().__init__()初始化父类属性

    # FIXED-P1: 删除有缺陷的 generate_value 覆写，继承 StandardDeviceBehavior 已修复的实现

    def on_write(self, point_name: str, value: Any) -> bool:
        if point_name in self._values:
            self._values[point_name] = value
            self._written_values[point_name] = value
            return True
        return False

    def set_value(self, point_name: str, value: Any) -> None:
        self._values[point_name] = value

    def get_value(self, point_name: str) -> Any:
        gen = self._generators.get(point_name)
        if gen:
            pt = self._points.get(point_name)
            if pt and hasattr(pt, "generator_type") and pt.generator_type.value != "fixed":
                if point_name in self._written_values:
                    return self._written_values[point_name]
                value = gen.generate()
                self._values[point_name] = value
                return value
        return self._values.get(point_name, 0)


class GB28181Server(ProtocolServer):
    protocol_name = "gb28181"
    protocol_display_name = "GB28181"

    def __init__(self):
        super().__init__()
        self._behaviors: dict[str, GB28181DeviceBehavior] = {}
        self._device_configs: dict[str, DeviceConfig] = {}
        self._gb_devices: dict[str, GB28181Device] = {}
        self._gb_devices_lock = asyncio.Lock()  # FIXED-P0: 保护_gb_devices并发读写
        self._transport: asyncio.DatagramTransport | None = None
        self._host = "0.0.0.0"
        self._port = 5060
        self._server_id = "34020000002000000001"
        self._heartbeat_task: asyncio.Task | None = None
        self._register_refresh_task: asyncio.Task | None = None
        self._rtp_tasks: list[asyncio.Task] = []
        self._allocated_media_ports: set[int] = set()
        self._media_ports_lock = threading.Lock()

    async def start(self, config: dict[str, Any]) -> None:
        self._status = ProtocolStatus.STARTING
        self._host = config.get("host", "0.0.0.0")
        self._port = config.get("port", 5060)
        self._validate_port(self._port)
        self._server_id = config.get("server_id", "34020000002000000001")
        self._srtp_enabled = config.get("srtp_enabled", False)
        self._srtp_crypto_suite = config.get("srtp_crypto_suite", "AES_CM_128_HMAC_SHA1_80")

        try:
            loop = asyncio.get_running_loop()
            self._transport, _ = await loop.create_datagram_endpoint(
                lambda: _SIPProtocolHandler(self),
                local_addr=(self._host, self._port),
            )

            self._heartbeat_task = asyncio.create_task(self._heartbeat_loop())
            self._register_refresh_task = asyncio.create_task(self._register_refresh_loop())

            self._status = ProtocolStatus.RUNNING
            self._log_debug("system", "server_start",
                            msg("gb28181", "service_started", host=self._host, port=self._port),
                            detail={"server_id": self._server_id, "port": self._port})
            logger.info("GB28181 server starting on %s:%d", self._host, self._port)
        except Exception as e:
            self._status = ProtocolStatus.ERROR
            self._log_debug("system", "server_error", msg("gb28181", "service_start_failed", error=e))
            logger.exception("Failed to start GB28181 server: %s", e)
            raise

    async def stop(self) -> None:
        try:
            for gb_device in dict(self._gb_devices).values():  # FIXED-P0: 快照读取避免并发迭代
                if gb_device.rtp_streamer and gb_device.rtp_streamer.is_running:
                    await gb_device.rtp_streamer.stop()
            if self._heartbeat_task:
                self._heartbeat_task.cancel()
                try:
                    await self._heartbeat_task
                except asyncio.CancelledError:
                    logger.debug("GB28181 task cancelled")
                except Exception as e:
                    logger.warning("GB28181 heartbeat task error: %s", e)
            if self._register_refresh_task:
                self._register_refresh_task.cancel()
                try:
                    await self._register_refresh_task
                except asyncio.CancelledError:
                    logger.debug("GB28181 register refresh task cancelled")
                except Exception as e:
                    logger.warning("GB28181 register refresh task error: %s", e)
            for t in self._rtp_tasks:
                if not t.done():
                    t.cancel()
            for t in self._rtp_tasks:
                try:
                    await t
                except (asyncio.CancelledError, Exception) as e:
                    logger.debug("GB28181 RTP task cancel error: %s", e)
            self._rtp_tasks.clear()
            if self._transport:
                self._transport.close()
        except Exception as e:
            logger.warning("GB28181 server stop error: %s", e)
        finally:
            self._status = ProtocolStatus.STOPPED
            self._log_debug("system", "server_stop", msg("gb28181", "service_stopped"))
            logger.info("GB28181 server stopped")

    @property
    def actual_port(self) -> int:
        return self._port

    def get_device_link_status(self, device_id: str) -> dict[str, Any] | None:
        """设备国标链路真实状态（注册/心跳/推流），供连接指南与前端展示。

        FIXED(UX): 测点里的 online 是模拟数据生成器（固定 true），与真实 SIP 注册状态
        无关——用户实测困惑点。链路状态此前只能翻调试日志（sip_register），现在可直接查询。
        """
        gb = dict(self._gb_devices).get(device_id)  # dict() 快照读取，与 _resolve_target 同风格
        if gb is None:
            return None
        return {
            "gb_id": gb.device_id,
            "registered": bool(gb.registered),
            "server": f"{gb.host}:{gb.port}",
            "expires": gb.expires,
            "keepalive_interval": gb._keepalive_interval,
            "channels": len(gb.channels) if gb.channels else 1,
            "streaming": bool(gb.rtp_streamer and gb.rtp_streamer.is_running),
        }

    async def create_device(self, device_config: DeviceConfig) -> str:
        behavior = GB28181DeviceBehavior(device_config.points)
        async with self._behaviors_lock:
            self._behaviors[device_config.id] = behavior
            self._device_configs[device_config.id] = device_config  # FIXED: S6 - move _device_configs write inside _behaviors_lock for consistency
        await self._update_default_device_async(device_config.id)

        proto_config = device_config.protocol_config or {}
        gb_device_id = proto_config.get("device_id", device_config.id)
        sip_server_id = proto_config.get("sip_server_id", self._server_id)
        sip_server_addr = proto_config.get("sip_server_addr", "")  # FIXED: removed hardcoded 127.0.0.1 fallback
        sip_server_port = proto_config.get("sip_server_port", 5060)
        register_interval = proto_config.get("register_interval", 3600)

        gb_device = GB28181Device(
            device_id=gb_device_id,
            server_id=sip_server_id,
            host=sip_server_addr,
            port=sip_server_port,
            username=proto_config.get("username", gb_device_id),
            password=proto_config.get("password", ""),
            # FIXED(UX): 高级配置历史字段名是 sip_domain（服务端只认 realm，用户填了不生效）——
            # 统一兜底：显式 realm > 历史 sip_domain > 默认；401 挑战仍会自动纠正
            realm=proto_config.get("realm") or proto_config.get("sip_domain") or "gb28181",
        )
        gb_device._protoforge_device_id = device_config.id
        gb_device._register_interval = register_interval
        # 心跳间隔：平台（如 wvp-GB28181-pro）默认 60s×3 次收不到即判离线
        gb_device._keepalive_interval = max(10, int(proto_config.get("keepalive_interval", 60)))
        gb_device._video_width = proto_config.get("video_width", 352)  # FIXED-P0: 从模板配置读取视频流参数
        gb_device._video_height = proto_config.get("video_height", 288)
        gb_device._video_fps = proto_config.get("video_fps", 25)
        # NVR 多通道：显式 channels 列表优先，否则按 channel_count 自动生成（ID: 域码+132+7位序号）
        domain_code = proto_config.get("domain_code") or (str(gb_device_id)[:10] or "3402000000")
        gb_device.setup_channels(proto_config.get("channels"), proto_config.get("channel_count"),
                                 domain_code=str(domain_code))
        gb_device.record_hours = int(proto_config.get("record_hours", 24))
        # FIXED(UX): 创建期自检——两类高频配置错误在调试日志直接给出可读原因（不阻断创建，
        # 部分平台可能接受非标编码），用户在「调试」页按类型过滤立即可见，不用等"设备一直不在线"再猜
        gb_id_str = str(gb_device_id)
        if not (gb_id_str.isdigit() and len(gb_id_str) == 20):
            self._log_debug(
                "system", "device_id_suspicious",
                f"Device GB code '{gb_id_str}' is not 20 digits — most platforms (WVP/gosip) will reject registration; check the domain prefix and type code",
                device_id=device_config.id,
                detail={"gb_id": gb_id_str})
        if not sip_server_addr:
            self._log_debug(
                "system", "register_skipped_no_addr",
                "sip_server_addr is empty — this device will NOT register to any platform; fill the upstream platform SIP address in the device protocol config",
                device_id=device_config.id)
        async with self._gb_devices_lock:  # FIXED-P0: 保护_gb_devices并发写入
            self._gb_devices[device_config.id] = gb_device

        if self._status == ProtocolStatus.RUNNING:
            if sip_server_addr:  # FIXED-P1: 空地址时跳过注册，避免sendto到('', port)导致socket family mismatch
                await self._register_device(gb_device)
            else:
                logger.warning("GB28181 device %s has no sip_server_addr configured, skipping REGISTER", device_config.id)

        self._log_debug("system", "device_created",
                        f"Device created: {device_config.name} (GB ID={gb_device_id})",
                        device_id=device_config.id,
                        detail={"gb_id": gb_device_id, "server": f"{sip_server_addr}:{sip_server_port}",
                                "channels": len(gb_device.channels) if gb_device.channels else 1})
        logger.info("GB28181 device created: %s (gb_id=%s, server=%s:%d, channels=%d)",
                     device_config.id, gb_device_id, sip_server_addr, sip_server_port,
                     len(gb_device.channels) if gb_device.channels else 1)
        return device_config.id

    async def set_channel_status(self, device_id: str, channel_id: str, status: str) -> bool:
        """运行时切换 NVR 子通道在线状态（ON/OFF，Catalog 下次查询生效）。"""
        async with self._gb_devices_lock:
            gb = self._gb_devices.get(device_id)
        if not gb:
            return False
        ch = gb.find_channel(channel_id)
        if not ch:
            return False
        ch["status"] = str(status).upper()
        self._log_debug("system", "channel_status_changed",
                        f"Channel {channel_id} status -> {ch['status']}",
                        device_id=device_id,
                        detail={"channel": channel_id, "status": ch["status"]})
        return True

    async def remove_device(self, device_id: str) -> None:
        async with self._gb_devices_lock:  # FIXED-P0: 保护_gb_devices并发读写
            gb = self._gb_devices.pop(device_id, None)
        if gb:
            if gb.rtp_streamer and gb.rtp_streamer.is_running:
                await gb.rtp_streamer.stop()
            gb.registered = False
            with self._media_ports_lock:  # FIXED-P0: remove_device时释放已分配的媒体端口
                self._allocated_media_ports.discard(gb._local_media_port)
                self._allocated_media_ports.discard(gb._local_media_port + 1)
        async with self._behaviors_lock:
            self._behaviors.pop(device_id, None)
            self._device_configs.pop(device_id, None)  # FIXED: S6 - move _device_configs write inside _behaviors_lock for consistency
        await self._clear_default_device_async(device_id)
        self._log_debug("system", "device_removed", msg("gb28181", "device_removed"), device_id=device_id)
        logger.info("GB28181 device removed: %s", device_id)

    async def read_points(self, device_id: str) -> list[PointValue]:
        behavior = self._behaviors.get(device_id)
        if not behavior:
            return []
        config = self._device_configs.get(device_id)
        if not config:
            return []
        now = time.time()
        result = []
        for point in config.points:
            value = behavior.get_value(point.name)
            result.append(PointValue(name=point.name, value=value, timestamp=now))
        return result

    async def write_point(self, device_id: str, point_name: str, value: Any) -> bool:
        behavior = self._behaviors.get(device_id)
        if not behavior:
            return False
        return behavior.on_write(point_name, value)

    def get_config_schema(self) -> dict[str, Any]:
        return {
            "type": "object",
            "properties": {
                "host": {"type": "string", "default": "0.0.0.0", "description": desc("listen_address")},  # FIXED: 中文硬编码→i18n常量
                "port": {"type": "integer", "default": 5060, "description": desc("listen_port")},  # FIXED: 中文硬编码→i18n常量
                "server_id": {"type": "string", "default": "34020000002000000001", "description": desc("sip_server_id")},  # FIXED: 中文硬编码→i18n常量
                "sip_server_addr": {"type": "string", "default": "", "description": desc("sip_server_addr", "SIP server address for REGISTER")},  # FIXED-P1
                "sip_server_port": {"type": "integer", "default": 5060, "description": desc("sip_server_port", "SIP server port")},  # FIXED-P1
                "srtp_enabled": {"type": "boolean", "default": False, "description": desc("srtp_enabled")},  # FIXED: 中文硬编码→i18n常量
                "srtp_crypto_suite": {
                    "type": "string",
                    "default": "AES_CM_128_HMAC_SHA1_80",
                    "enum": ["AES_CM_128_HMAC_SHA1_80", "AES_CM_128_HMAC_SHA1_32"],
                    "description": desc("srtp_crypto_suite")},
                "video_width": {"type": "integer", "default": 352, "description": desc("video_width", "Video width (pixels)")},  # FIXED-P0
                "video_height": {"type": "integer", "default": 288, "description": desc("video_height", "Video height (pixels)")},  # FIXED-P0
                "video_fps": {"type": "integer", "default": 25, "description": desc("video_fps", "Video frame rate (fps)")},  # FIXED-P0
                "channels": {"type": "array", "description": desc("gb28181_channels", "NVR sub-channel list [{device_id,name,status,video_width,video_height,video_fps}], overrides channel_count")},
                "channel_count": {"type": "integer", "default": 0, "description": desc("gb28181_channel_count", "Auto-generate N channels (ID = domain + 132 + 7-digit seq)")},
                "record_hours": {"type": "integer", "default": 24, "description": desc("gb28181_record_hours", "Recorded hours reported in RecordInfo queries")},
            },
        }

    @staticmethod
    def _resolve_sip_host(host: str) -> str:
        """FIXED: 将 SIP 平台地址解析为 IP——asyncio UDP socket 绑定 IPv4 后 sendto 主机名
        会报 "socket family mismatch or a DNS lookup is required"，compose 里填服务名
        （如 gowvp）也走不通；启动时解析一次并缓存。"""
        import socket as _socket
        try:
            infos = _socket.getaddrinfo(host, None, family=_socket.AF_INET, type=_socket.SOCK_DGRAM)
            if infos:
                return infos[0][4][0]
        except OSError:
            pass
        return host

    async def _register_device(self, gb_device: GB28181Device) -> None:
        register_msg = gb_device.make_register_request()
        try:
            server_host = self._resolve_sip_host(gb_device.host)
            server_port = gb_device.port
            if self._transport:
                self._transport.sendto(
                    register_msg.encode("utf-8"),
                    (server_host, server_port),
                )
                gb_device._last_register_time = time.time()
                self._log_debug("out", "sip_register",
                                f"Sending REGISTER to {server_host}:{server_port}",
                                device_id=gb_device._protoforge_device_id,
                                detail={"gb_id": gb_device.device_id,
                                        "server": f"{server_host}:{server_port}"})
                logger.info("Sent REGISTER for device %s to %s:%d",
                            gb_device.device_id, server_host, server_port)
        except Exception as e:
            self._log_debug("out", "sip_register_error",
                            msg("gb28181", "register_failed", error=e),
                            device_id=gb_device._protoforge_device_id)
            logger.warning("Failed to send REGISTER for %s: %s", gb_device.device_id, e)

    async def _heartbeat_loop(self) -> None:
        while self._status == ProtocolStatus.RUNNING:
            async with self._gb_devices_lock:  # FIXED-P0: 保护_gb_devices并发迭代
                devices_snapshot = list(self._gb_devices.values())
            for gb_device in devices_snapshot:
                await self._send_keepalive(gb_device)
            async with self._gb_devices_lock:
                # FIXED(wvp-GB28181-pro 实测): 按设备配置的 keepalive_interval 发心跳（默认 60s），
                # 不再取 expires/2 —— 3600s 的 REGISTER expires 对应 30min 心跳，任何平台都会判离线
                intervals = [max(10, gb._keepalive_interval) for gb in self._gb_devices.values()]
            refresh_interval = min(intervals, default=60)
            await asyncio.sleep(refresh_interval)

    async def _register_refresh_loop(self) -> None:
        """REGISTER 过期自动续注册（expires/2 周期，docs 对外承诺的行为）。

        平台在 expires（默认 3600s）内未收到续注册会删除注册并判定设备离线；
        此循环每 30s 检查一次，距上次 REGISTER 超过 expires/2 就重发 REGISTER
        （触发 401 摘要认证握手，完成续期）。
        """
        while self._status == ProtocolStatus.RUNNING:
            await asyncio.sleep(30)
            now = time.time()
            async with self._gb_devices_lock:
                devices_snapshot = list(self._gb_devices.values())
            for gb_device in devices_snapshot:
                if not gb_device.host:
                    continue
                interval = max(60, gb_device._register_interval // 2)
                if now - gb_device._last_register_time >= interval:
                    logger.info("REGISTER expires/2 reached for %s, re-registering", gb_device.device_id)
                    await self._register_device(gb_device)

    def _send_message_request(self, gb_device, body: str) -> None:
        """以设备身份向平台发送 MESSAGE 请求（GB28181 应答的标准承载方式）。

        GB/T 28181 中设备对查询类信令的应答（Catalog/RecordInfo/DeviceInfo 等的 <Response>）
        必须以独立 MESSAGE 请求发回平台；仅回复 200 OK（无 body）平台不会处理。
        """
        if not self._transport or not gb_device.host:
            return
        local_host = self._host if self._host != "0.0.0.0" else "127.0.0.1"
        local_port = self._port
        body_bytes = body.encode("gb2312", errors="replace")
        msg = (
            f"MESSAGE sip:{self._server_id}@{gb_device.host}:{gb_device.port} SIP/2.0\r\n"
            f"Via: SIP/2.0/UDP {local_host}:{local_port};rport;branch={uuid.uuid4().hex[:12]}\r\n"
            f"From: <sip:{gb_device.device_id}@{local_host}>;tag={uuid.uuid4().hex[:8]}\r\n"
            f"To: <sip:{self._server_id}@{gb_device.host}:{gb_device.port}>\r\n"
            f"Call-ID: {uuid.uuid4().hex[:16]}@{local_host}\r\n"
            f"CSeq: {int(time.time()) % 100000} MESSAGE\r\n"
            f"Content-Type: Application/MANSCDP+xml\r\n"
            f"Content-Length: {len(body_bytes)}\r\n\r\n"
            f"{body_bytes.decode('gb2312', errors='replace')}"
        )
        try:
            dest_ip = self._resolve_sip_host(gb_device.host)
            self._transport.sendto(msg.encode("utf-8"), (dest_ip, gb_device.port))
            logger.info("MESSAGE request (%d bytes body) sent to %s:%d", len(body_bytes),
                        gb_device.host, gb_device.port)
        except Exception as e:
            logger.warning("Failed to send MESSAGE request to %s:%d: %s", gb_device.host, gb_device.port, e)

    async def _send_keepalive(self, gb_device) -> None:
        if not self._transport:
            return
        if not gb_device.host:  # FIXED-P1: 空地址时跳过keepalive，避免sendto到('', port)导致socket错误
            return
        keepalive_body = f'<?xml version="1.0"?>\r\n<Notify>\r\n<CmdType>Keepalive</CmdType>\r\n<SN>{int(time.time()) % 100000}</SN>\r\n<DeviceID>{gb_device.device_id}</DeviceID>\r\n<Status>OK</Status>\r\n</Notify>'
        local_host = self._host if self._host != "0.0.0.0" else "127.0.0.1"
        local_port = self._port
        msg = (
            f"MESSAGE sip:{self._server_id}@{local_host} SIP/2.0\r\n"
            f"Via: SIP/2.0/UDP {local_host}:{local_port};rport;branch={uuid.uuid4().hex[:8]}\r\n"
            f"From: <sip:{gb_device.device_id}@{local_host}>;tag={gb_device.device_id}\r\n"
            f"To: <sip:{self._server_id}@{local_host}>\r\n"
            f"Call-ID: {uuid.uuid4().hex[:16]}@{local_host}\r\n"
            f"CSeq: {int(time.time()) % 100000} MESSAGE\r\n"
            f"Content-Type: Application/MANSCDP+xml\r\n"
            f"Content-Length: {len(keepalive_body.encode())}\r\n\r\n"
            f"{keepalive_body}"
        )
        try:
            dest_host = self._resolve_sip_host(gb_device.host)
            dest_port = gb_device.port
            self._transport.sendto(msg.encode(), (dest_host, dest_port))
        except Exception as e:
            logger.debug("Keepalive send failed for %s: %s", gb_device.device_id, e)

    def _parse_sdp(self, sdp: str) -> dict[str, Any]:
        result = {"media_ip": "", "media_port": 0, "media_type": "",
                  "session": "Play", "time_start": 0, "time_end": 0, "owner": "", "ssrc": ""}
        lines = sdp.strip().split("\r\n")
        conn_addr = ""
        for line in lines:
            if line.startswith("s="):
                result["session"] = line[2:].strip() or "Play"
            elif line.startswith("u="):
                result["owner"] = line[2:].strip()
            elif line.startswith("y="):
                # FIXED(wvp-GB28181-pro 实测): 平台在 SDP y= 字段指定 SSRC（GB/T 28181 规范行为），
                # 设备必须回带同一 SSRC 并用于 RTP 推流；否则单端口收流模式（ssrc 区分流）下
                # ZLM 会按自定义 SSRC 命名流，平台永远等不到自己注册的 stream_id
                result["ssrc"] = line[2:].strip()
            elif line.startswith("t="):
                parts = line[2:].strip().split()
                if len(parts) >= 2:
                    try:
                        result["time_start"] = int(float(parts[0]))
                        result["time_end"] = int(float(parts[1]))
                    except ValueError as e:
                        logger.debug("GB28181 SDP t= parse error: %s", e)
            elif line.startswith("c=IN IP4 "):
                conn_addr = line[9:].strip().split("/")[0]
            elif line.startswith("m=video "):
                parts = line.split()
                if len(parts) >= 2:
                    try:
                        result["media_port"] = int(parts[1])
                    except ValueError as e:
                        logger.debug("GB28181 SDP media port parse error: %s", e)
                    result["media_type"] = "video"
            elif line.startswith("m=audio "):
                parts = line.split()
                if len(parts) >= 2:
                    try:
                        result["media_port"] = int(parts[1])
                    except ValueError as e:
                        logger.debug("GB28181 SDP audio port parse error: %s", e)
                    result["media_type"] = "audio"
        if conn_addr:
            result["media_ip"] = conn_addr
        if result["media_port"] == 0:
            logger.warning("GB28181 SDP解析未找到有效媒体描述(m=video/m=audio)，可能无法建立RTP流")
        return result

    def handle_message(self, data: bytes, addr: tuple) -> None:
        # 网络仿真：检查是否应丢弃帧
        if self.should_drop_frame():
            return

        try:
            message = data.decode("utf-8", errors="replace")
            first_line = message.split("\r\n")[0]
            logger.info("Inbound SIP from %s:%d: %s", addr[0], addr[1], first_line[:100])
            self._log_debug("in", "sip_recv",
                            f"SIP message received from {addr[0]}:{addr[1]}: {first_line[:80]}",
                            detail={"from": f"{addr[0]}:{addr[1]}",
                                    "first_line": first_line[:120]})
            if "MESSAGE" in first_line:
                self._handle_message(message, addr)
            elif "INVITE" in first_line:
                self._handle_invite(message, addr)
            elif "BYE" in first_line:
                self._handle_bye(message, addr)
            elif "ACK" in first_line:
                self._handle_ack(message, addr)
            elif "200 OK" in message:
                self._handle_200_ok(message, addr)
            elif "401" in first_line:
                self._handle_401(message, addr)
            else:
                self._log_debug("in", "sip_unknown",
                                f"Unhandled SIP message: {first_line[:60]}")
        except Exception as e:
            logger.debug("handle_message: ignored exception: %s", e)
            self._log_debug("in", "sip_error", msg("gb28181", "sip_error", error=e))

    def _handle_message(self, message: str, addr: tuple) -> None:
        body_start = message.find("\r\n\r\n")
        if body_start == -1:
            return
        headers = message[:body_start]
        # GB/T 28181 回放控制走 MANSRTSP（Content-Type: Application/MANSRTSP）
        if "mansrtsp" in headers.lower():
            self._handle_playback_control(message, headers, addr)
            return
        body = message[body_start + 4:]
        try:
            root = ET.fromstring(body)
            cmd_type = root.findtext("CmdType", "")
            sn = root.findtext("SN", "0")
            device_id = root.findtext("DeviceID", "")

            gb_device = None
            is_channel_query = False
            # FIXED-P0: 使用快照迭代，避免与 remove_device 并发修改字典时 RuntimeError
            for _did, dev in dict(self._gb_devices).items():
                if dev.device_id == device_id:
                    gb_device = dev
                    break
            if not gb_device:
                # FIXED(wvp-GB28181-pro 实测): 平台对 NVR 子通道发查询（RecordInfo/DeviceStatus 等）
                # 时 DeviceID 是通道编码而非设备编码 —— 按 channel_map 二次定位到所属设备，
                # 否则整类通道级查询全部落入 unknown device 被忽略，wvp 录像查询/回放永不返回
                for _did, dev in dict(self._gb_devices).items():
                    if dev.channel_map and dev.find_channel(device_id):
                        gb_device = dev
                        is_channel_query = True
                        break
            if not gb_device:
                logger.info("MESSAGE %s for unknown device %s, ignored", cmd_type, device_id)
                self._log_debug("in", "sip_message_unknown",
                                f"Unknown device MESSAGE: {cmd_type}, DeviceID={device_id}")
                return
            logger.info("Received %s query from %s:%d (SN=%s, DeviceID=%s)",
                        cmd_type, addr[0], addr[1], sn, device_id)

            pf_id = gb_device._protoforge_device_id
            self._log_debug("in", f"sip_{cmd_type.lower()}",
                            f"Received {cmd_type} request (SN={sn})",
                            device_id=pf_id,
                            detail={"cmd": cmd_type, "sn": sn, "gb_id": device_id})

            if cmd_type == "Catalog":
                # NVR 多通道设备返回全部子通道；单通道设备保持历史行为
                response_body = gb_device.make_catalog_response(sn, channels=gb_device.channels or None)
                # GB28181 标准应答：200 OK 置空 + XML 以独立 MESSAGE 请求发回平台
                self._send_response(message, "", addr)
                self._send_message_request(gb_device, response_body)
                self._log_debug("out", "sip_catalog_response",
                                msg("gb28181", "catalog_response_sent"),
                                device_id=pf_id,
                                detail={"channels": len(gb_device.channels) if gb_device.channels else 1})
            elif cmd_type == "RecordInfo":
                # 录像检索：按查询的通道 ID + 时间范围返回一段模拟录像
                channel_id = device_id or gb_device.device_id
                channel = gb_device.find_channel(channel_id) or {"name": "Channel"}
                start = (root.findtext("StartTime", "") or "").replace(" ", "T")
                end = (root.findtext("EndTime", "") or "").replace(" ", "T")
                response_body = gb_device.make_record_info_response(
                    sn, channel_id, channel.get("name", "Channel"), start, end)
                self._send_response(message, "", addr)
                self._send_message_request(gb_device, response_body)
                self._log_debug("out", "sip_recordinfo_response",
                                f"RecordInfo response sent (channel={channel_id}, {start} ~ {end})",
                                device_id=pf_id,
                                detail={"channel": channel_id, "start": start, "end": end})
            elif cmd_type == "Keepalive":
                response_body = gb_device.make_heartbeat_response(sn)
                self._send_response(message, "", addr)
                self._send_message_request(gb_device, response_body)
                self._log_debug("out", "sip_keepalive_response",
                                msg("gb28181", "keepalive_response_sent"),  # FIXED: 中文硬编码→i18n常量
                                device_id=pf_id)
            elif cmd_type == "DeviceControl":
                parsed_ptz = gb_device.parse_ptz_command(body)
                response_body = gb_device.make_control_response(sn, parsed_ptz)
                self._send_response(message, "", addr)
                self._send_message_request(gb_device, response_body)
                self._log_debug("out", "sip_control_response",
                                msg("gb28181", "device_control_response_sent"),  # FIXED: 中文硬编码→i18n常量
                                device_id=pf_id,
                                detail={"ptz": parsed_ptz.get("cmd") if parsed_ptz else "N/A"})
            elif cmd_type == "DeviceInfo":
                response_body = gb_device.make_device_info_response(sn)
                self._send_response(message, "", addr)
                self._send_message_request(gb_device, response_body)
                self._log_debug("out", "sip_deviceinfo_response",
                                msg("gb28181", "device_info_response_sent"),
                                device_id=pf_id)
            elif cmd_type == "DeviceConfig":
                response_body = gb_device.make_config_response(sn)
                self._send_response(message, "", addr)
                self._send_message_request(gb_device, response_body)
                self._log_debug("out", "sip_config_response",
                                msg("gb28181", "device_config_response_sent"),
                                device_id=pf_id)
        except ET.ParseError:
            self._log_debug("in", "sip_xml_error", msg("gb28181", "xml_parse_failed"))

    def _resolve_target(self, target_id: str) -> tuple["GB28181Device | None", dict[str, Any] | None]:
        """按 INVITE To 头的 ID 解析目标：先精确匹配设备自身，再查 NVR 子通道。"""
        for _did, dev in dict(self._gb_devices).items():
            if dev.device_id == target_id:
                return dev, None
        for _did, dev in dict(self._gb_devices).items():
            ch = dev.find_channel(target_id)
            if ch:
                return dev, ch
        return None, None

    @staticmethod
    def parse_mansrtsp_command(body: str) -> dict[str, Any]:
        """解析 MANSRTSP 回放控制体：返回 {command, scale, range}。

        首行形如 ``PAUSE MANSRTSP/1.0``；SCALE/Range 在后续行（如 ``Scale: 4.0``、
        ``Range: npt=100.0-``）。
        """
        lines = [ln.strip() for ln in body.split("\r\n") if ln.strip()]
        command = lines[0].split()[0].upper() if lines else ""
        scale: float | None = None
        rng = ""
        for ln in lines[1:]:
            up = ln.upper()
            if up.startswith("SCALE"):
                try:
                    scale = float(ln.split()[-1])
                except (ValueError, IndexError):
                    scale = None
            elif up.startswith("RANGE"):
                rng = ln
        return {"command": command, "scale": scale, "range": rng}

    def _handle_playback_control(self, message: str, headers: str, addr: tuple) -> None:
        """处理回放控制（MANSRTSP）：PAUSE / RESUME / PLAY / SCALE。"""
        body_start = message.find("\r\n\r\n")
        body = message[body_start + 4:] if body_start != -1 else ""
        info = self.parse_mansrtsp_command(body)
        command = info["command"]

        call_id = ""
        for line in headers.split("\r\n"):
            if line.startswith("Call-ID:"):
                call_id = line.split(":", 1)[1].strip()
                break

        # 回放控制信令在点播对话框内：用 Call-ID 找到当前回放流
        target = None
        for gb_device in dict(self._gb_devices).values():
            if gb_device._invite_call_id and call_id == gb_device._invite_call_id:
                target = gb_device
                break
        if not target or not target.rtp_streamer:
            self._log_debug("in", "mansrtsp_no_stream",
                            f"MANSRTSP {command or '(empty)'} but no active playback stream",
                            detail={"call_id": call_id[:24]})
            return

        streamer = target.rtp_streamer
        pf_id = target._protoforge_device_id
        if command == "PAUSE":
            streamer.pause()
        elif command in ("RESUME", "PLAY"):
            streamer.resume()
            if info["range"]:
                # 拖动（Range npt=...）：模拟器仅记录，不重建时间轴
                self._log_debug("in", "mansrtsp_range",
                                f"Playback seek requested: {info['range'][:80]}",
                                device_id=pf_id)
            if info["scale"]:
                # 下载/倍速：PLAY MANSRTSP/1.0 + Scale: x.x（GB28181 历史媒体下载用 INFO 下发倍速）
                streamer.set_scale(info["scale"])
        elif command == "SCALE":
            if info["scale"]:
                streamer.set_scale(info["scale"])
        else:
            self._log_debug("in", "mansrtsp_unknown", f"Unknown MANSRTSP command: {command}",
                            device_id=pf_id)
            return

        response = (
            f"SIP/2.0 200 OK\r\n{headers}\r\nContent-Length: 0\r\n\r\n"
        )
        if self._transport:
            self._transport.sendto(response.encode("utf-8"), addr)
        self._log_debug("out", "mansrtsp_ok", f"MANSRTSP {command} acknowledged",
                        device_id=pf_id,
                        detail={"command": command, "scale": info["scale"]})

    def _handle_200_ok(self, message: str, addr: tuple) -> None:
        call_id = ""
        for line in message.split("\r\n"):
            if line.startswith("Call-ID:"):
                call_id = line.split(":", 1)[1].strip().split("@")[0]
                break
        for gb_device in dict(self._gb_devices).values():  # FIXED-P0: 快照读取避免并发迭代
            if gb_device.call_id and gb_device.call_id == call_id:
                was_registered = gb_device.registered
                gb_device.registered = True
                pf_id = gb_device._protoforge_device_id
                if not was_registered:
                    self._log_debug("in", "sip_register_ok",
                                    msg("gb28181", "register_success"),
                                    device_id=pf_id,
                                    detail={"gb_id": gb_device.device_id,
                                            "server": f"{gb_device.host}:{gb_device.port}"})
                else:
                    self._log_debug("in", "sip_register_refresh",
                                    msg("gb28181", "register_refresh_success"),  # FIXED: 中文硬编码→i18n常量
                                    device_id=pf_id)
                logger.info("Device %s registered successfully", gb_device.device_id)
                break

    def _handle_401(self, message: str, addr: tuple) -> None:
        nonce_match = re.search(r'nonce="([^"]+)"', message)
        realm_match = re.search(r'realm="([^"]+)"', message)
        qop_match = re.search(r'qop="([^"]+)"', message)
        if not nonce_match:
            return

        nonce = nonce_match.group(1)
        realm = realm_match.group(1) if realm_match else "gb28181"
        qop = qop_match.group(1).split(",")[0].strip() if qop_match else ""

        call_id = ""
        for line in message.split("\r\n"):
            if line.startswith("Call-ID:"):
                call_id = line.split(":", 1)[1].strip().split("@")[0]
                break

        # FIXED-P0: 使用快照迭代，避免与 remove_device 并发修改字典时 RuntimeError
        for gb_device in dict(self._gb_devices).values():
            if not call_id:
                continue
            if gb_device.call_id != call_id:
                continue
            auth_request = gb_device.make_register_with_auth(nonce, realm=realm, qop=qop)
            pf_id = gb_device._protoforge_device_id
            try:
                if self._transport:
                    self._transport.sendto(auth_request.encode("utf-8"), addr)
                    gb_device._last_register_time = time.time()
                    self._log_debug("out", "sip_register_auth",
                                    f"Sending authenticated REGISTER (Digest auth, nonce={nonce[:8]}...)",
                                    device_id=pf_id,
                                    detail={"realm": realm, "nonce": nonce[:16]})
                    logger.info("Sent authenticated REGISTER for %s", gb_device.device_id)
            except Exception as e:
                logger.debug("_handle_401: ignored exception: %s", e)
                self._log_debug("out", "sip_register_auth_error",
                                msg("gb28181", "auth_register_failed", error=e),
                                device_id=pf_id)

    def _handle_invite(self, message: str, addr: tuple) -> None:
        lines = message.split("\r\n")
        via = ""
        from_header = ""
        to_header = ""
        call_id = ""
        cseq = ""
        for line in lines:
            if line.startswith("Via:"):
                via = line
            elif line.startswith("From:"):
                from_header = line
            elif line.startswith("To:"):
                to_header = line
            elif line.startswith("Call-ID:"):
                call_id = line
            elif line.startswith("CSeq:"):
                cseq = line

        device_id = ""
        if to_header:
            m = re.search(r'sip:(\d+)@', to_header)
            if m:
                device_id = m.group(1)

        if self._transport:
            trying = f"SIP/2.0 100 Trying\r\n{via}\r\n{from_header}\r\n{to_header}\r\n{call_id}\r\n{cseq}\r\nContent-Length: 0\r\n\r\n"
            self._transport.sendto(trying.encode("utf-8"), addr)

        gb_device, channel = self._resolve_target(device_id)
        if not gb_device:
            self._log_debug("in", "sip_invite_no_device",
                            f"INVITE but no matching device/channel: {device_id}")
            return

        pf_id = gb_device._protoforge_device_id

        body_start = message.find("\r\n\r\n")
        sdp_info = {"media_ip": addr[0], "media_port": 0,
                    "session": "Play", "time_start": 0, "time_end": 0}
        if body_start != -1:
            sdp = message[body_start + 4:]
            sdp_info = self._parse_sdp(sdp)
            if not sdp_info["media_ip"]:
                sdp_info["media_ip"] = addr[0]

        # 回放/下载 INVITE：s=Playback / s=Download + t=起止时间（epoch 秒）
        session = sdp_info.get("session", "Play") or "Play"
        time_range: tuple[int, int] | None = None
        if session.lower() in ("playback", "download") and sdp_info.get("time_start"):
            time_range = (sdp_info["time_start"], sdp_info["time_end"])

        # 下载 INVITE 的消息体可能携带 MANSRTSP 下载倍速（multipart/mixed 或 SDP+MANSRTSP 拼接）：
        # 扫描 body 中的 Scale 行，记录为本次会话的下载倍速
        invite_scale: float | None = None
        if session.lower() == "download":
            m_scale = re.search(r"Scale:\s*([0-9.]+)", message[body_start + 4:] if body_start != -1 else message,
                                re.IGNORECASE)
            if m_scale:
                try:
                    invite_scale = float(m_scale.group(1))
                except ValueError:
                    invite_scale = None

        # 通道级媒体参数覆盖（NVR 模式下按通道取，否则用设备默认值）
        if channel:
            video_w = int(channel.get("video_width") or gb_device._video_width)
            video_h = int(channel.get("video_height") or gb_device._video_height)
            video_fps = int(channel.get("video_fps") or gb_device._video_fps)
        else:
            video_w, video_h, video_fps = gb_device._video_width, gb_device._video_height, gb_device._video_fps

        self._log_debug("in", "sip_invite",
                        f"INVITE ({session}, target={device_id}) received from {addr[0]}:{addr[1]}",
                        device_id=pf_id,
                        detail={"gb_id": gb_device.device_id,
                                "channel": device_id,
                                "session": session,
                                "media_addr": f"{sdp_info['media_ip']}:{sdp_info['media_port']}"})

        media_ip = self._host if self._host != "0.0.0.0" else "127.0.0.1"
        try:
            base_port = 6000 + (int(device_id[-4:], 10) % 1000)
        except (ValueError, IndexError):
            base_port = 6000
        media_port = base_port
        with self._media_ports_lock:
            while media_port in self._allocated_media_ports:
                media_port += 2
                if media_port > 6999:
                    media_port = 6000
                    break
            self._allocated_media_ports.add(media_port)
            self._allocated_media_ports.add(media_port + 1)
        ssrc = device_id[-10:] if len(device_id) >= 10 else f"0{device_id}"
        # FIXED(wvp-GB28181-pro 实测): 平台 SDP y= 指定的 SSRC 优先（回放为 1 开头的回放 SSRC），
        # 200 OK 应答与 RTP 推流必须与之一致；wvp 在 200OK 发现 SSRC 不一致时仅告警
        # "下级自定义了ssrc"，但 ZLM 单端口模式按 RTP 头 SSRC 命名流，导致平台侧点播永不就绪
        invite_ssrc = sdp_info.get("ssrc") or ssrc
        gb_device._invite_ssrc = invite_ssrc

        srtp_key_salt_b64 = ""
        srtp_context = None
        if getattr(self, '_srtp_enabled', False):
            import base64

            from protoforge.protocols.gb28181.rtp_streamer import SrtpContext, SrtpCryptoSuite
            master_key, master_salt = SrtpContext.generate_master_key_salt()
            crypto_suite = getattr(self, '_srtp_crypto_suite', SrtpCryptoSuite.AES_CM_128_HMAC_SHA1_80)
            srtp_context = SrtpContext(master_key, master_salt, crypto_suite)
            key_salt_raw = master_key + master_salt
            srtp_key_salt_b64 = base64.b64encode(key_salt_raw).decode("ascii")

        sdp_body = gb_device.make_sdp_answer(
            media_ip, media_port, invite_ssrc,
            srtp_enabled=getattr(self, '_srtp_enabled', False),
            srtp_crypto_suite=getattr(self, '_srtp_crypto_suite', 'AES_CM_128_HMAC_SHA1_80'),
            srtp_key_salt=srtp_key_salt_b64,
            session=session,
            time_range=time_range,
        )
        sdp_bytes = sdp_body.encode("utf-8")

        response = (
            f"SIP/2.0 200 OK\r\n"
            f"{via}\r\n"
            f"{from_header}\r\n"
            f"{to_header};tag={uuid.uuid4().hex[:8]}\r\n"
            f"{call_id}\r\n"
            f"{cseq}\r\n"
            f"Contact: <sip:{gb_device.device_id}@{gb_device.host}:{gb_device.port}>\r\n"
            f"Content-Type: application/sdp\r\n"
            f"Content-Length: {len(sdp_bytes)}\r\n\r\n"
        )
        if self._transport:
            self._transport.sendto(response.encode("utf-8") + sdp_bytes, addr)

        gb_device._invite_call_id = call_id
        gb_device._invite_media_ip = sdp_info["media_ip"]
        gb_device._invite_media_port = sdp_info["media_port"]
        gb_device._local_media_port = media_port  # FIXED-P0: 记录本地端口用于BYE时释放
        gb_device._invite_session = session
        gb_device._invite_channel_id = device_id
        gb_device._invite_video = (video_w, video_h, video_fps)
        gb_device._invite_scale = invite_scale  # 下载倍速（s=Download 时由 MANSRTSP Scale 携带）
        if srtp_context:
            gb_device._srtp_context = srtp_context  # type: ignore[attr-defined]

        self._log_debug("out", "sip_invite_ok",
                        msg("gb28181", "invite_ok_sent", detail=f"{media_ip}:{media_port}"),
                        device_id=pf_id,
                        detail={"media": f"{media_ip}:{media_port}",
                                "ssrc": ssrc,
                                "waiting_ack": True,
                                **({"download_scale": invite_scale} if invite_scale is not None else {})})
        logger.info("Sent INVITE 200 OK with SDP for %s (media: %s:%d, session=%s%s)",
                    device_id, media_ip, media_port, session,
                    f", download_scale={invite_scale}" if invite_scale is not None else "")

    def _handle_ack(self, message: str, addr: tuple) -> None:
        lines = message.split("\r\n")
        call_id = ""
        for line in lines:
            if line.startswith("Call-ID:"):
                call_id = line
                break

        gb_devices_snapshot = dict(self._gb_devices)  # FIXED-P0: 快照读取避免并发迭代
        for gb_device in gb_devices_snapshot.values():
            if gb_device._invite_call_id and call_id == gb_device._invite_call_id:
                pf_id = gb_device._protoforge_device_id
                dest_ip = gb_device._invite_media_ip
                dest_port = gb_device._invite_media_port

                if dest_ip and dest_port > 0:
                    if gb_device.rtp_streamer and gb_device.rtp_streamer.is_running:
                        t = asyncio.create_task(gb_device.rtp_streamer.stop())
                        t.add_done_callback(lambda fut: fut.exception() if not fut.cancelled() else None)
                        self._rtp_tasks = [t for t in self._rtp_tasks if not t.done()]  # FIXED-P0: 先清理再append，避免后append的任务被列表推导覆盖丢失
                        self._rtp_tasks.append(t)
                    try:
                        from protoforge.protocols.gb28181.rtp_streamer import RtpStreamer
                        try:  # FIXED-P1: int()对设备ID做异常保护，非数字时回退0
                            # FIXED(wvp-GB28181-pro 实测): RTP 推流 SSRC 必须与 INVITE SDP y= 一致，
                            # 否则 ZLM 单端口模式无法把流映射回平台注册的 stream_id，点播永不就绪
                            invite_ssrc = str(getattr(gb_device, "_invite_ssrc", "") or "")
                            if invite_ssrc.isdigit() and len(invite_ssrc) == 10:
                                ssrc = int(invite_ssrc)
                            else:
                                ssrc = int(gb_device.device_id[-10:]) if len(gb_device.device_id) >= 10 else 0
                        except (ValueError, IndexError):
                            ssrc = 0
                        # FIXED(wvp 回放实测): 不得再做 % 0x3FFFFFFF 截断 —— GB28181 回放 SSRC 以 '1'
                        # 开头（如 1200001771 > 2^30），截断后 RTP 头 SSRC 与平台注册值不一致，
                        # ZLM 按截断值命名流，平台侧回放永不就绪。32 位回绕由打包时 & 0xFFFFFFFF 处理。
                        w, h, fps = getattr(gb_device, "_invite_video",
                                            (gb_device._video_width, gb_device._video_height, gb_device._video_fps))
                        streamer = RtpStreamer(
                            dest_ip=dest_ip,
                            dest_port=dest_port,
                            ssrc=ssrc,
                            width=w,
                            height=h,
                            fps=fps,
                            srtp_context=getattr(gb_device, '_srtp_context', None),
                            gop_size=fps,  # FIXED-P1: GOP间隔=1秒帧数
                        )
                        streamer.set_debug_callback(
                            lambda direction, msg_type, summary, detail=None, did=pf_id:
                                self._log_debug(direction, msg_type, summary, device_id=did, detail=detail)
                        )
                        gb_device.rtp_streamer = streamer
                        t = asyncio.ensure_future(streamer.start())
                        t.add_done_callback(lambda fut: fut.exception() if not fut.cancelled() else None)
                        self._rtp_tasks.append(t)

                        self._log_debug("out", "rtp_stream_start",
                                        f"ACK received, starting RTP video stream to {dest_ip}:{dest_port}",
                                        device_id=pf_id,
                                        detail={"dest": f"{dest_ip}:{dest_port}",
                                                "ssrc": ssrc,
                                                "resolution": f"{w}x{h}",
                                                "fps": fps,
                                                "session": getattr(gb_device, "_invite_session", "Play")})
                        invite_session = getattr(gb_device, "_invite_session", "Play").lower()
                        if invite_session in ("playback", "download"):
                            # 回放/下载为模拟流：时间范围已在 INVITE/SDP 应答中回带
                            self._log_debug("out", "rtp_playback_start",
                                            f"{invite_session.capitalize()} stream simulated "
                                            f"(channel={gb_device._invite_channel_id}"
                                            + (f", scale={gb_device._invite_scale}" if getattr(gb_device, '_invite_scale', None) else "")
                                            + ")",
                                            device_id=pf_id,
                                            detail={"channel": gb_device._invite_channel_id,
                                                    "session": invite_session,
                                                    **({"scale": gb_device._invite_scale} if getattr(gb_device, '_invite_scale', None) else {})})
                    except Exception as e:
                        logger.debug("_handle_ack: ignored exception: %s", e)
                        self._log_debug("out", "rtp_stream_error",
                                        msg("gb28181", "rtp_start_failed", error=e),
                                        device_id=pf_id)
                else:
                    self._log_debug("in", "sip_ack_no_media",
                                    msg("gb28181", "ack_no_media"),
                                    device_id=pf_id)
                break

    def _handle_bye(self, message: str, addr: tuple) -> None:
        lines = message.split("\r\n")
        via = ""
        from_header = ""
        to_header = ""
        call_id = ""
        cseq = ""
        for line in lines:
            if line.startswith("Via:"):
                via = line
            elif line.startswith("From:"):
                from_header = line
            elif line.startswith("To:"):
                to_header = line
            elif line.startswith("Call-ID:"):
                call_id = line
            elif line.startswith("CSeq:"):
                cseq = line

        response = (
            f"SIP/2.0 200 OK\r\n"
            f"{via}\r\n"
            f"{from_header}\r\n"
            f"{to_header}\r\n"
            f"{call_id}\r\n"
            f"{cseq}\r\n"
            f"Content-Length: 0\r\n\r\n"
        )
        if self._transport:
            self._transport.sendto(response.encode("utf-8"), addr)

        for gb_device in dict(self._gb_devices).values():  # FIXED-P0: 快照读取避免并发迭代
            if gb_device._invite_call_id and call_id == gb_device._invite_call_id:
                pf_id = gb_device._protoforge_device_id
                if gb_device.rtp_streamer and gb_device.rtp_streamer.is_running:
                    t = asyncio.ensure_future(gb_device.rtp_streamer.stop())
                    t.add_done_callback(lambda fut: fut.exception() if not fut.cancelled() else None)
                    self._rtp_tasks.append(t)
                    self._log_debug("out", "rtp_stream_stop",
                                    msg("gb28181", "bye_received"),
                                    device_id=pf_id)
                gb_device._invite_call_id = ""
                with self._media_ports_lock:  # FIXED-P0: BYE时释放已分配的媒体端口
                    self._allocated_media_ports.discard(gb_device._local_media_port)
                    self._allocated_media_ports.discard(gb_device._local_media_port + 1)
                gb_device._local_media_port = 0
                break

        self._log_debug("out", "sip_bye_ok", msg("gb28181", "bye_ok_sent"))
        logger.info("Sent BYE 200 OK")

    def _send_response(self, original_message: str, body: str, addr: tuple) -> None:
        if not self._transport:
            return
        lines = original_message.split("\r\n")
        via = ""
        from_header = ""
        to_header = ""
        call_id = ""
        cseq = ""
        for line in lines:
            if line.startswith("Via:"):
                via = line
            elif line.startswith("From:"):
                from_header = line
            elif line.startswith("To:"):
                to_header = line
            elif line.startswith("Call-ID:"):
                call_id = line
            elif line.startswith("CSeq:"):
                cseq = line

        body_bytes = body.encode("gb2312", errors="replace")
        local_host = self._host if self._host != "0.0.0.0" else "127.0.0.1"
        response = (
            f"SIP/2.0 200 OK\r\n"
            f"{via}\r\n"
            f"{from_header}\r\n"
            f"{to_header};tag={uuid.uuid4().hex[:8]}\r\n"
            f"{call_id}\r\n"
            f"{cseq}\r\n"
            f"Contact: <sip:{self._server_id}@{local_host}:{self._port}>\r\n"
            f"Content-Type: Application/MANSCDP+xml\r\n"
            f"Content-Length: {len(body_bytes)}\r\n\r\n"
        )
        try:
            self._transport.sendto(response.encode("utf-8") + body_bytes, addr)
            logger.info("Response 200 OK (%s bytes) sent to %s:%d", len(body_bytes), addr[0], addr[1])
        except Exception as e:
            logger.warning("Failed to send SIP response to %s:%d: %s", addr[0], addr[1], e)


class _SIPProtocolHandler(asyncio.DatagramProtocol):
    def __init__(self, server: GB28181Server):
        self._server = server

    def datagram_received(self, data: bytes, addr: tuple) -> None:
        self._server.handle_message(data, addr)

    def error_received(self, exc: Exception) -> None:
        logger.debug("SIP protocol error: %s", exc)
