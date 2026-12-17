"""S7 块传输 E2E：真实 python-snap7 客户端（>= 3.8 纯 Python 实现）对仿真服务器的
get_block_info / db_get / upload / full_upload / download 全链路验证。

契约（python-snap7 s7protocol.py 逐字节对齐）：
  get_block_info  USERDATA Group3/Sub3 → 78 字节 TResDataBlockInfo
  upload          0x1D → 0x1E*(分片，首片含 36 字节紧凑块头并剥离) → 0x1F
  full_upload     同 upload，但保留 36 字节块头
  download        0x1A ACK → 服务器主动 0x1B 拉片 → 客户端分片 ACK → 0x1C
"""

import asyncio

import pytest

from protoforge.models.device import DeviceConfig, PointConfig
from protoforge.protocols.s7.server import S7Server

snap7 = pytest.importorskip("snap7")
from snap7.client import Client  # noqa: E402
from snap7.type import Block  # noqa: E402

HOST = "127.0.0.1"


async def start_server():
    from tests.wire_golden_harness import free_tcp_port, is_port_serving

    server = S7Server()
    port = free_tcp_port()
    await server.start({"host": HOST, "port": port, "rack": 0, "slot": 1})
    for _ in range(50):
        if is_port_serving(port):
            break
        await asyncio.sleep(0.2)
    else:
        raise TimeoutError(f"S7 server did not start on {port}")
    await server.create_device(DeviceConfig(
        id="dev-s7",
        name="S7 Block Transfer",
        protocol="s7",
        points=[
            PointConfig(name="temperature", address="DB1.DBD0", data_type="float32"),
        ],
    ))
    return server, port


async def connect_client(port: int) -> Client:
    # snap7 签名: connect(address, rack, slot, tcp_port=102)
    client = Client()
    await asyncio.to_thread(client.connect, HOST, 0, 1, port)
    return client


@pytest.mark.asyncio
async def test_get_block_info_and_db_get():
    server, port = await start_server()
    try:
        client = await connect_client(port)
        try:
            info = await asyncio.to_thread(client.get_block_info, Block.DB, 1)
            assert info.BlkNumber == 1
            assert info.MC7Size == 1024

            db = await asyncio.to_thread(client.db_get, 1)
            assert len(db) == 1024

            # 未预置的 DB 也应可查询（信息层 setdefault + 读扩展）
            db2 = await asyncio.to_thread(client.db_get, 2)
            assert len(db2) == 1024
        finally:
            await asyncio.to_thread(client.disconnect)
    finally:
        await asyncio.wait_for(server.stop(), timeout=10)


@pytest.mark.asyncio
async def test_upload_and_full_upload_roundtrip():
    server, port = await start_server()
    try:
        client = await connect_client(port)
        try:
            pattern = bytes(range(64))
            await asyncio.to_thread(client.db_write, 1, 0, pattern)

            body = await asyncio.to_thread(client.upload, 1)
            assert len(body) == 1024
            assert bytes(body[:64]) == pattern

            full, full_size = await asyncio.to_thread(client.full_upload, Block.DB, 1)
            assert full_size == 36 + 1024
            # 完整块 = 36 字节紧凑块头 + 1024 字节数据
            assert len(full) == 36 + 1024
            assert full[2] == 1 and full[4] == 5
            assert full[6:8] == (1).to_bytes(2, "big")
            assert full[34:36] == (1024).to_bytes(2, "big")
            assert bytes(full[36:100]) == pattern
        finally:
            await asyncio.to_thread(client.disconnect)
    finally:
        await asyncio.wait_for(server.stop(), timeout=10)


@pytest.mark.asyncio
async def test_download_replaces_db_content():
    server, port = await start_server()
    try:
        client = await connect_client(port)
        try:
            payload = bytes((i * 7 + 3) % 256 for i in range(1024))
            await asyncio.to_thread(client.download, bytearray(payload), 1)

            got = await asyncio.to_thread(client.db_read, 1, 0, 1024)
            assert bytes(got) == payload

            # download 后 upload 读回同样的内容
            body = await asyncio.to_thread(client.upload, 1)
            assert bytes(body) == payload
        finally:
            await asyncio.to_thread(client.disconnect)
    finally:
        await asyncio.wait_for(server.stop(), timeout=10)


@pytest.mark.asyncio
async def test_download_without_blocknum_argument():
    """block_num=-1 时客户端从块头 data[6:8] 提取块号；构造载荷使其解析为 DB1，
    服务器的 0x1B 轮询地址必须与之一致。"""
    server, port = await start_server()
    try:
        client = await connect_client(port)
        try:
            payload = bytearray(b"\x50\x46\x00\x01\x00\x00\x00\x01")  # data[6:8] = 0x0001 → DB1
            payload += bytes((i * 13 + 5) % 256 for i in range(248))
            await asyncio.to_thread(client.download, payload)  # block_num 默认 -1

            got = await asyncio.to_thread(client.db_read, 1, 0, len(payload))
            assert bytes(got) == bytes(payload)
        finally:
            await asyncio.to_thread(client.disconnect)
    finally:
        await asyncio.wait_for(server.stop(), timeout=10)


@pytest.mark.asyncio
async def test_download_full_block_strips_compact_header():
    """full_upload 的完整块（含 36 字节头）直接 download 回去，DB 应只存块体。"""
    server, port = await start_server()
    try:
        client = await connect_client(port)
        try:
            payload = b"XYZ" * 512  # 1536 字节，跨多个分片
            await asyncio.to_thread(client.db_write, 1, 0, payload[:1024])

            full, _full_size = await asyncio.to_thread(client.full_upload, Block.DB, 1)
            assert len(full) == 36 + 1024

            await asyncio.to_thread(client.download, bytearray(full))  # block_num 从块头 [6:8] 提取

            got = await asyncio.to_thread(client.db_read, 1, 0, 1024)
            assert bytes(got) == bytes(full[36:])  # 头被剥离，DB 存块体
        finally:
            await asyncio.to_thread(client.disconnect)
    finally:
        await asyncio.wait_for(server.stop(), timeout=10)


@pytest.mark.asyncio
async def test_small_block_download_extends_db():
    server, port = await start_server()
    try:
        client = await connect_client(port)
        try:
            payload = b"\x01\x02\x03\x04\x05"
            await asyncio.to_thread(client.download, bytearray(payload), 1)

            got = await asyncio.to_thread(client.db_read, 1, 0, 5)
            assert bytes(got) == payload

            body = await asyncio.to_thread(client.upload, 1)
            assert bytes(body) == payload
        finally:
            await asyncio.to_thread(client.disconnect)
    finally:
        await asyncio.wait_for(server.stop(), timeout=10)
