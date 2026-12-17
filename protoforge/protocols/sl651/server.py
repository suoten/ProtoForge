"""SL 651-2014 水文监测数据通信规约 server（遥测站 RTU 模拟，拨出连接中心站）.

HEX/BCD 编码传输模式（v1）：
帧：7E 7E | 中心站地址(1B) | 遥测站地址(5B BCD) | 密码(2B) | 功能码(1B) |
    上下行标志及正文长度(2B, 下行最高位=1；长度 = 02H 与结束符之间的字节数) |
    02H | 报文正文 | 结束符(上行 03H / 下行查询 05H / 下行确认 06H) | CRC16(2B, 大端)
下行帧地址域顺序相反：7E 7E | 遥测站地址(5B) | 中心站地址(1B) | ...

CRC16：多项式 X16+X15+X2+1（反射 0xA001），初值 0xFFFF，无异或，校验范围为
帧内 CRC 之前的全部字节——已用三帧真实黄金报文（加报 0x2C63 / 上报 0x8397 /
下行确认 0xDB17）逐字节验证。

要素编码：标识符(1B) + 数据长度/小数位字节(1B: 高 5 位 = 数据字节数, 低 3 位 = 小数位数)
+ 数据(nB BCD 数字)。例：0.345m 水位(4B3 位小数) -> 39 23 00 00 03 45；
12.04V 电压(2B2 位) -> 38 12 12 04；13.0mm 雨量(3B1 位) -> 20 19 00 01 30。

实现范围（遥测站侧）：
  - 设备拨出 TCP 连接中心站（center_host/center_port），断线自动重连
  - 上行：32H 加报（report_interval 周期）、01H 测试报（link_interval 链路维持）、
    写 report_trigger 点位立即加报一次
  - 下行：3AH 查询实时数据 -> 同功能码上行应答（F1F1 站址块 + F0F0 观测时间 + 要素）；
    确认报文（结束符 06H）记录日志；其他功能码记录后忽略
点位「地址」填要素标识符十六进制（如 39 / 0x39），按规约默认精度编码。
"""

from __future__ import annotations

import asyncio
import contextlib
import logging
import time
from typing import Any

from protoforge.models.device import DeviceConfig, PointValue
from protoforge.protocols.base import ProtocolErrorCategory, ProtocolServer, ProtocolStatus, shutdown_server_task
from protoforge.protocols.behavior import StandardDeviceBehavior

logger = logging.getLogger(__name__)

FRAME_HEAD = b"\x7e\x7e"
STX = 0x02
ETX_UP = 0x03            # 上行报文结束符
ETX_DOWN_QUERY = 0x05    # 下行查询报文结束符
ETX_DOWN_ACK = 0x06      # 下行确认报文结束符

FC_TEST = 0x01           # 测试报（链路维持）
FC_ADD_REPORT = 0x32     # 加报报文
FC_TIMED_REPORT = 0x33   # 定时报报文
FC_QUERY_REALTIME = 0x3A  # 查询实时数据（下行，同功能码应答）

# 要素标识符 -> (名称, 数据字节数, 小数位数)（SL 651-2014 附录 C 常用要素，黄金报文校准）
ELEMENT_DEFS: dict[int, tuple[str, int, int]] = {
    0x03: ("水温", 2, 1),
    0x20: ("当前雨量", 3, 1),
    0x22: ("五分钟雨量", 3, 1),
    0x27: ("瞬时流量", 4, 3),
    0x36: ("断面平均流速", 3, 3),
    0x37: ("瞬时流速", 3, 3),
    0x38: ("电池电压", 2, 2),
    0x39: ("瞬时河道水位", 4, 3),
    0x3A: ("库(闸、站)下水位", 4, 3),
    0x45: ("遥测站状态", 4, 0),
    0x47: ("溶解氧", 2, 1),
}

HEADER_SIZE = 13  # 7E7E(2) + 中心站(1) + 遥测站(5) + 密码(2) + 功能码(1) + 标志及长度(2)
MIN_FRAME_SIZE = HEADER_SIZE + 1 + 1 + 2  # + 02H + 结束符 + CRC


class FrameError(ValueError):
    """帧校验失败（CRC/长度/结构非法）。"""


def crc16_sl651(data: bytes) -> int:
    """SL 651-2014 CRC16：X16+X15+X2+1（反射 0xA001），初值 0xFFFF，无异或。"""
    crc = 0xFFFF
    for byte in data:
        crc ^= byte
        for _ in range(8):
            crc = (crc >> 1) ^ 0xA001 if crc & 1 else crc >> 1
    return crc


def _bcd_bytes(digits: str, nbytes: int) -> bytes:
    digits = str(digits).zfill(nbytes * 2)[-nbytes * 2:]
    if not digits.isdigit():
        digits = "0" * (nbytes * 2)
    return bytes.fromhex(digits)


def _addr_bytes(rtu_addr: str) -> bytes:
    """遥测站地址（5B BCD）：输入 10 位数字字符串。"""
    return _bcd_bytes("".join(ch for ch in str(rtu_addr) if ch.isdigit()), 5)


def _bcd_time(time_tuple: time.struct_time, six: bool) -> bytes:
    fmt = "%y%m%d%H%M%S" if six else "%y%m%d%H%M"
    return _bcd_bytes(time.strftime(fmt, time_tuple), 6 if six else 5)


def encode_element(elem_id: int, value: Any) -> bytes:
    """要素编码：标识符 + 长度/小数位字节(高5位字节数|低3位小数) + BCD 数据。"""
    _name, nbytes, decimals = ELEMENT_DEFS[elem_id]
    scaled = int(round(float(value) * (10 ** decimals)))
    if scaled < 0:
        scaled = 0
    data = _bcd_bytes(str(scaled), nbytes)
    len_byte = (nbytes << 3) | decimals
    return bytes([elem_id, len_byte]) + data


def decode_element(raw: bytes) -> tuple[int, float]:
    """解码单个要素（标识符 + 长度字节 + 数据），返回 (要素标识符, 数值)。"""
    if len(raw) < 2:
        raise FrameError("element shorter than header")
    elem_id, len_byte = raw[0], raw[1]
    nbytes, decimals = len_byte >> 3, len_byte & 0x07
    data = raw[2:2 + nbytes]
    if len(data) < nbytes:
        raise FrameError(f"element {elem_id:#04x} data incomplete")
    digits = "".join(f"{b >> 4}{b & 0x0F}" for b in data)
    value = int(digits) / (10 ** decimals) if decimals else int(digits)
    return elem_id, value


def build_frame(fc: int, body: bytes, *, downlink: bool = False, end_marker: int | None = None,
                center_addr: int = 1, rtu_addr: bytes = b"\x00" * 5, password: bytes = b"\x00\x00") -> bytes:
    """构造一帧。end_marker 缺省：上行 03H；下行 05H（查询）。"""
    length = len(body)
    flag = (0x8000 | length) if downlink else length
    if downlink:
        head = FRAME_HEAD + rtu_addr + bytes([center_addr & 0xFF])
    else:
        head = FRAME_HEAD + bytes([center_addr & 0xFF]) + rtu_addr
    core = (head + password[:2] + bytes([fc]) + flag.to_bytes(2, "big")
            + bytes([STX]) + body + bytes([end_marker if end_marker is not None
                                           else (ETX_DOWN_QUERY if downlink else ETX_UP)]))
    return core + crc16_sl651(core).to_bytes(2, "big")


def parse_frame(data: bytes) -> dict[str, Any]:
    """解析一帧（两个方向均可），返回 center_addr/rtu_addr/password/fc/downlink/body/end_marker。
    CRC 或长度非法抛 FrameError。"""
    if len(data) < MIN_FRAME_SIZE:
        raise FrameError(f"frame too short ({len(data)} bytes)")
    if data[:2] != FRAME_HEAD:
        raise FrameError("frame head must be 7E7E")
    expected_crc = int.from_bytes(data[-2:], "big")
    actual_crc = crc16_sl651(data[:-2])
    if expected_crc != actual_crc:
        raise FrameError(f"CRC mismatch: got {expected_crc:04x}, expect {actual_crc:04x}")
    flag = int.from_bytes(data[11:13], "big")
    downlink = bool(flag & 0x8000)
    length = flag & 0x7FFF
    if downlink:
        rtu_addr, center_addr = data[2:7], data[7]
    else:
        center_addr, rtu_addr = data[2], data[3:8]
    stx_idx, end_idx = HEADER_SIZE, len(data) - 3
    if data[stx_idx] != STX:
        raise FrameError("missing 02H start marker after header")
    body = data[stx_idx + 1:end_idx]
    if length != len(body):
        raise FrameError(f"length mismatch: flag says {length}, body is {len(body)}")
    return {
        "center_addr": center_addr, "rtu_addr": rtu_addr,
        "password": data[8:10], "fc": data[10], "downlink": downlink,
        "body": body, "end_marker": data[end_idx],
    }


class SL651Behavior(StandardDeviceBehavior):
    """SL651 遥测站设备行为 — 点位地址 = 要素标识符十六进制。"""


class SL651Server(ProtocolServer):
    """SL 651-2014 server（遥测站 RTU 仿真，拨出连接中心站 TCP）。"""

    protocol_name = "sl651"
    protocol_display_name = "SL 651-2014 Hydrology"
    protocol_description = (
        "SL 651-2014 水文监测数据通信规约（HEX/BCD 模式）- 遥测站 RTU 仿真：拨出 TCP 连接中心站，"
        "周期发送测试报(01H)/加报(32H)，应答 3AH 查询实时数据，CRC16 黄金报文校准，供水文平台联调"
    )
    protocol_version = "1.0"

    def __init__(self):
        super().__init__()
        self._behaviors: dict[str, SL651Behavior] = {}
        self._device_configs: dict[str, DeviceConfig] = {}
        self._device_tasks: dict[str, asyncio.Task] = {}
        self._conns: dict[str, tuple[asyncio.StreamReader, asyncio.StreamWriter]] = {}
        self._serials: dict[str, int] = {}
        self._center_host = "127.0.0.1"
        self._center_port = 5600
        self._running = False
        self._reconnect_interval = 3.0

    # ------------------------------------------------------------------
    # lifecycle
    # ------------------------------------------------------------------
    async def start(self, config: dict[str, Any]) -> None:
        self._status = ProtocolStatus.STARTING
        self._apply_connection_limit(config)
        self._center_host = str(config.get("center_host", "127.0.0.1")).strip() or "127.0.0.1"
        self._center_port = int(config.get("center_port", 5600))
        if not 1 <= self._center_port <= 65535:
            raise ValueError(f"center_port {self._center_port} out of range 1-65535")
        self._running = True
        for device_id in list(self._device_configs):
            self._ensure_device_task(device_id)
        self._status = ProtocolStatus.RUNNING
        logger.info("SL651 RTU simulator started: center=%s:%d", self._center_host, self._center_port)
        self._log_debug("system", "server_start",
                        f"SL651 RTU simulator started (center={self._center_host}:{self._center_port})",
                        detail={"center": f"{self._center_host}:{self._center_port}"})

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
            logger.warning("SL651 server stop error: %s", e)
        finally:
            self._status = ProtocolStatus.STOPPED
            logger.info("SL651 server stopped")
            self._log_debug("system", "server_stop", "SL651 RTU simulator stopped")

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

    async def _device_loop(self, device_id: str) -> None:
        pc = self._device_protocol_cfg(device_id)
        host = str(pc.get("center_host", "") or self._center_host)
        port = int(pc.get("center_port", 0) or self._center_port)
        report_interval = max(0.0, float(pc.get("report_interval", 60) or 0))
        link_interval = max(0.0, float(pc.get("link_interval", 300) or 0))
        try:
            while self._running and device_id in self._behaviors:
                try:
                    reader, writer = await asyncio.open_connection(host, port)
                except OSError as e:
                    self._log_debug("recv", "connect_failed",
                                    f"SL651 connect to center {host}:{port} failed: {e}",
                                    device_id=device_id)
                    await asyncio.sleep(self._reconnect_interval)
                    continue
                self._conns[device_id] = (reader, writer)
                self._log_debug("send", "connected",
                                f"SL651 RTU connected to center {host}:{port}", device_id=device_id)
                recv_task = asyncio.create_task(self._recv_loop(device_id, reader))
                try:
                    await self._report_loop(device_id, writer, report_interval, link_interval)
                except asyncio.CancelledError:
                    recv_task.cancel()
                    raise
                except Exception as e:
                    self._log_debug("recv", "link_error", f"SL651 RTU link error: {e}", device_id=device_id)
                finally:
                    self._conns.pop(device_id, None)
                    recv_task.cancel()
                    with contextlib.suppress(Exception):
                        writer.close()
                if self._running and device_id in self._behaviors:
                    await asyncio.sleep(self._reconnect_interval)
        except asyncio.CancelledError:
            pass

    async def _report_loop(self, device_id: str, writer: asyncio.StreamWriter,
                           report_interval: float, link_interval: float) -> None:
        next_report = time.monotonic() + report_interval if report_interval > 0 else float("inf")
        next_link = time.monotonic() + link_interval if link_interval > 0 else float("inf")
        while self._running and device_id in self._behaviors:
            now = time.monotonic()
            if now >= next_report:
                await self._send_report(device_id, writer, FC_ADD_REPORT)
                next_report = now + report_interval
            if now >= next_link:
                await self._send_test_report(device_id, writer)
                next_link = now + link_interval
            await asyncio.sleep(0.2)

    # ------------------------------------------------------------------
    # frame assembly (uplink)
    # ------------------------------------------------------------------
    def _next_serial(self, device_id: str) -> int:
        serial = (self._serials.get(device_id, 0) + 1) & 0xFFFF
        self._serials[device_id] = serial
        return serial

    def _collect_elements(self, device_id: str, only_ids: set[int] | None = None) -> list[bytes]:
        behavior = self._behaviors.get(device_id)
        cfg = self._device_configs.get(device_id)
        if not behavior or not cfg:
            return []
        out: list[bytes] = []
        for point in cfg.points:
            addr = str(point.address or "").strip().lower().removeprefix("0x")
            if not addr.isdigit():
                continue
            elem_id = int(addr, 16)
            if only_ids is not None and elem_id not in only_ids:
                continue
            if elem_id not in ELEMENT_DEFS:
                continue
            try:
                value = behavior.get_value(point.name)
            except Exception:
                continue
            if value in (None, ""):
                continue
            with contextlib.suppress(TypeError, ValueError):
                out.append(encode_element(elem_id, value))
        return out

    def _station_blocks(self, device_id: str) -> tuple[bytes, bytes]:
        """(F1F1 站址块, F0F0 观测时间块)"""
        pc = self._device_protocol_cfg(device_id)
        rtu = _addr_bytes(str(pc.get("rtu_addr", "1234567890")))
        station_type = int(pc.get("station_type", 0x48))
        f1 = b"\xf1\xf1" + rtu + bytes([station_type & 0xFF])
        f0 = b"\xf0\xf0" + _bcd_time(time.localtime(), six=False)
        return f1, f0

    def _link_params(self, device_id: str) -> tuple[bytes, bytes, int]:
        pc = self._device_protocol_cfg(device_id)
        rtu = _addr_bytes(str(pc.get("rtu_addr", "1234567890")))
        password = _bcd_bytes("".join(ch for ch in str(pc.get("password", "0000")) if ch.isdigit()), 2)
        center_addr = int(pc.get("center_addr", 1))
        return rtu, password, center_addr

    async def _send_frame(self, device_id: str, writer: asyncio.StreamWriter,
                          fc: int, body: bytes) -> None:
        rtu, password, center_addr = self._link_params(device_id)
        frame = build_frame(fc, body, center_addr=center_addr, rtu_addr=rtu, password=password)
        writer.write(frame)
        await writer.drain()
        self._log_debug("send", f"fc_{fc:02x}",
                        f"SL651 uplink FC {fc:02x}H sent ({len(body)} bytes body)", device_id=device_id,
                        detail={"fc": f"0x{fc:02X}", "serial": int.from_bytes(body[0:2], "big")})

    async def _send_report(self, device_id: str, writer: asyncio.StreamWriter, fc: int) -> None:
        body = (self._next_serial(device_id)).to_bytes(2, "big") + _bcd_time(time.localtime(), six=True)
        f1, f0 = self._station_blocks(device_id)
        body += f1 + f0 + b"".join(self._collect_elements(device_id))
        await self._send_frame(device_id, writer, fc, body)

    async def _send_test_report(self, device_id: str, writer: asyncio.StreamWriter) -> None:
        body = (self._next_serial(device_id)).to_bytes(2, "big") + _bcd_time(time.localtime(), six=True)
        f1, _f0 = self._station_blocks(device_id)
        body += f1
        await self._send_frame(device_id, writer, FC_TEST, body)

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
                                    "SL651 center closed the connection", device_id=device_id)
                    return
                buf += chunk
                while True:
                    frame, buf = self._extract_frame(buf)
                    if frame is None:
                        break
                    if not self.should_drop_frame():
                        await self._handle_downlink(device_id, frame)
        except asyncio.CancelledError:
            raise
        except Exception as e:
            self._log_debug("recv", "link_error", f"SL651 recv error: {e}", device_id=device_id)

    @staticmethod
    def _extract_frame(buf: bytes) -> tuple[bytes | None, bytes]:
        idx = buf.find(FRAME_HEAD)
        if idx < 0:
            return None, buf[-1:]  # 保留可能被拆开的 7E
        buf = buf[idx:]
        if len(buf) < MIN_FRAME_SIZE:
            return None, buf
        length = int.from_bytes(buf[11:13], "big") & 0x7FFF
        total = HEADER_SIZE + 1 + length + 1 + 2
        if len(buf) < total:
            return None, buf
        return buf[:total], buf[total:]

    async def _handle_downlink(self, device_id: str, frame: bytes) -> None:
        try:
            msg = parse_frame(frame)
        except FrameError as e:
            self.record_protocol_error(ProtocolErrorCategory.FRAME_PARSE,
                                       f"SL651 downlink frame error: {e}")
            self._log_debug("recv", "frame_error", f"SL651 bad downlink frame: {e}", device_id=device_id)
            return
        fc = msg["fc"]
        if fc == FC_QUERY_REALTIME:
            ids = {b for b in msg["body"][8:] if b in ELEMENT_DEFS}
            conn = self._conns.get(device_id)
            if conn:
                writer = conn[1]
                body = ((self._next_serial(device_id)).to_bytes(2, "big")
                        + _bcd_time(time.localtime(), six=True))
                f1, f0 = self._station_blocks(device_id)
                elements = self._collect_elements(device_id, only_ids=ids or None)
                body += f1 + f0 + b"".join(elements)
                await self._send_frame(device_id, writer, FC_QUERY_REALTIME, body)
        else:
            end_note = "ack" if msg["end_marker"] == ETX_DOWN_ACK else f"end {msg['end_marker']:#04x}"
            self._log_debug("recv", f"fc_{fc:02x}",
                            f"SL651 downlink FC {fc:02x}H ({end_note}) received", device_id=device_id)

    # ------------------------------------------------------------------
    # device registry / engine API
    # ------------------------------------------------------------------
    async def create_device(self, device_config: DeviceConfig) -> str:
        self._device_configs[device_config.id] = device_config
        self._behaviors[device_config.id] = SL651Behavior(device_config.points)
        self._ensure_device_task(device_config.id)
        self._update_default_device(device_config.id)
        self._log_debug("system", "device_create",
                        f"SL651 RTU created: {device_config.name} ({len(device_config.points)} points)",
                        device_id=device_config.id)
        logger.info("SL651 RTU created: %s (%d points)", device_config.id, len(device_config.points))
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
        self._clear_default_device(device_id)
        self._log_debug("system", "device_remove", f"SL651 RTU removed: {device_id}", device_id=device_id)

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
        self._log_debug("recv", "point_write", f"SL651 write {point_name}={value}", device_id=device_id)
        if point_name == "report_trigger" and value not in (0, False, "", None):
            conn = self._conns.get(device_id)
            if conn:
                await self._send_report(device_id, conn[1], FC_ADD_REPORT)
        return True

    async def sync_point_value(self, device_id: str, point_name: str, value: Any) -> None:
        behavior = self._behaviors.get(device_id)
        if behavior:
            behavior.set_value(point_name, value)
            if point_name == "report_trigger" and value not in (0, False, "", None):
                conn = self._conns.get(device_id)
                if conn:
                    await self._send_report(device_id, conn[1], FC_ADD_REPORT)

    def get_config_schema(self) -> dict[str, Any]:
        return {
            "type": "object",
            "properties": {
                "center_host": {"type": "string", "default": "127.0.0.1",
                                "description": "Center station (水文平台) TCP address to dial out to"},
                "center_port": {"type": "integer", "default": 5600,
                                "description": "Center station TCP port (no standard port, follow your platform)"},
            },
        }
