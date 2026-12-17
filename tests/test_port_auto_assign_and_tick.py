"""port=0 自动分配 + tick_interval 热更新 + resolved-addresses 端点回归测试。

- port=0（CI 并行测试场景）：OS 分配空闲端口，config 回填实际端口（Gitee 引流需求）。
- tick_interval：引擎 set_tick_interval 热更新 + API PUT /system/settings 生效。
- resolved-addresses：Modbus 双记法（4x0 / 40001）+ OPC-UA NodeId 推断。
"""

import pytest
from httpx import AsyncClient


# ---------------------------------------------------------------------------
# port=0 自动分配（引擎级）
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_protocol_port_zero_auto_assigned(engine):
    config = {"host": "127.0.0.1", "port": 0}
    await engine.start_protocol("modbus_tcp", config)
    try:
        assert isinstance(config["port"], int)
        assert 1 <= config["port"] <= 65535
        assert config.get("_port_changed") is True
        assert config.get("_original_port") == 0
        server = engine._protocol_servers.get("modbus_tcp")
        assert server is not None
        assert server.actual_port == config["port"]
    finally:
        await engine.stop_protocol("modbus_tcp")


@pytest.mark.asyncio
async def test_protocol_port_invalid_still_rejected(engine):
    with pytest.raises(ValueError):
        await engine.start_protocol("modbus_tcp", {"host": "127.0.0.1", "port": 70000})


@pytest.mark.asyncio
async def test_start_all_reports_auto_assigned_port(client: AsyncClient):
    """start 协议（port=0）→ 响应 port_changed 且 message 为 OS 分配文案。"""
    resp = await client.post("/api/v1/protocols/modbus_tcp/start", json={"host": "127.0.0.1", "port": 0})
    assert resp.status_code == 200
    data = resp.json()
    assert data.get("port_changed") is True
    assert data.get("original_port") == 0
    assert 1 <= data.get("actual_port", 0) <= 65535
    assert "auto-assigned" in data.get("message", "")
    # 清理：停掉协议
    await client.post("/api/v1/protocols/modbus_tcp/stop")


# ---------------------------------------------------------------------------
# tick_interval 热更新
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_engine_set_tick_interval_hot_update(engine):
    assert engine._tick_interval == 1.0
    old_task = engine._tick_task
    await engine.set_tick_interval(0.05)
    assert engine._tick_interval == 0.05
    assert engine._tick_task is not None
    assert engine._tick_task is not old_task  # 循环已重建，新周期立即生效
    with pytest.raises(ValueError):
        await engine.set_tick_interval(0)
    with pytest.raises(ValueError):
        await engine.set_tick_interval(-1)


@pytest.mark.asyncio
async def test_settings_tick_interval_api_hot_applies(client: AsyncClient):
    # 先写一个与默认不同的值（重复运行时 .env 可能已持久化旧值，以两次写入保证发生实际变更）
    resp = await client.put("/api/v1/settings", json={"tick_interval": 0.3})
    assert resp.status_code == 200
    resp = await client.put("/api/v1/settings", json={"tick_interval": 0.2})
    assert resp.status_code == 200
    data = resp.json()
    assert data["current"]["tick_interval"] == 0.2
    assert data["changed"].get("tick_interval", {}).get("new") == 0.2

    # 非法值 422
    resp = await client.put("/api/v1/settings", json={"tick_interval": 0})
    assert resp.status_code == 422
    # 还原默认，避免 .env 残留影响后续测试
    await client.put("/api/v1/settings", json={"tick_interval": 1.0})


# ---------------------------------------------------------------------------
# resolved-addresses（客户端实际访问地址）
# ---------------------------------------------------------------------------

def _device(device_id: str) -> dict:
    return {
        "id": device_id, "name": f"ResAddr {device_id}", "protocol": "modbus_tcp",
        "points": [
            {"name": "temperature", "address": "0", "data_type": "float32",
             "generator_type": "fixed", "fixed_value": 26.0, "access": "rw"},
            {"name": "alarm", "address": "0x10", "data_type": "bool",
             "generator_type": "fixed", "fixed_value": False, "access": "rw"},
            {"name": "pressure", "address": "IR5", "data_type": "float32",
             "generator_type": "fixed", "fixed_value": 1.0, "access": "r"},
        ],
    }


@pytest.mark.asyncio
async def test_resolved_addresses_modbus(client: AsyncClient):
    resp = await client.post("/api/v1/devices", json=_device("res-addr-mb"))
    assert resp.status_code in (200, 201), resp.text

    resp = await client.get("/api/v1/devices/res-addr-mb/resolved-addresses")
    assert resp.status_code == 200
    data = resp.json()
    assert data["protocol"] == "modbus_tcp"
    pts = {p["name"]: p for p in data["points"]}

    # 裸数字 float32 → 保持寄存器，占 2 个寄存器
    assert pts["temperature"]["register"] == "4x0"
    assert pts["temperature"]["register_one_based"] == "40001"
    assert pts["temperature"]["register_span"] == "4x0~4x1"
    assert pts["temperature"]["register_one_based_span"] == "40001~40002"
    assert "40001" in pts["temperature"]["display"]

    # 0x 记法 → 线圈区
    assert pts["alarm"]["register"] == "0x10"
    assert pts["alarm"]["register_one_based"] == "00011"

    # IR 前缀 → 输入寄存器
    assert pts["pressure"]["register"] == "3x5"
    assert pts["pressure"]["register_one_based"] == "30006"


@pytest.mark.asyncio
async def test_resolved_addresses_404(client: AsyncClient):
    resp = await client.get("/api/v1/devices/no-such-device/resolved-addresses")
    assert resp.status_code == 404
