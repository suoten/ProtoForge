"""Modbus DTU 反向外呼模式测试（mode=dtu_client）。

DTU 场景：4G DTU 免公网 IP 主动外呼透传云/主站平台。
ProtoForge 作为 TCP 客户端连接平台 → 发注册包 → RTU 帧透传（平台请求→从站应答）→
心跳保活 → 断线自动重连。

平台侧用 asyncio.start_server 模拟透传云，逐项断言：
注册包字节、RTU 请求-应答闭环（float32 读值）、心跳节奏、重连后再次注册。
"""

import asyncio
import struct

import pytest

from protoforge.models.device import DeviceConfig, PointConfig
from protoforge.protocols.modbus._common import crc16_modbus
from protoforge.protocols.modbus.rtu_server import ModbusRtuServer


def _point(name: str, address: str, dt: str = "float32", value: float = 26.0) -> PointConfig:
    return PointConfig(name=name, address=address, data_type=dt, access="rw",
                       generator_type="fixed", fixed_value=value)


class FakePlatform:
    """模拟透传云：接受 DTU 外呼连接，记录收到的字节，可主动下发 RTU 请求。"""

    def __init__(self):
        self.connections: list[dict] = []  # {"reader", "writer", "rx": bytes}
        self.server = None

    async def start(self, host="127.0.0.1", port=0):
        self.server = await asyncio.start_server(self._handle, host, port)
        return self.server.sockets[0].getsockname()[1]

    async def _handle(self, reader, writer):
        entry = {"reader": reader, "writer": writer, "rx": bytearray()}
        self.connections.append(entry)
        try:
            while True:
                chunk = await reader.read(4096)
                if not chunk:
                    break
                entry["rx"].extend(chunk)
        except (ConnectionResetError, asyncio.CancelledError, BrokenPipeError):
            pass

    async def wait_for_rx(self, index: int, min_len: int, timeout: float = 5.0) -> bytes:
        deadline = asyncio.get_event_loop().time() + timeout
        while asyncio.get_event_loop().time() < deadline:
            if len(self.connections) <= index:
                await asyncio.sleep(0.02)
                continue
            rx = bytes(self.connections[index]["rx"])
            if len(rx) >= min_len:
                return rx
            await asyncio.sleep(0.02)
        if len(self.connections) <= index:
            return b""

    async def send_rtu_request(self, index: int, slave: int, fc: int, data: bytes) -> None:
        frame = bytes([slave, fc]) + data
        frame += struct.pack("<H", crc16_modbus(frame))
        self.connections[index]["writer"].write(frame)
        await self.connections[index]["writer"].drain()

    async def close_connection(self, index: int) -> None:
        w = self.connections[index]["writer"]
        w.close()
        try:
            await w.wait_closed()
        except Exception:
            pass

    async def stop(self):
        if self.server:
            self.server.close()
            await self.server.wait_closed()


async def _make_server_with_device(platform_port: int, **dtu_cfg) -> ModbusRtuServer:
    server = ModbusRtuServer()
    config = {"mode": "dtu_client", "server_host": "127.0.0.1",
              "server_port": platform_port, "reconnect_interval": 1, **dtu_cfg}
    await server.start(config)
    await server.create_device(DeviceConfig(
        id="dtu-dev", name="DTU Demo", protocol="modbus_rtu",
        protocol_config={"slave_id": 1},
        points=[_point("temperature", "0"), _point("humidity", "2", value=58.0)],
    ))
    return server


@pytest.mark.asyncio
async def test_dtu_registration_and_rtu_roundtrip():
    """注册包按配置字节送达；平台 FC03 读请求得到带 CRC 的正确 RTU 应答。"""
    platform = FakePlatform()
    port = await platform.start()
    server = await _make_server_with_device(
        port, registration_packet="3C3C30313032333E3E", heartbeat_interval=0)
    try:
        reg = await platform.wait_for_rx(0, 9)
        assert reg == bytes.fromhex("3C3C30313032333E3E"), reg.hex()

        # 平台（主站）读 slave1 HR0-1（float32 温度 26.0）
        await platform.send_rtu_request(0, 1, 0x03, struct.pack(">HH", 0, 2))
        rx = await platform.wait_for_rx(0, 9 + 7, timeout=5)
        resp = rx[9:]
        assert len(resp) >= 7, resp.hex()
        assert resp[0] == 1 and resp[1] == 0x03 and resp[2] == 4
        recv_crc = struct.unpack("<H", resp[-2:])[0]
        assert crc16_modbus(resp[:-2]) == recv_crc
        regs = struct.unpack(">HH", resp[3:7])
        val = struct.unpack(">f", struct.pack(">HH", *regs))[0]
        assert abs(val - 26.0) < 0.01, val
    finally:
        await server.stop()
        await platform.stop()


@pytest.mark.asyncio
async def test_dtu_heartbeat_periodic():
    """心跳按间隔周期发送，间隔可配置。"""
    platform = FakePlatform()
    port = await platform.start()
    server = await _make_server_with_device(
        port, registration_packet="3C3C3E3E", heartbeat_interval=1,
        heartbeat_packet="AABB")
    try:
        # 等待 ≥3 次心跳（注册包 4 字节 + 心跳 2 字节/次）
        rx = await platform.wait_for_rx(0, 4 + 3 * 2, timeout=6)
        body = rx[4:]
        assert len(body) >= 6
        for i in range(0, 6, 2):
            assert body[i:i + 2] == b"\xaa\xbb", body.hex()
    finally:
        await server.stop()
        await platform.stop()


@pytest.mark.asyncio
async def test_dtu_ascii_registration():
    """ascii 格式注册包支持 \\r\\n 转义。"""
    platform = FakePlatform()
    port = await platform.start()
    server = await _make_server_with_device(
        port, registration_packet="REG-001\\r\\n", registration_format="ascii",
        heartbeat_interval=0)
    try:
        reg = await platform.wait_for_rx(0, 9)
        assert reg == b"REG-001\r\n", reg
    finally:
        await server.stop()
        await platform.stop()


@pytest.mark.asyncio
async def test_dtu_reconnect_and_reregister():
    """平台断开连接后 DTU 自动重连并重新发送注册包。"""
    platform = FakePlatform()
    port = await platform.start()
    server = await _make_server_with_device(port, registration_packet="3C3C3E3E")
    try:
        reg1 = await platform.wait_for_rx(0, 4)
        assert reg1 == bytes.fromhex("3C3C3E3E")
        await platform.close_connection(0)
        # 断线重连（reconnect_interval=1）后第二条连接再次注册
        deadline = asyncio.get_event_loop().time() + 8
        while len(platform.connections) < 2 and asyncio.get_event_loop().time() < deadline:
            await asyncio.sleep(0.05)
        assert len(platform.connections) >= 2
        reg2 = await platform.wait_for_rx(1, 4, timeout=8)
        assert reg2[:4] == bytes.fromhex("3C3C3E3E"), reg2.hex()
    finally:
        await server.stop()
        await platform.stop()


@pytest.mark.asyncio
async def test_dtu_write_from_platform():
    """平台（主站）FC06 写寄存器 → 本地从站存储生效（写读回闭环）。"""
    platform = FakePlatform()
    port = await platform.start()
    server = await _make_server_with_device(port, heartbeat_interval=0)
    try:
        await platform.wait_for_rx(0, 1)
        # FC06 写 HR10=1234（无注册包配置，rx 从首个应答帧起，FC06 应答 8 字节）
        await platform.send_rtu_request(0, 1, 0x06, struct.pack(">HH", 10, 1234))
        rx = await platform.wait_for_rx(0, 8, timeout=5)
        resp = rx[0:8]
        assert resp[0] == 1 and resp[1] == 0x06
        assert struct.unpack(">H", resp[2:4])[0] == 10
        assert struct.unpack(">H", resp[4:6])[0] == 1234
        # FC03 回读 HR10
        await platform.send_rtu_request(0, 1, 0x03, struct.pack(">HH", 10, 1))
        rx = await platform.wait_for_rx(0, 8 + 7, timeout=5)
        resp2 = rx[8:15]
        assert resp2[1] == 0x03 and resp2[2] == 2
        assert struct.unpack(">H", resp2[3:5])[0] == 1234
    finally:
        await server.stop()
        await platform.stop()


def test_dtu_config_validation():
    """缺 server_host / 非法 hex 注册包 / 非法间隔 → 明确 ValueError。"""
    server = ModbusRtuServer()
    with pytest.raises(ValueError, match="server_host"):
        asyncio.run(server.start({"mode": "dtu_client", "server_port": 9000}))
    with pytest.raises(ValueError, match="valid hex"):
        asyncio.run(server.start({"mode": "dtu_client", "server_host": "127.0.0.1",
                                  "server_port": 9000, "registration_packet": "XYZ"}))
    with pytest.raises(ValueError, match="server_port"):
        asyncio.run(server.start({"mode": "dtu_client", "server_host": "127.0.0.1",
                                  "server_port": 70000}))
    with pytest.raises(ValueError, match="reconnect_interval"):
        asyncio.run(server.start({"mode": "dtu_client", "server_host": "127.0.0.1",
                                  "server_port": 9000, "reconnect_interval": 0.2}))
