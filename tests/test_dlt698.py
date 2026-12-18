"""DL/T 698.45 tests: golden frames (HCS/FCS calibrated on real captures) + TCP E2E (v1.19.0).

黄金帧来自公开真实抓帧（请求 43H/应答 C3H、GET Normal/List），HCS/FCS =
CRC16（poly 0x8408 反射、初值 FFFF、异或输出 FFFF，X-25 型，低字节在前），
覆盖 L+C+A / L+C+A+HCS+APDU，8 个实帧校验值全部复现。
E2E：TCP 客户端发送黄金帧字节 -> 逐字节比对应答；再验证内置对象
（时钟/通信地址/电压/电流）、点位 OAD 读写、+33H 扰码回显、坏帧静默。
"""

import asyncio
import contextlib
import socket
import time

import pytest

from protoforge.models.device import DeviceConfig, PointConfig
from protoforge.protocols.dlt698.server import (
    Dlt698Server,
    FrameError,
    _addr_wire,
    build_frame,
    crc16_dlt698,
    decode_datachoice,
    descramble,
    enc_double_long,
    enc_double_long_unsigned,
    enc_long_unsigned,
    enc_octet_string,
    enc_scaler_unit,
    parse_frame,
    scramble,
)

# 黄金帧 1：GET Normal OAD 00100400（电能量 attr04 扩展精度数组），CA=00
F1_REQUEST = bytes.fromhex("68150043039178412800eb6405010000100400000ccb16")
# 黄金帧 2：F1 应答（C3H；表内电能为 0，故 5 个 long64-unsigned 全零；HCS=062D）
F2_RESPONSE = bytes.fromhex(
    "684600c3039178412800062d85010000100400010105"
    + ("15" + "0000000000000000") * 5 + "0000c35216"
)
# 黄金帧 3：GET List 5 个 OAD（0010 attr01..05），CA=09
F3_REQUEST = bytes.fromhex(
    "682600430391784128" + "09" + "8027" + "05023e05"
    + "0010010000100200001003000010040000100500" + "00" + "14be16"
)
# 黄金帧 4：F3 应答（电能全零表 -> 数组全零；由校准脚本按结构重建，FCS=d23f 已验证）
F4_APDU = bytes.fromhex(
    "85023e05"
    + "00100100" + "0109020010"
    + "00100200" + "010105" + "0600000000" * 5
    + "00100300" + "0159fe21"
    + "00100400" + "010105" + ("15" + "0000000000000000") * 5
    + "00100500" + "0159fc21"
    + "0000"
)
F4_RESPONSE = bytes.fromhex("688000c30391784128096c36") + F4_APDU + bytes.fromhex("d23f16")

SA_GOLDEN = bytes.fromhex("91784128")       # 表地址 28417891（低地址位在前）
SA_POINT = _addr_wire("000000000001")       # 6 字节
FEAT_GOLDEN = 0x03                          # SA 长度 4 字节
FEAT_POINT = 0x05                           # SA 长度 6 字节

OAD_TIME = bytes.fromhex("40000200")
OAD_ADDR = bytes.fromhex("40010200")
OAD_V = bytes.fromhex("20000200")
OAD_I = bytes.fromhex("20010200")
OAD_RELAY = bytes.fromhex("00400200")
OAD_NO = bytes.fromhex("00400300")
OAD_RO = bytes.fromhex("00400400")
OAD_UNKNOWN = bytes.fromhex("99990000")


def _golden_device() -> DeviceConfig:
    # 电能基准 0 -> 与黄金帧"全零表"逐字节一致
    return DeviceConfig(
        id="meter-golden", name="Golden Meter", protocol="dlt698", points=[],
        protocol_config={"server_addr": "28417891", "energy_kwh": 0.0,
                         "voltage": 220.0, "current": 1.0},
    )


def _point_device() -> DeviceConfig:
    return DeviceConfig(
        id="meter-points", name="Point Meter", protocol="dlt698",
        points=[
            PointConfig(name="relay", address="00400200", data_type="uint16",
                        access="rw", fixed_value=42),
            PointConfig(name="meter_no", address="00400300", data_type="string",
                        access="rw", fixed_value="284178910123"),
            PointConfig(name="ro_point", address="00400400", data_type="uint32",
                        access="r", fixed_value=7),
        ],
        protocol_config={"server_addr": "000000000001"},
    )


def _get_req(sa: bytes, feat: int, oad: bytes, *, scramble_apdu: bool = False) -> bytes:
    return build_frame(0x43, feat, sa, 0x00,
                       bytes([0x05, 0x01, 0x00]) + oad + b"\x00", scramble_apdu=scramble_apdu)


def _set_req(sa: bytes, feat: int, oad: bytes, data: bytes) -> bytes:
    return build_frame(0x43, feat, sa, 0x00,
                       bytes([0x06, 0x01, 0x00]) + oad + data + b"\x00")


def _action_req(sa: bytes, feat: int, oad: bytes, data: bytes) -> bytes:
    return build_frame(0x43, feat, sa, 0x00,
                       bytes([0x07, 0x01, 0x00]) + oad + b"\x00" + data + b"\x00")


def _get_resp(piid: int, oad: bytes, result: bytes) -> bytes:
    return bytes([0x85, 0x01, piid]) + oad + result + b"\x00\x00"


def _set_resp(tag: int, piid: int, oad: bytes, dar: int) -> bytes:
    return bytes([tag, 0x01, piid]) + oad + bytes([0x00, dar]) + b"\x00"


# ---------------------------------------------------------------------------
#  CRC golden（8 个实帧校验值）
# ---------------------------------------------------------------------------

def test_crc16_golden_hcs_fcs():
    # HCS = CRC(L+C+A)，FCS = CRC(L+C+A+HCS+APDU)，低字节在前
    assert crc16_dlt698(F1_REQUEST[1:10]) == 0x64EB
    assert crc16_dlt698(F1_REQUEST[1:-3]) == 0xCB0C
    assert crc16_dlt698(F2_RESPONSE[1:10]) == 0x2D06
    assert crc16_dlt698(F2_RESPONSE[1:-3]) == 0x52C3
    assert crc16_dlt698(F3_REQUEST[1:10]) == 0x2780
    assert crc16_dlt698(F3_REQUEST[1:-3]) == 0xBE14
    assert crc16_dlt698(F4_RESPONSE[1:10]) == 0x366C
    assert crc16_dlt698(F4_RESPONSE[1:-3]) == 0x3FD2


# ---------------------------------------------------------------------------
#  frame codec golden
# ---------------------------------------------------------------------------

def test_parse_golden_frames():
    msg = parse_frame(F1_REQUEST)
    assert msg["control"] == 0x43 and msg["sa_feat"] == 0x03
    assert msg["sa"] == SA_GOLDEN and msg["ca"] == 0x00
    assert msg["apdu"] == bytes.fromhex("0501000010040000") and not msg["scrambled"]

    msg2 = parse_frame(F2_RESPONSE)
    assert msg2["control"] == 0xC3
    assert msg2["apdu"] == F2_RESPONSE[12:-3]  # 68+L(2)+C+特征+SA(4)+CA+HCS(2) = 12 字节头

    msg3 = parse_frame(F3_REQUEST)
    assert msg3["ca"] == 0x09
    assert msg3["apdu"] == bytes.fromhex(
        "05023e05" + "0010010000100200001003000010040000100500" + "00")

    msg4 = parse_frame(F4_RESPONSE)
    assert msg4["control"] == 0xC3
    assert msg4["apdu"] == F4_APDU


def test_build_frame_golden_exact():
    frame = build_frame(0x43, FEAT_GOLDEN, SA_GOLDEN, 0x00,
                        bytes.fromhex("0501000010040000"))
    assert frame == F1_REQUEST
    frame3 = build_frame(0x43, FEAT_GOLDEN, SA_GOLDEN, 0x09,
                         bytes.fromhex("05023e05" + "0010010000100200001003000010040000100500" + "00"))
    assert frame3 == F3_REQUEST


def test_build_parse_roundtrip_scrambled():
    apdu = bytes([0x05, 0x01, 0x00]) + OAD_TIME + b"\x00"
    frame = build_frame(0x43, FEAT_GOLDEN, SA_GOLDEN, 0x00, apdu, scramble_apdu=True)
    assert frame[3] == 0x4B  # bit3 扰码
    msg = parse_frame(frame)
    assert msg["scrambled"] is True and msg["apdu"] == apdu
    with pytest.raises(FrameError):
        parse_frame(frame[:-3] + bytes([frame[-3] ^ 0xFF, frame[-2]]))  # FCS 篡改必不匹配


def test_scramble_roundtrip():
    data = bytes(range(256))
    assert descramble(scramble(data)) == data


def test_addr_wire_order():
    # 线上字节 = BCD 显示对倒序（低地址位在前）
    assert _addr_wire("28417891") == bytes.fromhex("91784128")
    assert _addr_wire("123456789012") == bytes.fromhex("129078563412")
    assert _addr_wire("1") == bytes.fromhex("10")[::-1]


# ---------------------------------------------------------------------------
#  DataChoice codec
# ---------------------------------------------------------------------------

def test_decode_datachoice_values():
    value, off = decode_datachoice(enc_double_long_unsigned(1000) + b"\x00", 0)
    assert value == 1000 and off == 5
    value, off = decode_datachoice(enc_long_unsigned(65535), 0)
    assert value == 65535 and off == 3
    value, off = decode_datachoice(enc_octet_string(b"AB"), 0)
    assert value == "AB" and off == 4
    value, off = decode_datachoice(enc_scaler_unit(-2, 0x21), 0)
    assert value == (-2, 0x21)
    value, off = decode_datachoice(
        bytes([0x02, 0x02]) + enc_long_unsigned(1) + enc_long_unsigned(2), 0)
    assert value == "" and off == 8  # structure 可跳过（2 头 + 2×(1 标签+2 值)）


def test_decode_datetime():
    from protoforge.protocols.dlt698.server import enc_datetime
    raw = enc_datetime()
    assert raw[0] == 0x1C
    value, off = decode_datachoice(raw, 0)
    assert off == 8
    assert value.startswith(f"{time.localtime().tm_year:04d}-")


@pytest.mark.parametrize("bad", [
    b"\x68\x10\x00\x43\x03\x91\x78\x41\x28\x00\xeb\x64\x00\x16",   # L 与实际长度不符
    b"\x68\x0f\x00\x43\x03\x91\x78\x41\x28\x00\xeb\x64\x05\x01\x00\x00\x10\x04\x00\x00\x0c\xcb\x15",  # 结束符非 16H
    b"\x68",                                                        # 过短
])
def test_parse_frame_errors(bad):
    with pytest.raises(Exception):
        parse_frame(bad)


# ---------------------------------------------------------------------------
#  TCP E2E
# ---------------------------------------------------------------------------

def _free_port() -> int:
    with contextlib.closing(socket.socket(socket.AF_INET, socket.SOCK_STREAM)) as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


class _StreamBuffer:
    """跨调用共享的帧缓冲：一次分段可能携带多帧，残留必须保留到下次读取。"""

    def __init__(self):
        self.buf = b""

    async def frame(self, reader: asyncio.StreamReader, timeout: float = 5.0) -> bytes:
        while True:
            frame, self.buf = Dlt698Server._extract_frame(self.buf)
            if frame is not None:
                return frame
            chunk = await asyncio.wait_for(reader.read(4096), timeout=timeout)
            if not chunk:
                raise RuntimeError("connection closed")
            self.buf += chunk


def _apdu_of(frame: bytes) -> bytes:
    return parse_frame(frame)["apdu"]


def test_dlt698_tcp_e2e():
    """全链路：黄金帧逐字节应答 -> 内置对象 -> 点位 OAD 读写 -> 扰码 -> 坏帧静默。"""

    async def scenario():
        port = _free_port()
        server = Dlt698Server()
        await server.start({"host": "127.0.0.1", "port": port})
        try:
            await server.create_device(_golden_device())
            await server.create_device(_point_device())
            await asyncio.sleep(0.1)

            reader, writer = await asyncio.open_connection("127.0.0.1", port)
            rx = _StreamBuffer()

            # 1) 黄金帧 1 -> 应答逐字节一致（含 HCS/FCS）
            writer.write(F1_REQUEST)
            await writer.drain()
            assert await rx.frame(reader) == F2_RESPONSE

            # 2) 黄金帧 3（GET List）-> 应答逐字节一致
            writer.write(F3_REQUEST)
            await writer.drain()
            assert await rx.frame(reader) == F4_RESPONSE

            # 3) 内置对象：OI 4000 时钟（date-time，年 2B 大端）
            writer.write(_get_req(SA_GOLDEN, FEAT_GOLDEN, OAD_TIME))
            await writer.drain()
            apdu = _apdu_of(await rx.frame(reader))
            assert apdu[:7] == bytes([0x85, 0x01, 0x00]) + OAD_TIME
            assert apdu[7] == 0x01 and apdu[8] == 0x1C and len(apdu) == 18
            assert int.from_bytes(apdu[9:11], "big") == time.localtime().tm_year

            # 4) 内置对象：OI 4001 通信地址（octet-string，低地址位在前）
            writer.write(_get_req(SA_GOLDEN, FEAT_GOLDEN, OAD_ADDR))
            await writer.drain()
            apdu = _apdu_of(await rx.frame(reader))
            assert apdu == _get_resp(0, OAD_ADDR, b"\x01" + enc_octet_string(SA_GOLDEN))

            # 5) 内置对象：OI 2000 三相电压（x10 long-unsigned 数组）
            writer.write(_get_req(SA_GOLDEN, FEAT_GOLDEN, OAD_V))
            await writer.drain()
            apdu = _apdu_of(await rx.frame(reader))
            assert apdu == _get_resp(0, OAD_V, b"\x01\x01\x03" + enc_long_unsigned(2200) * 3)

            # 6) 内置对象：OI 2001 三相电流（x1000 double-long 有符号数组，同真实抓帧）
            writer.write(_get_req(SA_GOLDEN, FEAT_GOLDEN, OAD_I))
            await writer.drain()
            apdu = _apdu_of(await rx.frame(reader))
            assert apdu == _get_resp(0, OAD_I,
                                     b"\x01\x01\x03" + enc_double_long(1000) * 3)

            # 7) 未知 OAD -> DAR 02（对象未定义）
            writer.write(_get_req(SA_GOLDEN, FEAT_GOLDEN, OAD_UNKNOWN))
            await writer.drain()
            apdu = _apdu_of(await rx.frame(reader))
            assert apdu == _get_resp(0, OAD_UNKNOWN, b"\x00\x02")

            # 8) 点位 OAD GET（relay=42 -> long-unsigned 0x002a）
            writer.write(_get_req(SA_POINT, FEAT_POINT, OAD_RELAY))
            await writer.drain()
            apdu = _apdu_of(await rx.frame(reader))
            assert apdu == _get_resp(0, OAD_RELAY, b"\x01" + enc_long_unsigned(42))

            # 9) SET 点位 = 99（double-long-unsigned）-> DAR 00，GET 读回 99
            writer.write(_set_req(SA_POINT, FEAT_POINT, OAD_RELAY,
                                  enc_double_long_unsigned(99)))
            await writer.drain()
            apdu = _apdu_of(await rx.frame(reader))
            assert apdu == _set_resp(0x86, 0x00, OAD_RELAY, 0)
            writer.write(_get_req(SA_POINT, FEAT_POINT, OAD_RELAY))
            await writer.drain()
            apdu = _apdu_of(await rx.frame(reader))
            assert apdu == _get_resp(0, OAD_RELAY, b"\x01" + enc_long_unsigned(99))

            # 10) ACTION 点位 = 50 -> DAR 00，GET 读回 50
            writer.write(_action_req(SA_POINT, FEAT_POINT, OAD_RELAY,
                                     enc_double_long_unsigned(50)))
            await writer.drain()
            apdu = _apdu_of(await rx.frame(reader))
            assert apdu == _set_resp(0x87, 0x00, OAD_RELAY, 0)
            writer.write(_get_req(SA_POINT, FEAT_POINT, OAD_RELAY))
            await writer.drain()
            apdu = _apdu_of(await rx.frame(reader))
            assert apdu == _get_resp(0, OAD_RELAY, b"\x01" + enc_long_unsigned(50))

            # 11) SET 只读点位 -> DAR 05（读写被拒）
            writer.write(_set_req(SA_POINT, FEAT_POINT, OAD_RO,
                                  enc_double_long_unsigned(1)))
            await writer.drain()
            apdu = _apdu_of(await rx.frame(reader))
            assert apdu == _set_resp(0x86, 0x00, OAD_RO, 5)

            # 12) 字符串点位 GET -> octet-string
            writer.write(_get_req(SA_POINT, FEAT_POINT, OAD_NO))
            await writer.drain()
            apdu = _apdu_of(await rx.frame(reader))
            assert apdu == _get_resp(0, OAD_NO, b"\x01" + enc_octet_string(b"284178910123"))

            # 13) +33H 扰码请求 -> 扰码应答（C=0xCB），APDU 语义不变
            writer.write(_get_req(SA_POINT, FEAT_POINT, OAD_RELAY, scramble_apdu=True))
            await writer.drain()
            msg = parse_frame(await rx.frame(reader))
            assert msg["control"] == 0xCB and msg["scrambled"] is True
            assert msg["apdu"] == _get_resp(0, OAD_RELAY, b"\x01" + enc_long_unsigned(50))

            # 14) 坏 FCS -> 静默（不响应）
            bad = bytearray(F1_REQUEST)
            bad[-3] ^= 0xFF
            writer.write(bytes(bad))
            await writer.drain()
            with pytest.raises(asyncio.TimeoutError):
                await rx.frame(reader, timeout=0.6)

            # 15) 未绑定 SA -> 静默
            writer.write(_get_req(bytes.fromhex("AAAA1111"), FEAT_GOLDEN, OAD_TIME))
            await writer.drain()
            with pytest.raises(asyncio.TimeoutError):
                await rx.frame(reader, timeout=0.6)

            # 16) 流内重同步：垃圾前缀 + 两帧连发
            writer.write(b"\xde\xad\xbe\xef" + F1_REQUEST + F3_REQUEST)
            await writer.drain()
            assert await rx.frame(reader) == F2_RESPONSE
            assert await rx.frame(reader) == F4_RESPONSE

            # 17) 引擎 API：read_points / sync_point_value / get_config_schema
            pvs = await server.read_points("meter-points")
            assert {pv.name for pv in pvs} >= {"relay", "meter_no", "ro_point"}
            assert any(pv.name == "relay" and pv.value == 50 for pv in pvs)
            await server.sync_point_value("meter-points", "relay", 77)
            pvs = await server.read_points("meter-points")
            assert any(pv.name == "relay" and pv.value == 77 for pv in pvs)
            schema = server.get_config_schema()
            assert schema["properties"]["port"]["default"] == 8899

            writer.close()
        finally:
            await asyncio.wait_for(server.stop(), timeout=10)

    asyncio.run(scenario())
