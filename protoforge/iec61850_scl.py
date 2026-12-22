"""IEC 61850 SCL / ICD / CID / SCD → ProtoForge 设备模板导入。

SCL（Substation Configuration Language，IEC 61850-6）是变电站 IED 的标准
工程交换格式，常见文件类型：

- ``.icd``：IED Capability Description，装置能力描述（未配置，最常用于导入）
- ``.cid``：Configured IED Description，完成通信参数配置的单装置文件
- ``.scd``：Substation Configuration Description，全站配置（可含多个 IED）
- ``.scl``：通用扩展名

本模块把 SCL 信息模型展开为 ProtoForge 点表：

- 遍历 ``IED → AccessPoint → Server → LDevice → LN0/LN``
- 结合 ``DataTypeTemplates`` 的 ``LNodeType / DOType / DAType`` 递归展开
  DO / SDO / DA / BDA 叶子，生成地址 ``LD/LN.DO.SDO...DA``
- ``bType`` → ProtoForge ``data_type``；``Enum`` 展开为 ``value_map``
- FC（功能约束）决定读写权限，测量值（MX）默认随机游走
- 无法解析/不支持的类型跳过并记录原因，不中断整份文件导入

生成的点地址与 ``protoforge.protocols.iec61850.server.IEC61850Server`` 的
``LD/LN.DO...DA`` 映射直接兼容，可用于 MMS Read / GetNameList 联调。
"""

from __future__ import annotations

import re
import xml.etree.ElementTree as ET
from collections.abc import Iterable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

SCL_NAMESPACE = "http://www.iec.ch/61850/2003/SCL"
SUPPORTED_EXTENSIONS = (".icd", ".cid", ".scd", ".scl")

# SCL bType → ProtoForge data_type。Struct 由调用方递归展开，不在此表。
_BTYPE_MAP: dict[str, str] = {
    "BOOLEAN": "bool",
    "INT8": "int16",
    "INT16": "int16",
    "INT8U": "uint16",
    "INT16U": "uint16",
    "INT24": "int32",
    "INT32": "int32",
    "INT24U": "uint32",
    "INT32U": "uint32",
    "FLOAT32": "float32",
    "FLOAT64": "float64",
    "Enum": "int16",
    "Dbpos": "int16",
    "Tcmd": "int16",
    "Quality": "uint16",
    "Timestamp": "string",
    "EntryTime": "string",
    "VisString32": "string",
    "VisString64": "string",
    "VisString129": "string",
    "VisString255": "string",
    "Unicode255": "string",
    "Octet64": "string",
    "Check": "string",
    "ObjRef": "string",
}

# 功能约束 → 读写权限。控制类（CO/SP/SV/SE/SG）允许客户端写。
_FC_ACCESS: dict[str, str] = {
    "ST": "r",
    "MX": "r",
    "EX": "r",
    "OR": "r",
    "BL": "r",
    "CF": "r",
    "DC": "r",
    "CO": "rw",
    "SP": "rw",
    "SV": "rw",
    "SE": "rw",
    "SG": "rw",
}

# 部分 bType 自带枚举语义（没有 EnumType 引用）
_BUILTIN_VALUE_MAPS: dict[str, dict[str, str]] = {
    "Dbpos": {"0": "intermediate", "1": "off", "2": "on", "3": "bad"},
    "Tcmd": {"0": "none", "1": "select", "2": "operate"},
}

_MEASUREMENT_TYPES = {"int16", "int32", "uint16", "uint32", "float32", "float64"}

_SLUG_RE = re.compile(r"[^a-z0-9]+")
_MAX_POINT_NAME = 64


class SCLParseError(ValueError):
    """SCL 文件无法解析（非 XML / 根节点不是 SCL）。"""


@dataclass
class SCLIED:
    """单个 IED 的解析结果（尚未转换成模板）。"""

    name: str
    description: str = ""
    manufacturer: str = ""
    model: str = ""
    config_version: str = ""
    points: list[dict[str, Any]] = field(default_factory=list)
    skipped: list[dict[str, str]] = field(default_factory=list)
    logical_devices: list[str] = field(default_factory=list)
    logical_nodes: int = 0

    @property
    def skip_reasons(self) -> dict[str, int]:
        return _tally(self.skipped)


@dataclass
class SCLDocument:
    """一份 SCL 文件的解析结果。"""

    header: dict[str, str] = field(default_factory=dict)
    ieds: list[SCLIED] = field(default_factory=list)
    source: str = ""

    def get_ied(self, name: str) -> SCLIED | None:
        """按 IED name 查找（大小写不敏感）。"""
        wanted = (name or "").strip().lower()
        for ied in self.ieds:
            if ied.name.lower() == wanted:
                return ied
        return None

    @property
    def ied_names(self) -> list[str]:
        return [ied.name for ied in self.ieds]


# ---------------------------------------------------------------------------
#  XML helpers（忽略命名空间，兼容 Ed.1/Ed.2 与无命名空间文件）
# ---------------------------------------------------------------------------


def _local(tag: str) -> str:
    return tag.rsplit("}", 1)[-1] if "}" in tag else tag


def _attr(elem: ET.Element, name: str, default: str = "") -> str:
    value = elem.get(name)
    return value.strip() if isinstance(value, str) and value.strip() else default


def _children(elem: ET.Element, name: str) -> list[ET.Element]:
    return [child for child in elem if _local(child.tag) == name]


def _child(elem: ET.Element, name: str) -> ET.Element | None:
    for child in elem:
        if _local(child.tag) == name:
            return child
    return None


def _val_text(elem: ET.Element) -> str:
    val = _child(elem, "Val")
    if val is not None and val.text:
        return val.text.strip()
    return ""


def _slug(text: str) -> str:
    slug = _SLUG_RE.sub("_", (text or "").lower()).strip("_")
    return slug or "point"


def _tally(skipped: Iterable[dict[str, str]]) -> dict[str, int]:
    out: dict[str, int] = {}
    for item in skipped:
        reason = item.get("reason", "unknown")
        out[reason] = out.get(reason, 0) + 1
    return out


# ---------------------------------------------------------------------------
#  DataTypeTemplates
# ---------------------------------------------------------------------------


class _TypeTemplates:
    """DataTypeTemplates 的索引（LNodeType / DOType / DAType / EnumType）。"""

    def __init__(self, root: ET.Element):
        self.lnode: dict[str, dict[str, Any]] = {}
        self.dotype: dict[str, dict[str, Any]] = {}
        self.datype: dict[str, list[dict[str, str]]] = {}
        self.enum: dict[str, dict[str, str]] = {}

        container = _child(root, "DataTypeTemplates")
        if container is None:
            return

        for elem in container:
            tag = _local(elem.tag)
            type_id = _attr(elem, "id")
            if not type_id:
                continue

            if tag == "LNodeType":
                self.lnode[type_id] = {
                    "ln_class": _attr(elem, "lnClass"),
                    "dos": [
                        (_attr(do, "name"), _attr(do, "type"))
                        for do in _children(elem, "DO")
                        if _attr(do, "name")
                    ],
                }
            elif tag == "DOType":
                items: list[dict[str, str]] = []
                for child in elem:
                    ctag = _local(child.tag)
                    if ctag == "DA":
                        items.append({
                            "kind": "da",
                            "name": _attr(child, "name"),
                            "btype": _attr(child, "bType"),
                            "type": _attr(child, "type"),
                            "fc": _attr(child, "fc"),
                        })
                    elif ctag == "SDO":
                        items.append({
                            "kind": "sdo",
                            "name": _attr(child, "name"),
                            "type": _attr(child, "type"),
                        })
                self.dotype[type_id] = {"cdc": _attr(elem, "cdc"), "items": items}
            elif tag == "DAType":
                bdas: list[dict[str, str]] = []
                for bda in _children(elem, "BDA"):
                    bdas.append({
                        "name": _attr(bda, "name"),
                        "btype": _attr(bda, "bType"),
                        "type": _attr(bda, "type"),
                    })
                self.datype[type_id] = bdas
            elif tag == "EnumType":
                values: list[tuple[int, str]] = []
                for index, enum_val in enumerate(_children(elem, "EnumVal")):
                    text = _attr(enum_val, "value")
                    if not text:
                        continue
                    try:
                        order = int(_attr(enum_val, "ord") or index)
                    except ValueError:
                        order = index
                    values.append((order, text))
                values.sort(key=lambda pair: pair[0])
                self.enum[type_id] = {str(order): text for order, text in values}


# ---------------------------------------------------------------------------
#  DOI / SDI / DAI 元数据（描述与单位）
# ---------------------------------------------------------------------------


def _collect_doi_meta(ln_elem: ET.Element) -> tuple[dict[tuple[str, ...], str],
                                                    dict[tuple[str, ...], str]]:
    """收集 LN 下 DOI/SDI/DAI 的描述与单位。

    :return: (descriptions, units)，键均为相对 LN 的路径元组
    """
    descriptions: dict[tuple[str, ...], str] = {}
    units: dict[tuple[str, ...], str] = {}

    def walk(elem: ET.Element, path: tuple[str, ...]) -> None:
        for child in elem:
            tag = _local(child.tag)
            if tag in ("DOI", "SDI"):
                name = _attr(child, "name")
                if name:
                    desc = _attr(child, "desc")
                    if desc:
                        descriptions.setdefault(path + (name,), desc)
                    walk(child, path + (name,))
            elif tag == "DAI":
                name = _attr(child, "name")
                if not name:
                    continue
                leaf_path = path + (name,)
                desc = _attr(child, "desc")
                text = _val_text(child)
                if desc:
                    descriptions[leaf_path] = desc
                elif text and name in ("d", "dU"):
                    # <DAI name="d"><Val>断路器位置</Val></DAI> 是 DO 的描述
                    descriptions.setdefault(path, text)
                if name == "SIUnit" and path and path[-1] == "units":
                    units[path[:-1]] = text

    for doi in _children(ln_elem, "DOI"):
        name = _attr(doi, "name")
        if not name:
            continue
        desc = _attr(doi, "desc")
        if desc:
            descriptions[(name,)] = desc
        walk(doi, (name,))

    return descriptions, units


def _lookup(mapping: dict[tuple[str, ...], str], path: tuple[str, ...]) -> str:
    """沿路径向上查找最近的非空值（叶子没有描述时回退到 DO/SDO 描述）。"""
    for end in range(len(path), 0, -1):
        value = mapping.get(path[:end])
        if value:
            return value
    return ""


# ---------------------------------------------------------------------------
#  DO / SDO / DA / BDA 展开
# ---------------------------------------------------------------------------


def _expand_do_type(
    templates: _TypeTemplates,
    do_type_id: str,
    prefix: str,
    fc: str,
    stack: frozenset[str],
    leaves: list[dict[str, Any]],
    skipped: list[dict[str, str]],
) -> None:
    do_type = templates.dotype.get(do_type_id)
    if do_type is None:
        skipped.append({
            "address": prefix,
            "reason": f"missing DOType '{do_type_id}'",
        })
        return
    if do_type_id in stack:
        skipped.append({
            "address": prefix,
            "reason": f"recursive DOType '{do_type_id}'",
        })
        return

    stack = stack | {do_type_id}
    for item in do_type["items"]:
        name = item["name"]
        if not name:
            continue
        path = f"{prefix}.{name}" if prefix else name
        if item["kind"] == "sdo":
            _expand_do_type(templates, item["type"], path, fc, stack, leaves, skipped)
        else:
            _expand_da(templates, item, path, item["fc"] or fc, stack, leaves, skipped)


def _expand_da(
    templates: _TypeTemplates,
    da: dict[str, str],
    path: str,
    fc: str,
    stack: frozenset[str],
    leaves: list[dict[str, Any]],
    skipped: list[dict[str, str]],
) -> None:
    btype = da["btype"]
    type_id = da["type"]

    if btype == "Struct":
        if not type_id:
            skipped.append({"address": path, "reason": "Struct DA without DAType reference"})
            return
        if type_id in stack:
            skipped.append({"address": path, "reason": f"recursive DAType '{type_id}'"})
            return
        bdas = templates.datype.get(type_id)
        if bdas is None:
            skipped.append({"address": path, "reason": f"missing DAType '{type_id}'"})
            return
        nested_stack = stack | {type_id}
        for bda in bdas:
            if not bda["name"]:
                continue
            _expand_da(
                templates, bda, f"{path}.{bda['name']}", fc,
                nested_stack, leaves, skipped,
            )
        return

    data_type = _BTYPE_MAP.get(btype)
    if data_type is None:
        skipped.append({"address": path, "reason": f"unsupported bType '{btype}'"})
        return

    value_map: dict[str, str] = {}
    if btype == "Enum" and type_id:
        value_map = dict(templates.enum.get(type_id, {}))
    elif btype in _BUILTIN_VALUE_MAPS:
        value_map = dict(_BUILTIN_VALUE_MAPS[btype])

    leaves.append({
        "address": path,
        "btype": btype,
        "data_type": data_type,
        "fc": fc,
        "value_map": value_map,
    })


# ---------------------------------------------------------------------------
#  LN / LDevice / IED
# ---------------------------------------------------------------------------


def _ln_name(ln_elem: ET.Element) -> str:
    ln_class = _attr(ln_elem, "lnClass")
    if _local(ln_elem.tag) == "LN0" and not ln_class:
        ln_class = "LLN0"
    inst = _attr(ln_elem, "inst")
    return f"{ln_class}{inst}" or "LLN0"


def _generator_for(data_type: str, fc: str, access: str) -> tuple[str, dict[str, Any]]:
    """按类型/功能约束选择生成器。

    - MX（测量值）的数值点：随机游走，便于客户端观察变化
    - 其余点：固定值（状态/控制/字符串），避免无意义抖动
    """
    if access == "r" and fc == "MX" and data_type in _MEASUREMENT_TYPES:
        return "random_walk", {"step_size": 1}
    return "fixed", {}


def _default_fixed_value(data_type: str) -> Any:
    if data_type == "bool":
        return False
    if data_type == "string":
        return ""
    return 0


def _unique_name(base: str, used: set[str]) -> str:
    name = base[:_MAX_POINT_NAME].rstrip("_") or "point"
    if name not in used:
        used.add(name)
        return name
    index = 2
    while True:
        suffix = f"_{index}"
        candidate = f"{name[: _MAX_POINT_NAME - len(suffix)].rstrip('_')}{suffix}"
        if candidate not in used:
            used.add(candidate)
            return candidate
        index += 1


def _expand_ldevice(
    templates: _TypeTemplates,
    ldevice: ET.Element,
    ied: SCLIED,
    prefix_ld: bool,
    used_names: set[str],
    used_addresses: set[str],
) -> None:
    ld_name = _attr(ldevice, "inst") or "LD0"
    ied.logical_devices.append(ld_name)

    for ln_elem in ldevice:
        if _local(ln_elem.tag) not in ("LN", "LN0"):
            continue
        ln_name = _ln_name(ln_elem)
        ied.logical_nodes += 1

        ln_type_id = _attr(ln_elem, "lnType")
        lnode = templates.lnode.get(ln_type_id)
        if lnode is None:
            ied.skipped.append({
                "address": f"{ld_name}/{ln_name}",
                "reason": f"missing LNodeType '{ln_type_id}'",
            })
            continue

        descriptions, units = _collect_doi_meta(ln_elem)

        for do_name, do_type_id in lnode["dos"]:
            leaves: list[dict[str, Any]] = []
            _expand_do_type(
                templates, do_type_id, do_name, "",
                frozenset(), leaves, ied.skipped,
            )
            for leaf in leaves:
                address = f"{ld_name}/{ln_name}.{leaf['address']}"
                if address in used_addresses:
                    ied.skipped.append({
                        "address": address,
                        "reason": "duplicate address",
                    })
                    continue
                used_addresses.add(address)

                rel_path = tuple(leaf["address"].split("."))
                description = _lookup(descriptions, rel_path)
                unit = _lookup(units, rel_path)

                raw_name = "_".join(
                    ([ld_name] if prefix_ld else []) + [ln_name, *rel_path]
                )
                point_name = _unique_name(_slug(raw_name), used_names)

                data_type = leaf["data_type"]
                fc = leaf["fc"] or "ST"
                access = _FC_ACCESS.get(fc, "r")
                generator_type, generator_config = _generator_for(
                    data_type, fc, access
                )

                point: dict[str, Any] = {
                    "name": point_name,
                    "address": address,
                    "data_type": data_type,
                    "unit": unit,
                    "description": description or f"{ln_name}.{leaf['address']}",
                    "access": access,
                    "generator_type": generator_type,
                }
                if generator_type == "random_walk":
                    point["generator_config"] = generator_config
                    point["min_value"] = 0
                    point["max_value"] = 100
                else:
                    point["fixed_value"] = _default_fixed_value(data_type)
                if leaf["value_map"]:
                    point["value_map"] = dict(leaf["value_map"])

                ied.points.append(point)


def _parse_ied(
    ied_elem: ET.Element,
    templates: _TypeTemplates,
) -> SCLIED:
    ied = SCLIED(
        name=_attr(ied_elem, "name") or "IED",
        description=_attr(ied_elem, "desc"),
        manufacturer=_attr(ied_elem, "manufacturer"),
        model=_attr(ied_elem, "type"),
        config_version=_attr(ied_elem, "configVersion"),
    )

    ldevices: list[ET.Element] = []
    for access_point in _children(ied_elem, "AccessPoint"):
        for server in _children(access_point, "Server"):
            ldevices.extend(_children(server, "LDevice"))

    if not ldevices:
        ied.skipped.append({
            "address": ied.name,
            "reason": "no AccessPoint/Server/LDevice found",
        })
        return ied

    # 多个 LD 时点名加 LD 前缀，避免不同 LD 下同名 LN 冲突
    prefix_ld = len({_attr(ld, "inst") or "LD0" for ld in ldevices}) > 1
    used_names: set[str] = set()
    used_addresses: set[str] = set()

    for ldevice in ldevices:
        _expand_ldevice(templates, ldevice, ied, prefix_ld, used_names, used_addresses)

    return ied


# ---------------------------------------------------------------------------
#  Public API
# ---------------------------------------------------------------------------


def parse_scl(xml: str | bytes, source_name: str = "") -> SCLDocument:
    """解析 SCL XML 文本/字节，返回文档模型。

    :raises SCLParseError: XML 非法或根节点不是 ``SCL``
    """
    try:
        root = ET.fromstring(xml)
    except ET.ParseError as exc:
        raise SCLParseError(f"invalid XML: {exc}") from exc

    if _local(root.tag) != "SCL":
        raise SCLParseError(
            f"not an SCL document: root element is <{_local(root.tag)}>"
        )

    header_elem = _child(root, "Header")
    header: dict[str, str] = {}
    if header_elem is not None:
        for key in ("id", "version", "revision", "toolID", "nameStructure"):
            value = _attr(header_elem, key)
            if value:
                header[key] = value

    templates = _TypeTemplates(root)
    document = SCLDocument(header=header, source=source_name)

    for ied_elem in _children(root, "IED"):
        document.ieds.append(_parse_ied(ied_elem, templates))

    return document


def parse_scl_file(path: str | Path) -> SCLDocument:
    """读取并解析 SCL 文件（.icd/.cid/.scd/.scl，容忍 BOM）。"""
    file_path = Path(path)
    try:
        raw = file_path.read_bytes()
    except OSError as exc:
        raise SCLParseError(f"cannot read '{file_path}': {exc}") from exc
    return parse_scl(raw, source_name=str(file_path))


def ied_to_template(ied: SCLIED, document: SCLDocument | None = None) -> dict[str, Any]:
    """单个 IED → ProtoForge 模板 JSON（可直接写入 templates 目录）。"""
    header = document.header if document else {}
    source = document.source if document else ""

    name = ied.description or ied.name
    template: dict[str, Any] = {
        "id": f"iec61850-scl-{_slug(ied.name)}"[:80],
        "name": name,
        "protocol": "iec61850",
        "description": (
            ied.description
            or f"{ied.name} — imported from IEC 61850 SCL"
        ),
        "manufacturer": ied.manufacturer or "IEC 61850",
        "model": ied.model or ied.name,
        "points": ied.points,
        "protocol_config": {"ied_name": ied.name},
        "tags": ["iec61850", "scl"] + ([_slug(ied.manufacturer)] if ied.manufacturer else []),
    }

    notes = [
        f"source: {source}" if source else "source: IEC 61850 SCL",
        f"ied: {ied.name}",
        f"configVersion: {ied.config_version}" if ied.config_version else "",
        f"scl: version={header.get('version', '?')} revision={header.get('revision', '?')}",
        f"logical devices: {', '.join(ied.logical_devices) or '-'}",
        f"logical nodes: {ied.logical_nodes}",
        f"points: {len(ied.points)} imported, {len(ied.skipped)} skipped",
    ]
    template["notes"] = "; ".join(note for note in notes if note)
    return template


def build_report(
    document: SCLDocument,
    ied: SCLIED | None = None,
) -> dict[str, Any]:
    """转换报告（导入/跳过统计与逐条原因）。"""
    targets = [ied] if ied is not None else document.ieds
    report: dict[str, Any] = {
        "source": document.source,
        "scl_header": dict(document.header),
        "ieds": document.ied_names,
        "total_imported": sum(len(item.points) for item in targets),
        "total_skipped": sum(len(item.skipped) for item in targets),
        "details": [
            {
                "ied": item.name,
                "description": item.description,
                "manufacturer": item.manufacturer,
                "model": item.model,
                "logical_devices": list(item.logical_devices),
                "logical_nodes": item.logical_nodes,
                "imported": len(item.points),
                "skipped": item.skipped,
                "skip_reasons": item.skip_reasons,
            }
            for item in targets
        ],
    }
    if ied is not None:
        report["ied"] = ied.name
        report["imported"] = len(ied.points)
        report["skipped"] = ied.skipped
        report["skip_reasons"] = ied.skip_reasons
    return report


def scl_inspection(document: SCLDocument) -> dict[str, Any]:
    """解析预览（供 Web 导入向导展示 IED 列表、点数/跳过统计与点表摘要）。"""
    return {
        "source": document.source,
        "header": dict(document.header),
        "ieds": [
            {
                "name": ied.name,
                "description": ied.description,
                "manufacturer": ied.manufacturer,
                "model": ied.model,
                "config_version": ied.config_version,
                "logical_devices": list(ied.logical_devices),
                "logical_nodes": ied.logical_nodes,
                "points": len(ied.points),
                "skipped": len(ied.skipped),
                "skip_reasons": ied.skip_reasons,
                "preview_points": ied.points[:30],
                "preview_truncated": len(ied.points) > 30,
            }
            for ied in document.ieds
        ],
    }


def scl_to_template(
    xml: str | bytes,
    *,
    ied_name: str = "",
    source_name: str = "",
) -> tuple[dict[str, Any], dict[str, Any]]:
    """便捷入口：SCL 文本 → (单个 IED 模板, 报告)。

    :param ied_name: 指定 IED（大小写不敏感）；为空时取第一个 IED
    :raises SCLParseError: 解析失败或找不到指定 IED
    """
    document = parse_scl(xml, source_name=source_name)
    if not document.ieds:
        raise SCLParseError("SCL document contains no <IED>")

    if ied_name:
        ied = document.get_ied(ied_name)
        if ied is None:
            raise SCLParseError(
                f"IED '{ied_name}' not found (available: {', '.join(document.ied_names)})"
            )
    else:
        ied = document.ieds[0]

    return ied_to_template(ied, document), build_report(document, ied)
