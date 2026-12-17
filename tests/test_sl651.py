"""SL 651-2014 tests: golden frames (CRC/elements) + dial-out E2E (v1.19.0).

黄金报文来自公开真实抓帧（水测家 SCJ-RTU01 与数采物联网示例），CRC16
（X16+X15+X2+1 反射 0xA001、初值 FFFF、大端）逐字节验证。
E2E：本机起假中心站，验证设备拨出连接、周期加报、3AH 查询同功能码应答、断线自动重连。
"""

import asyncio
import contextlib
import time

import pytest

from protoforge.models.device import DataType, DeviceConfig, PointConfig
from protoforge.protocols.sl651.server import (
    ELEMENT_DEFS,
    SL651Server,
    build_frame,
    crc16_sl651,
    decode_element,
    encode_element,
    parse_frame,
)

# 黄金帧 1：加报上行（数采物联网示例，CRC 8397 / 长度 0x2B）
GOLDEN_UP_1 = bytes.fromhex(
    "7e7e 01 00 10 10 00 01 a0 00 32 00 2b 02 00 0c 20 07 24 17 23 49 f1 f1 00 10 10 00 01 48 "
    "f0 f0 20 07 24 17 23 20 19 00 01 30 22 19 00 00 40 39 23 00 00 05 50 38 12 12 68 03 83 97".replace(" ", "")
)
# 黄金帧 2：下行确认（结束符 06H，CRC DB17）
GOLDEN_DOWN_ACK = bytes.fromhex(
    "7e 7e 00 10 10 00 01 01 a0 00 32 80 08 02 00 0c 20 07 24 17 23 49 06 db 17".replace(" ", "")
)
# 黄金帧 3：完整要素加报（水测家示例，CRC 2C63，含自定义精度要素）
GOLDEN_UP_FULL = bytes.fromhex(
    "7e7e 01 12 34 56 78 90 00 02 33 00 8e 02 00 01 23 03 08 11 15 01 f1 f1 12 34 56 78 90 48 "
    "f0 f0 23 03 08 11 14 39 23 00 00 03 45 3a 23 00 00 03 05 03 11 02 54 28 36 00 00 00 41 95 20 "
    "29 36 00 00 00 36 60 00 27 36 00 00 00 78 55 20 36 1b 00 03 04 37 1b 00 06 00 3c 1b 00 03 45 "
    "3d 1b 00 03 05 c1 55 00 00 00 00 00 00 01 16 51 34 c2 55 00 00 00 00 00 00 01 01 65 20 49 19 "
    "00 09 69 47 11 00 79 4a 19 00 09 68 45 20 00 00 00 01 38 12 12 04 c9 11 00 51 7a 08 00 ca 10 "
    "01 00 03 2c 63".replace(" ", "")
)


# ---------------------------------------------------------------------------
#  CRC / element codec golden
# ---------------------------------------------------------------------------

def test_crc16_golden_frames():
    assert crc16_sl651(GOLDEN_UP_1[:-2]) == 0x8397
    assert crc16_sl651(GOLDEN_DOWN_ACK[:-2]) == 0xDB17
    assert crc16_sl651(GOLDEN_UP_FULL[:-2]) == 0x2C63


def test_encode_element_golden():
    # 水位 0.345m（4B3位小数）-> 39 23 00 00 03 45
    assert encode_element(0x39, 0.345) == bytes.fromhex("39 23 00 00 03 45".replace(" ", ""))
    # 电压 12.04V（2B2位）-> 38 12 12 04
    assert encode_element(0x38, 12.04) == bytes.fromhex("3812 1204".replace(" ", ""))
    # 雨量 13.0mm（3B1位）-> 20 19 00 01 30
    assert encode_element(0x20, 13.0) == bytes.fromhex("2019 000130".replace(" ", ""))
    # 状态 1（4B0位）
    assert encode_element(0x45, 1) == bytes.fromhex("4520 00000001".replace(" ", ""))


def test_decode_element_roundtrip():
    elem_id, value = decode_element(bytes.fromhex("3923 00000345".replace(" ", "")))
    assert elem_id == 0x39 and abs(value - 0.345) < 1e-9
    elem_id, value = decode_element(bytes.fromhex("3812 1204".replace(" ", "")))
    assert elem_id == 0x38 and abs(value - 12.04) < 1e-9


def test_element_defs_coverage():
    # 黄金帧里出现的标准要素必须在定义表内（水测家自定义要素 c1/c2/c9/ca/49/4a/7a 除外）
    for elem in (0x03, 0x20, 0x22, 0x27, 0x36, 0x37, 0x38, 0x39, 0x3A, 0x45, 0x47):
        assert elem in ELEMENT_DEFS


# ---------------------------------------------------------------------------
#  frame codec golden
# ---------------------------------------------------------------------------

def test_parse_golden_uplink_1():
    msg = parse_frame(GOLDEN_UP_1)
    assert msg["fc"] == 0x32 and msg["downlink"] is False
    assert msg["center_addr"] == 1
    assert msg["rtu_addr"] == bytes.fromhex("0010100001")
    assert msg["end_marker"] == 0x03
    body = msg["body"]
    assert body[0:2] == b"\x00\x0c"            # 流水号 12
    assert body[2:8] == bytes.fromhex("200724172349")   # 发报时间 2020-07-24 17:23:49
    assert body[8:10] == b"\xf1\xf1"
    assert body[10:15] == bytes.fromhex("0010100001")
    assert body[15] == 0x48                    # 分类码：河道站
    assert body[16:18] == b"\xf0\xf0"
    assert body[18:23] == bytes.fromhex("2007241723")   # 观测时间
    # 当前雨量 13.0 / 五分钟雨量 4.0 / 水位 0.550 / 电压 12.68
    assert decode_element(body[23:28]) == (0x20, 13.0)
    assert decode_element(body[28:33]) == (0x22, 4.0)
    assert decode_element(body[33:39])[0] == 0x39
    assert abs(decode_element(body[33:39])[1] - 0.55) < 1e-9
    assert decode_element(body[39:43]) == (0x38, 12.68)


def test_parse_golden_uplink_full_custom_decimals():
    """水测家帧：通用要素遍历解码（含自定义精度要素），标准要素数值逐个校验。"""
    msg = parse_frame(GOLDEN_UP_FULL)
    assert msg["fc"] == 0x33 and msg["downlink"] is False
    assert msg["rtu_addr"] == bytes.fromhex("1234567890")
    body = msg["body"]
    assert body[0:2] == b"\x00\x01"
    assert body[2:8] == bytes.fromhex("230308111501")   # 2023-03-08 11:15:01
    assert body[8:10] == b"\xf1\xf1" and body[15] == 0x48
    assert body[16:18] == b"\xf0\xf0"
    elements = {}
    i = 23  # 正文 = 流水号2 + 发报时间6 + F1F1块8 + F0F0块7
    while i + 2 <= len(body):
        nbytes = body[i + 1] >> 3
        if i + 2 + nbytes > len(body):
            break
        elem_id, value = decode_element(body[i:])
        elements[elem_id] = value
        i += 2 + nbytes
    assert abs(elements[0x39] - 0.345) < 1e-9    # 瞬时河道水位
    assert abs(elements[0x3A] - 0.305) < 1e-9    # 库(闸、站)下水位
    assert elements[0x03] == 25.4                # 水温
    assert abs(elements[0x28] - 0.41952) < 1e-6  # Q1（自定义 6 位小数）
    assert abs(elements[0x29] - 0.366) < 1e-6    # Q2
    assert abs(elements[0x27] - 0.78552) < 1e-6  # Q = Q1 + Q2
    assert abs(elements[0x36] - 0.304) < 1e-9    # VA 断面平均流速
    assert abs(elements[0x37] - 0.6) < 1e-9      # VJ 瞬时流速
    assert abs(elements[0x3C] - 0.345) < 1e-9    # Z1
    assert abs(elements[0x3D] - 0.305) < 1e-9    # Z2
    assert abs(elements[0x47] - 7.9) < 1e-9      # 溶解氧
    assert elements[0x45] == 1.0                 # 遥测站状态
    assert abs(elements[0x38] - 12.04) < 1e-9    # 电池电压


def test_parse_golden_downlink_ack():
    msg = parse_frame(GOLDEN_DOWN_ACK)
    assert msg["fc"] == 0x32 and msg["downlink"] is True
    assert msg["rtu_addr"] == bytes.fromhex("0010100001")
    assert msg["center_addr"] == 1
    assert msg["end_marker"] == 0x06
    assert msg["body"] == b"\x00\x0c" + bytes.fromhex("200724172349")


def test_build_downlink_ack_golden_exact():
    """按黄金帧参数重建下行确认帧，逐字节一致（含 CRC）。"""
    frame = build_frame(0x32, b"\x00\x0c" + bytes.fromhex("200724172349"),
                        downlink=True, end_marker=0x06, center_addr=1,
                        rtu_addr=bytes.fromhex("0010100001"), password=b"\xa0\x00")
    assert frame == GOLDEN_DOWN_ACK


def test_build_parse_roundtrip_uplink():
    rtu = bytes.fromhex("1234567890")
    body = (b"\x00\x01" + bytes.fromhex("260101080000")
            + b"\xf1\xf1" + rtu + b"\x48"
            + b"\xf0\xf0" + bytes.fromhex("2601010800")
            + encode_element(0x39, 0.345) + encode_element(0x38, 12.04))
    frame = build_frame(0x32, body, center_addr=1, rtu_addr=rtu, password=b"\x00\x02")
    msg = parse_frame(frame)
    assert msg["fc"] == 0x32 and not msg["downlink"]
    assert msg["rtu_addr"] == rtu and msg["password"] == b"\x00\x02"
    assert msg["body"] == body
    assert msg["end_marker"] == 0x03
    # 长度域 = 02H 与结束符之间的字节数
    assert int.from_bytes(frame[11:13], "big") == len(body)


@pytest.mark.parametrize("bad", [
    b"\x7e\x7e" + b"\x00" * 15,                                    # 无 02H
    bytes.fromhex("7e7e010010100001a00032002b02000c") + b"\x00" * 40 + b"\x03\x00\x00",  # CRC 错
])
def test_parse_frame_errors(bad):
    with pytest.raises(Exception):
        parse_frame(bad)


# ---------------------------------------------------------------------------
#  dial-out E2E
# ---------------------------------------------------------------------------

def _device_config() -> DeviceConfig:
    points = [
        PointConfig(name="water_level", address="39", data_type=DataType.FLOAT32,
                    access="rw", fixed_value=0.345),
        PointConfig(name="rain", address="20", data_type=DataType.FLOAT32,
                    access="rw", fixed_value=13.0),
        PointConfig(name="voltage", address="38", data_type=DataType.FLOAT32,
                    access="rw", fixed_value=12.04),
    ]
    return DeviceConfig(
        id="rtu-1", name="Hydro RTU", protocol="sl651", points=points,
        protocol_config={"rtu_addr": "1234567890", "center_addr": 1, "password": "0002",
                         "station_type": 0x48, "report_interval": 0.5, "link_interval": 0},
    )


class _Center:
    """假中心站：收集上行帧，可下发查询/确认。"""

    def __init__(self):
        self.received: asyncio.Queue = asyncio.Queue()
        self.conn_count = 0
        self.connected: asyncio.Queue = asyncio.Queue()
        self.writer = None

    async def handle(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        self.conn_count += 1
        self.connected.put_nowait(self.conn_count)
        self.writer = writer
        buf = b""
        try:
            while True:
                chunk = await reader.read(4096)
                if not chunk:
                    return
                buf += chunk
                while True:
                    frame, buf = SL651Server._extract_frame(buf)
                    if frame is None:
                        break
                    self.received.put_nowait(frame)
        except Exception:
            return
        finally:
            with contextlib.suppress(Exception):
                writer.close()



def test_sl651_dialout_e2e():
    """全链路：拨出连接 -> 周期加报 -> 3AH 查询同码应答 -> 断线重连。"""

    async def scenario():
        center = _Center()
        center_server = await asyncio.start_server(center.handle, "127.0.0.1", 0)
        port = center_server.sockets[0].getsockname()[1]
        server = SL651Server()
        await server.start({"center_host": "127.0.0.1", "center_port": port})
        try:
            await server.create_device(_device_config())

            # 拨出连接 + 首帧加报
            conn_no = await asyncio.wait_for(center.connected.get(), timeout=5)
            assert conn_no == 1
            up1 = await asyncio.wait_for(center.received.get(), timeout=5)
            msg = parse_frame(up1)
            assert msg["fc"] == 0x32 and not msg["downlink"]
            assert msg["rtu_addr"] == bytes.fromhex("1234567890")
            body = msg["body"]
            assert body[8:10] == b"\xf1\xf1" and body[15] == 0x48
            assert body[16:18] == b"\xf0\xf0"
            elements = {}
            i = 23  # 正文 = 流水号2 + 发报时间6 + F1F1块8 + F0F0块7
            while i + 2 <= len(body):
                nbytes = body[i + 1] >> 3
                if i + 2 + nbytes > len(body):
                    break
                elem_id, value = decode_element(body[i:])
                elements[elem_id] = value
                i += 2 + nbytes
            assert abs(elements[0x39] - 0.345) < 1e-9
            assert abs(elements[0x20] - 13.0) < 1e-9
            assert abs(elements[0x38] - 12.04) < 1e-9

            # 第二帧周期加报（0.5s 周期）
            up2 = await asyncio.wait_for(center.received.get(), timeout=5)
            assert parse_frame(up2)["fc"] == 0x32
            serial2 = int.from_bytes(parse_frame(up2)["body"][0:2], "big")

            # 中心站 3AH 查询实时数据（要素 0x39）-> 同功能码应答
            query_body = (b"\x00\x7f"
                          + bytes.fromhex(time.strftime("%y%m%d%H%M%S")) + b"\x39")
            down = build_frame(0x3A, query_body, downlink=True, end_marker=0x05,
                               center_addr=1, rtu_addr=bytes.fromhex("1234567890"),
                               password=b"\x00\x02")
            center.writer.write(down)
            await center.writer.drain()
            up3 = await asyncio.wait_for(center.received.get(), timeout=5)
            msg3 = parse_frame(up3)
            assert msg3["fc"] == 0x3A and not msg3["downlink"]
            body3 = msg3["body"]
            assert body3[8:10] == b"\xf1\xf1" and body3[16:18] == b"\xf0\xf0"
            elem_id, value = decode_element(body3[23:])
            assert elem_id == 0x39 and abs(value - 0.345) < 1e-9

            # 中心站确认报文（06H）-> 设备不崩溃，链路保持
            ack = build_frame(0x32, b"\x00\x0c" + bytes.fromhex("200724172349"),
                              downlink=True, end_marker=0x06, center_addr=1,
                              rtu_addr=bytes.fromhex("1234567890"), password=b"\xa0\x00")
            center.writer.write(ack)
            await center.writer.drain()
            await asyncio.sleep(0.4)
            assert serial2 > 0

            # 中心站断开 -> 自动重连（第二次连接）
            center.writer.close()
            conn_no2 = await asyncio.wait_for(center.connected.get(), timeout=10)
            assert conn_no2 == 2
        finally:
            center_server.close()
            with contextlib.suppress(Exception):
                await center_server.wait_closed()
            await asyncio.wait_for(server.stop(), timeout=10)

    asyncio.run(scenario())
