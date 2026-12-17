"""Atlas Copco Open Protocol tests: frame codec golden + TCP E2E (v1.19.0).

帧级黄金用例 + 真实 TCP 客户端全链路：
comm start (0001->0002) / 订阅 (0060->0005) / 触发拧紧 -> MID 0061 推送 -> 0062 应答 /
Pset/Job 列表与选择 (0010->0011, 0018, 0030->0031, 0038) / VIN 下载 (0050) /
时间读取 (0080->0081) / keepalive (9999) / 未知 MID -> 0005 / 退订后不再推送 / 坏帧 -> 0005 + 断开
"""

import asyncio
import socket

import pytest

from protoforge.models.device import DataType, DeviceConfig, PointConfig
from protoforge.protocols.atlas_open.server import (
    HEADER_SIZE,
    AtlasOpenServer,
    FrameError,
    build_frame,
    build_mid_0002,
    build_mid_0061,
    parse_frame,
)


# ---------------------------------------------------------------------------
#  frame codec golden
# ---------------------------------------------------------------------------

def test_frame_roundtrip_basic():
    frame = build_frame(1, payload=b"AB")
    assert len(frame) == HEADER_SIZE + 2 + 1  # + NUL
    assert frame[-1:] == b"\x00"
    assert frame[0:4] == b"0022"  # 20 header + 2 payload, excl NUL
    assert frame[4:8] == b"0001"
    assert frame[8:11] == b"001"
    assert frame[11:12] == b" "  # ack required
    assert frame[12:14] == b"01"
    assert frame[14:16] == b"01"
    assert frame[16:20] == b"    "
    mid, rev, no_ack, station, spindle, payload = parse_frame(frame[:-1])
    assert (mid, rev, no_ack, station, spindle, payload) == (1, 1, False, 1, 1, b"AB")


def test_frame_no_ack_and_revision():
    frame = build_frame(9999, revision=3, payload=b"PING", no_ack=True, station=7, spindle=2)
    assert frame[8:11] == b"003"
    assert frame[11:12] == b"1"
    assert frame[12:14] == b"07"
    assert frame[14:16] == b"02"
    mid, rev, no_ack, station, spindle, payload = parse_frame(frame[:-1])
    assert mid == 9999 and rev == 3 and no_ack is True
    assert station == 7 and spindle == 2 and payload == b"PING"


def test_frame_blank_revision_defaults_to_1():
    raw = b"00200001   " + b" " + b"01" + b"01" + b"    "  # rev field blank
    mid, rev, no_ack, station, spindle, payload = parse_frame(raw)
    assert mid == 1 and rev == 1 and no_ack is False and payload == b""


@pytest.mark.parametrize("bad", [
    b"0020",                # shorter than header
    b"zzzz0001001 0101    ",  # non-numeric length
    b"0020zzzz001 0101    ",  # non-numeric MID
    b"00000001001 0101    ",  # length below header size (0000)
    b"00100001001 0101    ",  # length below header size (0010)
])
def test_frame_error_garbage(bad):
    with pytest.raises(FrameError):
        parse_frame(bad)


# ---------------------------------------------------------------------------
#  MID 0002 / MID 0061 payload golden
# ---------------------------------------------------------------------------

def test_mid_0002_payload_125_bytes():
    payload = build_mid_0002(1, 1, "ProtoForge Tightening Controller")
    assert len(payload) == 125
    assert payload[0:4] == b"0001"            # cell id
    assert payload[4:6] == b"01"              # channel id
    assert payload[6:31] == b"ProtoForge Tightening Con"  # name truncated to 25
    assert payload[31:34] == b"PFT"           # supplier code
    assert payload[34:53] == b"OpenProtocol R2.8.0"         # open protocol version (19)
    assert payload[115:125] == b"PF00000001"  # serial number (10)


def test_mid_0061_payload_211_bytes_fields():
    result = {
        "cell_id": 1, "channel_id": 1, "controller_name": "ProtoForge TC",
        "vin": "VIN-001", "job_id": 2, "pset_id": 3, "batch_size": 5, "batch_counter": 2,
        "tightening_status": 1, "torque_status": 1, "angle_status": 1,
        "torque_min": 7.0, "torque_max": 9.0, "torque_final_target": 8.0, "torque": 8.03,
        "angle_min": 50, "angle_max": 70, "angle_final_target": 60, "angle": 61,
        "time_stamp": "2026-12-17:10:30:00", "last_change": "2026-12-17:10:30:00",
        "batch_status": 0, "tightening_id": 1000000001,
    }
    payload = build_mid_0061(result)
    assert len(payload) == 211
    fields = _split_0061(payload)
    assert fields["01"] == b"0001"
    assert fields["03"].strip() == b"ProtoForge TC"
    assert fields["04"].strip() == b"VIN-001"
    assert fields["05"] == b"02"
    assert fields["06"] == b"003"
    assert fields["07"] == b"0005"
    assert fields["08"] == b"0002"
    assert fields["09"] == b"1"
    assert fields["12"] == b"000700"  # 7.0 * 100
    assert fields["13"] == b"000900"  # 9.0 * 100
    assert fields["14"] == b"000800"
    assert fields["15"] == b"000803"  # 8.03 * 100
    assert fields["16"] == b"00050"  # angle fields are plain integer degrees
    assert fields["19"] == b"00061"
    assert fields["20"] == b"2026-12-17:10:30:00"
    assert fields["23"] == b"1000000001"


def _split_0061(payload: bytes) -> dict:
    widths = {"01": 4, "02": 2, "03": 25, "04": 25, "05": 2, "06": 3, "07": 4, "08": 4,
              "09": 1, "10": 1, "11": 1, "12": 6, "13": 6, "14": 6, "15": 6, "16": 5,
              "17": 5, "18": 5, "19": 5, "20": 19, "21": 19, "22": 1, "23": 10}
    fields, i = {}, 0
    while i < len(payload):
        key = payload[i:i + 2].decode("ascii")
        width = widths[key]
        fields[key] = payload[i + 2:i + 2 + width]
        i += 2 + width
    return fields


# ---------------------------------------------------------------------------
#  TCP E2E
# ---------------------------------------------------------------------------

def _device_config() -> DeviceConfig:
    points = [
        PointConfig(name="torque", address="torque", data_type=DataType.FLOAT32, access="rw"),
        PointConfig(name="angle", address="angle", data_type=DataType.FLOAT32, access="rw"),
        PointConfig(name="tightening_status", address="tightening_status", data_type=DataType.INT16, access="r"),
        PointConfig(name="batch_counter", address="batch_counter", data_type=DataType.INT16, access="r"),
        PointConfig(name="tightening_id", address="tightening_id", data_type=DataType.UINT32, access="r"),
        PointConfig(name="pset_id", address="pset_id", data_type=DataType.INT16, access="rw"),
        PointConfig(name="vin", address="vin", data_type=DataType.STRING, access="rw"),
        PointConfig(name="tightening_trigger", address="tightening_trigger", data_type=DataType.BOOL, access="rw"),
    ]
    return DeviceConfig(
        id="atlas-1", name="Tightening Cell", protocol="atlas_open",
        points=points,
        protocol_config={
            "torque_target": 8.0, "torque_min": 7.0, "torque_max": 9.0,
            "angle_target": 60, "angle_min": 50, "angle_max": 70,
            "pset_list": "1,2,3", "job_list": "1", "pset_id": 1, "job_id": 0,
            "batch_size": 5, "nok_rate": 0,
        },
    )


class _OPClient:
    def __init__(self):
        self.reader = None
        self.writer = None

    async def connect(self, port: int) -> None:
        self.reader, self.writer = await asyncio.open_connection("127.0.0.1", port)

    async def send(self, mid: int, payload: bytes = b"", revision: int = 1,
                   no_ack: bool = False) -> None:
        self.writer.write(build_frame(mid, revision=revision, payload=payload, no_ack=no_ack))
        await self.writer.drain()

    async def recv(self, timeout: float = 5.0):
        head = await asyncio.wait_for(self.reader.readexactly(4), timeout=timeout)
        length = int(head)
        rest = await asyncio.wait_for(self.reader.readexactly(length + 1 - 4), timeout=timeout)
        return parse_frame(head + rest[:-1])

    async def expect_silence(self, wait: float = 0.5) -> None:
        try:
            data = await asyncio.wait_for(self.reader.read(1), timeout=wait)
        except asyncio.TimeoutError:
            return
        raise AssertionError(f"unexpected data after unsubscribe: {data!r}")

    async def close(self) -> None:
        self.writer.close()


def test_atlas_open_tcp_e2e():
    """全链路：comm start -> 订阅 -> 触发拧紧 -> MID 0061 推送 -> 应答 ->
    Pset/Job 列表与选择 / VIN 下载 / 时间 / keepalive / 未知 MID / 退订 / 坏帧。"""

    async def scenario():
        server = AtlasOpenServer()
        probe = socket.socket(socket.AF_INET, socket.SOCK_STREAM)  # TCP 探测端口
        probe.bind(("127.0.0.1", 0))
        port = probe.getsockname()[1]
        probe.close()
        await server.start({"host": "127.0.0.1", "port": port})
        client = _OPClient()
        try:
            await server.create_device(_device_config())
            await client.connect(port)

            # MID 0001 comm start -> 0002 (125 字节 rev1 payload)
            await client.send(1)
            mid, rev, no_ack, station, spindle, payload = await client.recv()
            assert mid == 2 and rev == 1 and no_ack is False
            assert len(payload) == 125

            # MID 0060 订阅 -> 0005 载荷 0060
            await client.send(60)
            mid, _rev, _na, _st, _sp, payload = await client.recv()
            assert mid == 5 and payload == b"0060"

            # 写点位触发一次拧紧 -> 推送 MID 0061（211 字节）
            await server.write_point("atlas-1", "tightening_trigger", 1)
            mid, _rev, _na, _st, _sp, payload = await client.recv()
            assert mid == 61 and len(payload) == 211
            fields = _split_0061(payload)
            torque = int(fields["15"]) / 100.0
            assert 7.8 <= torque <= 8.15  # 目标 8.0 ±1.5% 抖动
            assert fields["09"] == b"1"           # tightening OK
            assert fields["08"] == b"0001"        # batch_counter 1/5
            assert int(fields["23"]) == 1000000001  # tightening_id 起始

            # MID 0062 应答后无多余回复
            await client.send(62)
            await client.expect_silence()

            # 第二次拧紧：批次递增
            await server.write_point("atlas-1", "tightening_trigger", 1)
            mid, _rev, _na, _st, _sp, payload = await client.recv()
            assert mid == 61
            fields = _split_0061(payload)
            assert fields["08"] == b"0002"
            await client.send(62)

            # MID 0010 -> 0011 PsetID 列表
            await client.send(10)
            mid, _rev, _na, _st, _sp, payload = await client.recv()
            assert mid == 11 and payload == b"003" + b"001" + b"002" + b"003"

            # MID 0018 选择 Pset 002 -> 接受；009 -> 命令错误
            await client.send(18, payload=b"002")
            mid, _rev, _na, _st, _sp, payload = await client.recv()
            assert mid == 5 and payload == b"0018"
            await client.send(18, payload=b"009")
            mid, _rev, _na, _st, _sp, payload = await client.recv()
            assert mid == 4

            # MID 0030 -> 0031 JobID 列表；0038 选择 Job 01 -> 接受；09 -> 命令错误
            await client.send(30)
            mid, _rev, _na, _st, _sp, payload = await client.recv()
            assert mid == 31 and payload == b"01" + b"01"
            await client.send(38, payload=b"01")
            mid, _rev, _na, _st, _sp, payload = await client.recv()
            assert mid == 5 and payload == b"0038"
            await client.send(38, payload=b"09")
            mid, _rev, _na, _st, _sp, payload = await client.recv()
            assert mid == 4

            # MID 0050 VIN 下载 -> 接受；后续结果带 VIN 且 Pset=002/Job=01
            await client.send(50, payload=b"VIN12345PROTOTYPE")
            mid, _rev, _na, _st, _sp, payload = await client.recv()
            assert mid == 5 and payload == b"0050"
            await server.write_point("atlas-1", "tightening_trigger", 1)
            mid, _rev, _na, _st, _sp, payload = await client.recv()
            assert mid == 61
            fields = _split_0061(payload)
            assert fields["04"].strip() == b"VIN12345PROTOTYPE"
            assert fields["06"] == b"002"  # 已选 Pset
            assert fields["05"] == b"01"   # 已选 Job
            await client.send(62)

            # MID 0080 读时间 -> 0081（12 位数字 YYMMDDHHMMSS）
            await client.send(80)
            mid, _rev, _na, _st, _sp, payload = await client.recv()
            assert mid == 81 and len(payload) == 12 and payload.isdigit()

            # MID 9999 keepalive 原样回
            await client.send(9999, payload=b"PING", no_ack=True)
            mid, _rev, _na, _st, _sp, payload = await client.recv()
            assert mid == 9999 and payload == b"PING"

            # 未知 MID 1234 -> 0005 载荷 1234
            await client.send(1234)
            mid, _rev, _na, _st, _sp, payload = await client.recv()
            assert mid == 5 and payload == b"1234"

            # MID 0063 退订 -> 接受；之后触发拧紧不再推送
            await client.send(63)
            mid, _rev, _na, _st, _sp, payload = await client.recv()
            assert mid == 5 and payload == b"0063"
            await server.write_point("atlas-1", "tightening_trigger", 1)
            await client.expect_silence()

            # 坏帧（length 0010 低于头长）-> 0005 (0000) 后断开
            client.writer.write(b"0010")
            await client.writer.drain()
            mid, _rev, _na, _st, _sp, payload = await client.recv()
            assert mid == 5 and payload == b"0000"
            with pytest.raises(asyncio.IncompleteReadError):
                await client.recv(timeout=3)

            # 自动拧紧：auto_tighten_seconds 周期触发（新设备 + 新订阅）
            device2 = _device_config()
            device2.id = "atlas-2"
            device2.protocol_config = dict(device2.protocol_config, auto_tighten_seconds=0.3)
            await server.create_device(device2)
            client2 = _OPClient()
            await client2.connect(port)
            await client2.send(1)
            await client2.recv()
            await client2.send(60)
            await client2.recv()
            mid, _rev, _na, _st, _sp, payload = await client2.recv(timeout=5)
            assert mid == 61  # 周期自动推送
            await client2.close()
        finally:
            await asyncio.wait_for(server.stop(), timeout=10)

    asyncio.run(scenario())


def test_atlas_open_server_config_schema():
    server = AtlasOpenServer()
    schema = server.get_config_schema()
    assert "properties" in schema
    assert schema["properties"]["port"]["default"] == 4545
