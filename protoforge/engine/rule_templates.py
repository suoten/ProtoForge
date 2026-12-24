"""联动模板库（Linkage Templates）—— 参数化的行业联动规则半成品.

目标（v1.23.0）：让"觅乐式"的设备联动需求开箱即用——用户选模板 → 填 3~4 个参数
（源设备/测点、阈值、目标设备/动作）→ 直接生成可运行的协同规则，无需理解规则引擎字段。

设计要点:
    - 每个模板 = ``params``（参数清单，供前端渲染表单）+ ``build``（参数 → 规则 dict 列表）
    - 工业防抖语义（回差 hysteresis / 延时确认 confirm_seconds / cooldown）由模板**预填**，
      用户不需要理解这些字段也能得到"泵不频繁启停、报警不误报"的正确行为
    - 一个模板可产出多条规则（如 加药联动 = 启泵规则 + 停泵规则），apply 一次性返回
    - 自定义模板（用户"导出为模板"沉淀）与内置模板走同一 apply 接口

规则 dict 与 protoforge.models.scenario.Rule 对齐（rule_type=collaboration + actions 链），
设备 id 在 apply 时由调用方传入（模板内为占位空串）。
"""

from __future__ import annotations

import json
import logging
import uuid
from pathlib import Path
from typing import Any, Callable

logger = logging.getLogger(__name__)


def _custom_store_path() -> Path:
    """自定义模板存放路径：跟随数据库所在 data 目录（备份/迁移一起走）。"""
    try:
        from protoforge.config import get_settings

        db_path = getattr(get_settings(), "db_path", "data/protoforge.db")
        parent = Path(str(db_path).replace("sqlite:///", "").replace("sqlite://", "")).parent
    except Exception as e:
        logger.debug("Failed to resolve data dir from settings (%s), falling back to ./data", e)
        parent = Path("data")
    return parent / "rule_templates.json"

# ---------------------------------------------------------------------------
#  参数表单字段辅助
# ---------------------------------------------------------------------------


def _num(key: str, label_zh: str, label_en: str, default: float, hint_zh: str = "", hint_en: str = "") -> dict[str, Any]:
    return {"key": key, "type": "number", "label_zh": label_zh, "label_en": label_en,
            "default": default, "hint_zh": hint_zh, "hint_en": hint_en}


def _point(key: str, label_zh: str, label_en: str, default: str = "", hint_zh: str = "", hint_en: str = "") -> dict[str, Any]:
    return {"key": key, "type": "point", "label_zh": label_zh, "label_en": label_en,
            "default": default, "hint_zh": hint_zh, "hint_en": hint_en}


def _rule_dict(
    rule_id: str,
    name: str,
    source_point: str,
    condition: dict[str, Any],
    actions: list[dict[str, Any]],
    cooldown: float = 0,
    description: str = "",
) -> dict[str, Any]:
    """构造与 scenario.Rule 对齐的协同规则 dict（设备 id 占位，apply 时填充）。"""
    return {
        "id": rule_id,
        "name": name,
        "rule_type": "collaboration",
        "source_device_id": "",  # apply 时填 source_device_id
        "source_point": source_point,
        "condition": condition,
        "target_device_id": "",  # apply 时填 target_device_id（首动作目标，画布连线用）
        "target_point": actions[0].get("target_point", "") if actions else "",
        "target_value": actions[0].get("value") if actions else None,
        "actions": actions,
        "cooldown": cooldown,
        "enabled": True,
        "description": description,
    }


def _act(target_point: str, value: Any, action_type: str = "set", delay: float = 0.0) -> dict[str, Any]:
    return {"target_device_id": "", "target_point": target_point, "action_type": action_type,
            "value": value, "delay": delay}


# ---------------------------------------------------------------------------
#  内置模板定义
# ---------------------------------------------------------------------------

_BUILT_IN: list[dict[str, Any]] = [
    {
        "id": "dosing-linkage",
        "name": "加药泵联动",
        "name_en": "Dosing Pump Linkage",
        "description": "水质指标（浊度/余氯/pH）超过阈值自动开泵加药，低于回差自动停泵——泵不会频繁启停。",
        "description_en": "Auto-start dosing pump when water quality exceeds threshold; auto-stop below hysteresis band.",
        "category": "水处理",
        "category_en": "Water Treatment",
        "params": [
            _num("start_threshold", "启动阈值", "Start threshold", 10, "超过该值开泵，如浊度 10 NTU", "Start pump above this value"),
            _num("hysteresis", "回差", "Hysteresis", 2, "低于 启动阈值-回差 才停泵，防止频繁启停", "Stop pump below start threshold minus hysteresis"),
            _num("pump_value", "泵频率/开度 %", "Pump speed %", 60),
            _point("source_point", "源测点", "Source point", "turbidity_ntu"),
            _point("target_point", "目标测点（泵）", "Target point (pump)", "dosing_pump_speed"),
        ],
        "build": lambda p, src, tgt: [
            _rule_dict(
                "dosing-start", "加药启动", p.get("source_point") or "turbidity_ntu",
                {"operator": ">", "value": p.get("start_threshold", 10), "hysteresis": p.get("hysteresis", 2)},
                [_act(p.get("target_point") or "dosing_pump_speed", p.get("pump_value", 60))],
                description="超过启动阈值开泵（带回差）",
            ),
            _rule_dict(
                "dosing-stop", "加药停止", p.get("source_point") or "turbidity_ntu",
                {"operator": "<", "value": float(p.get("start_threshold", 10)) - float(p.get("hysteresis", 2)),
                 "hysteresis": p.get("hysteresis", 2)},
                [_act(p.get("target_point") or "dosing_pump_speed", 0)],
                description="低于 启动阈值-回差 停泵（回差复位后才能再启动）",
            ),
        ],
    },
    {
        "id": "alarm-confirm",
        "name": "超限报警 + 延时确认",
        "name_en": "Alarm with Delay Confirm",
        "description": "测值超过阈值且持续 N 秒才报警——瞬时毛刺不误报。",
        "description_en": "Raise alarm only when value exceeds threshold for N seconds — spikes don't false-alarm.",
        "category": "报警",
        "category_en": "Alarm",
        "params": [
            _num("threshold", "报警阈值", "Alarm threshold", 80),
            _num("confirm_seconds", "持续确认秒数", "Confirm seconds", 5, "条件持续满足 N 秒才触发", "Trigger only after condition holds N seconds"),
            _num("cooldown", "报警冷却秒数", "Cooldown seconds", 30),
            _point("source_point", "源测点", "Source point", "value"),
            _point("target_point", "报警测点", "Alarm point", "alarm"),
        ],
        "build": lambda p, src, tgt: [
            _rule_dict(
                "alarm-confirm", "超限报警", p.get("source_point") or "value",
                {"operator": ">", "value": p.get("threshold", 80), "confirm_seconds": p.get("confirm_seconds", 5)},
                [_act(p.get("target_point") or "alarm", "true")],
                cooldown=p.get("cooldown", 30),
                description="超限且持续确认秒数才报警（防误报）",
            ),
        ],
    },
    {
        "id": "level-two-limit",
        "name": "液位双限位控制",
        "name_en": "Level Two-Limit Control",
        "description": "液位超高限启动排水/停进水，超低限恢复——双限位回差控制。",
        "description_en": "Start drain above high limit, restore below low limit, with hysteresis.",
        "category": "水处理",
        "category_en": "Water Treatment",
        "params": [
            _num("high_limit", "高限", "High limit", 80),
            _num("low_limit", "低限", "Low limit", 20),
            _num("hysteresis", "回差", "Hysteresis", 2),
            _point("source_point", "源测点（液位）", "Source point (level)", "level"),
            _point("target_point", "目标测点（泵/阀）", "Target point (pump/valve)", "pump_run"),
        ],
        "build": lambda p, src, tgt: [
            _rule_dict(
                "level-high", "液位超高启动", p.get("source_point") or "level",
                {"operator": ">", "value": p.get("high_limit", 80), "hysteresis": p.get("hysteresis", 2)},
                [_act(p.get("target_point") or "pump_run", 1)],
                description="超过高限启动",
            ),
            _rule_dict(
                "level-low", "液位超低停止", p.get("source_point") or "level",
                {"operator": "<", "value": p.get("low_limit", 20), "hysteresis": p.get("hysteresis", 2)},
                [_act(p.get("target_point") or "pump_run", 0)],
                description="低于低限停止",
            ),
        ],
    },
    {
        "id": "temp-hysteresis",
        "name": "恒温回差控制",
        "name_en": "Thermostat Hysteresis Control",
        "description": "温度超过设定值+回差开制冷，低于设定值-回差关——空调/冷机标准控制回路。",
        "description_en": "Cooling on above setpoint+hysteresis, off below setpoint-hysteresis.",
        "category": "通用控制",
        "category_en": "Control",
        "params": [
            _num("setpoint", "设定温度", "Setpoint", 25),
            _num("hysteresis", "回差", "Hysteresis", 1),
            _point("source_point", "源测点（温度）", "Source point (temp)", "temperature"),
            _point("target_point", "目标测点（制冷）", "Target point (cooling)", "cooler_on"),
        ],
        "build": lambda p, src, tgt: [
            _rule_dict(
                "cool-on", "制冷开启", p.get("source_point") or "temperature",
                {"operator": ">", "value": float(p.get("setpoint", 25)) + float(p.get("hysteresis", 1)),
                 "hysteresis": p.get("hysteresis", 1)},
                [_act(p.get("target_point") or "cooler_on", "true")],
                description="超过 设定值+回差 开制冷",
            ),
            _rule_dict(
                "cool-off", "制冷关闭", p.get("source_point") or "temperature",
                {"operator": "<", "value": float(p.get("setpoint", 25)) - float(p.get("hysteresis", 1)),
                 "hysteresis": p.get("hysteresis", 1)},
                [_act(p.get("target_point") or "cooler_on", "false")],
                description="低于 设定值-回差 关制冷",
            ),
        ],
    },
    {
        "id": "linkage-stop",
        "name": "故障联动停机",
        "name_en": "Fault Linkage Stop",
        "description": "故障信号出现 → 停机 → 延迟后频率归零（多动作链）。",
        "description_en": "On fault signal: stop device, then zero the frequency after a delay (action chain).",
        "category": "安全联动",
        "category_en": "Safety",
        "params": [
            _point("fault_point", "故障测点", "Fault point", "fault"),
            _num("fault_value", "故障值", "Fault value", 1),
            _point("stop_point", "停机测点", "Stop point", "running"),
            _point("freq_point", "频率测点", "Frequency point", "freq"),
            _num("delay_seconds", "停机后延迟秒数", "Delay seconds", 2),
        ],
        "build": lambda p, src, tgt: [
            _rule_dict(
                "fault-stop", "故障停机", p.get("fault_point") or "fault",
                {"operator": "==", "value": p.get("fault_value", 1)},
                [
                    _act(p.get("stop_point") or "running", "false"),
                    _act(p.get("freq_point") or "freq", 0, "set", p.get("delay_seconds", 2)),
                ],
                cooldown=10,
                description="故障→停机→延迟归零频率",
            ),
        ],
    },
    {
        "id": "pressure-release",
        "name": "压力超限卸放",
        "name_en": "Pressure Relief",
        "description": "压力超阈值打开泄压阀，保持 N 秒后自动关闭（带回差防抖）。",
        "description_en": "Open relief valve above threshold, auto-close after N seconds.",
        "category": "安全联动",
        "category_en": "Safety",
        "params": [
            _num("threshold", "压力阈值", "Pressure threshold", 2.5),
            _num("hold_seconds", "泄放保持秒数", "Hold seconds", 30),
            _num("hysteresis", "回差", "Hysteresis", 0.2),
            _point("source_point", "源测点（压力）", "Source point (pressure)", "pressure"),
            _point("valve_point", "泄压阀测点", "Valve point", "valve"),
        ],
        "build": lambda p, src, tgt: [
            _rule_dict(
                "pressure-release", "压力泄放", p.get("source_point") or "pressure",
                {"operator": ">", "value": p.get("threshold", 2.5), "hysteresis": p.get("hysteresis", 0.2)},
                [
                    _act(p.get("valve_point") or "valve", 1),
                    _act(p.get("valve_point") or "valve", 0, "set", p.get("hold_seconds", 30)),
                ],
                description="超压开阀→保持→自动关闭",
            ),
        ],
    },
    {
        "id": "flow-proportional",
        "name": "比例投加联动",
        "name_en": "Proportional Dosing",
        "description": "加药量 = 流量 × 投加系数（表达式联动）——流量变化自动重算投加量。",
        "description_en": "Dosing = flow × dosing factor (expression linkage), recalculated on flow change.",
        "category": "水处理",
        "category_en": "Water Treatment",
        "params": [
            _num("factor", "投加系数", "Dosing factor", 0.05),
            _num("min_delta", "流量变化灵敏度", "Flow min delta", 0.1, "流量变化小于该值不重算", "Recalculate only when flow changes more than this"),
            _point("source_point", "源测点（流量）", "Source point (flow)", "flow_rate"),
            _point("target_point", "目标测点（投加量）", "Target point (dosing)", "dosing_flow"),
        ],
        "build": lambda p, src, tgt: [
            _rule_dict(
                "flow-proportional", "比例投加", p.get("source_point") or "flow_rate",
                {"operator": "changed", "value": p.get("min_delta", 0.1)},
                [{"target_device_id": "", "target_point": p.get("target_point") or "dosing_flow",
                  "action_type": "expression", "value": f"value * {p.get('factor', 0.05)}", "delay": 0}],
                description="投加量 = 流量 × 投加系数（流量变化自动重算）",
            ),
        ],
    },
    {
        "id": "dual-condition-interlock",
        "name": "双条件互锁联动",
        "name_en": "Dual-Condition Interlock",
        "description": "两个测点同时满足条件才动作（AND 互锁），如 温度高 且 压力低 才停机。",
        "description_en": "Act only when two conditions are both met (AND logic).",
        "category": "通用控制",
        "category_en": "Control",
        "params": [
            _num("cond_a_value", "条件一阈值", "Condition A threshold", 30),
            _num("cond_b_value", "条件二阈值", "Condition B threshold", 1),
            _point("source_point", "源测点", "Source point", "value"),
            _point("target_point", "目标测点", "Target point", "alarm"),
            _point("target_value", "目标值", "Target value", "true"),
        ],
        "build": lambda p, src, tgt: [
            _rule_dict(
                "dual-interlock", "双条件互锁", p.get("source_point") or "value",
                {"conditions": [
                    {"operator": ">", "value": p.get("cond_a_value", 30)},
                    {"operator": "<", "value": p.get("cond_b_value", 1)},
                ], "logic": "and"},
                [_act(p.get("target_point") or "alarm", p.get("target_value", "true"))],
                cooldown=15,
                description="双条件同时满足才触发（多条件 AND）",
            ),
        ],
    },
    {
        "id": "value-scale",
        "name": "信号变换联动",
        "name_en": "Signal Scale Linkage",
        "description": "把源测值按 系数×源值+偏移 写入目标点位（量程换算/单位换算）。",
        "description_en": "Write target point = source value × factor + offset (range/unit conversion).",
        "category": "通用控制",
        "category_en": "Control",
        "params": [
            _num("factor", "系数", "Factor", 1.5),
            _num("offset", "偏移", "Offset", 0),
            _point("source_point", "源测点", "Source point", "value"),
            _point("target_point", "目标测点", "Target point", "scaled_value"),
        ],
        "build": lambda p, src, tgt: [
            _rule_dict(
                "value-scale", "信号变换", p.get("source_point") or "value",
                {"operator": "changed", "value": 0.01},
                [{"target_device_id": "", "target_point": p.get("target_point") or "scaled_value",
                  "action_type": "expression", "value": f"value * {p.get('factor', 1.5)} + {p.get('offset', 0)}", "delay": 0}],
                description="目标值 = 源值 × 系数 + 偏移",
            ),
        ],
    },
]


# ---------------------------------------------------------------------------
#  自定义模板（用户"导出为模板"沉淀）持久化
# ---------------------------------------------------------------------------


def _load_custom_templates() -> list[dict[str, Any]]:
    try:
        path = _custom_store_path()
        if path.exists():
            return json.loads(path.read_text(encoding="utf-8"))
    except Exception as e:
        logger.warning("Failed to load custom rule templates: %s", e)
    return []


def _save_custom_templates(templates: list[dict[str, Any]]) -> None:
    path = _custom_store_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(templates, ensure_ascii=False, indent=2), encoding="utf-8")


def save_custom_template(template: dict[str, Any]) -> dict[str, Any]:
    """保存自定义模板。template 需含 id/name/rule；params 自动从 rule 提取常用参数。"""
    templates = _load_custom_templates()
    tid = template.get("id") or f"custom-{uuid.uuid4().hex[:8]}"
    template = {**template, "id": tid, "builtin": False}
    templates = [t for t in templates if t.get("id") != tid]
    templates.append(template)
    _save_custom_templates(templates)
    return template


def delete_custom_template(template_id: str) -> bool:
    templates = _load_custom_templates()
    remaining = [t for t in templates if t.get("id") != template_id]
    if len(remaining) == len(templates):
        return False
    _save_custom_templates(remaining)
    return True


def _default_param_paths(rule: dict[str, Any]) -> list[dict[str, str]]:
    """从规则 dict 提取默认可调参数路径（阈值 / 目标值 / 冷却）。"""
    paths = [{"key": "threshold", "label_zh": "触发阈值", "label_en": "Threshold",
              "path": "condition.value", "default": rule.get("condition", {}).get("value", 0)}]
    actions = rule.get("actions") or []
    if actions:
        paths.append({"key": "target_value", "label_zh": "动作值", "label_en": "Action value",
                      "path": "actions.0.value", "default": actions[0].get("value")})
    paths.append({"key": "cooldown", "label_zh": "冷却秒数", "label_en": "Cooldown",
                  "path": "cooldown", "default": rule.get("cooldown", 0)})
    return paths


def extract_template_from_rule(rule: dict[str, Any], name: str = "", description: str = "") -> dict[str, Any]:
    """把用户调好的规则转成可复用的自定义模板（P2「导出为模板」）。

    规则里的 source/target 设备 id 清空（apply 时重选），常用参数暴露为可调项。
    """
    stripped = json.loads(json.dumps(rule, ensure_ascii=False, default=str))  # deep copy
    stripped["source_device_id"] = ""
    stripped["target_device_id"] = ""
    for act in stripped.get("actions") or []:
        act["target_device_id"] = ""
    return {
        "id": f"custom-{uuid.uuid4().hex[:8]}",
        "name": name or rule.get("name") or "自定义联动",
        "name_en": name or rule.get("name") or "Custom Linkage",
        "description": description or f"由规则「{rule.get('name', '')}」导出",
        "description_en": description or f"Exported from rule '{rule.get('name', '')}'",
        "category": "我的模板",
        "category_en": "My Templates",
        "params": _default_param_paths(stripped),
        "rule": stripped,
        "builtin": False,
    }


# ---------------------------------------------------------------------------
#  列表 / 套用
# ---------------------------------------------------------------------------

def list_templates() -> list[dict[str, Any]]:
    """返回全部模板元信息（内置 + 自定义，不含 build 函数）。"""
    result: list[dict[str, Any]] = []
    for t in _BUILT_IN:
        result.append({
            "id": t["id"], "name": t["name"], "name_en": t.get("name_en", t["name"]),
            "description": t["description"], "description_en": t.get("description_en", t["description"]),
            "category": t["category"], "category_en": t.get("category_en", t["category"]),
            "params": t["params"], "builtin": True,
        })
    for t in _load_custom_templates():
        result.append({
            "id": t.get("id"), "name": t.get("name", t.get("id")),
            "name_en": t.get("name_en", t.get("name", "")),
            "description": t.get("description", ""), "description_en": t.get("description_en", ""),
            "category": t.get("category", "我的模板"), "category_en": t.get("category_en", "My Templates"),
            "params": t.get("params", []), "builtin": False,
        })
    return result


def get_template(template_id: str) -> dict[str, Any] | None:
    for t in _BUILT_IN:
        if t["id"] == template_id:
            return t
    for t in _load_custom_templates():
        if t.get("id") == template_id:
            return t
    return None


def _set_by_path(obj: Any, path: str, value: Any) -> None:
    """按点分路径写入嵌套结构（如 actions.0.value）。"""
    parts = path.split(".")
    cur = obj
    for part in parts[:-1]:
        if isinstance(cur, list):
            cur = cur[int(part)]
        else:
            cur = cur.setdefault(part, {})
    last = parts[-1]
    if isinstance(cur, list):
        cur[int(last)] = value
    else:
        cur[last] = value


def apply_template(
    template_id: str,
    params: dict[str, Any] | None,
    source_device_id: str,
    target_device_id: str,
    source_device_name: str = "",
    target_device_name: str = "",
) -> list[dict[str, Any]]:
    """套用模板生成规则 dict 列表（可直接存入 scenario.rules）。

    :param params: 用户填写的参数（缺省项用模板默认值）
    :param source_device_id/target_device_id: 画布上选择的源/目标设备 id
    """
    template = get_template(template_id)
    if not template:
        raise KeyError(f"Rule template not found: {template_id}")
    if not source_device_id:
        raise ValueError("source_device_id is required to apply a rule template")

    merged: dict[str, Any] = {}
    for p in template.get("params", []):
        merged[p["key"]] = p.get("default")
    for k, v in (params or {}).items():
        if v is not None and v != "":
            merged[k] = v

    if template.get("builtin") or "build" in template:
        build: Callable[..., list[dict[str, Any]]] = template["build"]
        rules = build(merged, source_device_id, target_device_id)
    else:
        # 自定义模板：规则骨架 + 参数路径替换
        rule = json.loads(json.dumps(template["rule"], ensure_ascii=False, default=str))
        for p in template.get("params", []):
            v = merged.get(p["key"])
            if v is not None:
                _set_by_path(rule, p["path"], v)
        rules = [rule]

    src = source_device_id or ""
    tgt = target_device_id or src
    for r in rules:
        r["source_device_id"] = src
        r["target_device_id"] = r.get("target_device_id") or tgt
        if not r.get("target_device_id"):
            r["target_device_id"] = tgt
        for act in r.get("actions") or []:
            act["target_device_id"] = act.get("target_device_id") or tgt
        # 规则名带设备名，画布/列表里能对上号
        if source_device_name and r.get("name"):
            r["name"] = f"{r['name']}({source_device_name}→{target_device_name or target_device_id})"

    # 参数校验：规则必须能通过 scenario.Rule pydantic 校验
    from protoforge.models.scenario import Rule

    validated: list[dict[str, Any]] = []
    for r in rules:
        try:
            validated.append(Rule(**r).model_dump(exclude_none=True))
        except Exception as e:
            raise ValueError(f"Template '{template_id}' produced invalid rule: {e}") from e
    return validated
