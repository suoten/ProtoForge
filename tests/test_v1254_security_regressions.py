"""v1.25.4 第二轮复核安全收尾回归测试。

覆盖：SEC-02（CIDR 可信代理 + 多跳 XFF 回溯）、SEC-08（统一 SSRF 模块）、
BUG-04（审计安全事件记录）、SEC-04（删除用户令牌吊销）。
"""

import ipaddress
from types import SimpleNamespace

import pytest

import protoforge.api.v1.rate_limit as rl
from protoforge.integrations import ssrf


# ---------- SEC-02: get_client_ip ----------

class _FakeRequest:
    def __init__(self, client_host, xff=None):
        self.client = SimpleNamespace(host=client_host) if client_host else None
        self.headers = {"X-Forwarded-For": xff} if xff is not None else {}


def _set_trusted_proxies(monkeypatch, raw):
    networks = tuple(
        ipaddress.ip_network(p.strip(), strict=False)
        for p in raw.split(",") if p.strip()
    )
    monkeypatch.setattr(rl, "_trusted_proxies_cache", (networks, __import__("time").time() + 3600))


def test_xff_ignored_when_direct_ip_untrusted(monkeypatch):
    _set_trusted_proxies(monkeypatch, "10.0.0.0/8")
    assert rl.get_client_ip(_FakeRequest("203.0.113.5", "1.2.3.4")) == "203.0.113.5"


def test_xff_ignored_when_no_proxies_configured(monkeypatch):
    _set_trusted_proxies(monkeypatch, "")
    assert rl.get_client_ip(_FakeRequest("10.1.2.3", "1.2.3.4")) == "10.1.2.3"


def test_cidr_proxy_single_hop(monkeypatch):
    _set_trusted_proxies(monkeypatch, "10.0.0.0/8")
    # Nginx (10.5.5.5) 追加 XFF：客户端为 198.51.100.7
    assert rl.get_client_ip(_FakeRequest("10.5.5.5", "198.51.100.7")) == "198.51.100.7"


def test_multi_hop_backtrack(monkeypatch):
    _set_trusted_proxies(monkeypatch, "10.0.0.0/8,192.168.0.0/16")
    # CDN→Nginx→后端：XFF = 客户端, CDN, Nginx；后端直连 Nginx
    assert rl.get_client_ip(_FakeRequest("10.5.5.5", "198.51.100.7,192.168.1.9,10.5.5.5")) == "198.51.100.7"


def test_xff_all_trusted_falls_back_leftmost(monkeypatch):
    _set_trusted_proxies(monkeypatch, "10.0.0.0/8")
    assert rl.get_client_ip(_FakeRequest("10.5.5.5", "10.1.1.1,10.2.2.2")) == "10.1.1.1"


def test_malformed_xff_falls_back_to_direct(monkeypatch):
    _set_trusted_proxies(monkeypatch, "10.0.0.0/8")
    assert rl.get_client_ip(_FakeRequest("10.5.5.5", "not-an-ip,evil")) == "10.5.5.5"


# ---------- SEC-08: 统一 SSRF 模块 ----------

def test_blocked_networks_coverage():
    nets = ssrf.get_blocked_networks()
    # 17 个网段（含 0.0.0.0/8、100.64.0.0/10、198.18.0.0/15、组播/保留段）
    assert len(nets) >= 17
    for ip in ("0.0.0.0", "100.64.1.1", "198.18.0.1", "224.0.0.1", "240.0.0.1",
               "169.254.169.254", "127.0.0.1", "10.0.0.1", "172.16.0.1", "192.168.1.1"):
        assert ssrf._ip_is_blocked(ipaddress.ip_address(ip)), ip


def test_validate_url_sync_rejects_private_and_literal():
    ok, _ = ssrf.validate_url_sync("http://169.254.169.254/latest/meta-data")
    assert not ok
    ok, _ = ssrf.validate_url_sync("http://localhost/x")
    assert not ok
    ok, _ = ssrf.validate_url_sync("ftp://example.com/x")
    assert not ok
    ok, _ = ssrf.validate_url_sync("http://internal.host.local/x")
    assert not ok


@pytest.mark.asyncio
async def test_validate_url_async_resolves_private():
    ok, reason = await ssrf.validate_url_async("http://127.0.0.1:8080/")
    assert not ok
    assert "internal IP" in reason or "private" in reason


# ---------- BUG-04: 审计安全事件 ----------

def test_security_event_throttled_per_key(monkeypatch):
    import protoforge.observability.audit as audit_mod

    audit_mod._security_event_last = {}
    req = _FakeRequest("9.9.9.9")
    resp = SimpleNamespace(status_code=401)

    written = []
    class _FakeLoop:
        def create_task(self, coro):
            # 直接同步消费协程，避免悬挂
            written.append(coro)
            coro.close()
    monkeypatch.setattr(audit_mod.asyncio, "get_running_loop", lambda: _FakeLoop())

    audit_mod._log_security_event(req, resp, "/api/v1/auth/login", "POST")
    # 5 秒节流：同一键第二次不生成新任务
    audit_mod._log_security_event(req, resp, "/api/v1/auth/login", "POST")
    assert len(written) == 1


# ---------- SEC-04: 删除用户后令牌吊销 ----------

@pytest.mark.asyncio
async def test_deleted_user_lookup_returns_none(tmp_path, monkeypatch):
    """删号后 get_user_by_id 必须返回 None——auth_middleware/_ws_authenticate
    依赖此检查强制 401/4001（get_token_version 缺省 0 不足以判定）。"""
    from protoforge.core.auth import UserManager

    um = UserManager()
    um._db = None
    user = await um.create_user("victim", "Str0ngPass!x", "user")
    assert user is not None
    assert await um.delete_user("victim")
    assert um.get_user_by_id(user.id) is None
