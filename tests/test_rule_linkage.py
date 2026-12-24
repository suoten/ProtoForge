"""联动模板库 + 工业防抖语义（回差/延时确认）测试 —— v1.23.0.

覆盖:
    - DeviceCollaboration 回差 hysteresis（触发→未复位不重触发→复位→再触发）
    - DeviceCollaboration 延时确认 confirm_seconds（持续满足才触发、毛刺被吞）
    - 内置联动模板：列表、套用（dosing-linkage 双规则、linkage-stop 多动作链、
      flow-proportional 表达式）且产物通过 scenario.Rule pydantic 校验
    - 自定义模板：从规则导出 → 参数路径替换套用 → 删除
"""

from __future__ import annotations

import asyncio

import pytest

from protoforge.simulation.collaboration import (
    CollaborationAction,
    CollaborationRule,
    DeviceCollaboration,
)
from protoforge.engine import rule_templates as rt


# ---------------------------------------------------------------------------
#  回差 hysteresis
# ---------------------------------------------------------------------------


def _make_collab(state: dict):
    """构造最小协同引擎：state['t'] 为源点位值，写入记录在 state['writes']。"""

    async def on_write(dev, point, value):
        state["writes"].append((dev, point, value))
        return True

    def on_read(dev, point):
        if (dev, point) == ("src", "p"):
            return state["t"]
        return None

    return DeviceCollaboration(on_write_point=on_write, on_read_point=on_read)


def _drive(collab: DeviceCollaboration, state: dict, values: list):
    async def run():
        out = []
        for v in values:
            state["t"] = v
            n = await collab.tick()
            out.append((n, list(state["writes"])))
            state["writes"].clear()
        return out

    return asyncio.run(run())


def test_hysteresis_rearm_cycle():
    state = {"t": 0.0, "writes": []}
    collab = _make_collab(state)
    collab.add_rule(CollaborationRule(
        id="r1", source_device_id="src", source_point="p",
        condition={"operator": ">", "value": 80, "hysteresis": 2},
        actions=[CollaborationAction(target_device_id="tgt", target_point="pump", action_type="set", value=1)],
    ))
    result = _drive(collab, state, [81, 82, 79, 77, 81])
    # 81 触发；82 未回差复位不触发；79 未低于 78 不复位；77 复位但不触发；81 再次触发
    assert [r[0] for r in result] == [1, 0, 0, 0, 1]
    assert result[0][1] == [("tgt", "pump", 1)]
    assert result[4][1] == [("tgt", "pump", 1)]


def test_hysteresis_below_side():
    state = {"t": 50.0, "writes": []}
    collab = _make_collab(state)
    collab.add_rule(CollaborationRule(
        id="r2", source_device_id="src", source_point="p",
        condition={"operator": "<", "value": 20, "hysteresis": 5},
        actions=[CollaborationAction(target_device_id="tgt", target_point="pump", action_type="set", value=0)],
    ))
    result = _drive(collab, state, [15, 18, 26, 22, 15])
    # 15 触发；18 未复位（需 > 25）；26 复位；22 不触发；15 再触发
    assert [r[0] for r in result] == [1, 0, 0, 0, 1]


# ---------------------------------------------------------------------------
#  延时确认 confirm_seconds
# ---------------------------------------------------------------------------


def test_confirm_seconds_gates_spikes():
    state = {"t": 60.0, "writes": []}
    collab = _make_collab(state)
    collab.add_rule(CollaborationRule(
        id="r3", source_device_id="src", source_point="p",
        condition={"operator": ">", "value": 50, "confirm_seconds": 0.2},
        actions=[CollaborationAction(target_device_id="tgt", target_point="alarm", action_type="set", value=True)],
    ))

    async def run():
        r1 = await collab.tick()          # 开始计时，不触发
        await asyncio.sleep(0.05)
        r2 = await collab.tick()          # 未满 0.2s，不触发
        await asyncio.sleep(0.25)
        r3 = await collab.tick()          # 持续满足超 0.2s → 触发
        state["t"] = 40
        r4 = await collab.tick()          # 条件不满足 → 清空计时
        state["t"] = 60
        r5 = await collab.tick()          # 重新计时，不触发
        return r1, r2, r3, r4, r5

    assert asyncio.run(run()) == (0, 0, 1, 0, 0)


# ---------------------------------------------------------------------------
#  联动模板
# ---------------------------------------------------------------------------


def test_builtin_templates_present():
    templates = rt.list_templates()
    assert len(templates) >= 9
    ids = {t["id"] for t in templates}
    assert "dosing-linkage" in ids
    assert "alarm-confirm" in ids
    # 每个模板都有参数定义
    for t in templates:
        assert t["params"], t["id"]


def test_apply_dosing_linkage_produces_two_rules():
    rules = rt.apply_template("dosing-linkage", {"start_threshold": 12, "hysteresis": 3, "pump_value": 70},
                              "wtp-turbidity", "wtp-chlorine")
    assert len(rules) == 2
    start, stop = rules
    assert start["condition"] == {"operator": ">", "value": 12, "hysteresis": 3}
    assert stop["condition"]["value"] == 9  # start_threshold - hysteresis
    assert start["source_device_id"] == "wtp-turbidity"
    assert start["actions"][0]["target_device_id"] == "wtp-chlorine"
    assert start["actions"][0]["value"] == 70
    assert stop["actions"][0]["value"] == 0


def test_apply_multi_action_and_expression():
    rules = rt.apply_template("linkage-stop", {}, "dev-a", "dev-b")
    assert len(rules[0]["actions"]) == 2
    assert rules[0]["actions"][1]["delay"] == 2

    rules2 = rt.apply_template("flow-proportional", {"factor": 0.08}, "f1", "d1")
    assert rules2[0]["actions"][0]["action_type"] == "expression"
    assert rules2[0]["actions"][0]["value"] == "value * 0.08"


def test_apply_output_passes_rule_model():
    from protoforge.models.scenario import Rule

    for tid in ("dosing-linkage", "alarm-confirm", "level-two-limit", "temp-hysteresis",
                "linkage-stop", "pressure-release", "flow-proportional",
                "dual-condition-interlock", "value-scale"):
        rules = rt.apply_template(tid, {}, "src-dev", "tgt-dev")
        assert rules, tid
        for r in rules:
            Rule(**r)  # pydantic 校验不抛异常


def test_apply_missing_device_rejected():
    with pytest.raises(Exception):
        rt.apply_template("dosing-linkage", {}, "", "")


def test_custom_template_roundtrip(tmp_path, monkeypatch):
    monkeypatch.setattr(rt, "_custom_store_path", lambda: tmp_path / "rule_templates.json")
    base = rt.apply_template("dosing-linkage", {}, "old-src", "old-tgt")[0]
    tpl = rt.extract_template_from_rule(base, name="我的加药")
    saved = rt.save_custom_template(tpl)
    assert saved["id"] == tpl["id"]
    assert any(t["id"] == tpl["id"] for t in rt.list_templates())
    # 套用：设备重选 + 参数路径替换
    rules = rt.apply_template(tpl["id"], {"threshold": 15}, "new-src", "new-tgt")
    assert rules[0]["condition"]["value"] == 15
    assert rules[0]["source_device_id"] == "new-src"
    assert rules[0]["actions"][0]["target_device_id"] == "new-tgt"
    assert rt.delete_custom_template(tpl["id"])
    assert not any(t["id"] == tpl["id"] for t in rt.list_templates())
