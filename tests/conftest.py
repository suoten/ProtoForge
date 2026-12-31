"""Shared test fixtures and configuration for ProtoForge test suite."""

import os
import sys
from collections.abc import AsyncIterator
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock

import pytest
import pytest_asyncio

# NOTE(v1.8.1): 曾尝试切换 SelectorEventLoopPolicy 规避全量回归偶发挂起，
# 实测 Selector 下 iec61850 黄金用例响应丢失（写入不落盘），已回退到默认
# Proactor；挂起的真正根因是 free_tcp_port 端口碰撞 + pytest-timeout 兜底
# （见 wire_golden_harness.py 与 pyproject timeout 配置）。

# NOTE(v1.9.0): Python 3.12.0 存在 asyncio 唤醒丢失解释器缺陷（3.12.1 修复），
# 本机（3.12.0）上真实 asyncua OPC UA 服务器的 load_standard_address_space
# 概率性永久挂死（pytest-timeout 无法恢复，终止整个进程）。同一提交在 CI
# （Python 3.12 latest）全量绿。以下三个测试文件会启动真实 asyncua 服务器，
# 在 3.12.0 解释器上自动跳过——升级本机 Python ≥3.12.1 后自动恢复执行，
# 无需手工 --ignore。
_ASYNCUA_SERVER_TEST_FILES = {
    "test_e2e_multi_protocol_real.py",
    "test_opcua_datavalue_compat.py",
    "test_wire_golden_opcua.py",
}


def pytest_collection_modifyitems(config, items):
    if sys.version_info[:3] != (3, 12, 0):
        return
    skip = pytest.mark.skip(
        reason="Python 3.12.0 asyncio 唤醒丢失缺陷：真实 asyncua 服务器初始化"
               "概率性挂死（解释器缺陷，3.12.1+ 已修复；CI 3.12 latest 正常执行）")
    for item in items:
        if Path(str(item.fspath)).name in _ASYNCUA_SERVER_TEST_FILES:
            item.add_marker(skip)


# Disable auth by default for testing; use the 'auth_enabled' fixture to opt-in
os.environ["PROTOFORGE_NO_AUTH"] = "1"
os.environ.setdefault("PROTOFORGE_TEST_MODE", "1")

# Track original auth state so the auth_enabled fixture can restore it
_original_no_auth = os.environ.get("PROTOFORGE_NO_AUTH", "1")

collect_ignore_glob = ["*/testing.py"]


@pytest.fixture(autouse=True)
def _ensure_no_auth():
    """Ensure auth is disabled for every test unless auth_enabled is used."""
    os.environ["PROTOFORGE_NO_AUTH"] = "1"
    # Reset cached settings so is_no_auth() picks up the env var
    import protoforge.config as cfg
    old = cfg._settings
    cfg._settings = None
    # Reset auth module warning flag
    from protoforge.api.v1 import auth as auth_module
    auth_module._no_auth_warning_shown = False
    yield
    cfg._settings = old


# ---------------------------------------------------------------------------
# Core service fixtures
# ---------------------------------------------------------------------------

@pytest.fixture
def log_bus():
    """Provide a fresh LogBus instance."""
    from protoforge.observability.log_bus import LogBus
    return LogBus()


@pytest.fixture
def template_manager():
    """Provide a TemplateManager with built-in templates loaded."""
    from protoforge.engine.template import TemplateManager
    tm = TemplateManager()
    tm.load_builtin_templates()
    return tm


@pytest_asyncio.fixture
async def database():
    """Provide a connected in-memory database, cleaned up after test."""
    from protoforge.db.session import Database
    db = Database()
    await db.connect()
    try:
        yield db
    finally:
        await db.close()


@pytest_asyncio.fixture
async def engine():
    """Provide a started SimulationEngine with common protocols, cleaned up after test."""
    from protoforge.engine.engine import SimulationEngine
    from protoforge.protocols.http.server import HttpSimulatorServer
    from protoforge.protocols.modbus.server import ModbusTcpServer

    eng = SimulationEngine()
    eng.register_protocol(ModbusTcpServer())
    eng.register_protocol(HttpSimulatorServer())
    await eng.start()
    try:
        yield eng
    finally:
        await eng.stop()


# ---------------------------------------------------------------------------
# Auth-enabled testing fixture
# ---------------------------------------------------------------------------

@pytest.fixture
def auth_enabled(monkeypatch):
    """Enable authentication for tests that need to verify auth/authorization.

    Usage::

        async def test_login_with_auth(auth_enabled, client):
            resp = await client.post("/api/v1/auth/login", json={...})
            assert resp.status_code == 200
    """
    monkeypatch.setenv("PROTOFORGE_NO_AUTH", "0")
    # Reset cached settings so is_no_auth() picks up the env var change
    import protoforge.config as cfg
    old_settings = cfg._settings
    cfg._settings = None
    # Re-evaluate the auth flag in the auth module
    from protoforge.api.v1 import auth as auth_module
    auth_module._no_auth_warning_shown = False
    yield
    monkeypatch.setenv("PROTOFORGE_NO_AUTH", _original_no_auth)
    cfg._settings = old_settings
    auth_module._no_auth_warning_shown = False


# ---------------------------------------------------------------------------
# Full application client fixture
# ---------------------------------------------------------------------------

@pytest_asyncio.fixture
async def client() -> AsyncIterator:
    """Provide an async HTTP client backed by the ASGI app.

    This fixture sets up the full application stack including engine,
    database, template manager, and log bus. It is shared across all
    test modules that need API access.
    """
    from httpx import ASGITransport, AsyncClient

    import protoforge.main as main_module
    from protoforge.engine.engine import SimulationEngine
    from protoforge.engine.registry import (
        clear_all as _clear_registry,
    )
    from protoforge.engine.registry import (
        register_database as _register_database,
    )
    from protoforge.engine.registry import (
        register_engine as _register_engine,
    )
    from protoforge.engine.registry import (
        register_log_bus as _register_log_bus,
    )
    from protoforge.engine.registry import (
        register_template_manager as _register_template_manager,
    )
    from protoforge.engine.template import TemplateManager
    from protoforge.observability.log_bus import LogBus
    from protoforge.protocols.bacnet.server import BACnetServer
    from protoforge.protocols.http.server import HttpSimulatorServer
    from protoforge.protocols.modbus.server import ModbusTcpServer
    from protoforge.protocols.s7.server import S7Server

    main_module._log_bus = LogBus()

    main_module._template_manager = TemplateManager()
    main_module._template_manager.load_builtin_templates()

    from protoforge.db.session import Database
    main_module._database = Database()
    await main_module._database.connect()

    main_module._engine = SimulationEngine()
    main_module._engine.register_protocol(ModbusTcpServer())
    main_module._engine.register_protocol(HttpSimulatorServer())
    main_module._engine.register_protocol(BACnetServer())
    main_module._engine.register_protocol(S7Server())
    await main_module._engine.start()

    _register_engine(main_module._engine)
    _register_database(main_module._database)
    _register_log_bus(main_module._log_bus)
    _register_template_manager(main_module._template_manager)

    # Reset rate limiter state to avoid cross-test contamination
    # v1.25.0: limiter rewritten as O(1) token buckets (_buckets keyed by client ip)
    try:
        from protoforge.api.v1.rate_limit import _auth_limiter, _default_limiter
        _default_limiter._buckets.clear()
        _auth_limiter._buckets.clear()
    except Exception:
        pass

    transport = ASGITransport(app=main_module.app)
    async with AsyncClient(transport=transport, base_url="http://test") as ac:
        yield ac

    await main_module._engine.stop()
    await main_module._database.close()

    # FIXED: 重置 Recorder 单例，避免跨测试事件循环导致 Queue 绑定失效
    try:
        from protoforge.api.v1.recorder_routes import reset_recorder
        reset_recorder()
    except Exception:
        pass

    main_module._engine = None
    main_module._template_manager = None
    main_module._database = None
    main_module._log_bus = None
    _clear_registry()


# ---------------------------------------------------------------------------
# Mock factories
# ---------------------------------------------------------------------------

@pytest.fixture
def mock_device_config():
    """Provide a factory for device configurations."""
    def _make(
        device_id: str = "mock-device-001",
        protocol: str = "modbus_tcp",
        name: str = "mock-sensor",
        points: list | None = None,
    ):
        if points is None:
            points = [
                {
                    "name": "temperature",
                    "address": "0",
                    "data_type": "float32",
                    "unit": "C",
                    "generator_type": "random",
                    "min_value": 15.0,
                    "max_value": 35.0,
                }
            ]
        return {
            "id": device_id,
            "name": name,
            "protocol": protocol,
            "points": points,
        }
    return _make


@pytest.fixture
def mock_scenario_config():
    """Provide a factory for scenario configurations."""
    def _make(
        scenario_id: str = "mock-scenario-001",
        name: str = "mock-scenario",
        devices: list | None = None,
        rules: list | None = None,
    ):
        return {
            "id": scenario_id,
            "name": name,
            "description": "mock scenario for testing",
            "devices": devices or [],
            "rules": rules or [],
        }
    return _make


@pytest.fixture
def make_mock_protocol_server():
    """Provide a factory for mock protocol servers."""
    def _make(protocol_name: str = "mock_protocol"):
        server = MagicMock()
        server.protocol_name = protocol_name
        server.protocol_display_name = protocol_name.upper()
        server.start = AsyncMock()
        server.stop = AsyncMock()
        server.is_running = False
        server.get_status = MagicMock(return_value={"running": False})
        server.list_devices = MagicMock(return_value=[])
        return server
    return _make
