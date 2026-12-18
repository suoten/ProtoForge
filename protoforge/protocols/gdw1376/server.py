"""Q/GDW 376.1-2009 电力用户用电信息采集系统通信协议 server（终端/集中器模拟，拨出连接主站）.

帧结构（2009 版）：
  68 | L(2B) | L(2B 重复) | 68 | C(1B) | A(5B) | AFN(1B) | SEQ(1B) | 用户数据(nB) | CS(1B) | 16
  - L 16 位：D0~D1 = 协议标识（0b10 = 376.1），D2~D15 = L1 = C+A+AFN+SEQ+用户数据 字节数
  - C：D7 DIR(1=终端上行)，D6 PRM(1=启动站)，D5 ACD/FCB，D4 保留/FCV，D3~D0 链路功能码
  - A：A1 行政区划码(2B BCD 低位在前) + A2 终端地址(2B BIN 低位在前) + A3 主站地址 MSA/组标志(1B)
  - SEQ：D7 TpV，D6 FIR，D5 FIN，D4 CON，D3~D0 PSEQ/RSEQ（PFC 低 4 位循环）
  - CS：控制域 C 起至用户数据末字节的算术和 mod 256
  - Fn 编码：DT1 各位从低到高 + DT2×8，例 DT=01 00 -> F1、04 00 -> F3、02 01 -> F10、01 10 -> F129
  - Tp 时间标签(6B)：PFC(1B) + 秒分时日(4B BCD) + 允许发送传输延时(1B)；请求带 TpV=1 时应答原样回送

校准：CS 算术和已用 8 帧公开真实抓帧逐字节验证（登录 88 / 心跳 8C / 主站确认 B8、B9 /
复位 FC+29 / 参数设置 F1 / 参数回读 6B / 控制 67）；AFN=04 设置参数与 AFN=0A 回读的
56B 参数体逐字节一致亦经同一终端的真实抓帧对验证。应答控制域/帧序列域（复位 80/E1、
设置与控制 88/E4、88/E1、回读 88/E5）均按抓帧复现。

实现范围（终端/集中器侧，拨出 TCP 连接主站前置机）：
  - 上行：AFN=02 F1 登录（每次连接首帧，PFC 从 1 起）、F3 心跳（heartbeat_interval 周期）
  - 下行：AFN=00 确认/否认记录；AFN=01 复位 -> AFN=00 确认（Tp 回送）；
    AFN=04 设置参数 -> 存储参数体（剥除尾部 16B 消息认证码 PW）+ AFN=00 确认；
    AFN=05 控制命令 -> AFN=00 确认并记录 Fn；AFN=0A 查询参数 -> 原样回送已存参数体；
    AFN=0C F129 当前正向有功电能示值 -> 抄表应答（energy_kwh 点/参数驱动，费率 60/20/10/10%）；
    其他 AFN/Fn（0D/0E/09/0B/10 等）-> AFN=00 F2 否认
未实现（不模拟应答）：ACD/EC 事件上报、AFN=0D/0E 历史与事件数据、PW 消息认证码校验、级联终端。
"""

from __future__ import annotations

import asyncio
import contextlib
import logging
import time
from typing import Any

from protoforge.models.device import DeviceConfig, PointValue
from protoforge.protocols.base import ProtocolErrorCategory, ProtocolServer, ProtocolStatus
from protoforge.protocols.behavior import StandardDeviceBehavior

logger = logging.getLogger(__name__)

FRAME_START = 0x68
FRAME_END = 0x16
PROTO_FLAG = 0b10          # L 域 D0~D1：376.1 协议标识
PW_SIZE = 16               # 消息认证码 PW 固定 16B（AFN=01/04 强制）
TP_SIZE = 6                # 时间标签 Tp 固定 6B
MIN_FRAME_SIZE = 6 + 8 + 2  # 68+L×2+68 + C+A+AFN+SEQ(最少 8B L1) + CS+16
MAX_FRAME_LEN = 4096

# 控制域常用取值（DIR/PRM/功能码按抓帧）
C_UPLINK_LINK = 0xC9       # 终端上行启动帧：DIR=1 PRM=1 FC=9（链路测试/用户数据）
C_TERM_ACK = 0x80          # 终端上行从动帧：FC=0 认可/确认
C_TERM_RESP = 0x88         # 终端上行从动帧：FC=8 响应帧·用户数据

SEQ_TPV = 0x80             # 带时间标签 Tp
SEQ_FIR = 0x40
SEQ_FIN = 0x20
SEQ_CON = 0x10             # 需要确认

AFN_ACK = 0x00             # 确认/否认
AFN_RESET = 0x01           # 复位
AFN_LINK = 0x02            # 链路接口检测（登录/退出/心跳）
AFN_SET_PARAM = 0x04       # 设置参数
AFN_CONTROL = 0x05         # 控制命令
AFN_QUERY_PARAM = 0x0A     # 查询参数
AFN_CLASS1 = 0x0C          # 请求 1 类数据（实时数据）
AFN_CLASS2 = 0x0D          # 请求 2 类数据（历史数据）
AFN_CLASS3 = 0x0E          # 请求 3 类数据（事件数据）

FN_CONFIRM = 1             # AFN=00 F1 确认
FN_DENY = 2                # AFN=00 F2 否认
FN_LOGIN = 1               # AFN=02 F1 登录
FN_EXIT = 2                # AFN=02 F2 退出
FN_HEARTBEAT = 3           # AFN=02 F3 心跳
FN_METER_ENERGY = 129      # AFN=0C F129 当前正向有功电能示值（总、费率 1~M）

TARIFF_RATIOS = (0.6, 0.2, 0.1, 0.1)  # 费率 1~4 示值占比（默认 4 费率，与 698.45 一致）


class FrameError(ValueError):
    """帧校验失败（长度/协议标识/CS/结构非法）。"""


def checksum(data: bytes) -> int:
    """CS：算术和 mod 256（已用 8 帧真实抓帧校准）。"""
    return sum(data) & 0xFF


def encode_length(l1: int) -> int:
    """L1（C+A+AFN+SEQ+用户数据字节数）编码为 16 位 L 域（低 2 位 = 协议标识）。"""
    return ((l1 & 0x3FFF) << 2) | PROTO_FLAG


def decode_length(raw: int) -> int:
    if raw & 0x03 != PROTO_FLAG:
        raise FrameError(f"protocol flag bits must be 0b10, got {raw & 0x03:#04x}")
    return raw >> 2


def enc_fn(fn: int) -> bytes:
    """信息类 Fn 编码为 DT1/DT2 两字节。"""
    if not 1 <= fn <= 2048:
        raise ValueError(f"Fn {fn} out of range 1-2048")
    dt2, bit = divmod(fn - 1, 8)
    return bytes([1 << bit, dt2])


def decode_fn_list(dt1: int, dt2: int) -> list[int]:
    """DT1/DT2 解码为 Fn 列表（DT1 多位同时置位表示批量）。"""
    return [dt2 * 8 + bit + 1 for bit in range(8) if dt1 & (1 << bit)]


def build_frame(control: int, addr: bytes, afn: int, seq: int, payload: bytes) -> bytes:
    """构造完整帧。addr 为 5B 地址域，payload 为 SEQ 之后的用户数据（DA/DT/正文/Tp）。"""
    if len(addr) != 5:
        raise ValueError("addr must be 5 bytes")
    if len(payload) > MAX_FRAME_LEN:
        raise ValueError("payload too long")
    l1 = 1 + len(addr) + 1 + 1 + len(payload)
    l = encode_length(l1)
    user = bytes([control]) + addr + bytes([afn, seq]) + payload
    return (bytes([FRAME_START]) + l.to_bytes(2, "little") + l.to_bytes(2, "little")
            + bytes([FRAME_START]) + user + bytes([checksum(user), FRAME_END]))


def parse_frame(data: bytes) -> dict[str, Any]:
    """解析一帧（两个方向均可），CS/长度/结构非法抛 FrameError。"""
    if len(data) < MIN_FRAME_SIZE:
        raise FrameError(f"frame too short ({len(data)} bytes)")
    if data[0] != FRAME_START or data[5] != FRAME_START:
        raise FrameError("frame must start with 68 ... 68")
    if data[-1] != FRAME_END:
        raise FrameError("frame must end with 16H")
    l_raw = int.from_bytes(data[1:3], "little")
    if data[1:3] != data[3:5]:
        raise FrameError("duplicate L fields mismatch")
    l1 = decode_length(l_raw)
    if l1 < 8:
        raise FrameError(f"L1 too small: {l1}")
    if len(data) != l1 + 8:
        raise FrameError(f"length mismatch: L1={l1} implies {l1 + 8} bytes, got {len(data)}")
    if checksum(data[6:-2]) != data[-2]:
        raise FrameError(f"CS mismatch: got {data[-2]:02X}, expect {checksum(data[6:-2]):02X}")
    control, afn, seq = data[6], data[12], data[13]
    return {
        "control": control,
        "dir": bool(control & 0x80),
        "prm": bool(control & 0x40),
        "acd": bool(control & 0x20) and control & 0x80,
        "fc": control & 0x0F,
        "region_bcd": data[7:9],
        "terminal_addr": int.from_bytes(data[9:11], "little"),
        "msa": data[11],
        "afn": afn,
        "seq": seq,
        "tpv": bool(seq & SEQ_TPV),
        "fir": bool(seq & SEQ_FIR),
        "fin": bool(seq & SEQ_FIN),
        "con": bool(seq & SEQ_CON),
        "pseq": seq & 0x0F,
        "payload": data[14:-2],
    }


def _bcd_le(scaled: int, nbytes: int) -> bytes:
    """十进制整数 -> nbytes BCD，低位字节在前（如 1138 -> 38 11 00 00）。"""
    scaled = max(0, min(scaled, int("9" * (nbytes * 2))))
    digits = str(scaled).zfill(nbytes * 2)
    return bytes.fromhex(digits)[::-1]


def encode_energy_5b(kwh: float) -> bytes:
    """电能示值 5B：1B 溢出/符号标志(00=正常) + 4B BCD ×0.01 kWh（11.38 -> 00 38 11 00 00）。"""
    scaled = min(int(round(max(0.0, float(kwh)) * 100)), 99_999_999)
    return b"\x00" + _bcd_le(scaled, 4)


def decode_energy_5b(raw: bytes) -> float:
    if len(raw) != 5:
        raise FrameError("energy value must be 5 bytes")
    digits = "".join(f"{b >> 4}{b & 0x0F}" for b in raw[1:5][::-1])
    return int(digits) / 100


def meter_time_5b() -> bytes:
    """终端抄表时间 5B BCD：分 时 日 月 年（各 1 字节）。"""
    t = time.localtime()
    return bytes.fromhex(f"{t.tm_min:02d}{t.tm_hour:02d}{t.tm_mday:02d}"
                         f"{t.tm_mon:02d}{t.tm_year % 100:02d}")


class Gdw1376Behavior(StandardDeviceBehavior):
    """376.1 终端设备行为 — energy_kwh 点位可被生成器驱动，作为 F129 抄表数据源。"""


class Gdw1376Server(ProtocolServer):
    """Q/GDW 376.1 server（用电信息采集终端/集中器仿真，拨出连接主站前置机 TCP）。"""

    protocol_name = "gdw1376"
    protocol_display_name = "Q/GDW 376.1"
    protocol_description = (
        "Q/GDW 376.1-2009 电力用户用电信息采集系统通信协议 - 终端/集中器仿真：拨出 TCP 连接主站前置机，"
        "登录/心跳链路维持，应答复位/设置参数/控制命令/查询参数/抄表（AFN=0C F129 正向有功电能示值），"
        "CS 算术和与帧序列域经 8 帧真实抓帧逐字节校准，供电采主站/采集平台联调"
    )
    protocol_version = "1.0"

    def __init__(self):
        super().__init__()
        self._behaviors: dict[str, Gdw1376Behavior] = {}
        self._device_configs: dict[str, DeviceConfig] = {}
        self._device_tasks: dict[str, asyncio.Task] = {}
        self._conns: dict[str, tuple[asyncio.StreamReader, asyncio.StreamWriter]] = {}
        self._pfc: dict[str, int] = {}
        self._params: dict[tuple[str, bytes], bytes] = {}
        self._logged_in: set[str] = set()
        self._center_host = "127.0.0.1"
        self._center_port = 3761
        self._running = False
        self._reconnect_interval = 3.0

    # ------------------------------------------------------------------
    # lifecycle
    # ------------------------------------------------------------------
    async def start(self, config: dict[str, Any]) -> None:
        self._status = ProtocolStatus.STARTING
        self._apply_connection_limit(config)
        self._center_host = str(config.get("center_host", "127.0.0.1")).strip() or "127.0.0.1"
        self._center_port = int(config.get("center_port", 3761))
        if not 1 <= self._center_port <= 65535:
            raise ValueError(f"center_port {self._center_port} out of range 1-65535")
        self._running = True
        for device_id in list(self._device_configs):
            self._ensure_device_task(device_id)
        self._status = ProtocolStatus.RUNNING
        logger.info("376.1 terminal simulator started: master=%s:%d", self._center_host, self._center_port)
        self._log_debug("system", "server_start",
                        f"376.1 terminal simulator started (master={self._center_host}:{self._center_port})",
                        detail={"master": f"{self._center_host}:{self._center_port}"})

    async def stop(self) -> None:
        try:
            self._running = False
            for task in self._device_tasks.values():
                task.cancel()
            for task in self._device_tasks.values():
                with contextlib.suppress(asyncio.CancelledError, Exception):
                    await task
            self._device_tasks.clear()
            for _reader, writer in self._conns.values():
                with contextlib.suppress(Exception):
                    writer.close()
            self._conns.clear()
        except Exception as e:
            logger.warning("376.1 server stop error: %s", e)
        finally:
            self._status = ProtocolStatus.STOPPED
            logger.info("376.1 server stopped")
            self._log_debug("system", "server_stop", "376.1 terminal simulator stopped")

    # ------------------------------------------------------------------
    # per-device link
    # ------------------------------------------------------------------
    def _ensure_device_task(self, device_id: str) -> None:
        old = self._device_tasks.pop(device_id, None)
        if old:
            old.cancel()
        if self._running:
            self._device_tasks[device_id] = asyncio.create_task(self._device_loop(device_id))

    def _device_protocol_cfg(self, device_id: str) -> dict[str, Any]:
        cfg = self._device_configs.get(device_id)
        return dict(cfg.protocol_config) if cfg and cfg.protocol_config else {}

    def _addr5(self, device_id: str) -> bytes:
        pc = self._device_protocol_cfg(device_id)
        digits = "".join(ch for ch in str(pc.get("region_code", "4403")) if ch.isdigit()).zfill(4)[-4:]
        a1 = bytes.fromhex(digits[2:4] + digits[0:2])  # BCD 低位在前：4403 -> 03 44
        a2 = (max(1, int(pc.get("terminal_addr", 4) or 1)) & 0xFFFF).to_bytes(2, "little")
        return a1 + a2 + b"\x00"  # 终端发起帧 MSA=0

    def _next_pfc(self, device_id: str) -> int:
        pfc = (self._pfc.get(device_id, 0) + 1) & 0xFF
        self._pfc[device_id] = pfc
        return pfc

    async def _device_loop(self, device_id: str) -> None:
        pc = self._device_protocol_cfg(device_id)
        host = str(pc.get("center_host", "") or self._center_host)
        port = int(pc.get("center_port", 0) or self._center_port)
        hb_interval = max(0.0, float(pc.get("heartbeat_interval", 60) or 0))
        try:
            while self._running and device_id in self._behaviors:
                try:
                    reader, writer = await asyncio.open_connection(host, port)
                except OSError as e:
                    self._log_debug("recv", "connect_failed",
                                    f"376.1 connect to master {host}:{port} failed: {e}",
                                    device_id=device_id)
                    await asyncio.sleep(self._reconnect_interval)
                    continue
                self._conns[device_id] = (reader, writer)
                self._pfc[device_id] = 0
                self._logged_in.discard(device_id)
                self._log_debug("send", "connected",
                                f"376.1 terminal connected to master {host}:{port}", device_id=device_id)
                recv_task = asyncio.create_task(self._recv_loop(device_id, reader))
                try:
                    await self._send_link_frame(device_id, writer, AFN_LINK, FN_LOGIN)
                    await self._heartbeat_loop(device_id, writer, hb_interval)
                except asyncio.CancelledError:
                    recv_task.cancel()
                    raise
                except Exception as e:
                    self._log_debug("recv", "link_error", f"376.1 terminal link error: {e}", device_id=device_id)
                finally:
                    self._conns.pop(device_id, None)
                    recv_task.cancel()
                    with contextlib.suppress(Exception):
                        writer.close()
                if self._running and device_id in self._behaviors:
                    await asyncio.sleep(self._reconnect_interval)
        except asyncio.CancelledError:
            pass

    async def _heartbeat_loop(self, device_id: str, writer: asyncio.StreamWriter, interval: float) -> None:
        next_hb = time.monotonic() + interval if interval > 0 else float("inf")
        while self._running and device_id in self._behaviors:
            if time.monotonic() >= next_hb:
                await self._send_link_frame(device_id, writer, AFN_LINK, FN_HEARTBEAT)
                next_hb = time.monotonic() + interval
            await asyncio.sleep(0.2)

    # ------------------------------------------------------------------
    # uplink frames
    # ------------------------------------------------------------------
    async def _send_link_frame(self, device_id: str, writer: asyncio.StreamWriter,
                               afn: int, fn: int) -> None:
        """终端发起帧：C=C9（DIR=1 PRM=1 FC=9），SEQ=FIR|FIN|CON|PFC 低 4 位，数据 = p0 + Fn。"""
        pseq = self._next_pfc(device_id) & 0x0F
        seq = SEQ_FIR | SEQ_FIN | SEQ_CON | pseq
        payload = b"\x00\x00" + enc_fn(fn)
        frame = build_frame(C_UPLINK_LINK, self._addr5(device_id), afn, seq, payload)
        writer.write(frame)
        await writer.drain()
        name = {FN_LOGIN: "login", FN_EXIT: "exit", FN_HEARTBEAT: "heartbeat"}.get(fn, f"f{fn}")
        self._log_debug("send", f"afn_{afn:02X}_{name}",
                        f"376.1 uplink AFN={afn:02X} F{fn} ({name}) sent (PSEQ={pseq})",
                        device_id=device_id, detail={"afn": f"0x{afn:02X}", "fn": fn, "pseq": pseq})

    # ------------------------------------------------------------------
    # downlink handling
    # ------------------------------------------------------------------
    async def _recv_loop(self, device_id: str, reader: asyncio.StreamReader) -> None:
        buf = b""
        try:
            while self._running and device_id in self._behaviors:
                chunk = await reader.read(1024)
                if not chunk:
                    self._log_debug("recv", "link_closed",
                                    "376.1 master closed the connection", device_id=device_id)
                    return
                buf += chunk
                while True:
                    frame, buf = self._extract_frame(buf)
                    if frame is None:
                        break
                    if self.should_drop_frame():
                        continue
                    response = await self._handle_master_frame(device_id, frame)
                    if response:
                        conn = self._conns.get(device_id)
                        if conn:
                            conn[1].write(response)
                            await conn[1].drain()
        except asyncio.CancelledError:
            raise
        except Exception as e:
            self._log_debug("recv", "link_error", f"376.1 recv error: {e}", device_id=device_id)

    @staticmethod
    def _extract_frame(buf: bytes) -> tuple[bytes | None, bytes]:
        idx = buf.find(FRAME_START.to_bytes(1, "big"))
        if idx < 0:
            return None, b""
        buf = buf[idx:]
        if len(buf) < MIN_FRAME_SIZE:
            return None, buf
        l_raw = int.from_bytes(buf[1:3], "little")
        if buf[3:5] != buf[1:3] or l_raw & 0x03 != PROTO_FLAG or l_raw >> 2 < 8:
            return None, buf[1:]
        total = (l_raw >> 2) + 8
        if len(buf) < total:
            return None, buf
        if buf[total - 1] != FRAME_END:
            return None, buf[1:]
        return buf[:total], buf[total:]

    def _seq_response(self, tpv: bool, req_seq: int) -> int:
        """应答 SEQ：TpV 随请求，FIR|FIN，RSEQ = 请求 PSEQ。"""
        return ((SEQ_TPV if tpv else 0) | SEQ_FIR | SEQ_FIN | (req_seq & 0x0F))

    def _confirm(self, control: int, addr5: bytes, resp_seq: int, tp: bytes,
                 deny: bool = False) -> bytes:
        fn = FN_DENY if deny else FN_CONFIRM
        return build_frame(control, addr5, AFN_ACK, resp_seq, b"\x00\x00" + enc_fn(fn) + tp)

    async def _handle_master_frame(self, device_id: str, frame: bytes) -> bytes | None:
        """处理主站下行帧，返回应答帧字节（无应答返回 None）。纯逻辑，便于单测。"""
        try:
            msg = parse_frame(frame)
        except FrameError as e:
            self.record_protocol_error(ProtocolErrorCategory.FRAME_PARSE, f"376.1 downlink frame error: {e}")
            self._log_debug("recv", "frame_error", f"376.1 bad downlink frame: {e}", device_id=device_id)
            return None
        addr5 = frame[7:12]
        afn, seq, payload = msg["afn"], msg["seq"], msg["payload"]
        tp = payload[-TP_SIZE:] if msg["tpv"] and len(payload) >= TP_SIZE else b""
        resp_seq = self._seq_response(msg["tpv"], seq)

        if not msg["prm"]:
            # 主站对终端上行的响应（登录/心跳确认等）
            if afn == AFN_ACK and len(payload) >= 4:
                fns = decode_fn_list(payload[2], payload[3])
                if FN_CONFIRM in fns:
                    self._logged_in.add(device_id)
                    self._log_debug("recv", f"afn_{afn:02X}_confirm",
                                    "376.1 master confirm received", device_id=device_id)
                elif FN_DENY in fns:
                    self._log_debug("recv", f"afn_{afn:02X}_deny",
                                    "376.1 master deny received", device_id=device_id)
            else:
                self._log_debug("recv", f"afn_{afn:02X}",
                                f"376.1 master response AFN={afn:02X} received", device_id=device_id)
            return None

        if afn == AFN_RESET:
            self._log_debug("recv", f"afn_{afn:02X}", "376.1 master reset command -> confirm",
                            device_id=device_id)
            return self._confirm(C_TERM_ACK, addr5, resp_seq, tp)

        if afn == AFN_LINK:
            self._log_debug("recv", f"afn_{afn:02X}", "376.1 master link test -> confirm",
                            device_id=device_id)
            return self._confirm(C_TERM_ACK, addr5, resp_seq, tp)

        if afn == AFN_SET_PARAM:
            end = len(payload) - (TP_SIZE if msg["tpv"] else 0)
            body = payload[4:end]
            if len(body) >= PW_SIZE:
                self._params[(device_id, payload[:4])] = body[:-PW_SIZE]
                self._log_debug("recv", f"afn_{afn:02X}",
                                f"376.1 param set stored ({len(body) - PW_SIZE} bytes) -> confirm",
                                device_id=device_id, detail={"da_dt": payload[:4].hex()})
            else:
                self._log_debug("recv", f"afn_{afn:02X}",
                                f"376.1 param set too short ({len(body)} bytes) -> confirm only",
                                device_id=device_id)
            return self._confirm(C_TERM_RESP, addr5, resp_seq, tp)

        if afn == AFN_CONTROL:
            fns = decode_fn_list(payload[2], payload[3]) if len(payload) >= 4 else []
            self._log_debug("recv", f"afn_{afn:02X}",
                            f"376.1 control command F{','.join(str(f) for f in fns) or '?'} -> confirm",
                            device_id=device_id)
            return self._confirm(C_TERM_RESP, addr5, resp_seq, tp)

        if afn == AFN_QUERY_PARAM:
            blob = self._params.get((device_id, payload[:4]))
            if blob is None:
                self._log_debug("recv", f"afn_{afn:02X}",
                                "376.1 param query for unstored DA/DT -> deny", device_id=device_id)
                return self._confirm(C_TERM_ACK, addr5, resp_seq, tp, deny=True)
            self._log_debug("recv", f"afn_{afn:02X}",
                            f"376.1 param query -> echo {len(blob)} bytes", device_id=device_id)
            return build_frame(C_TERM_RESP, addr5, AFN_QUERY_PARAM, resp_seq, payload[:4] + blob + tp)

        if afn == AFN_CLASS1:
            fns = decode_fn_list(payload[2], payload[3]) if len(payload) >= 4 else []
            if FN_METER_ENERGY in fns:
                self._log_debug("recv", f"afn_{afn:02X}_f{FN_METER_ENERGY}",
                                "376.1 read meter active energy (F129) -> response", device_id=device_id)
                content = self._energy_content(device_id)
                return build_frame(C_TERM_RESP, addr5, AFN_CLASS1, resp_seq, payload[:4] + content + tp)
            self._log_debug("recv", f"afn_{afn:02X}",
                            f"376.1 class-1 read Fn {fns or '?'} not implemented -> deny",
                            device_id=device_id)
            return self._confirm(C_TERM_ACK, addr5, resp_seq, tp, deny=True)

        self._log_debug("recv", f"afn_{afn:02X}",
                        f"376.1 AFN={afn:02X} not implemented -> deny", device_id=device_id)
        return self._confirm(C_TERM_ACK, addr5, resp_seq, tp, deny=True)

    def _energy_content(self, device_id: str) -> bytes:
        """F129 应答数据单元内容：抄表时间(5B) + 费率数 M + (M+1)×电能示值 5B。"""
        pc = self._device_protocol_cfg(device_id)
        energy = pc.get("energy_kwh", 12345.67)
        behavior = self._behaviors.get(device_id)
        if behavior:
            with contextlib.suppress(TypeError, ValueError):
                v = behavior.get_value("energy_kwh")
                if v not in (None, ""):
                    energy = float(v)
        m = max(0, min(14, int(pc.get("tariff_count", 4) or 0)))
        values = [max(0.0, float(energy))] + [max(0.0, float(energy)) * TARIFF_RATIOS[i] for i in range(m)]
        return meter_time_5b() + bytes([m]) + b"".join(encode_energy_5b(v) for v in values)

    # ------------------------------------------------------------------
    # device registry / engine API
    # ------------------------------------------------------------------
    async def create_device(self, device_config: DeviceConfig) -> str:
        self._device_configs[device_config.id] = device_config
        self._behaviors[device_config.id] = Gdw1376Behavior(device_config.points)
        self._ensure_device_task(device_config.id)
        self._update_default_device(device_config.id)
        self._log_debug("system", "device_create",
                        f"376.1 terminal created: {device_config.name} ({len(device_config.points)} points)",
                        device_id=device_config.id)
        logger.info("376.1 terminal created: %s (%d points)", device_config.id, len(device_config.points))
        return device_config.id

    async def remove_device(self, device_id: str) -> None:
        self._behaviors.pop(device_id, None)
        self._device_configs.pop(device_id, None)
        task = self._device_tasks.pop(device_id, None)
        if task:
            task.cancel()
        conn = self._conns.pop(device_id, None)
        if conn:
            with contextlib.suppress(Exception):
                conn[1].close()
        self._params = {k: v for k, v in self._params.items() if k[0] != device_id}
        self._logged_in.discard(device_id)
        self._clear_default_device(device_id)
        self._log_debug("system", "device_remove", f"376.1 terminal removed: {device_id}", device_id=device_id)

    async def read_points(self, device_id: str) -> list[PointValue]:
        behavior = self._behaviors.get(device_id)
        if not behavior:
            return []
        return [PointValue(name=name, value=behavior.get_value(name),
                           timestamp=time.time(), quality="good", simulated=True)
                for name in behavior._values]

    async def write_point(self, device_id: str, point_name: str, value: Any) -> bool:
        behavior = self._behaviors.get(device_id)
        if not behavior:
            return False
        behavior.on_write(point_name, value)
        self._log_debug("recv", "point_write", f"376.1 write {point_name}={value}", device_id=device_id)
        return True

    async def sync_point_value(self, device_id: str, point_name: str, value: Any) -> None:
        behavior = self._behaviors.get(device_id)
        if behavior:
            behavior.set_value(point_name, value)

    def get_config_schema(self) -> dict[str, Any]:
        return {
            "type": "object",
            "properties": {
                "center_host": {"type": "string", "default": "127.0.0.1",
                                "description": "Master front-end (主站前置机) TCP address to dial out to"},
                "center_port": {"type": "integer", "default": 3761,
                                "description": "Master front-end TCP port (no standard port, follow your platform)"},
                "region_code": {"type": "string", "default": "4403",
                                "description": "A1 administrative region code, 4 BCD digits"},
                "terminal_addr": {"type": "integer", "default": 4,
                                  "description": "A2 terminal/collector address (1-65535)"},
                "heartbeat_interval": {"type": "integer", "default": 60,
                                       "description": "Heartbeat (AFN=02 F3) cycle in seconds (0 = disabled)"},
                "energy_kwh": {"type": "number", "default": 12345.67,
                               "description": "Active energy reading (kWh) answered for AFN=0C F129; "
                                              "a point named energy_kwh overrides it live"},
                "tariff_count": {"type": "integer", "default": 4,
                                 "description": "Tariff count M in F129 answer (0-14, tariffs split 60/20/10/10%)"},
            },
        }
