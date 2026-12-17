"""官方 FOCAS1/Ethernet 原生协议帧级测试（Issue: 硬件网关采集不到数据）。

模拟真实 fwlib32 客户端的完整采集流程（帧格式逆向依据 pyfanuc，真机验证）：
  A0A0A0A0 握手（0101→0102）→ 数据请求（2101, 命令块 c1,c2,c3+5×i32）→
  数据应答（2102, 子块 = cmd 回显 + error + errdetail + dlen + data）。
覆盖: 连接/断开/prognum/actf/acts/坐标/statinfo/报警/未知命令错误/日期时间。
"""

import struct

import pytest

from protoforge.models.device import DeviceConfig, PointConfig
from protoforge.protocols.fanuc.server import FanucServer
from tests.wire_golden_harness import free_tcp_port

HOST = "127.0.0.1"
SYNC = b"\xa0\xa0\xa0\xa0"


def _encap(ftype: int, payload: bytes, fvers: int = 1) -> bytes:
    """pyfanuc._encap 同款封包。"""
    return SYNC + struct.pack(">HHH", fvers, ftype, len(payload)) + payload


def _var_request(subs: list[bytes]) -> bytes:
    """pyfanuc._encap(FTYPE_VAR_REQU, list) 同款：count + [len+2 前缀子块]。"""
    payload = struct.pack(">H", len(subs)) + b"".join(
        struct.pack(">H", len(t) + 2) + t for t in subs)
    return _encap(0x2101, payload)


def _sub(c1: int, c2: int, c3: int, *vals: int) -> bytes:
    """pyfanuc._req_rdsub 同款：c1,c2,c3 + 5×i32。"""
    v = list(vals) + [0] * (5 - len(vals))
    return struct.pack(">HHHiiiii", c1, c2, c3, *v)


def _decap(resp: bytes) -> dict:
    assert resp[:4] == SYNC, f"bad sync: {resp[:8].hex(' ')}"
    fvers, ftype, plen = struct.unpack(">HHH", resp[4:10])
    assert fvers == 1 and plen + 10 == len(resp), "bad frame length"
    return {"ftype": ftype, "payload": resp[10:10 + plen]}


def _var_subs(payload: bytes) -> list[dict]:
    """pyfanuc._decap + _req_rdsingle 的应答子块解析。"""
    count = struct.unpack(">H", payload[0:2])[0]
    out, pos = [], 2
    for _ in range(count):
        le = struct.unpack(">H", payload[pos:pos + 2])[0]
        sub = payload[pos + 2:pos + le]
        pos += le
        out.append({
            "cmd": sub[0:6],
            "error": struct.unpack(">h", sub[6:8])[0],
            "errdetail": struct.unpack(">h", sub[8:10])[0],
            "len": struct.unpack(">H", sub[12:14])[0],
            "data": sub[14:],
        })
    assert pos == len(payload), "payload length mismatch"
    return out


def _decode8(val: bytes) -> float:
    """pyfanuc._decode8 同款。"""
    return struct.unpack(">i", val[0:4])[0] / val[5] ** val[7]


async def start_server():
    server = FanucServer()
    port = free_tcp_port()
    await server.start({"host": HOST, "port": port})
    await asyncio.sleep(0.1)
    await server.create_device(DeviceConfig(
        id="dev-focas",
        name="FANUC Native",
        protocol="fanuc",
        points=[
            PointConfig(name="feed_rate", address="actf", data_type="float32"),
            PointConfig(name="spindle_speed", address="acts", data_type="float32"),
        ],
        protocol_config={"meter_address": "1", "port": port},
    ))
    await server.sync_point_value("dev-focas", "feed_rate", 500.0)
    await server.sync_point_value("dev-focas", "spindle_speed", 3000.0)
    return server, port


async def teardown(server, writer=None):
    if writer is not None:
        writer.close()
        try:
            await asyncio.wait_for(writer.wait_closed(), timeout=3)
        except (asyncio.TimeoutError, ConnectionError):
            pass
    await asyncio.wait_for(server.stop(), timeout=10)


async def _connect_and_get_writer(port):
    """真实客户端连接流程：TCP + 握手（0101→0102）。返回 (reader, writer)。"""
    reader, writer = await asyncio.open_connection(HOST, port)
    writer.write(_encap(0x0101, b"\x00\x02"))
    await writer.drain()
    resp = await asyncio.wait_for(reader.read(1500), timeout=5)
    d = _decap(resp)
    assert d["ftype"] == 0x0102, f"connect response ftype wrong: {d['ftype']:#x}"
    return reader, writer


@pytest.mark.asyncio
async def test_native_connect_and_disconnect():
    """握手 0101→0102；断开 0201→0202。"""
    server, port = await start_server()
    reader = writer = None
    try:
        reader, writer = await _connect_and_get_writer(port)
        writer.write(_encap(0x0201, b""))
        await writer.drain()
        resp = await asyncio.wait_for(reader.read(1500), timeout=5)
        assert _decap(resp)["ftype"] == 0x0202
    finally:
        await teardown(server, writer)


@pytest.mark.asyncio
async def test_native_read_prognum():
    """cnc_rdprgnum (1,1,0x1c): data 8B = run i32 + main i32。"""
    server, port = await start_server()
    reader = writer = None
    try:
        reader, writer = await _connect_and_get_writer(port)
        writer.write(_var_request([_sub(1, 1, 0x1C)]))
        await writer.drain()
        resp = await asyncio.wait_for(reader.read(1500), timeout=5)
        d = _decap(resp)
        assert d["ftype"] == 0x2102
        subs = _var_subs(d["payload"])
        assert len(subs) == 1 and subs[0]["error"] == 0
        assert subs[0]["len"] == 8
        run, main = struct.unpack(">ii", subs[0]["data"])
        assert run == 1 and main == 1  # 默认程序 O0001 → 1
    finally:
        await teardown(server, writer)


@pytest.mark.asyncio
async def test_native_read_actf_and_acts():
    """cnc_actf(0x24)/cnc_acts(0x25): data 8B FOCAS 编码，值与仿真一致。"""
    server, port = await start_server()
    reader = writer = None
    try:
        reader, writer = await _connect_and_get_writer(port)
        writer.write(_var_request([
            _sub(1, 1, 0x24),
            _sub(1, 1, 0x25),
        ]))
        await writer.drain()
        resp = await asyncio.wait_for(reader.read(1500), timeout=5)
        subs = _var_subs(_decap(resp)["payload"])
        assert len(subs) == 2
        assert all(s["error"] == 0 and s["len"] == 8 for s in subs)
        assert _decode8(subs[0]["data"]) == 500.0   # feed_rate
        assert _decode8(subs[1]["data"]) == 3000.0  # spindle_speed
    finally:
        await teardown(server, writer)


@pytest.mark.asyncio
async def test_native_read_position_abs():
    """cnc_rdposition (1,1,0x26, v1=4 ABS, v2=-1 全轴): data = 8B×轴数。"""
    server, port = await start_server()
    reader = writer = None
    try:
        reader, writer = await _connect_and_get_writer(port)
        writer.write(_var_request([_sub(1, 1, 0x26, 4, -1)]))
        await writer.drain()
        resp = await asyncio.wait_for(reader.read(1500), timeout=5)
        subs = _var_subs(_decap(resp)["payload"])
        assert subs[0]["error"] == 0
        assert subs[0]["len"] % 8 == 0 and subs[0]["len"] // 8 == 5  # 默认 5 轴
        # 默认绝对坐标全 0
        for pos in range(0, subs[0]["len"], 8):
            assert _decode8(subs[0]["data"][pos:pos + 8]) == 0.0
    finally:
        await teardown(server, writer)


@pytest.mark.asyncio
async def test_native_read_statinfo():
    """cnc_statinfo (1,1,0x19): data 14B = aut,run,motion,mstb,emergency,alarm,edit。"""
    server, port = await start_server()
    reader = writer = None
    try:
        reader, writer = await _connect_and_get_writer(port)
        writer.write(_var_request([_sub(1, 1, 0x19)]))
        await writer.drain()
        resp = await asyncio.wait_for(reader.read(1500), timeout=5)
        subs = _var_subs(_decap(resp)["payload"])
        assert subs[0]["error"] == 0 and subs[0]["len"] == 14
        aut, run, motion, mstb, emergency, alarm, edit = struct.unpack(
            ">HHHHHHH", subs[0]["data"])
        assert aut == 1 and run == 3 and alarm == 0 and edit == 0
    finally:
        await teardown(server, writer)


@pytest.mark.asyncio
async def test_native_read_alarm():
    """cnc_rdalarm 位域 (1,1,0x1a): data 4B u32 BE。"""
    server, port = await start_server()
    reader = writer = None
    try:
        reader, writer = await _connect_and_get_writer(port)
        await server.sync_point_value("dev-focas", "alarm", 5)
        writer.write(_var_request([_sub(1, 1, 0x1A)]))
        await writer.drain()
        resp = await asyncio.wait_for(reader.read(1500), timeout=5)
        subs = _var_subs(_decap(resp)["payload"])
        assert subs[0]["error"] == 0 and subs[0]["len"] == 4
        assert struct.unpack(">I", subs[0]["data"])[0] == 5
    finally:
        await teardown(server, writer)


@pytest.mark.asyncio
async def test_native_unknown_command_returns_ew_func():
    """未知命令码 → error=EW_FUNC(1)，dlen=0（客户端优雅降级）。"""
    server, port = await start_server()
    reader = writer = None
    try:
        reader, writer = await _connect_and_get_writer(port)
        writer.write(_var_request([_sub(1, 1, 0x7F)]))
        await writer.drain()
        resp = await asyncio.wait_for(reader.read(1500), timeout=5)
        subs = _var_subs(_decap(resp)["payload"])
        assert subs[0]["error"] == 1 and subs[0]["len"] == 0
    finally:
        await teardown(server, writer)


@pytest.mark.asyncio
async def test_native_legacy_fwlib32_poll_sequence():
    """完整采集轮询序列：握手 → 程序号+进给+主轴+坐标 一次多命令请求。"""
    server, port = await start_server()
    reader = writer = None
    try:
        reader, writer = await _connect_and_get_writer(port)
        writer.write(_var_request([
            _sub(1, 1, 0x1C),           # prognum
            _sub(1, 1, 0x24),           # actf
            _sub(1, 1, 0x25),           # acts
            _sub(1, 1, 0x26, 1, -1),    # machine position
        ]))
        await writer.drain()
        resp = await asyncio.wait_for(reader.read(1500), timeout=5)
        subs = _var_subs(_decap(resp)["payload"])
        assert len(subs) == 4 and all(s["error"] == 0 for s in subs)
        run, _ = struct.unpack(">ii", subs[0]["data"])
        assert run == 1
        assert _decode8(subs[1]["data"]) == 500.0
        assert _decode8(subs[2]["data"]) == 3000.0
        assert subs[3]["len"] == 40  # 5 轴 × 8B
    finally:
        await teardown(server, writer)


import asyncio  # noqa: E402  置底避免与 pyfanuc 同名导入混淆
