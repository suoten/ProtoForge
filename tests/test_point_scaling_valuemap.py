"""点表线性缩放（raw×k+b）+ 位枚举 Value Map 测试（v1.19）。

网关语义：工程值 = raw × scale_factor + scale_offset。
- 模拟侧 behavior/engine 存工程值，落寄存器前反变换为 wire raw
  （raw = (eng - offset) / factor），外部客户端按 eng=raw×k+b 还原工程量
- 外部客户端写入 wire raw，engine/UI/历史展示工程值
- bool 点位与默认 k=1/b=0 不参与变换（线圈语义不受工程量缩放污染）

Value Map：整数字面量键 → 显示标签；按标签写入自动反解为数值，
读值时命中键附带 PointValue.label。
"""

import asyncio
import csv as _csv
import io as _io
import json
import struct

import pytest
from httpx import AsyncClient
from pymodbus.client import AsyncModbusTcpClient

from protoforge.engine.engine import SimulationEngine
from protoforge.models.device import DeviceConfig, PointConfig
from protoforge.protocols.modbus.server import ModbusTcpServer


def _pt(name, address, dt="float32", value=26.0, **kw) -> PointConfig:
    return PointConfig(name=name, address=address, data_type=dt, access="rw",
                       generator_type="fixed", fixed_value=value, **kw)


async def _make_engine(points: list[PointConfig]):
    eng = SimulationEngine()
    eng.register_protocol(ModbusTcpServer())
    await eng.start()
    cfg = {"host": "127.0.0.1", "port": 0}
    await eng.start_protocol("modbus_tcp", cfg)
    port = cfg["port"]
    dev_id = "scale-dev"
    await eng.create_device(DeviceConfig(
        id=dev_id, name="Scale Demo", protocol="modbus_tcp", points=points,
    ))
    await eng.start_device(dev_id)
    await asyncio.sleep(0.3)
    return eng, dev_id, port


async def _close_client(client: AsyncModbusTcpClient) -> None:
    closed = client.close()
    if asyncio.iscoroutine(closed):
        await closed


# ---------------------------------------------------------------------------
#  线性缩放：wire raw ↔ 工程值
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_scale_roundtrip_external_client():
    """固定 26.0℃（k=0.1, b=-40）→ 线上 raw=(26+40)/0.1=660；引擎读回工程值 26.0。"""
    eng, dev_id, port = await _make_engine([
        _pt("temperature", "0", scale_factor=0.1, scale_offset=-40),
        _pt("humidity", "2", value=58.0),  # 未配置缩放的点位不受影响
    ])
    client = AsyncModbusTcpClient("127.0.0.1", port=port)
    try:
        assert await client.connect()
        rr = await client.read_holding_registers(address=0, count=2)
        assert not rr.isError(), rr
        raw = struct.unpack(">f", struct.pack(">HH", *rr.registers))[0]
        assert abs(raw - 660.0) < 0.5, raw

        rr2 = await client.read_holding_registers(address=2, count=2)
        raw2 = struct.unpack(">f", struct.pack(">HH", *rr2.registers))[0]
        assert abs(raw2 - 58.0) < 0.01, raw2

        pts = await eng.read_device_points(dev_id)
        vals = {p.name: p.value for p in pts}
        assert abs(vals["temperature"] - 26.0) < 0.01, vals
        assert abs(vals["humidity"] - 58.0) < 0.01, vals
    finally:
        await _close_client(client)
        await eng.stop()


@pytest.mark.asyncio
async def test_external_raw_write_shows_engineering_value():
    """外部主站 FC16 写 raw=1000 → 引擎/UI 读到工程值 1000×0.1-40=60.0。"""
    eng, dev_id, port = await _make_engine([
        _pt("setpoint", "0", value=0.0, scale_factor=0.1, scale_offset=-40),
    ])
    client = AsyncModbusTcpClient("127.0.0.1", port=port)
    try:
        assert await client.connect()
        regs = list(struct.unpack(">HH", struct.pack(">f", 1000.0)))
        wr = await client.write_registers(address=0, values=regs)
        assert not wr.isError(), wr
        await asyncio.sleep(0.3)  # 等 _notify_external_write 回调落地

        pts = await eng.read_device_points(dev_id)
        vals = {p.name: p.value for p in pts}
        assert abs(vals["setpoint"] - 60.0) < 0.01, vals

        # DeviceInstance 内部状态（写冻结基线）必须是工程值——
        # 若回调收到的是 raw 1000，这里会显示 1000.0
        inst = eng._devices[dev_id]
        memory = {p.name: p.value for p in inst.read_all_points()}
        assert abs(memory["setpoint"] - 60.0) < 0.01, memory
    finally:
        await _close_client(client)
        await eng.stop()


@pytest.mark.asyncio
async def test_bool_point_scale_skipped():
    """bool 点位即便配置了缩放也保持线圈 0/1 语义。"""
    eng, dev_id, port = await _make_engine([
        _pt("door", "0", dt="bool", value=True, scale_factor=10.0, scale_offset=5),
    ])
    client = AsyncModbusTcpClient("127.0.0.1", port=port)
    try:
        assert await client.connect()
        rr = await client.read_coils(address=0, count=1)
        assert not rr.isError(), rr
        assert rr.bits[0] is True, rr.bits
        pts = await eng.read_device_points(dev_id)
        vals = {p.name: p.value for p in pts}
        assert vals["door"] is True, vals  # 而非 15.0
    finally:
        await _close_client(client)
        await eng.stop()


# ---------------------------------------------------------------------------
#  位枚举 Value Map
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_value_map_label_roundtrip():
    """按标签写入反解为数值；读值命中键附带 label；外部写数值同样出标签。"""
    eng, dev_id, port = await _make_engine([
        _pt("run_mode", "0", dt="uint16", value=0,
            value_map={"0": "停机", "1": "运行", "0x2": "故障"}),
    ])
    client = AsyncModbusTcpClient("127.0.0.1", port=port)
    try:
        assert await client.connect()
        # 按标签写入 → 寄存器落数值
        assert await eng.write_device_point(dev_id, "run_mode", "运行") is True
        rr = await client.read_holding_registers(address=0, count=1)
        assert rr.registers[0] == 1, rr.registers

        # 键字面量（含进制前缀）也可直接写入
        assert await eng.write_device_point(dev_id, "run_mode", "0x2") is True
        rr = await client.read_holding_registers(address=0, count=1)
        assert rr.registers[0] == 2, rr.registers

        pts = await eng.read_device_points(dev_id)
        pv = next(p for p in pts if p.name == "run_mode")
        assert pv.value == 2 and pv.label == "故障", (pv.value, pv.label)

        # 外部主站写数值 → 引擎读值同样附标签
        wr = await client.write_register(address=0, value=1)
        assert not wr.isError(), wr
        await asyncio.sleep(0.3)
        pts = await eng.read_device_points(dev_id)
        pv = next(p for p in pts if p.name == "run_mode")
        assert pv.value == 1 and pv.label == "运行", (pv.value, pv.label)
    finally:
        await _close_client(client)
        await eng.stop()


# ---------------------------------------------------------------------------
#  配置校验
# ---------------------------------------------------------------------------


def test_scaling_validation():
    with pytest.raises(ValueError):
        PointConfig(name="p", address="0", scale_factor=0)
    with pytest.raises(ValueError):
        PointConfig(name="p", address="0", value_map={"abc": "标签"})
    # 合法：进制字面量与前导零键
    pt = PointConfig(name="p", address="0",
                     value_map={"0b01": "慢速", "01": "预备", "2": "运行"})
    assert pt.value_map["0b01"] == "慢速"
    assert pt.scale_factor == 1.0  # 默认不缩放


# ---------------------------------------------------------------------------
#  CSV 导入导出（含 v1.19 新列 + 导出配置列修复回归）
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_csv_scale_valuemap_roundtrip(client: AsyncClient):
    """导出携带 scale/value_map；删库后导入可完整还原（并验证配置列不再为空）。"""
    device = {
        "id": "csv-scale-1",
        "name": "CSV Scale",
        "protocol": "modbus_tcp",
        "points": [
            {"name": "temp", "address": "0", "data_type": "float32",
             "generator_type": "fixed", "fixed_value": 26.0,
             "scale_factor": 0.1, "scale_offset": -40},
            {"name": "mode", "address": "2", "data_type": "uint16",
             "generator_type": "fixed", "fixed_value": 1,
             "value_map": {"0": "停机", "1": "运行"}},
        ],
    }
    resp = await client.post("/api/v1/devices", json=device)
    assert resp.status_code in (200, 201), resp.text

    resp = await client.get("/api/v1/devices/export-csv")
    assert resp.status_code == 200, resp.text
    csv_text = resp.text
    rows = list(_csv.DictReader(_io.StringIO(csv_text)))
    temp = next(r for r in rows if r["point_name"] == "temp")
    # 配置列（v1.18 引入但此前恒为空的 address/data_type）
    assert temp["address"] == "0" and temp["data_type"] == "float32"
    assert float(temp["scale_factor"]) == pytest.approx(0.1)
    assert float(temp["scale_offset"]) == pytest.approx(-40)
    mode = next(r for r in rows if r["point_name"] == "mode")
    assert json.loads(mode["value_map"]) == {"0": "停机", "1": "运行"}

    resp = await client.delete("/api/v1/devices/csv-scale-1")
    assert resp.status_code in (200, 204), resp.text

    resp = await client.post("/api/v1/devices/import-csv",
                             json={"csv_text": csv_text, "auto_start": False})
    assert resp.status_code == 200, resp.text

    resp = await client.get("/api/v1/devices/csv-scale-1")
    assert resp.status_code == 200, resp.text
    pts = {p["name"]: p for p in resp.json()["points"]}
    assert float(pts["temp"]["scale_factor"]) == pytest.approx(0.1)
    assert float(pts["temp"]["scale_offset"]) == pytest.approx(-40)
    assert pts["mode"]["value_map"] == {"0": "停机", "1": "运行"}
