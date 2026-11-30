"""Issue#38 回归：CSV 点表导出/导入优化。

- 全字段解析：generator_config（生成器参数 JSON）/ gen_interval / deadband
- 增量合并：`on_existing=merge` 时按测点名 upsert 进已有设备
  （同名全字段更新、新增追加、既有点保留、protocol_config 等设备级配置不变）
"""

import json

from protoforge.api.v1.device_routes import (
    _merge_points_into_config,
    _parse_csv_point,
)
from protoforge.models.device import DeviceConfig, PointConfig


def _existing_config() -> DeviceConfig:
    return DeviceConfig(
        id="plc1",
        name="产线 PLC",
        protocol="modbus_tcp",
        protocol_config={"port": 1502},
        points=[
            PointConfig(name="temp", address="0", data_type="float32", unit="℃",
                        generator_type="sine",
                        generator_config={"amplitude": 10, "base": 25}),
            PointConfig(name="switch", address="1", data_type="bool",
                        generator_type="fixed", fixed_value=True),
        ],
    )


CSV_ROW_UPDATED = {
    "point_name": "temp", "address": "0", "data_type": "float32", "unit": "℃",
    "description": "温度(已更新)", "access": "rw", "generator_type": "random",
    "min_value": "20", "max_value": "30", "fixed_value": "",
    "generator_config": json.dumps({"min": 20, "max": 30}),
    "gen_interval": "2.5", "deadband": "0.1",
}
CSV_ROW_NEW = {
    "point_name": "pressure", "address": "2", "data_type": "float32", "unit": "kPa",
    "description": "", "access": "rw", "generator_type": "fixed",
    "min_value": "", "max_value": "", "fixed_value": "101.3",
    "generator_config": "", "gen_interval": "", "deadband": "",
}


def test_parse_csv_point_full_fields():
    pt = _parse_csv_point(CSV_ROW_UPDATED)
    assert pt["name"] == "temp"
    assert pt["generator_type"] == "random"
    assert pt["generator_config"] == {"min": 20, "max": 30}
    assert pt["gen_interval"] == 2.5
    assert pt["deadband"] == 0.1
    assert pt["min_value"] == 20.0 and pt["max_value"] == 30.0


def test_parse_csv_point_empty_optional_fields():
    pt = _parse_csv_point(CSV_ROW_NEW)
    assert "generator_config" not in pt
    assert "gen_interval" not in pt
    assert "deadband" not in pt
    assert pt["fixed_value"] == 101.3


def test_parse_csv_point_bad_json_ignored():
    row = dict(CSV_ROW_UPDATED, generator_config="{not-json")
    pt = _parse_csv_point(row)
    assert "generator_config" not in pt


def test_merge_upserts_and_preserves():
    cfg = _merge_points_into_config(_existing_config(),
                                    [_parse_csv_point(CSV_ROW_UPDATED),
                                     _parse_csv_point(CSV_ROW_NEW)])
    by_name = {p.name: p for p in cfg.points}
    # 2 既有 + 1 新增
    assert len(cfg.points) == 3
    # 同名点全字段更新（含生成器参数）
    temp = by_name["temp"]
    assert temp.generator_type == "random"
    assert temp.generator_config == {"min": 20, "max": 30}
    assert temp.gen_interval == 2.5
    assert temp.deadband == 0.1
    assert temp.description == "温度(已更新)"
    # 未出现在 CSV 中的既有点保留
    assert by_name["switch"].fixed_value is True
    # 新增点
    assert by_name["pressure"].fixed_value == 101.3
    # 设备级配置不变
    assert cfg.protocol_config == {"port": 1502}
    assert cfg.name == "产线 PLC" and cfg.protocol == "modbus_tcp"


def test_merge_device_id_enforced():
    cfg = _merge_points_into_config(_existing_config(), [_parse_csv_point(CSV_ROW_NEW)])
    assert cfg.id == "plc1"
