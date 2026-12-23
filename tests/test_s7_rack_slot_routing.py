"""S7 rack/slot 路由唯一性测试（社区反馈：多台 S7 设备默认同 rack/slot 会静默覆盖路由）."""

import pytest

from protoforge.models.device import DeviceConfig, PointConfig
from protoforge.protocols.s7.server import S7Server


def _device(device_id: str, rack: int | None = None, slot: int | None = None) -> DeviceConfig:
    proto_config = {}
    if rack is not None:
        proto_config["rack"] = rack
    if slot is not None:
        proto_config["slot"] = slot
    return DeviceConfig(
        id=device_id,
        name=f"PLC-{device_id}",
        protocol="s7",
        points=[PointConfig(name="value", address="DB1.DBW0", data_type="int16")],
        protocol_config=proto_config,
    )


@pytest.mark.asyncio
async def test_s7_duplicate_rack_slot_auto_assigns_next_slot():
    """同 rack/slot 的第二台设备自动顺延 slot，两台都可路由（修复静默覆盖）。"""
    server = S7Server()
    await server.create_device(_device("plc-a", rack=0, slot=1))
    await server.create_device(_device("plc-b", rack=0, slot=1))

    assert server._rack_slot_map[(0, 1)] == "plc-a"   # 先建者保住原地址
    assert server._rack_slot_map[(0, 2)] == "plc-b"   # 后建者自动顺延
    assert server._device_info["plc-b"]["rack"] == 0
    assert server._device_info["plc-b"]["slot"] == 2


@pytest.mark.asyncio
async def test_s7_default_rack_slot_collision_autofix():
    """不配 rack/slot（走默认 0/1）的多台设备同样自动顺延。"""
    server = S7Server()
    await server.create_device(_device("plc-1"))
    await server.create_device(_device("plc-2"))
    await server.create_device(_device("plc-3"))

    assert server._rack_slot_map[(0, 1)] == "plc-1"
    assert server._rack_slot_map[(0, 2)] == "plc-2"
    assert server._rack_slot_map[(0, 3)] == "plc-3"


@pytest.mark.asyncio
async def test_s7_unique_rack_slot_untouched():
    """显式配置唯一地址时不做任何改写。"""
    server = S7Server()
    await server.create_device(_device("plc-a", rack=1, slot=5))
    await server.create_device(_device("plc-b", rack=2, slot=6))

    assert server._rack_slot_map[(1, 5)] == "plc-a"
    assert server._rack_slot_map[(2, 6)] == "plc-b"
    assert server._device_info["plc-a"]["slot"] == 5
    assert server._device_info["plc-b"]["slot"] == 6


@pytest.mark.asyncio
async def test_s7_remove_device_frees_route():
    """移除设备后路由释放，地址可复用。"""
    server = S7Server()
    await server.create_device(_device("plc-a", rack=0, slot=1))
    await server.create_device(_device("plc-b", rack=0, slot=1))  # -> 0/2
    await server.remove_device("plc-a")

    assert (0, 1) not in server._rack_slot_map
    assert server._rack_slot_map[(0, 2)] == "plc-b"
    await server.create_device(_device("plc-c", rack=0, slot=1))
    assert server._rack_slot_map[(0, 1)] == "plc-c"
