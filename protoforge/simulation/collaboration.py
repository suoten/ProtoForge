"""多设备协同联动引擎（Device Collaboration）.

实现设备间的链式联动——"真正的仿真"关键能力。典型场景：

    温度传感器 > 80°C → 触发风扇（set speed=100）→ 风扇转速反馈到主设备
    压力 < 1.0MPa   → 触发报警灯（toggle）→ 报警灯状态联动到 SCADA

核心概念:
    - ``CollaborationRule``: 源设备点位满足条件时，触发一组链式动作
    - ``CollaborationAction``: 对目标设备点位的操作（set/toggle/increment/decrement/delay）
    - ``DeviceCollaboration``: 引擎，评估规则并触发动作链；支持 cooldown 抑制重复触发

工业防抖语义（condition 内置字段，联动模板自动预填，用户无需理解）:
    - ``hysteresis`` 回差: condition {"operator": ">", "value": 80, "hysteresis": 2} ——
      触发一次后需要值退回到 78 以下才重新"武装"，防止阈值附近反复启停（水厂加药/温控刚需）
    - ``confirm_seconds`` 延时确认: condition {"operator": ">", "value": 80, "confirm_seconds": 5} ——
      条件需持续满足 N 秒才触发，瞬时毛刺不误报（报警联动刚需）

设计要点:
    - 与 DeviceInstance 解耦：通过 ``on_write_point`` / ``on_read_point`` 回调交互，
      便于单测（无需启动完整引擎）
    - 延迟动作用 ``asyncio.sleep``，不阻塞其他规则评估
    - cooldown 按规则维度计时，防止同一规则在一个周期内重复触发

典型用法::

    collab = DeviceCollaboration(
        on_write_point=engine.write_device_point,
        on_read_point=_read_fn,
    )
    collab.add_rule(CollaborationRule(
        id="fan-control",
        source_device_id="temp-sensor",
        source_point="temperature",
        condition={"operator": ">", "value": 80},
        actions=[CollaborationAction(
            target_device_id="fan", target_point="speed",
            action_type="set", value=100,
        )],
        cooldown=5.0,
    ))
    await collab.tick()  # 在引擎 tick 循环中调用
"""

from __future__ import annotations

import asyncio
import logging
import time
from collections.abc import Awaitable, Callable
from typing import Any, Literal

from pydantic import BaseModel, Field

logger = logging.getLogger(__name__)

_UNSET = object()  # "changed" 条件首次评估的哨兵（区别于 None 值）

# 回调类型
WritePointCallback = Callable[[str, str, Any], Awaitable[bool]]
ReadPointCallback = Callable[[str, str], Any]
InjectFaultCallback = Callable[[str, dict[str, Any]], Awaitable[str | None]]  # (device_id, fault_config) -> fault_id


# ---------------------------------------------------------------------------
#  数据模型
# ---------------------------------------------------------------------------


class CollaborationAction(BaseModel):
    """协同动作：对目标设备点位的一次操作。"""

    target_device_id: str
    target_point: str = ""  # inject_fault 动作可为空（作用于整个设备）
    action_type: Literal["set", "toggle", "increment", "decrement", "delay", "inject_fault", "expression"] = "set"
    value: Any = None  # set 的目标值 / increment&decrement 的步长（默认 1）/ inject_fault 的故障配置 dict /
    # expression 的表达式字符串（如 "value * 0.8"，value=源点位当前值，current=目标点位当前值）
    delay: float = 0.0  # 秒；>0 时在该动作前等待，用于链式延迟


class CollaborationRule(BaseModel):
    """协同规则：源点位满足条件 → 触发链式动作。"""

    id: str
    name: str = ""
    source_device_id: str
    source_point: str
    condition: dict[str, Any] = Field(default_factory=dict)
    actions: list[CollaborationAction] = Field(default_factory=list)
    cooldown: float = 0.0  # 秒；>0 时两次触发间至少间隔该时长
    enabled: bool = True


# ---------------------------------------------------------------------------
#  条件评估
# ---------------------------------------------------------------------------


def evaluate_condition(value: Any, condition: dict[str, Any]) -> bool:
    """评估点位值是否满足条件。

    支持的 operator:
        ``>`` ``<`` ``>=`` ``<=`` ``==`` ``!=`` ``between`` ``in`` ``not_in``

    condition 示例::

        {"operator": ">", "value": 80}
        {"operator": "between", "value": [10, 50]}
        {"operator": "in", "value": [1, 2, 3]}
    """
    if not condition:
        return False
    op = str(condition.get("operator", "")).strip().lower()
    target = condition.get("value")

    try:
        if op == ">":
            return value is not None and value > target
        if op == "<":
            return value is not None and value < target
        if op == ">=":
            return value is not None and value >= target
        if op == "<=":
            return value is not None and value <= target
        if op == "==":
            return value == target
        if op == "!=":
            return value != target
        if op == "between":
            if not isinstance(target, (list, tuple)) or len(target) != 2:
                return False
            return value is not None and target[0] <= value <= target[1]
        if op == "in":
            return value in (target or [])
        if op == "not_in":
            return value not in (target or [])
    except TypeError:
        # 类型不兼容的比较（如 None > 80）→ 不满足
        return False

    logger.warning("Unknown collaboration operator: %s", op)
    return False


# ---------------------------------------------------------------------------
#  协同引擎
# ---------------------------------------------------------------------------


class DeviceCollaboration:
    """多设备协同联动引擎。

    :param on_write_point: 异步回调 ``(device_id, point_name, value) -> bool``，
        用于写入目标设备点位（通常绑定 ``engine.write_device_point``）。
    :param on_read_point: 同步回调 ``(device_id, point_name) -> Any``，
        用于读取源设备点位值。返回 None 表示读取失败/设备不存在。
    """

    def __init__(
        self,
        on_write_point: WritePointCallback,
        on_read_point: ReadPointCallback,
        on_inject_fault: InjectFaultCallback | None = None,
    ):
        self._on_write = on_write_point
        self._on_read = on_read_point
        self._on_inject_fault = on_inject_fault
        self._rules: list[CollaborationRule] = []
        self._last_trigger: dict[str, float] = {}  # rule_id -> last trigger timestamp
        self._last_source_values: dict[str, Any] = {}  # rule_id -> 源点位上次值（"changed" 条件用）
        # v1.23.0 工业防抖语义: 回差武装位 + 延时确认起始时刻（均按规则维度）
        self._armed: dict[str, bool] = {}  # rule_id -> True=可触发（回差语义）
        self._cond_since: dict[str, float | None] = {}  # rule_id -> 条件开始持续满足的时刻（延时确认用）

    def add_rule(self, rule: CollaborationRule) -> None:
        self._rules.append(rule)
        logger.info("Collaboration rule added: %s (%s)", rule.id, rule.name)

    def remove_rule(self, rule_id: str) -> None:
        self._rules = [r for r in self._rules if r.id != rule_id]
        self._last_trigger.pop(rule_id, None)
        self._last_source_values.pop(rule_id, None)
        self._armed.pop(rule_id, None)
        self._cond_since.pop(rule_id, None)

    @property
    def rules(self) -> list[CollaborationRule]:
        return list(self._rules)

    async def tick(self) -> int:
        """评估所有规则并触发满足条件的动作链。

        :return: 本次 tick 触发的规则数量。
        """
        if not self._rules:
            return 0

        triggered = 0
        now = time.time()
        for rule in self._rules:
            if not rule.enabled:
                continue
            # cooldown 检查
            if rule.cooldown > 0:
                last = self._last_trigger.get(rule.id, 0.0)
                if now - last < rule.cooldown:
                    continue

            try:
                source_value = self._on_read(rule.source_device_id, rule.source_point)
            except Exception as e:
                logger.debug("Collaboration read failed for %s.%s: %s", rule.source_device_id, rule.source_point, e)
                continue

            if source_value is None:
                continue

            # FIXED(社区反馈 2026-12-23): 新增 "changed" 条件（值变化触发/边沿触发）——
            # 反馈值跟随设定值类联动需要在源值变化时才重算（如 泵频率设定变化→反馈重算）。
            # condition: {"operator": "changed", "value": <最小变化量, 缺省 0=任意变化>}。
            # 规则首次注册的第一次 tick 视为变化（完成联动初始化）。
            op = str((rule.condition or {}).get("operator", "")).strip().lower()
            if op == "changed":
                prev = self._last_source_values.get(rule.id, _UNSET)
                self._last_source_values[rule.id] = source_value
                try:
                    min_delta = float(rule.condition.get("value", 0) or 0)
                except (TypeError, ValueError):
                    min_delta = 0.0
                if prev is _UNSET:
                    pass  # 首次评估：视为变化，完成联动初始化
                elif prev == source_value:
                    continue
                elif min_delta > 0:
                    try:
                        if abs(float(source_value) - float(prev)) < min_delta:
                            continue
                    except (TypeError, ValueError):
                        pass
            # FIXED(社区反馈 2026-12-23): 协同规则支持多条件 AND/OR
            # （condition: {"conditions": [{operator, value}, ...], "logic": "and|or"}，
            #   与 scenario 引擎阈值规则的多条件格式一致）
            elif True:
                # v1.23.0: 条件评估 + 工业防抖语义（回差 hysteresis / 延时确认 confirm_seconds）
                condition = rule.condition if isinstance(rule.condition, dict) else {}
                raw_pass = self._evaluate_rule_conditions(source_value, condition)
                confirm_seconds = self._get_number(condition, "confirm_seconds")
                hysteresis = self._get_number(condition, "hysteresis")

                if not raw_pass:
                    self._cond_since[rule.id] = None
                    # 回差复位：值越过阈值±回差后重新武装（下次满足条件才真正触发）
                    if hysteresis > 0 and not self._armed.get(rule.id, True):
                        if self._hysteresis_reset(source_value, condition, hysteresis):
                            self._armed[rule.id] = True
                    continue

                if confirm_seconds > 0:
                    # 延时确认：条件需持续满足 N 秒才触发，瞬时毛刺直接被吞掉
                    since = self._cond_since.get(rule.id)
                    if since is None:
                        self._cond_since[rule.id] = now
                        continue
                    if now - since < confirm_seconds:
                        continue
                    self._cond_since[rule.id] = None

                if hysteresis > 0:
                    # 回差：触发后进入"未武装"状态，直到值退回阈值±回差之外才允许再次触发
                    if not self._armed.get(rule.id, True):
                        continue
                    self._armed[rule.id] = False

            # 满足条件 → 触发动作链
            self._last_trigger[rule.id] = now
            triggered += 1
            logger.info(
                "Collaboration rule %s triggered: %s.%s=%s %s",
                rule.id, rule.source_device_id, rule.source_point, source_value, rule.condition,
            )
            try:
                await self._trigger_chain(rule, source_value)
            except Exception as e:
                logger.warning("Collaboration rule %s chain error: %s", rule.id, e)

        return triggered

    def _evaluate_rule_conditions(self, value: Any, condition: dict[str, Any]) -> bool:
        """评估规则条件：支持单条件或 {"conditions": [...], "logic": "and|or"} 多条件
        （与 scenario 引擎阈值规则的多条件格式一致）。"""
        conds = condition.get("conditions") if isinstance(condition, dict) else None
        if not conds or not isinstance(conds, list):
            return evaluate_condition(value, condition)
        logic = str(condition.get("logic", "and")).strip().lower()
        results = [evaluate_condition(value, c) for c in conds if isinstance(c, dict) and c]
        if not results:
            return False
        return all(results) if logic == "and" else any(results)

    @staticmethod
    def _get_number(condition: dict[str, Any], key: str) -> float:
        """从 condition dict 里安全取数值字段（hysteresis/confirm_seconds）。"""
        try:
            return float(condition.get(key, 0) or 0)
        except (TypeError, ValueError):
            return 0.0

    @staticmethod
    def _hysteresis_reset(value: Any, condition: dict[str, Any], hysteresis: float) -> bool:
        """回差复位判断：'>' 类条件需低于 阈值-回差，'<' 类需高于 阈值+回差 才重新武装。

        非数值比较（==/in 等）退化为"条件不满足即复位"。
        """
        target = condition.get("value")
        try:
            v = float(value)
            t = float(target)
        except (TypeError, ValueError):
            return True
        op = str(condition.get("operator", ">")).strip().lower()
        if op in (">", ">="):
            return v < t - hysteresis
        if op in ("<", "<="):
            return v > t + hysteresis
        return True

    async def _trigger_chain(self, rule: CollaborationRule, source_value: Any = None) -> None:
        """顺序执行规则的动作链。delay 动作用 asyncio.sleep 实现链式延迟。

        :param source_value: 源点位当前值，供 expression 动作实时计算目标值。
        """
        for action in rule.actions:
            if action.delay > 0:
                await asyncio.sleep(action.delay)

            if action.action_type == "delay":
                # 纯延迟动作，不写点位
                continue

            if action.action_type == "inject_fault":
                # 故障注入链式：调用 on_inject_fault 回调注入并激活故障
                await self._do_inject_fault(action, rule)
                continue

            try:
                current = self._on_read(action.target_device_id, action.target_point)
            except Exception as e:
                logger.debug("_trigger_chain: ignored exception: %s", e)
                current = None

            if action.action_type == "expression":
                # 表达式动作在链内联求值：除 value/current 外，注入 src('point_name')
                # 访问器读取源设备任意点位 —— 支持跨点计算（社区案例：加药泵流量
                # = 频率 × 冲程 × 系数，两个变量都在源设备上）。
                expr = action.value if isinstance(action.value, str) else None
                if not expr:
                    logger.warning("Expression action missing expression string: %s", action)
                    continue

                def src(name: str, _dev: str = rule.source_device_id) -> Any:
                    """读取源设备任意点位当前值（表达式内使用 src('point_name')）。"""
                    try:
                        return self._on_read(_dev, name)
                    except Exception as e:
                        logger.debug("Expression src('%s') read failed: %s", name, e)
                        return None

                try:
                    from protoforge.engine.generator import SafeEval
                    # time：供平滑波动类表达式使用（如 反馈值 = 设定值 + math.sin(time*…)*幅度）
                    evaluator = SafeEval({"value": source_value, "current": current, "src": src, "time": time.time()})
                    new_value = evaluator.eval_expr(expr)
                except Exception as e:
                    logger.warning("Expression action eval error ('%s'): %s", expr, e)
                    new_value = None

                if new_value is None:
                    # 表达式求值失败或结果为 None —— 跳过写入，避免把 None 落到设备点位
                    logger.warning(
                        "Collaboration expression action skipped (eval failed/None): %s.%s expr=%s (rule %s)",
                        action.target_device_id, action.target_point, action.value, rule.id,
                    )
                    continue

                try:
                    ok = await self._on_write(action.target_device_id, action.target_point, new_value)
                    if not ok:
                        logger.warning(
                            "Collaboration write rejected: %s.%s = %s (rule %s)",
                            action.target_device_id, action.target_point, new_value, rule.id,
                        )
                except Exception as e:
                    logger.warning(
                        "Collaboration write error: %s.%s (rule %s): %s",
                        action.target_device_id, action.target_point, rule.id, e,
                    )
                continue

            new_value = self._compute_action_value(action, current, source_value)
            try:
                ok = await self._on_write(action.target_device_id, action.target_point, new_value)
                if not ok:
                    logger.warning(
                        "Collaboration write rejected: %s.%s = %s (rule %s)",
                        action.target_device_id, action.target_point, new_value, rule.id,
                    )
            except Exception as e:
                logger.warning(
                    "Collaboration write error: %s.%s (rule %s): %s",
                    action.target_device_id, action.target_point, rule.id, e,
                )

    async def _do_inject_fault(self, action: CollaborationAction, rule: CollaborationRule) -> None:
        """执行故障注入动作。``action.value`` 为故障配置 dict。"""
        if not self._on_inject_fault:
            logger.warning(
                "Collaboration inject_fault action skipped (no callback): rule=%s device=%s",
                rule.id, action.target_device_id,
            )
            return
        fault_cfg = action.value if isinstance(action.value, dict) else {}
        # 允许 action.target_point 作为 target_point（故障作用点位）
        if action.target_point and "target_point" not in fault_cfg:
            fault_cfg = {**fault_cfg, "target_point": action.target_point}
        try:
            fault_id = await self._on_inject_fault(action.target_device_id, fault_cfg)
            if fault_id:
                logger.info(
                    "Collaboration inject_fault: device=%s fault_id=%s (rule %s)",
                    action.target_device_id, fault_id, rule.id,
                )
            else:
                logger.warning(
                    "Collaboration inject_fault returned no fault_id: device=%s (rule %s)",
                    action.target_device_id, rule.id,
                )
        except Exception as e:
            logger.warning(
                "Collaboration inject_fault error: device=%s (rule %s): %s",
                action.target_device_id, rule.id, e,
            )

    @staticmethod
    def _compute_action_value(action: CollaborationAction, current: Any, source_value: Any = None) -> Any:
        """根据动作类型计算要写入的新值。"""
        if action.action_type == "set":
            return action.value
        if action.action_type == "expression":
            # 表达式动作（社区需求：水厂加药"泵频率=流量×投加系数"类比例联动）
            # 可用变量: value=源点位当前值, current=目标点位当前值
            expr = action.value if isinstance(action.value, str) else None
            if not expr:
                logger.warning("Expression action missing expression string: %s", action)
                return None
            try:
                from protoforge.engine.generator import SafeEval
                evaluator = SafeEval({"value": source_value, "current": current})
                return evaluator.eval_expr(expr)
            except Exception as e:
                logger.warning("Expression action eval error ('%s'): %s", expr, e)
                return None
        if action.action_type == "toggle":
            # 布尔翻转；非布尔当前值按 falsy 处理
            return not bool(current)
        if action.action_type == "increment":
            step = action.value if action.value is not None else 1
            try:
                return (current or 0) + step
            except TypeError:
                return step
        if action.action_type == "decrement":
            step = action.value if action.value is not None else 1
            try:
                return (current or 0) - step
            except TypeError:
                return -step
        # 不应到达此处（delay 已在前面处理）
        return action.value
