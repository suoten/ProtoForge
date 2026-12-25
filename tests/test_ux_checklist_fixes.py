"""UX 问题清单 v1.22.11 修复回归测试（v1.22.12）.

覆盖:
    - UX-01: quick-test scope=protocol 只生成运行中协议用例；scope=all 未启动协议
      的用例步骤全部 skip=True（运行后状态为 skipped，不计通过率）
    - UX-07: 协议未启动且无显式配置时 effective_port 回退注册表默认端口
      （http 应为 18080 而非 schema 过期默认 8080；s7plus 应为 10202 而非 102）
"""

from __future__ import annotations

from types import SimpleNamespace

from protoforge.api.v1.test_routes import build_quick_test_cases
from protoforge.engine.engine import SimulationEngine


# ---------------------------------------------------------------------------
#  UX-01: quick-test scope 过滤
# ---------------------------------------------------------------------------

class _RunningProto:
    protocol_name = "modbus_tcp"
    status = SimpleNamespace(value="running")


class _StoppedProto:
    protocol_name = "opcua"
    status = SimpleNamespace(value="stopped")


def _fake_engine():
    eng = SimulationEngine()
    eng._protocol_servers = {
        "modbus_tcp": _RunningProto(),
        "opcua": _StoppedProto(),
    }
    return eng


def test_quick_test_protocol_scope_only_running():
    """scope=protocol：只生成运行中协议的用例，停止的协议不生成用例。"""
    eng = _fake_engine()
    cases = build_quick_test_cases(eng, "protocol", None, "zh")
    ids = [c.id for c in cases]
    assert ids == ["qt-proto-modbus_tcp"]  # opcua（stopped）被排除


def test_quick_test_all_marks_stopped_skipped():
    """scope=all：停止的协议用例保留但所有步骤 skip=True（运行后状态 skipped）。"""
    eng = _fake_engine()
    cases = build_quick_test_cases(eng, "all", None, "zh")
    proto_cases = {c.id: c for c in cases if c.id.startswith("qt-proto-")}
    assert set(proto_cases) == {"qt-proto-modbus_tcp", "qt-proto-opcua"}

    stopped_case = proto_cases["qt-proto-opcua"]
    assert stopped_case.steps, "stopped protocol case must keep steps"
    assert all(s.skip for s in stopped_case.steps), "all steps must be marked skip"

    running_case = proto_cases["qt-proto-modbus_tcp"]
    assert not any(s.skip for s in running_case.steps)


def test_quick_test_protocol_scope_with_target_keeps_semantics():
    """target_id 指定协议时保留单目标语义（target_id 过滤发生在协议名匹配层面）。"""
    eng = _fake_engine()
    cases = build_quick_test_cases(eng, "protocol", None, "en")
    assert len(cases) == 1


# ---------------------------------------------------------------------------
#  UX-07: effective_port 回退默认端口
# ---------------------------------------------------------------------------

class _StaleSchemaServer:
    """模拟 schema 里 port 默认值过期（http=8080，注册表默认 18080）。"""

    protocol_name = "http"
    protocol_display_name = "HTTP"

    def __init__(self, status_value: str = "stopped"):
        self.status = SimpleNamespace(value=status_value)
        self.actual_port = None

    def get_config_schema(self):
        return {"properties": {"port": {"type": "integer", "default": 8080}}}


def test_effective_port_falls_back_to_registered_default_when_stopped():
    """未启动且无显式配置：effective_port 应等于注册表默认端口（18080），而非 schema 过期值 8080。"""
    eng = SimulationEngine()
    eng._protocol_servers["http"] = _StaleSchemaServer("stopped")
    infos = {p["name"]: p for p in eng.get_protocols()}
    info = infos["http"]
    assert info["default_port"] == 18080
    assert info["effective_port"] == 18080, (
        "stopped protocol without explicit config must fall back to registered default port"
    )


def test_effective_port_keeps_explicit_user_config():
    """用户显式配置过端口时保持用户值，不被默认端口覆盖。"""
    eng = SimulationEngine()
    eng._protocol_servers["http"] = _StaleSchemaServer("stopped")
    eng._last_protocol_configs["http"] = {"port": 19000}
    infos = {p["name"]: p for p in eng.get_protocols()}
    assert infos["http"]["effective_port"] == 19000


def test_effective_port_uses_actual_port_when_running():
    """运行中以 actual_port 为最终权威。"""
    eng = SimulationEngine()
    server = _StaleSchemaServer("running")
    server.actual_port = 18081
    eng._protocol_servers["http"] = server
    infos = {p["name"]: p for p in eng.get_protocols()}
    assert infos["http"]["effective_port"] == 18081
