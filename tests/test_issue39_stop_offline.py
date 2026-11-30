"""Issue#39 回归：设备停止后协议层离线语义（不再返回 good 的 0 值）。

- Modbus：设备移除（从站未映射）→ FC 读返回异常 0x0B（Gateway Target
  Device Failed To Respond）；设备存在但状态非 run（stop）→ 同样异常。
- S7：behavior 缺失或设备状态非 run → Read/Write Var 数据项返回码 0x0A
  （对象不存在），不再返回全 0 + 成功码。
- AB：已有 CIP status 0x04 错误应答（read/write 均），不在本文件重复。
"""

import struct

import pytest

from protoforge.models.device import DataType, DeviceConfig, PointConfig
from protoforge.protocols.modbus.server import ModbusTcpServer
from protoforge.protocols.s7.server import S7DeviceBehavior, S7Server

from protoforge.models.device import DataType, DeviceConfig, PointConfig
from protoforge.protocols.modbus.server import ModbusTcpServer
from protoforge.protocols.s7.server import S7Server


def _make_qv_server():
    """构造带 Q0.1/V10.0/VD100 测点的 S7 服务器（无网络，直调帧处理）。"""
    from types import SimpleNamespace
    from protoforge.models.device import PointConfig as _PC  # noqa

    class P(dict):
        def __getattr__(self, k):
            try:
                return self[k]
            except KeyError:
                raise AttributeError(k)

    pts = [
        P(name="q01", address="Q0.1", data_type="bool", generator="fixed",
          fixed_value=1, generator_config={}, min_value=0, max_value=1),
        P(name="v100", address="V10.0", data_type="bool", generator="fixed",
          fixed_value=1, generator_config={}, min_value=0, max_value=1),
        P(name="vd100", address="VD100", data_type="float32", generator="fixed",
          fixed_value=23.5, generator_config={}, min_value=0, max_value=100),
    ]
    behavior = S7DeviceBehavior(points=pts)
    srv = S7Server()
    srv._behaviors["dev-s7"] = behavior
    srv._default_device_id = "dev-s7"
    srv._on_write = None
    if not hasattr(srv, "_log_debug"):
        srv._log_debug = lambda *a, **k: None
    behavior.set_value("q01", True)
    behavior.set_value("v100", True)
    behavior.set_value("vd100", 23.5)
    return srv, behavior


def _parse_read_items(resp: bytes) -> tuple[int, int, tuple[int, bytes]]:
    assert resp[19] == 0x04, f"function {resp[19]:#x}"
    ret, ts = resp[21], resp[22]
    if ret != 0xFF or len(resp) < 26:
        return ret, ts, (0, b"")   # 错误项: 无数据段（0x0A 等）
    ln = (resp[23] << 8) | resp[24]
    return ret, ts, (ln, resp[25])


def _read_frame(area: int, byte_off: int, bit: int) -> bytes:
    from tests.test_s7_200_smart_areas import s7_item, s7_job  # noqa
    return s7_job(b"\x04", bytes([0x01]) + s7_item(0x01, 1, 0, area, byte_off, bit=bit))


# ---------- Modbus ----------

def _modbus_server() -> ModbusTcpServer:
    server = ModbusTcpServer()
    server.set_device_state_provider(lambda device_id: "run")
    config = DeviceConfig(
        id="dev1", name="MB", protocol="modbus_tcp",
        points=[PointConfig(name="reg0", address="0", data_type=DataType.UINT16,
                            access="rw", generator_type="fixed", fixed_value=123)],
    )
    server._slave_map[config.id] = 1
    server._device_configs[config.id] = config
    return server


def test_modbus_removed_slave_returns_0x0b():
    server = _modbus_server()
    # 模拟 stop_device：移除映射与数据区
    server._slave_map.pop("dev1", None)
    server._data_stores.pop(1, None)
    exc = server._check_device_state_for_exception(1)
    assert exc == 0x0B
    resp = server._process_modbus_frame(1, 0x03, struct.pack(">HH", 0, 1))
    assert resp is not None and resp[0] == (0x03 | 0x80) and resp[1] == 0x0B


def test_modbus_stopped_state_returns_0x0b():
    server = _modbus_server()
    server.set_device_state_provider(lambda device_id: "stop")
    exc = server._check_device_state_for_exception(1)
    assert exc == 0x0B
    resp = server._process_modbus_frame(1, 0x03, struct.pack(">HH", 0, 1))
    assert resp is not None and resp[1] == 0x0B


def test_modbus_running_slave_still_serves_data():
    server = _modbus_server()
    store = server._get_data_store(1)
    store.set_point(3, 0, 123)
    assert server._check_device_state_for_exception(1) is None
    resp = server._process_modbus_frame(1, 0x03, struct.pack(">HH", 0, 1))
    assert resp is not None and resp[0] == 0x03 and not (resp[0] & 0x80)


# ---------- S7 ----------

@pytest.mark.asyncio
def test_s7_removed_device_read_returns_0x0a():
    srv, behavior = _make_qv_server()
    # 模拟 stop_device：移除 behavior（remove_device 语义）
    srv._behaviors.pop("dev-s7", None)
    srv._default_device_id = None
    resp = srv._make_s7_read_response(_read_frame(0x83, 4, 1), "dev-s7")
    ret, ts, (ln, data) = _parse_read_items(resp)
    assert ret == 0x0A, f"stopped device must return 0x0A, got {ret:#x}"


@pytest.mark.asyncio
def test_s7_stopped_state_read_returns_0x0a():
    srv, behavior = _make_qv_server()
    srv.set_device_state_provider(lambda device_id: "stop")
    resp = srv._make_s7_read_response(_read_frame(0x83, 4, 1), "dev-s7")
    ret, ts, (ln, data) = _parse_read_items(resp)
    assert ret == 0x0A


@pytest.mark.asyncio
def test_s7_running_device_read_still_works():
    srv, behavior = _make_qv_server()
    srv.set_device_state_provider(lambda device_id: "run")
    resp = srv._make_s7_read_response(_read_frame(0x82, 0, 1), "dev-s7")   # Q0.1
    ret, ts, (ln, data) = _parse_read_items(resp)
    assert ret == 0xFF and data == 0x01


@pytest.mark.asyncio
def test_s7_removed_device_write_returns_0x0a():
    srv, behavior = _make_qv_server()
    srv._behaviors.pop("dev-s7", None)
    srv._default_device_id = None
    # Write Var 帧：item(M4.1 BIT) + 数据项(Reserved+TS BIT+Len+Val)
    frame = bytearray(19 + 12 + 5)
    frame[11:13] = b"\x56\x78"
    frame[17] = 0x05
    frame[18] = 0x01
    addr = 4 * 8 + 1
    frame[19:31] = bytes([0x12, 0x0A, 0x10, 0x01, 0x00, 0x01, 0x00, 0x00, 0x83,
                          (addr >> 16) & 0xFF, (addr >> 8) & 0xFF, addr & 0xFF])
    frame[31] = 0x00
    frame[32] = 0x03
    frame[33:35] = (1).to_bytes(2, "big")
    frame[35] = 0x01
    resp = srv._make_s7_write_response(bytes(frame), "dev-s7")
    # 写响应数据项: ReturnCode(1) @ offset 21
    assert resp[21] == 0x0A
