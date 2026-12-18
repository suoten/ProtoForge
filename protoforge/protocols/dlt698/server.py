"""DL/T 698.45 面向对象数据交换协议 server（电能表/采集终端仿真）.

帧格式（native，无第二个 68H）：
    68H | L(2B 小端) | C(1B) | A(SA特征 1B + 服务器地址 NB + 客户机地址 CA 1B) |
    HCS(2B) | APDU | FCS(2B) | 16H
L = 总帧长 - 2（即 L 域本身 + C + A + HCS + APDU + FCS）。
HCS/FCS = CRC16（poly 0x8408 反射、初值 0xFFFF、异或输出 0xFFFF，X-25 型），
覆盖范围从 L 域起：HCS = CRC(L+C+A)，FCS = CRC(L+C+A+HCS+APDU)，低字节在前。
——已用四组公开真实抓帧（请求/响应 x Normal/List）逐字节验证。

控制域 C：bit7 DIR（0 客户机->服务器 / 1 上行），bit6 PRM，bit5 分帧，bit3 扰码
（APDU 每字节 +33H），bit2..0 功能码（3 = 应用连接管理及数据交换）。
请求 43H -> 应答 C3H（应答 = 请求 | 0x80，清除分帧位）。

APDU（仅安全模式 0）：
  05 GET-Request（01 Normal / 02 List） -> 85 GET-Response
  06 SET-Request（01 Normal）           -> 86 SET-Response
  07 ACTION-Request（01 Normal）        -> 87 ACTION-Response
Get-Result：01 + 数据（DataChoice）或 00 + 访问结果（0 成功 / 2 对象未定义 /
4 属性无效 / 5 读写被拒 ...）。

DataChoice 类型标签（实帧校准）：array=01、structure=02、double-long=05、
double-long-unsigned=06、octet-string=09、long-unsigned=12、long64-unsigned=15、
date-time=1C（年 2B 大端 + 月日时分秒）、Scaler_Unit=59（换算 int8 + 单位 1B）。

内置对象（无点位也可读）：OI 4000 attr02 = 当前时间；OI 4001 attr02 = 通信地址
（octet-string）；OI 0010 attr01/02/03/04/05 = 电能量（逻辑名 / 总及费率数组
x0.01 kWh / 换算单位 / 扩展精度数组 x0.0001 / 换算单位）；OI 2000 attr02 =
三相电压（x10，long-unsigned）；OI 2001 attr02 = 三相电流（x1000，double-long）。
点位地址 = 8 位十六进制 OAD（如 00400200，仅 4 位时按属性 02 匹配），
数值按 long-unsigned（16 位/bool）/ double-long-unsigned（32 位/浮点）、
字符串按 octet-string 编码。
实现范围：GetRequestNormal/List、SetRequestNormal、ActionRequestNormal、
+33H 扰码回显；GetRequestRecord/分帧/安全模式 1-4 未实现（记录日志不响应）。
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

FRAME_START = 0x68
FRAME_END = 0x16

FC_DATA = 0x03          # 控制域功能码：应用连接管理及数据交换
CTRL_DIR = 0x80         # 传输方向位（应答置 1）
CTRL_FRAGMENT = 0x20    # 分帧标志位（本实现只回完整 APDU，清除）
CTRL_SCRAMBLE = 0x08    # 扰码标志位（APDU 每字节 +33H）

APDU_GET_REQUEST = 0x05
APDU_GET_RESPONSE = 0x85
APDU_SET_REQUEST = 0x06
APDU_SET_RESPONSE = 0x86
APDU_ACTION_REQUEST = 0x07
APDU_ACTION_RESPONSE = 0x87

CHOICE_NORMAL = 0x01
CHOICE_LIST = 0x02

GET_RESULT_DATA = 0x01
GET_RESULT_DAR = 0x00

DAR_OK = 0
DAR_ERROR_GENERAL = 1
DAR_OBJECT_UNDEFINED = 2
DAR_OBJECT_CLASS_INVALID = 3
DAR_OBJECT_ATTR_INVALID = 4
DAR_READ_WRITE_DENIED = 5
DAR_ATTR_VALUE_INVALID = 6

TYPE_NULL = 0x00
TYPE_ARRAY = 0x01
TYPE_STRUCTURE = 0x02
TYPE_DOUBLE_LONG = 0x05
TYPE_DOUBLE_LONG_UNSIGNED = 0x06
TYPE_OCTET_STRING = 0x09
TYPE_LONG_UNSIGNED = 0x12
TYPE_LONG64_UNSIGNED = 0x15
TYPE_DATETIME = 0x1C
TYPE_SCALER_UNIT = 0x59

OI_TIME = 0x4000
OI_ADDRESS = 0x4001
OI_ENERGY = 0x0010
OI_VOLTAGE = 0x2000
OI_CURRENT = 0x2001

MIN_FRAME_SIZE = 12  # 68 + L(2) + C(1) + SA特征(1) + SA(1) + CA(1) + HCS(2) + FCS(2) + 16
MAX_FRAME_LEN = 4096


class FrameError(ValueError):
    """帧校验失败（头尾/L/HCS/FCS 非法）。"""


def crc16_dlt698(data: bytes) -> int:
    """CRC16：poly 0x8408（反射）、初值 0xFFFF、异或输出 0xFFFF，X-25 型。"""
    crc = 0xFFFF
    for byte in data:
        crc ^= byte
        for _ in range(8):
            crc = (crc >> 1) ^ 0x8408 if crc & 1 else crc >> 1
    return crc ^ 0xFFFF


def scramble(data: bytes) -> bytes:
    return bytes((b + 0x33) & 0xFF for b in data)


def descramble(data: bytes) -> bytes:
    return bytes((b - 0x33) & 0xFF for b in data)


def _addr_wire(addr: str) -> bytes:
    """通信地址（BCD 数字串）-> 线上字节：低地址位在前（如 28417891 -> 91 78 41 28）。"""
    digits = "".join(ch for ch in str(addr) if ch.isdigit())
    if len(digits) % 2:
        digits += "0"
    if not digits:
        digits = "00"
    return bytes.fromhex(digits)[::-1]


# ---------------------------------------------------------------------------
#  frame codec
# ---------------------------------------------------------------------------

def build_frame(control: int, sa_feat: int, sa: bytes, ca: int, apdu: bytes,
                *, scramble_apdu: bool = False) -> bytes:
    """构造一帧。control 为链路控制域；scramble_apdu 时按 +33H 加扰并置 bit3。"""
    if scramble_apdu:
        control |= CTRL_SCRAMBLE
        apdu = scramble(apdu)
    body = (bytes([control, sa_feat]) + sa + bytes([ca & 0xFF]))
    length = 2 + len(body) + 2 + len(apdu) + 2  # L域自身 + C+A + HCS + APDU + FCS
    frame = bytearray()
    frame += bytes([FRAME_START])
    frame += length.to_bytes(2, "little")
    frame += body
    hcs = crc16_dlt698(bytes(frame[1:]))
    frame += hcs.to_bytes(2, "little")
    frame += apdu
    fcs = crc16_dlt698(bytes(frame[1:]))
    frame += fcs.to_bytes(2, "little")
    frame += bytes([FRAME_END])
    return bytes(frame)


def parse_frame(data: bytes) -> dict[str, Any]:
    """解析一帧（两个方向均可），校验 68/16、L、HCS、FCS。返回
    control/sa_feat/sa/ca/apdu/scrambled；HCS 或 FCS 非法抛 FrameError。"""
    if len(data) < MIN_FRAME_SIZE:
        raise FrameError(f"frame too short ({len(data)} bytes)")
    if data[0] != FRAME_START or data[-1] != FRAME_END:
        raise FrameError("frame must start with 68H and end with 16H")
    length = int.from_bytes(data[1:3], "little")
    if length != len(data) - 2:
        raise FrameError(f"length mismatch: L={length}, frame body is {len(data) - 2}")
    if length > MAX_FRAME_LEN:
        raise FrameError(f"length {length} exceeds limit")
    control = data[3]
    sa_feat = data[4]
    sa_len = (sa_feat & 0x0F) + 1
    a_len = 1 + sa_len + 1
    if length < 2 + 1 + a_len + 2 + 2:
        raise FrameError("frame shorter than minimum structure")
    sa = data[5:5 + sa_len]
    ca = data[5 + sa_len]
    hcs = int.from_bytes(data[4 + a_len:6 + a_len], "little")
    expect_hcs = crc16_dlt698(data[1:4 + a_len])
    if hcs != expect_hcs:
        raise FrameError(f"HCS mismatch: got {hcs:04x}, expect {expect_hcs:04x}")
    apdu = data[6 + a_len:-3]
    fcs = int.from_bytes(data[-3:-1], "little")
    expect_fcs = crc16_dlt698(data[1:-3])
    if fcs != expect_fcs:
        raise FrameError(f"FCS mismatch: got {fcs:04x}, expect {expect_fcs:04x}")
    scrambled = bool(control & CTRL_SCRAMBLE)
    if scrambled:
        apdu = descramble(apdu)
    return {
        "control": control, "sa_feat": sa_feat, "sa": bytes(sa), "ca": ca,
        "apdu": bytes(apdu), "scrambled": scrambled,
    }


# ---------------------------------------------------------------------------
#  DataChoice codec
# ---------------------------------------------------------------------------

_FIXED_SIZES = {
    TYPE_NULL: 0, 0x03: 1, 0x04: None, TYPE_DOUBLE_LONG: 4, TYPE_DOUBLE_LONG_UNSIGNED: 4,
    0x07: 1, 0x08: 2, TYPE_LONG_UNSIGNED: 2, 0x13: 2, TYPE_LONG64_UNSIGNED: 8,
    0x16: 8, TYPE_DATETIME: 7, TYPE_SCALER_UNIT: 2,
}


def enc_octet_string(raw: bytes) -> bytes:
    return bytes([TYPE_OCTET_STRING, len(raw) & 0xFF]) + raw


def enc_double_long_unsigned(value: int) -> bytes:
    return bytes([TYPE_DOUBLE_LONG_UNSIGNED]) + (int(value) & 0xFFFFFFFF).to_bytes(4, "big")


def enc_double_long(value: int) -> bytes:
    return bytes([TYPE_DOUBLE_LONG]) + (int(value) & 0xFFFFFFFF).to_bytes(4, "big")


def enc_long_unsigned(value: int) -> bytes:
    return bytes([TYPE_LONG_UNSIGNED]) + (int(value) & 0xFFFF).to_bytes(2, "big")


def enc_long64_unsigned(value: int) -> bytes:
    return bytes([TYPE_LONG64_UNSIGNED]) + (int(value) & 0xFFFFFFFFFFFFFFFF).to_bytes(8, "big")


def enc_datetime(moment: time.struct_time | None = None) -> bytes:
    t = moment or time.localtime()
    return (bytes([TYPE_DATETIME])
            + int(time.strftime("%Y", t)).to_bytes(2, "big")
            + _bcd_bytes(time.strftime("%m%d%H%M%S", t), 5))


def enc_scaler_unit(scale: int, unit: int) -> bytes:
    return bytes([TYPE_SCALER_UNIT, scale & 0xFF, unit & 0xFF])


def enc_array(elements: list[bytes]) -> bytes:
    return bytes([TYPE_ARRAY, len(elements) & 0xFF]) + b"".join(elements)


def _bcd_bytes(digits: str, nbytes: int) -> bytes:
    digits = str(digits).zfill(nbytes * 2)[-nbytes * 2:]
    if not digits.isdigit():
        digits = "0" * (nbytes * 2)
    return bytes.fromhex(digits)


def decode_datachoice(buf: bytes, offset: int) -> tuple[Any, int]:
    """解码一个 DataChoice 值，返回 (python 值, 结束偏移)。复合结构返回 ('', 偏移)。"""
    if offset >= len(buf):
        raise FrameError("DataChoice truncated")
    tag = buf[offset]
    offset += 1
    if tag in (TYPE_ARRAY, TYPE_STRUCTURE):
        if offset >= len(buf):
            raise FrameError("composite count truncated")
        count = buf[offset]
        offset += 1
        for _ in range(count):
            _v, offset = decode_datachoice(buf, offset)
        return "", offset
    if tag in (TYPE_OCTET_STRING, 0x0A, 0x0B):
        if offset >= len(buf):
            raise FrameError("string length truncated")
        n = buf[offset]
        offset += 1
        if offset + n > len(buf):
            raise FrameError("string data truncated")
        return buf[offset:offset + n].decode("utf-8", errors="replace"), offset + n
    if tag == TYPE_DATETIME:
        if offset + 7 > len(buf):
            raise FrameError("date-time truncated")
        year = int.from_bytes(buf[offset:offset + 2], "big")
        rest = buf[offset + 2:offset + 7].hex()  # MMDDHHMMSS
        return f"{year:04d}-{rest[0:2]}-{rest[2:4]} {rest[4:6]}:{rest[6:8]}:{rest[8:10]}", offset + 7
    size = _FIXED_SIZES.get(tag)
    if size is None or offset + size > len(buf):
        raise FrameError(f"unsupported/invalid DataChoice type {tag:#04x}")
    raw = buf[offset:offset + size]
    offset += size
    if tag in (TYPE_DOUBLE_LONG, TYPE_DOUBLE_LONG_UNSIGNED):
        return int.from_bytes(raw, "big"), offset
    if tag in (TYPE_LONG_UNSIGNED, 0x13, 0x08):
        return int.from_bytes(raw, "big"), offset
    if tag in (TYPE_LONG64_UNSIGNED, 0x16):
        return int.from_bytes(raw, "big"), offset
    if tag == TYPE_SCALER_UNIT:
        return (raw[0] - 256 if raw[0] > 127 else raw[0], raw[1]), offset
    if tag == TYPE_NULL:
        return None, offset
    return raw[0], offset  # bool / integer 等单字节


def encode_point_value(data_type: str, value: Any) -> bytes:
    """点位值 -> DataChoice：16 位/bool 用 long-unsigned，32 位/浮点用
    double-long-unsigned，字符串用 octet-string（数值取整，不缩放）。"""
    if data_type == "string":
        return enc_octet_string(str("" if value is None else value).encode("utf-8"))
    try:
        num = float(value)
    except (TypeError, ValueError):
        num = 0.0
    num = max(0, int(round(num)))
    if data_type in ("bool", "int16", "uint16"):
        return enc_long_unsigned(num)
    return enc_double_long_unsigned(num)


class Dlt698Behavior(StandardDeviceBehavior):
    """DL/T 698.45 设备行为 — 点位地址 = 8 位十六进制 OAD。"""


class Dlt698Server(ProtocolServer):
    """DL/T 698.45 server（智能电能表 / 集中器仿真，TCP 监听）。"""

    protocol_name = "dlt698"
    protocol_display_name = "DL/T 698.45"
    protocol_description = (
        "DL/T 698.45 面向对象电力数据交换协议 - 电能表/采集终端仿真：链路层 "
        "68 L C A HCS APDU FCS 16（CRC16 实帧校准），GET Normal/List 读取时钟/通信地址/"
        "电能量数组/电压/电流及点位 OAD，SET/ACTION 写点位，+33H 扰码回显，安全模式 0"
    )
    protocol_version = "1.0"

    def __init__(self):
        super().__init__()
        self._behaviors: dict[str, Dlt698Behavior] = {}
        self._device_configs: dict[str, DeviceConfig] = {}
        self._oad_map: dict[str, dict[bytes, Any]] = {}   # device_id -> OAD bytes -> point
        self._host = "0.0.0.0"
        self._port = 8899
        self._server_task: asyncio.Task | None = None
        self._server_running = False

    # ------------------------------------------------------------------
    # lifecycle
    # ------------------------------------------------------------------
    async def start(self, config: dict[str, Any]) -> None:
        self._status = ProtocolStatus.STARTING
        self._apply_connection_limit(config)
        self._host = config.get("host", "0.0.0.0")
        self._port = int(config.get("port", 8899))
        self._validate_port(self._port)
        self._server_running = True
        self._server_task = asyncio.create_task(self._serve())
        self._status = ProtocolStatus.RUNNING
        logger.info("DL/T 698.45 server started on %s:%d", self._host, self._port)
        self._log_debug("system", "server_start",
                        f"DL/T 698.45 server started {self._host}:{self._port}",
                        detail={"host": self._host, "port": self._port})

    async def stop(self) -> None:
        try:
            self._server_running = False
            if self._server_task:
                self._server_task.cancel()
                await shutdown_server_task(self._server_task)
            self._oad_map.clear()
        except Exception as e:
            logger.warning("DL/T 698.45 server stop error: %s", e)
        finally:
            self._status = ProtocolStatus.STOPPED
            logger.info("DL/T 698.45 server stopped")
            self._log_debug("system", "server_stop", "DL/T 698.45 server stopped")

    async def _serve(self) -> None:
        try:
            server = await asyncio.start_server(self._handle_connection, self._host, self._port)
            async with server:
                await server.serve_forever()
        except asyncio.CancelledError:
            pass
        except Exception as e:
            logger.exception("DL/T 698.45 server error: %s", e)
            self._status = ProtocolStatus.ERROR

    # ------------------------------------------------------------------
    # framing over stream
    # ------------------------------------------------------------------
    @staticmethod
    def _extract_frame(buf: bytes) -> tuple[bytes | None, bytes]:
        idx = buf.find(bytes([FRAME_START]))
        if idx < 0:
            return None, b""
        buf = buf[idx:]
        if len(buf) < 5:
            return None, buf
        length = int.from_bytes(buf[1:3], "little")
        total = length + 2
        if length < MIN_FRAME_SIZE - 2 or length > MAX_FRAME_LEN or len(buf) < total:
            if length < MIN_FRAME_SIZE - 2 or length > MAX_FRAME_LEN:
                return None, buf[1:]  # 长度非法，跳过这个假 68H 重新同步
            return None, buf
        if buf[total - 1] != FRAME_END:
            return None, buf[1:]
        return buf[:total], buf[total:]

    async def _handle_connection(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        if not self._connection_gate(writer):
            return
        self.on_client_connect()
        peer = writer.get_extra_info("peername", default=("?", "?"))
        self._log_debug("recv", "connection", f"DL/T 698.45 client connected: {peer[0]}:{peer[1]}")
        buf = b""
        try:
            while self._server_running:
                chunk = await asyncio.wait_for(reader.read(4096), timeout=120)
                if not chunk:
                    break
                buf += chunk
                while True:
                    frame, buf = self._extract_frame(buf)
                    if frame is None:
                        break
                    if self.should_drop_frame():
                        continue
                    await self._handle_frame(writer, frame)
        except asyncio.TimeoutError:
            self._log_debug("recv", "timeout", "DL/T 698.45 connection read timeout")
        except asyncio.IncompleteReadError:
            pass
        except Exception:
            logger.exception("DL/T 698.45 connection handler error from %s", peer)
            self.record_protocol_error(ProtocolErrorCategory.NETWORK, "connection handler error")
        finally:
            with contextlib.suppress(Exception):
                writer.close()
            self.on_client_disconnect()
            self._log_debug("send", "disconnected", f"DL/T 698.45 client disconnected: {peer[0]}:{peer[1]}")

    async def _handle_frame(self, writer: asyncio.StreamWriter, frame: bytes) -> None:
        try:
            msg = parse_frame(frame)
        except FrameError as e:
            self.record_protocol_error(ProtocolErrorCategory.FRAME_PARSE,
                                       f"DL/T 698.45 frame error: {e}")
            self._log_debug("recv", "frame_error", f"DL/T 698.45 bad frame: {e}")
            return
        control = msg["control"]
        if control & 0x07 != FC_DATA:
            self._log_debug("recv", "fc_skip",
                            f"DL/T 698.45 control {control:#04x} (FC {control & 0x07}) "
                            "not data exchange, no reply")
            return
        device_id = self._match_device(msg["sa"], msg["sa_feat"])
        if device_id is None:
            self._log_debug("recv", "addr_unmatched",
                            f"DL/T 698.45 SA {msg['sa'].hex()} not bound to any device, no reply")
            return
        try:
            resp_apdu = await self._dispatch_apdu(device_id, msg["apdu"])
        except FrameError as e:
            self.record_protocol_error(ProtocolErrorCategory.FRAME_PARSE,
                                       f"DL/T 698.45 APDU error: {e}")
            self._log_debug("recv", "apdu_error", f"DL/T 698.45 bad APDU: {e}")
            return
        if not resp_apdu:
            return
        resp_control = (control | CTRL_DIR) & ~CTRL_FRAGMENT
        resp = build_frame(resp_control, msg["sa_feat"], msg["sa"], msg["ca"],
                           resp_apdu, scramble_apdu=msg["scrambled"])
        writer.write(resp)
        self._log_debug("send", "response",
                        f"DL/T 698.45 response sent ({len(resp_apdu)}B APDU, "
                        f"scrambled={msg['scrambled']})", device_id=device_id)

    # ------------------------------------------------------------------
    # device routing
    # ------------------------------------------------------------------
    def _device_addr_wire(self, device_id: str) -> bytes:
        cfg = self._device_configs.get(device_id)
        pc = dict(cfg.protocol_config) if cfg and cfg.protocol_config else {}
        return _addr_wire(str(pc.get("server_addr", "000000000001")))

    def _match_device(self, sa: bytes, sa_feat: int) -> str | None:
        if (sa_feat >> 6) & 0x03:  # 通配/组/广播地址无需应答
            return None
        for device_id in self._device_configs:
            if self._device_addr_wire(device_id) == sa:
                return device_id
        if len(self._behaviors) == 1:
            return next(iter(self._behaviors))  # 单设备时宽松匹配，便于联调
        return None

    # ------------------------------------------------------------------
    # APDU dispatch
    # ------------------------------------------------------------------
    async def _dispatch_apdu(self, device_id: str, apdu: bytes) -> bytes | None:
        if not apdu:
            return None
        tag = apdu[0]
        if tag == APDU_GET_REQUEST:
            return self._handle_get(device_id, apdu)
        if tag == APDU_SET_REQUEST:
            return await self._handle_set(device_id, apdu)
        if tag == APDU_ACTION_REQUEST:
            return await self._handle_action(device_id, apdu)
        self._log_debug("recv", "apdu_skip",
                        f"DL/T 698.45 APDU tag {tag:#04x} unsupported (no reply)")
        return None

    def _handle_get(self, device_id: str, apdu: bytes) -> bytes | None:
        if len(apdu) < 3:
            return None
        choice, piid = apdu[1], apdu[2]
        if choice == CHOICE_NORMAL:
            if len(apdu) < 7:
                raise FrameError("GetRequestNormal truncated")
            oad = apdu[3:7]
            return bytes([APDU_GET_RESPONSE, CHOICE_NORMAL, piid]) + oad \
                + self._get_result(device_id, oad) + b"\x00\x00"
        if choice == CHOICE_LIST:
            if len(apdu) < 4:
                raise FrameError("GetRequestList truncated")
            count = min(apdu[3], 64)
            body = bytearray([APDU_GET_RESPONSE, CHOICE_LIST, piid, count])
            for i in range(count):
                off = 4 + 4 * i
                if off + 4 > len(apdu):
                    break
                oad = apdu[off:off + 4]
                body += oad + self._get_result(device_id, oad)
            body += b"\x00\x00"
            return bytes(body)
        self._log_debug("recv", "get_skip",
                        f"DL/T 698.45 Get-Request choice {choice} unsupported (Record/Next), no reply")
        return None

    async def _handle_set(self, device_id: str, apdu: bytes) -> bytes | None:
        if len(apdu) < 3 or apdu[1] != CHOICE_NORMAL:
            self._log_debug("recv", "set_skip", "DL/T 698.45 SET choice unsupported, no reply")
            return None
        piid, oad = apdu[2], apdu[3:7]
        value: Any = None
        if len(apdu) > 7:
            try:
                value, _off = decode_datachoice(apdu, 7)
            except FrameError:
                value = None
        dar = await self._write_oad(device_id, oad, value)
        return bytes([APDU_SET_RESPONSE, CHOICE_NORMAL, piid]) + oad \
            + bytes([GET_RESULT_DAR, dar]) + b"\x00"

    async def _handle_action(self, device_id: str, apdu: bytes) -> bytes | None:
        if len(apdu) < 3 or apdu[1] != CHOICE_NORMAL:
            self._log_debug("recv", "action_skip", "DL/T 698.45 ACTION choice unsupported, no reply")
            return None
        piid, oad = apdu[2], apdu[3:7]
        value: Any = None
        if len(apdu) > 8:
            try:
                value, _off = decode_datachoice(apdu, 8)
            except FrameError:
                value = None
        dar = await self._write_oad(device_id, oad, value)
        return bytes([APDU_ACTION_RESPONSE, CHOICE_NORMAL, piid]) + oad \
            + bytes([GET_RESULT_DAR, dar]) + b"\x00"

    # ------------------------------------------------------------------
    # object access
    # ------------------------------------------------------------------
    def _get_result(self, device_id: str, oad: bytes) -> bytes:
        value = self._read_oad(device_id, oad)
        if value is None:
            return bytes([GET_RESULT_DAR, DAR_OBJECT_UNDEFINED])
        return bytes([GET_RESULT_DATA]) + value

    def _read_oad(self, device_id: str, oad: bytes) -> bytes | None:
        if len(oad) < 4:
            return None
        oi, attr = int.from_bytes(oad[0:2], "big"), oad[2]
        point = self._oad_map.get(device_id, {}).get(bytes(oad)) \
            or self._oad_map.get(device_id, {}).get(oad[0:2] + b"\x02\x00")
        if point is not None:
            behavior = self._behaviors.get(device_id)
            value = behavior.get_value(point.name) if behavior else None
            dt = point.data_type.value if hasattr(point.data_type, "value") else str(point.data_type)
            return encode_point_value(dt, value if value is not None else 0)
        if oi == OI_TIME and attr == 0x02:
            return enc_datetime()
        if oi == OI_ADDRESS and attr == 0x02:
            return enc_octet_string(self._device_addr_wire(device_id))
        if oi == OI_ENERGY:
            return self._read_energy(device_id, attr)
        if oi == OI_VOLTAGE and attr == 0x02:
            v = int(round(self._pc_num(device_id, "voltage", 220.0) * 10))
            return enc_array([enc_long_unsigned(v)] * 3)
        if oi == OI_CURRENT and attr == 0x02:
            a = int(round(self._pc_num(device_id, "current", 1.0) * 1000))
            return enc_array([enc_double_long(a)] * 3)
        return None

    def _read_energy(self, device_id: str, attr: int) -> bytes | None:
        kwh = self._pc_num(device_id, "energy_kwh", 12345.67)
        if attr == 0x01:
            return enc_octet_string(bytes([0x00, 0x10]))
        if attr == 0x02:
            total = int(round(kwh * 100))
            parts = [int(round(total * r)) for r in (0.6, 0.2, 0.1, 0.1)]
            return enc_array([enc_double_long_unsigned(total)] + [enc_double_long_unsigned(p) for p in parts])
        if attr == 0x03:
            return enc_scaler_unit(-2, 0x21)
        if attr == 0x04:
            total = int(round(kwh * 10000))
            parts = [int(round(total * r)) for r in (0.6, 0.2, 0.1, 0.1)]
            return enc_array([enc_long64_unsigned(total)] + [enc_long64_unsigned(p) for p in parts])
        if attr == 0x05:
            return enc_scaler_unit(-4, 0x21)
        return None

    async def _write_oad(self, device_id: str, oad: bytes, value: Any) -> int:
        if len(oad) < 4:
            return DAR_OBJECT_UNDEFINED
        oi, attr = int.from_bytes(oad[0:2], "big"), oad[2]
        point = self._oad_map.get(device_id, {}).get(bytes(oad)) \
            or self._oad_map.get(device_id, {}).get(oad[0:2] + b"\x02\x00")
        if point is None:
            return DAR_OBJECT_UNDEFINED
        if point.access not in ("w", "rw"):
            self._log_debug("recv", "write_denied",
                            f"DL/T 698.45 write rejected: OAD {oad.hex()} is read-only",
                            device_id=device_id)
            return DAR_READ_WRITE_DENIED
        behavior = self._behaviors.get(device_id)
        if behavior:
            dt = point.data_type.value if hasattr(point.data_type, "value") else str(point.data_type)
            coerced = value
            if dt != "string" and isinstance(value, str):
                coerced = value
            elif dt != "string" and isinstance(value, (int, float)):
                coerced = value
            behavior.on_write(point.name, coerced)
            await self._fire_write_callback(device_id, point.name, coerced)
        self._log_debug("recv", "oad_write",
                        f"DL/T 698.45 SET OAD {oad.hex()} = {value!r}", device_id=device_id)
        return DAR_OK

    async def _fire_write_callback(self, device_id: str, point_name: str, value: Any) -> None:
        if not self._on_write:
            return
        try:
            await self._on_write(device_id, point_name, value)
        except Exception as e:
            logger.debug("DL/T 698.45 external write callback error for %s.%s: %s",
                         device_id, point_name, e)

    def _pc_num(self, device_id: str, key: str, default: float) -> float:
        cfg = self._device_configs.get(device_id)
        pc = dict(cfg.protocol_config) if cfg and cfg.protocol_config else {}
        try:
            return float(pc.get(key, default))
        except (TypeError, ValueError):
            return default

    # ------------------------------------------------------------------
    # device registry / engine API
    # ------------------------------------------------------------------
    async def create_device(self, device_config: DeviceConfig) -> str:
        self._device_configs[device_config.id] = device_config
        self._behaviors[device_config.id] = Dlt698Behavior(device_config.points)
        oad_map: dict[bytes, Any] = {}
        for p in device_config.points:
            addr = str(p.address or "").strip().lower().removeprefix("0x")
            if addr and all(ch in "0123456789abcdef" for ch in addr):
                oad = bytes.fromhex(addr.zfill(8)[-8:])
                oad_map[oad] = p
        self._oad_map[device_config.id] = oad_map
        self._update_default_device(device_config.id)
        self._log_debug("system", "device_create",
                        f"DL/T 698.45 device created: {device_config.name} "
                        f"({len(device_config.points)} points, addr={self._device_addr_wire(device_config.id).hex()})",
                        device_id=device_config.id)
        logger.info("DL/T 698.45 device created: %s (%d points)", device_config.id, len(device_config.points))
        return device_config.id

    async def remove_device(self, device_id: str) -> None:
        self._behaviors.pop(device_id, None)
        self._device_configs.pop(device_id, None)
        self._oad_map.pop(device_id, None)
        self._clear_default_device(device_id)
        self._log_debug("system", "device_remove", f"DL/T 698.45 device removed: {device_id}",
                        device_id=device_id)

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
        self._log_debug("recv", "point_write", f"DL/T 698.45 write {point_name}={value}",
                        device_id=device_id)
        return True

    async def sync_point_value(self, device_id: str, point_name: str, value: Any) -> None:
        behavior = self._behaviors.get(device_id)
        if behavior:
            behavior.set_value(point_name, value)

    def get_config_schema(self) -> dict[str, Any]:
        return {
            "type": "object",
            "properties": {
                "host": {"type": "string", "default": "0.0.0.0", "description": "Listen address"},
                "port": {"type": "integer", "default": 8899,
                         "description": "TCP listen port (no standard port for DL/T 698.45 over TCP; default 8899, align with your master tool)"},
            },
        }
