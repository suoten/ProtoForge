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
