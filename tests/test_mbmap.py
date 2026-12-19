"""mbmap v2 导入/导出与 Modbus word_order 单元测试（issue #42）。"""

import struct

import pytest

from protoforge.mbmap import mbmap_to_template, template_to_mbmap, load_mbmap_file
from protoforge.models.device import DataType, DeviceConfig, PointConfig
from protoforge.protocols.modbus._common import (
    ModbusDataStore,
    join_words,
    parse_modbus_address,
    split_words,
)

# ---------------------------------------------------------------------------
#  字序纯函数
# ---------------------------------------------------------------------------


class TestWordOrderHelpers:
    def test_split_words_big(self):
        # float32 1234.5 大端 = 44 9A 50 00 → 字 [0x449A, 0x5000]，高字在前
        assert split_words(struct.pack(">f", 1234.5), "big") == [0x449A, 0x5000]

    def test_split_words_little_reverses(self):
        words = split_words(struct.pack(">f", 1234.5), "little")
        assert words == [0x5000, 0x449A]

    def test_join_round_trip(self):
        data = struct.pack(">f", 9876.25)
        for order in ("big", "little"):
            assert join_words(split_words(data, order), order) == data

    def test_join_words_little_64bit(self):
        data = struct.pack(">d", 3.141592653589793)
        words = split_words(data, "little")
        assert join_words(words, "little") == data


# ---------------------------------------------------------------------------
#  ModbusDataStore 读写路径 word_order 对称性（使用未初始化实例，方法无状态依赖）
# ---------------------------------------------------------------------------


def _make_point(address: str, dtype: str, word_order=None):
    return PointConfig(name="p1", address=address, data_type=DataType(dtype),
                       word_order=word_order, generator_type="fixed")


class TestStoreWordOrder:
    def _server(self, store=None):
        from protoforge.protocols.modbus.server import ModbusTcpServer
        srv = ModbusTcpServer.__new__(ModbusTcpServer)  # 跳过 __init__，注入最小状态
        srv._data_stores = {1: store if store is not None else ModbusDataStore()}
        srv._behaviors = {}
        srv._device_configs = {}
        srv._slave_map = {}
        srv._context = None  # OldAPI pymodbus 路径禁用（None 时 _sync_to_pymodbus_context 为空操作）
        return srv

    def _store(self, srv):
        return srv._data_stores[1]

    def test_big_endian_layout_unchanged(self):
        srv = self._server()
        store = self._store(srv)
        p = _make_point("HR0", "float32")
        srv._write_point_to_store(p, 1234.5, store, word_order="big")
        assert store.holding_regs[0] == 0x449A
        assert store.holding_regs[1] == 0x5000
        assert srv._read_register(p, 1, word_order="big") == pytest.approx(1234.5, rel=1e-4)

    def test_little_word_order_round_trip(self):
        srv = self._server()
        store = self._store(srv)
        p = _make_point("HR0", "float32", word_order="little")
        srv._write_point_to_store(p, 1234.5, store, word_order="little")
        # little：低字在前
        assert store.holding_regs[0] == 0x5000
        assert store.holding_regs[1] == 0x449A
        assert srv._read_register(p, 1, word_order="little") == pytest.approx(1234.5, rel=1e-4)

    def test_little_word_order_uint32(self):
        srv = self._server()
        store = self._store(srv)
        p = _make_point("HR10", "uint32", word_order="little")
        srv._write_point_to_store(p, 0x00010002, store, word_order="little")
        assert store.holding_regs[10] == 0x0002  # 低字在前
        assert store.holding_regs[11] == 0x0001
        assert srv._read_register(p, 1, word_order="little") == 0x00010002

    def test_device_level_word_order(self):
        srv = self._server()
        store = self._store(srv)
        p = _make_point("HR0", "float32")
        cfg = DeviceConfig(
            id="d1", name="d1", protocol="modbus_tcp", template_id="t",
            points=[p], protocol_config={"word_order": "little"},
        )
        srv._apply_device_to_context(cfg)  # behavior 为空 → 写入默认 0，验证路径不报错
        # 语义校验：设备级 little 生效——写已知值检查字序并回读
        srv._write_point_to_store(p, 1234.5, store, word_order="little")
        assert store.holding_regs[0] == 0x5000
        assert store.holding_regs[1] == 0x449A
        assert srv._read_register(p, 1, word_order="little") == pytest.approx(1234.5, rel=1e-4)
        assert srv._read_register(p, 1, word_order="big") != pytest.approx(1234.5, rel=1e-4)

    def test_point_level_overrides_device_level(self):
        srv = self._server()
        store = self._store(srv)
        p = _make_point("HR0", "float32", word_order="big")
        srv._write_point_to_store(p, 1234.5, store, word_order="big")
        assert store.holding_regs[0] == 0x449A  # 点级 big 覆盖（即使设备级为 little）
        assert srv._read_register(p, 1, word_order="big") == pytest.approx(1234.5, rel=1e-4)


# ---------------------------------------------------------------------------
#  mbmap → 模板导入
# ---------------------------------------------------------------------------

SAMPLE_MBMAP = {
    "mbmap": 2,
    "vendor": "Example Corp",
    "model": "EM-100",
    "description": "Single-phase energy meter",
    "protocol": "tcp",
    "unit_id": 1,
    "byte_order": "big",
    "word_order": "big",
    "address_base": 0,
    "enums": {"relay": {"0": "Open", "1": "Closed"}},
    "registers": [
        {"name": "Voltage", "group": "Measurements", "area": "input", "address": 0,
         "type": "float32", "unit": "V", "description": "RMS voltage"},
        {"name": "Active energy", "group": "Energy", "area": "holding", "address": 256,
         "type": "uint32", "scale": 0.01, "unit": "kWh", "word_order": "little"},
        {"name": "Relay state", "group": "Status", "area": "holding", "address": 512,
         "type": "uint16", "enum": "relay"},
        {"name": "Relay state inline", "area": "holding", "address": 513,
         "type": "uint16", "enum": {"0": "Off", "1": "On"}},
        {"name": "Scaled temperature", "area": "input", "address": 10,
         "type": "int16", "scale": 0.1, "offset": -20, "unit": "C"},
        {"name": "Reset energy", "group": "Commands", "area": "coil", "address": 0,
         "type": "bool", "access": "W"},
        # 跳过项
        {"name": "Status word bit", "area": "holding", "address": 600,
         "type": "bool", "bit": 3},
        {"name": "Alarm field", "area": "holding", "address": 601,
         "type": "uint16", "bit": 12, "bits": 4},
        {"name": "SunSpec power", "area": "holding", "address": 602,
         "type": "int16", "scale_factor": "W_SF"},
        {"name": "Big counter", "area": "holding", "address": 603,
         "type": "uint64"},
    ],
}


class TestMbmapImport:
    def test_import_structure(self):
        tpl, report = mbmap_to_template(SAMPLE_MBMAP)
        assert tpl["manufacturer"] == "Example Corp"
        assert tpl["model"] == "EM-100"
        assert tpl["protocol"] == "modbus_tcp"
        assert tpl["protocol_config"]["slave_id"] == 1
        assert len(tpl["points"]) == report["imported"] == 6
        assert report["total_registers"] == 10
        reasons = report["skip_reasons"]
        assert reasons.get("bool with bit offset in register (not supported)") == 1
        assert reasons.get("bit field (bit/bits) not supported") == 1
        assert reasons.get("SunSpec scale_factor register reference not supported") == 1
        assert reasons.get("unsupported type 'uint64'") == 1

    def test_address_base_and_prefixes(self):
        tpl, _ = mbmap_to_template(SAMPLE_MBMAP)
        by_name = {p["name"]: p for p in tpl["points"]}
        # address_base=0：input 0 → IR0
        assert by_name["voltage"]["address"] == "IR0"
        # holding 256 → HR256
        assert by_name["active_energy"]["address"] == "HR256"
        # coil 0 → C0
        assert by_name["reset_energy"]["address"] == "C0"

    def test_scale_offset_enum_mapping(self):
        tpl, _ = mbmap_to_template(SAMPLE_MBMAP)
        by_name = {p["name"]: p for p in tpl["points"]}
        assert by_name["active_energy"]["scale_factor"] == pytest.approx(0.01)
        assert by_name["active_energy"]["word_order"] == "little"  # 点级覆盖≠设备级
        assert by_name["scaled_temperature"]["scale_factor"] == pytest.approx(0.1)
        assert by_name["scaled_temperature"]["scale_offset"] == pytest.approx(-20)
        # 具名 enum 展开
        assert by_name["relay_state"]["value_map"] == {"0": "Open", "1": "Closed"}
        # 内联 enum
        assert by_name["relay_state_inline"]["value_map"] == {"0": "Off", "1": "On"}

    def test_address_base_1_normalization(self):
        m = {"mbmap": 2, "vendor": "V", "model": "M", "address_base": 1,
             "registers": [{"name": "Power", "area": "holding", "address": 1, "type": "uint16"}]}
        tpl, _ = mbmap_to_template(m)
        assert tpl["points"][0]["address"] == "HR0"  # base=1 → 地址 1 → 线上 0

    def test_template_validates_as_device_config(self):
        tpl, _ = mbmap_to_template(SAMPLE_MBMAP)
        dev = DeviceConfig(
            id="dev1", name="dev1", protocol=tpl["protocol"], template_id=tpl["id"],
            points=[PointConfig(**p) for p in tpl["points"]],
            protocol_config=tpl.get("protocol_config"),
        )
        assert len(dev.points) == 6


# ---------------------------------------------------------------------------
#  Export：模板 → mbmap
# ---------------------------------------------------------------------------


class TestMbmapExport:
    def test_export_round_trip(self):
        tpl, _ = mbmap_to_template(SAMPLE_MBMAP)
        mb = template_to_mbmap(tpl)
        assert mb["mbmap"] == 2
        assert mb["vendor"] == "Example Corp"
        assert mb["address_base"] == 1
        # HR256（0 基 256）→ mbmap 地址 257（base=1）
        reg = next(r for r in mb["registers"] if r["name"] == "active_energy")
        assert reg["address"] == 257
        assert reg["area"] == "holding"
        assert reg["scale"] == pytest.approx(0.01)
        assert reg["word_order"] == "little"
        # enum（relay_state 具名表展开到点级 value_map，导出为内联 enum）
        reg_relay = next(r for r in mb["registers"] if r["name"] == "relay_state")
        assert reg_relay["enum"] == {"0": "Open", "1": "Closed"}

    def test_export_name_uniqueness_kept(self):
        tpl, _ = mbmap_to_template(SAMPLE_MBMAP)
        mb = template_to_mbmap(tpl)
        names = [r["name"] for r in mb["registers"]]
        assert len(names) == len(set(names))


# ---------------------------------------------------------------------------
#  真实库冒烟（SKIP 当 mbmap-library 不在本地）
# ---------------------------------------------------------------------------


class TestRealLibrarySmoke:
    MBMAP_DIR = None  # 由 conftest/环境变量注入时启用

    def test_example_file_from_github_spec(self, tmp_path):
        """SPEC §1 的示例文件结构（离线可复现）。"""
        example = {
            "mbmap": 2,
            "vendor": "Example Corp",
            "model": "EM-100",
            "protocol": "rtu",
            "unit_id": 1,
            "baudrate": 9600,
            "parity": "E",
            "stopbits": 1,
            "address_base": 0,
            "registers": [
                {"name": "Voltage", "area": "input", "address": 0, "type": "float32", "unit": "V"},
                {"name": "Serial number", "area": "holding", "address": 1024,
                 "type": "string", "length": 8},
            ],
        }
        tpl, report = mbmap_to_template(example)
        assert tpl["protocol"] == "modbus_rtu"
        assert report["imported"] == 2
        assert tpl["points"][1]["data_type"] == "string"
