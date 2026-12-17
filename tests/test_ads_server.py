"""Beckhoff ADS wire-level regression tests against a mini AMS client.

Exercises the exact pyads client flow: ReadDeviceInfo -> ReadState ->
ReadWrite(HNDBYNAME) open handle -> Read/Write(VALBYHND) -> Write(RELEASEHND).

AMS header = 34 bytes (target netid:port + source netid:port + cmd + flags +
datalen + errcode + invokeid), payload little-endian. Response payload of each
command = result(u32) + command-specific data.
"""

import asyncio
import struct

import pytest

from protoforge.models.device import DeviceConfig, PointConfig
from protoforge.protocols.ads.server import AdsServer

HOST = "127.0.0.1"
PORT = 14898
ADS_PORT = 851  # TwinCAT3 runtime AMS 端口（pyads connect 默认）

CMD_READ_DEVICE_INFO = 0x01
CMD_READ = 0x02
CMD_WRITE = 0x03
CMD_READ_STATE = 0x04
CMD_READ_WRITE = 0x05

IGRP_VALBYHND = 0xF005
IGRP_RELEASEHND = 0xF006
IGRP_HNDBYNAME = 0xF003

ADS_ERR_NOTSYMBOL = 1810
ADS_ERR_INVALIDACCESS = 1803


def ams_string(s: str) -> bytes:
    data = s.encode("utf-8")
    return struct.pack("<I", len(data))[:3] + data


class MiniAmsClient:
    def __init__(self, reader, writer):
        self.reader = reader
        self.writer = writer
        self.invoke_id = 0

    async def request(self, cmd: int, payload: bytes = b"", target_port: int = ADS_PORT) -> bytes:
        head = bytearray(34)
        head[0:6] = b"\x01\x01\x01\x01\x01\x01"  # 目标 NetID
        struct.pack_into("<H", head, 6, target_port)
        head[8:14] = b"\x02\x02\x02\x02\x02\x02"  # 源 NetID
        struct.pack_into("<H", head, 14, 1000 + self.invoke_id % 100)
        struct.pack_into("<H", head, 16, cmd)
        struct.pack_into("<I", head, 18, 0x04)  # Request
        struct.pack_into("<I", head, 22, len(payload))
        struct.pack_into("<I", head, 26, 0)  # 报文级错误码
        self.invoke_id += 1
        struct.pack_into("<I", head, 30, self.invoke_id)
        self.writer.write(bytes(head) + payload)
        await self.writer.drain()

        head = await asyncio.wait_for(self.reader.readexactly(34), timeout=5)
        flags = struct.unpack("<I", head[18:22])[0]
        data_len = struct.unpack("<I", head[22:26])[0]
        err_code = struct.unpack("<I", head[26:30])[0]
        assert flags == 0x05, f"expected Response flag, got {flags:#x}"
        assert err_code == 0, f"header-level error: {err_code}"
        if data_len:
            return await asyncio.wait_for(self.reader.readexactly(data_len), timeout=5)
        return b""

    async def open_handle(self, symbol: str) -> int:
        payload = struct.pack("<IIII", IGRP_HNDBYNAME, 0, 4, len(ams_string(symbol))) + ams_string(symbol)
        resp = await self.request(CMD_READ_WRITE, payload)
        result, handle = struct.unpack("<II", resp[0:8])
        assert result == 0, f"HNDBYNAME result={result}"
        return handle

    async def read_by_handle(self, handle: int, length: int) -> tuple[int, bytes]:
        resp = await self.request(CMD_READ, struct.pack("<III", IGRP_VALBYHND, handle, length))
        result = struct.unpack("<I", resp[0:4])[0]
        return result, resp[4:]

    async def write_by_handle(self, handle: int, data: bytes) -> int:
        resp = await self.request(CMD_WRITE, struct.pack("<III", IGRP_VALBYHND, handle, len(data)) + data)
        return struct.unpack("<I", resp[0:4])[0]

    async def release_handle(self, handle: int) -> int:
        resp = await self.request(CMD_WRITE, struct.pack("<III", IGRP_RELEASEHND, handle, 0))
        return struct.unpack("<I", resp[0:4])[0]


def build_device() -> DeviceConfig:
    return DeviceConfig(
        id="dev-ads",
        name="Beckhoff ADS Test",
        protocol="ads",
        points=[
            PointConfig(name="speed", address="0", data_type="float32", access="rw"),
            PointConfig(name="counter", address="1", data_type="uint32", access="rw"),
            PointConfig(name="running", address="2", data_type="bool", access="rw"),
            PointConfig(name="position", address="3", data_type="float64", access="rw"),
            PointConfig(name="sensor_value", address="4", data_type="float32", access="r"),
            PointConfig(name="recipe_name", address="5", data_type="string", access="rw"),
        ],
    )


async def start_server(server: AdsServer):
    await server.create_device(build_device())
    await server.start({"host": HOST, "port": PORT, "ads_port": ADS_PORT})
    await asyncio.sleep(0.15)
    return server


async def stop_server(server: AdsServer):
    await server.stop()


# ---------------------------------------------------------------------------
# tests
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_read_device_info():
    server = await start_server(AdsServer())
    try:
        reader, writer = await asyncio.open_connection(HOST, PORT)
        client = MiniAmsClient(reader, writer)
        resp = await client.request(CMD_READ_DEVICE_INFO)
        result, major, minor, build = struct.unpack("<IBBH", resp[0:8])
        assert result == 0
        assert (major, minor, build) == (3, 1, 19)
        # 设备名：AMS 串（3 字节长度前缀 + UTF-8）
        name_len = resp[8] | resp[9] << 8 | resp[10] << 16
        name = resp[11:11 + name_len].decode("utf-8")
        assert name == "ProtoForge ADS Simulator"
        assert len(resp) == 11 + name_len
        writer.close()
    finally:
        await stop_server(server)


@pytest.mark.asyncio
async def test_read_state_run():
    server = await start_server(AdsServer())
    try:
        reader, writer = await asyncio.open_connection(HOST, PORT)
        client = MiniAmsClient(reader, writer)
        resp = await client.request(CMD_READ_STATE)
        result, ads_state, device_state = struct.unpack("<IHH", resp)
        assert result == 0
        assert ads_state == 5  # ADSSTATE_RUN
        writer.close()
    finally:
        await stop_server(server)


@pytest.mark.asyncio
async def test_handle_lifecycle_and_float32_roundtrip():
    """pyads read_by_name/write_by_name 全流程：开句柄→读→写→释放。"""
    server = await start_server(AdsServer())
    try:
        callback_calls = []

        async def on_write(device_id, point_name, value):
            callback_calls.append((device_id, point_name, value))
            return True

        server.set_write_callback(on_write)

        reader, writer = await asyncio.open_connection(HOST, PORT)
        client = MiniAmsClient(reader, writer)
        handle = await client.open_handle("speed")
        assert handle > 0

        # 读：引擎同步值 → float32 小端
        await server.sync_point_value("dev-ads", "speed", 123.456)
        result, data = await client.read_by_handle(handle, 4)
        assert result == 0 and len(data) == 4
        assert abs(struct.unpack("<f", data)[0] - 123.456) < 0.01

        # 写：float32 LE → 行为层 + 外部写回调（DeviceInstance 一致性）
        result = await client.write_by_handle(handle, struct.pack("<f", 88.5))
        assert result == 0
        result, data = await client.read_by_handle(handle, 4)
        assert abs(struct.unpack("<f", data)[0] - 88.5) < 0.01
        assert ("dev-ads", "speed", 88.5) in callback_calls

        # 释放句柄后再读 → 符号不存在
        assert await client.release_handle(handle) == 0
        result, _ = await client.read_by_handle(handle, 4)
        assert result == ADS_ERR_NOTSYMBOL
        writer.close()
    finally:
        await stop_server(server)


@pytest.mark.asyncio
async def test_unknown_symbol_error():
    server = await start_server(AdsServer())
    try:
        reader, writer = await asyncio.open_connection(HOST, PORT)
        client = MiniAmsClient(reader, writer)
        payload = struct.pack("<IIII", IGRP_HNDBYNAME, 0, 4, len(ams_string("nope"))) + ams_string("nope")
        resp = await client.request(CMD_READ_WRITE, payload)
        assert struct.unpack("<I", resp[0:4])[0] == ADS_ERR_NOTSYMBOL
        writer.close()
    finally:
        await stop_server(server)


@pytest.mark.asyncio
async def test_readonly_symbol_write_rejected():
    server = await start_server(AdsServer())
    try:
        reader, writer = await asyncio.open_connection(HOST, PORT)
        client = MiniAmsClient(reader, writer)
        handle = await client.open_handle("sensor_value")
        result = await client.write_by_handle(handle, struct.pack("<f", 1.0))
        assert result == ADS_ERR_INVALIDACCESS
        # 只读点仍可正常读
        await server.sync_point_value("dev-ads", "sensor_value", 42.0)
        result, data = await client.read_by_handle(handle, 4)
        assert result == 0
        assert abs(struct.unpack("<f", data)[0] - 42.0) < 0.01
        writer.close()
    finally:
        await stop_server(server)


@pytest.mark.asyncio
async def test_type_encoding_bool_uint32_float64():
    server = await start_server(AdsServer())
    try:
        reader, writer = await asyncio.open_connection(HOST, PORT)
        client = MiniAmsClient(reader, writer)
        h_bool = await client.open_handle("running")
        h_u32 = await client.open_handle("counter")
        h_f64 = await client.open_handle("position")

        assert await client.write_by_handle(h_bool, b"\x01") == 0
        result, data = await client.read_by_handle(h_bool, 1)
        assert result == 0 and data[0] == 1

        assert await client.write_by_handle(h_u32, struct.pack("<I", 4000000000)) == 0
        result, data = await client.read_by_handle(h_u32, 4)
        assert struct.unpack("<I", data)[0] == 4000000000

        assert await client.write_by_handle(h_f64, struct.pack("<d", -273.15)) == 0
        result, data = await client.read_by_handle(h_f64, 8)
        assert abs(struct.unpack("<d", data)[0] + 273.15) < 1e-9
        writer.close()
    finally:
        await stop_server(server)


@pytest.mark.asyncio
async def test_string_roundtrip_ams_format():
    server = await start_server(AdsServer())
    try:
        reader, writer = await asyncio.open_connection(HOST, PORT)
        client = MiniAmsClient(reader, writer)
        handle = await client.open_handle("recipe_name")

        assert await client.write_by_handle(handle, ams_string("Batch-A")) == 0
        result, data = await client.read_by_handle(handle, 64)
        assert result == 0
        name_len = data[0] | data[1] << 8 | data[2] << 16
        assert data[3:3 + name_len].decode("utf-8") == "Batch-A"
        writer.close()
    finally:
        await stop_server(server)


@pytest.mark.asyncio
async def test_direct_offset_fallback_read():
    """句柄未知的 VALBYHND 直读：offset 按符号创建序号解析。"""
    server = await start_server(AdsServer())
    try:
        await server.sync_point_value("dev-ads", "counter", 777)
        reader, writer = await asyncio.open_connection(HOST, PORT)
        client = MiniAmsClient(reader, writer)
        resp = await client.request(CMD_READ, struct.pack("<III", IGRP_VALBYHND, 1, 4))
        result = struct.unpack("<I", resp[0:4])[0]
        assert result == 0
        assert struct.unpack("<I", resp[4:8])[0] == 777  # 创建序号 1 = counter
        writer.close()
    finally:
        await stop_server(server)


@pytest.mark.asyncio
async def test_wrong_target_port_gets_error():
    """目标 AMS 端口不匹配（客户端连错了 PLC runtime）→ 回符号不存在错误。"""
    server = await start_server(AdsServer())
    try:
        reader, writer = await asyncio.open_connection(HOST, PORT)
        client = MiniAmsClient(reader, writer)
        resp = await client.request(CMD_READ_STATE, target_port=999)
        assert struct.unpack("<I", resp[0:4])[0] == ADS_ERR_NOTSYMBOL
        writer.close()
    finally:
        await stop_server(server)
