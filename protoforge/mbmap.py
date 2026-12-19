"""mbmap v2 ↔ ProtoForge 模板双向转换。

支持 [mbmap-library](https://github.com/nobrega8/mbmap-library) 的 .mbmap.json 格式
（约 850 张真实设备寄存器映射 / 217 家厂商，CC0 许可），一次导入即可把整个
真实设备点位库接入仿真器。

映射规则（mbmap v2 → ProtoForge 模板）：
- ``area``     → 地址前缀：holding→HR / input→IR / coil→C / discrete→DI
- ``address``  → 按 ``address_base`` 归一为 0 基线地址（base=1 时减 1）
- ``type``     → 原样映射（bool/int16/uint16/int32/uint32/float32/float64/string；
                 int64/uint64 无对应类型，跳过并计入报告）
- ``scale``/``offset`` → ``scale_factor``/``scale_offset``（工程值 = raw×k+b）
- ``enum``     → ``value_map``（顶层 ``enums`` 具名表自动展开）
- ``word_order``/``byte_order`` → 设备级 protocol_config 与点级 word_order
- ``access``   → r/w/rw
- 不支持的特性（SunSpec ``scale_factor`` 指数寄存器引用、寄存器内 bit/bits 位域、
  ``sentinels``、``parts``、固件区间寄存器）跳过并计入报告，不影响其余点导入。
"""

from __future__ import annotations

import re
from typing import Any

SUPPORTED_TYPES = {"bool", "int16", "uint16", "int32", "uint32", "float32", "float64", "string"}

_AREA_PREFIX = {"holding": "HR", "input": "IR", "coil": "C", "discrete": "DI"}

_MBMAP_PROTOCOL = {"tcp": "modbus_tcp", "rtu": "modbus_rtu", "tcp+rtu": "modbus_tcp"}

_SLUG_RE = re.compile(r"[^a-z0-9_]+")


def _slug(text: str) -> str:
    slug = _SLUG_RE.sub("_", (text or "").lower()).strip("_")
    return slug or "device"


def _normalize_table(table: dict[str, Any] | None) -> dict[str, str]:
    """mbmap 表（键允许 "1040"/"0x0410" 两种写法）→ ProtoForge value_map（十进制键字符串）。"""
    out: dict[str, str] = {}
    for k, v in (table or {}).items():
        try:
            out[str(int(str(k), 0))] = str(v)
        except ValueError:
            continue
    return out


def _wire_address(area: str, address: int, address_base: int) -> int:
    """mbmap 用户地址 → 线上 0 基地址。"""
    return address - 1 if address_base == 1 else address


def _to_int(value: Any, default: int = 0) -> int:
    """mbmap 数值字段解析：容忍十进制字符串与 '0x5B00' 十六进制写法。"""
    if isinstance(value, bool):
        return int(value)
    if isinstance(value, int):
        return value
    try:
        return int(str(value).strip(), 0)
    except (TypeError, ValueError):
        return default


def mbmap_to_template(mbmap: dict[str, Any]) -> tuple[dict[str, Any], dict[str, Any]]:
    """mbmap v2 JSON → (ProtoForge 模板 JSON, 转换报告)。

    报告包含 imported/skipped 统计与逐条跳过原因，供调用方展示。
    """
    vendor = str(mbmap.get("vendor", "")).strip()
    model = str(mbmap.get("model", "")).strip()
    address_base = 1 if mbmap.get("address_base") == 1 else 0
    default_word_order = mbmap.get("word_order") if mbmap.get("word_order") in ("big", "little") else "big"
    protocol = _MBMAP_PROTOCOL.get(str(mbmap.get("protocol", "tcp+rtu")).lower(), "modbus_tcp")

    named_enums: dict[str, dict[str, str]] = {
        k: _normalize_table(v) for k, v in (mbmap.get("enums") or {}).items()
    }

    points: list[dict[str, Any]] = []
    skipped: list[dict[str, str]] = []
    seen_names: set[str] = set()

    for reg in mbmap.get("registers", []):
        name = str(reg.get("name", "")).strip() or f"reg_{reg.get('address')}"
        area = reg.get("area", "holding")
        rtype = str(reg.get("type", "")).strip()
        base_note = f"[{vendor} {model}] {name}"

        # —— 不支持的特性，跳过并记录 ——
        if rtype not in SUPPORTED_TYPES:
            skipped.append({"name": name, "reason": f"unsupported type '{rtype}'"})
            continue
        if rtype == "bool" and reg.get("bit") is not None:
            skipped.append({"name": name, "reason": "bool with bit offset in register (not supported)"})
            continue
        if rtype == "uint16" and reg.get("bit") is not None:
            skipped.append({"name": name, "reason": "bit field (bit/bits) not supported"})
            continue
        if reg.get("scale_factor"):
            # SunSpec 指数寄存器引用：仿真侧无动态引用能力
            skipped.append({"name": name, "reason": "SunSpec scale_factor register reference not supported"})
            continue
        if reg.get("firmware_min") or reg.get("firmware_max"):
            skipped.append({"name": name, "reason": "firmware-scoped register"})
            continue
        if area not in _AREA_PREFIX:
            skipped.append({"name": name, "reason": f"unknown area '{area}'"})
            continue

        wire = _wire_address(area, _to_int(reg.get("address", 0)), address_base)
        if wire < 0:
            skipped.append({"name": name, "reason": f"address {reg.get('address')} underflows after base normalization"})
            continue

        # 点名唯一化（同一 map 内 name 可能重复，如固件分段——已过滤固件段，此处兜底）
        point_name = _slug(name)
        if point_name in seen_names:
            point_name = f"{point_name}_{area}_{wire}"
        if point_name in seen_names:  # 极端情况兜底
            k = 2
            while f"{point_name}_{k}" in seen_names:
                k += 1
            point_name = f"{point_name}_{k}"
        seen_names.add(point_name)

        point: dict[str, Any] = {
            "name": point_name,
            "address": f"{_AREA_PREFIX[area]}{wire}",
            "data_type": rtype,
            "unit": str(reg.get("unit", "")),
            "description": f"{base_note}" + (f" ({reg.get('description')})" if reg.get("description") else ""),
            "access": {"R": "r", "W": "w", "RW": "rw"}.get(str(reg.get("access", "R")).upper(), "r"),
        }

        # mbmap 的 "scale" 是数值乘数、"offset" 是加数（ProtoForge 工程值 = raw×k+b）
        try:
            if reg.get("scale") is not None:
                point["scale_factor"] = float(reg["scale"])
        except (TypeError, ValueError):
            pass
        try:
            if reg.get("offset") is not None:
                point["scale_offset"] = float(reg["offset"])
        except (TypeError, ValueError):
            pass

        # enum：内联表或顶层具名表
        enum = reg.get("enum")
        if isinstance(enum, dict):
            vm = _normalize_table(enum)
            if vm:
                point["value_map"] = vm
        elif isinstance(enum, str) and enum in named_enums and named_enums[enum]:
            point["value_map"] = named_enums[enum]

        # 点级字序覆盖（与设备级不同时才写）
        rwo = reg.get("word_order")
        if rwo in ("big", "little") and rwo != default_word_order:
            point["word_order"] = rwo

        # access="W" 的点是纯写点（无读语义），模板生成器用 fixed_value 0
        if point["access"] == "w":
            point["generator_type"] = "fixed"
            point["fixed_value"] = 0 if rtype != "string" else ""

        points.append(point)

    template: dict[str, Any] = {
        "id": f"mbmap_{_slug(vendor)}_{_slug(model)}"[:80],
        "name": f"{vendor} {model}".strip() or "Imported mbmap device",
        "protocol": protocol,
        "description": (str(mbmap.get("description", "")).strip()
                        or f"{vendor} {model} — imported from mbmap-library (CC0)"),
        "manufacturer": vendor,
        "model": model,
        "points": points,
    }

    # 设备级连接默认与字序（写入模板，创建设备时由用户按需调整端口）
    protocol_config: dict[str, Any] = {"slave_id": _to_int(mbmap.get("unit_id", 1) or 1, 1)}
    if default_word_order != "big":
        protocol_config["word_order"] = default_word_order
    template["protocol_config"] = protocol_config

    fw = mbmap.get("firmware") or (
        f"{mbmap.get('firmware_min')}-{mbmap.get('firmware_max')}"
        if mbmap.get("firmware_min") or mbmap.get("firmware_max") else ""
    )
    meta_notes = [
        f"source: mbmap-library (CC0), vendor={vendor}, model={model}",
        f"firmware: {fw}" if fw else "",
        f"protocol: {mbmap.get('protocol', 'tcp+rtu')}, unit_id={mbmap.get('unit_id', 1)}, port={mbmap.get('port', 502)}",
    ]
    template["tags"] = ["mbmap", vendor.lower()] if vendor else ["mbmap"]
    template["notes"] = "; ".join(n for n in meta_notes if n)

    report = {
        "vendor": vendor,
        "model": model,
        "total_registers": len(mbmap.get("registers", [])),
        "imported": len(points),
        "skipped": skipped,
        "skip_reasons": _tally(skipped),
    }
    return template, report


def _tally(skipped: list[dict[str, str]]) -> dict[str, int]:
    out: dict[str, int] = {}
    for s in skipped:
        out[s["reason"]] = out.get(s["reason"], 0) + 1
    return out


# ---------------------------------------------------------------------------
#  Export：ProtoForge 模板 → mbmap v2
# ---------------------------------------------------------------------------

_PREFIX_AREA = {v: k for k, v in _AREA_PREFIX.items()}

_PROTOFORF_TO_MBMAP_TYPE = {
    "bool": "bool", "int16": "int16", "uint16": "uint16", "int32": "int32",
    "uint32": "uint32", "float32": "float32", "float64": "float64", "string": "string",
}


def template_to_mbmap(template: dict[str, Any]) -> dict[str, Any]:
    """ProtoForge 模板 JSON → mbmap v2 JSON（address_base=1，符合手册习惯记法）。"""
    from protoforge.protocols.modbus._common import parse_modbus_address

    name = str(template.get("name", "")).strip()
    manufacturer = str(template.get("manufacturer", "")).strip()
    protocol_cfg = template.get("protocol_config") or {}
    dev_word_order = protocol_cfg.get("word_order") if protocol_cfg.get("word_order") in ("big", "little") else None

    registers: list[dict[str, Any]] = []
    for p in template.get("points", []):
        try:
            addr, area = parse_modbus_address(str(p.get("address", "")))
        except ValueError:
            continue
        rtype = _PROTOFORF_TO_MBMAP_TYPE.get(str(p.get("data_type", "")))
        if rtype is None or area not in ("holding", "input", "coil", "discrete"):
            continue
        reg: dict[str, Any] = {
            "name": str(p.get("name", "")),
            "area": area,
            "address": addr + 1,  # 输出统一 address_base=1（手册习惯记法）
            "type": rtype,
        }
        if rtype == "string":
            reg["length"] = 32
        access = str(p.get("access", "r")).lower()
        reg["access"] = {"r": "R", "w": "W", "rw": "RW"}.get(access, "R")
        unit = str(p.get("unit", ""))
        if unit:
            reg["unit"] = unit
        desc = str(p.get("description", ""))
        if desc:
            reg["description"] = desc
        try:
            if float(p.get("scale_factor", 1.0) or 1.0) != 1.0:
                reg["scale"] = float(p["scale_factor"])
        except (TypeError, ValueError):
            pass
        try:
            if float(p.get("scale_offset", 0.0) or 0.0) != 0.0:
                reg["offset"] = float(p["scale_offset"])
        except (TypeError, ValueError):
            pass
        if p.get("value_map"):
            reg["enum"] = p["value_map"]
        pwo = p.get("word_order") or dev_word_order
        if pwo in ("big", "little") and pwo != "big":
            reg["word_order"] = pwo
        registers.append(reg)

    mbmap: dict[str, Any] = {
        "mbmap": 2,
        "vendor": manufacturer or name,
        "model": name or "device",
        "protocol": "tcp+rtu",
        "unit_id": int(protocol_cfg.get("slave_id", 1) or 1),
        "address_base": 1,
        "registers": registers,
    }
    if dev_word_order:
        mbmap["word_order"] = dev_word_order
    desc = str(template.get("description", "")).strip()
    if desc:
        mbmap["description"] = desc
    return mbmap


def load_mbmap_file(path: str) -> dict[str, Any]:
    """读取 .mbmap.json（容忍 BOM）。"""
    import json
    with open(path, encoding="utf-8-sig") as f:
        return json.load(f)
