import pytest

from protoforge.protocols.modbus.rtu_server import ModbusRtuServer


def test_modbus_rtu_config_schema():
    server = ModbusRtuServer()
    schema = server.get_config_schema()
    assert "properties" in schema
    assert "port" in schema["properties"]
    assert "baudrate" in schema["properties"]
    assert schema["properties"]["baudrate"]["default"] == 9600


def test_modbus_rtu_protocol_name():
    server = ModbusRtuServer()
    assert server.protocol_name == "modbus_rtu"
    assert server.protocol_display_name == "Modbus RTU"


def test_modbus_rtu_initial_status():
    server = ModbusRtuServer()
    from protoforge.protocols.base import ProtocolStatus
    assert server.status == ProtocolStatus.STOPPED


# ---------------------------------------------------------------------------
#  Word order (32-bit) — 社区案例：KEPServerEX 默认 CDAB 读 ABCD 值得到 -2.9E-013
# ---------------------------------------------------------------------------

def _float_point():
    from protoforge.models.device import PointConfig
    return PointConfig(name="flow", address="40001", data_type="float32")


def test_rtu_word_order_big_default_abcd():
    """默认 big：高字在前（ABCD，Modbus 标准）。"""
    import struct

    server = ModbusRtuServer()
    store = server._get_data_store(1)
    point = _float_point()

    server._write_point_to_store(point, 22.9583, store)
    packed = struct.pack(">f", 22.9583)
    hi, lo = struct.unpack(">HH", packed)
    assert store.holding_regs[0] == hi
    assert store.holding_regs[1] == lo
    assert server._read_register(point, 1) == pytest.approx(22.9583, rel=1e-6)


def test_rtu_word_order_little_cdab_roundtrip():
    """little：低字在前（CDAB），KEPServerEX 类客户端默认词序。"""
    import struct

    server = ModbusRtuServer()
    store = server._get_data_store(1)
    point = _float_point()

    server._write_point_to_store(point, 22.9583, store, word_order="little")
    packed = struct.pack(">f", 22.9583)
    hi, lo = struct.unpack(">HH", packed)
    assert store.holding_regs[0] == lo   # 低字在前
    assert store.holding_regs[1] == hi
    assert server._read_register(point, 1, word_order="little") == pytest.approx(22.9583, rel=1e-6)


def test_rtu_effective_word_order_point_overrides_device():
    from protoforge.models.device import DeviceConfig, PointConfig
    server = ModbusRtuServer()
    device = DeviceConfig(id="d1", name="D1", protocol="modbus_rtu",
                          protocol_config={"word_order": "little"})
    pt = _float_point()
    assert server._effective_word_order(pt, device) == "little"
    assert server._effective_word_order(pt, None) == "big"
    # 点级覆盖设备级
    pt_big = PointConfig(name="f2", address="40003", data_type="float32", word_order="big")
    assert server._effective_word_order(pt_big, device) == "big"


def test_rtu_int32_word_order_little_roundtrip():
    from protoforge.models.device import PointConfig
    server = ModbusRtuServer()
    store = server._get_data_store(1)
    point = PointConfig(name="energy", address="40001", data_type="int32")

    server._write_point_to_store(point, 305419896, store, word_order="little")  # 0x12345678
    assert store.holding_regs[0] == 0x5678  # 低字在前
    assert store.holding_regs[1] == 0x1234
    assert server._read_register(point, 1, word_order="little") == 305419896


# ---------------------------------------------------------------------------
#  从站号冲突校验（对齐 TCP server FIXED-P1 语义）
# ---------------------------------------------------------------------------

def _rtu_device(device_id: str, slave_id: int | None = None, addr: str = "40001") -> "DeviceConfig":
    from protoforge.models.device import DeviceConfig, PointConfig
    proto_config = {"slave_id": slave_id} if slave_id is not None else {}
    return DeviceConfig(
        id=device_id, name=f"RTU-{device_id}", protocol="modbus_rtu",
        points=[PointConfig(name="f", address=addr, data_type="float32")],
        protocol_config=proto_config,
    )


@pytest.mark.asyncio
async def test_rtu_duplicate_slave_id_overlapping_addresses_rejected():
    """同从站号 + 地址重叠：创建被拦截（修复前会静默互相覆盖寄存器数据）。"""
    server = ModbusRtuServer()
    await server.create_device(_rtu_device("dev1", slave_id=1))
    with pytest.raises(ValueError, match="从站地址 1 已被其他设备占用"):
        await server.create_device(_rtu_device("dev2", slave_id=1))
    # 拦截失败不留下半注册状态
    assert "dev2" not in server._slave_map
    assert "dev2" not in server._device_configs


@pytest.mark.asyncio
async def test_rtu_same_slave_id_non_overlapping_addresses_allowed():
    """同从站号但地址不重叠：合法共享配置，放行并给出共享提示。"""
    server = ModbusRtuServer()
    await server.create_device(_rtu_device("dev1", slave_id=1, addr="40001"))
    dev2 = await server.create_device(_rtu_device("dev2", slave_id=1, addr="40010"))
    assert dev2 == "dev2"
    assert server._slave_map == {"dev1": 1, "dev2": 1}


@pytest.mark.asyncio
async def test_rtu_slave_id_auto_assignment_skips_used():
    """不配从站号时自动分配跳过已占用地址（默认自增）。"""
    server = ModbusRtuServer()
    await server.create_device(_rtu_device("dev1", slave_id=1))
    dev2 = await server.create_device(_rtu_device("dev2", slave_id=None))
    assert server._slave_map[dev2] == 2
