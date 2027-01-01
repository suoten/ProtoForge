"""SEC-08: 统一的 SSRF 校验模块（forward.py 与 webhook.py 共用单一事实源）。

- 13+ 个内网/保留/组播网段黑名单（含 0.0.0.0/8、100.64.0.0/10、198.18.0.0/15、
  组播 224.0.0.0/4 与保留段 240.0.0.0/4 等）；
- DNS 解析走 asyncio 事件循环的 getaddrinfo（不阻塞），或调用方指定线程池；
- 字面量内网主机名（localhost / .local / .internal / 私网段写法）直接拦截；
- 已知限制：解析后未固定连接 IP，理论上仍存在 DNS 重绑定 TOCTOU 窗口
  （配置类操作低频，风险可接受；如需彻底封闭可后续用自定义 transport 固定 IP）。
"""

import asyncio
import ipaddress
import logging
import socket
from urllib.parse import urlparse

logger = logging.getLogger(__name__)

ALLOWED_SCHEMES = frozenset({"http", "https"})

_BLOCKED_NETWORKS: list[ipaddress.IPv4Network | ipaddress.IPv6Network] | None = None


def get_blocked_networks() -> list[ipaddress.IPv4Network | ipaddress.IPv6Network]:
    global _BLOCKED_NETWORKS
    if _BLOCKED_NETWORKS is None:
        _BLOCKED_NETWORKS = [
            ipaddress.ip_network(n) for n in (
                # IPv4 私网与回环
                "127.0.0.0/8", "10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16",
                # 链路本地与未指定地址
                "169.254.0.0/16", "0.0.0.0/8",
                # 运营商级 NAT（CGN）与基准测试保留段
                "100.64.0.0/10", "198.18.0.0/15",
                # IETF 保留/文档段
                "192.0.0.0/24", "192.0.2.0/24", "198.51.100.0/24", "203.0.113.0/24",
                # 组播与保留段
                "224.0.0.0/4", "240.0.0.0/4",
                # IPv6 回环 / 唯一本地 / 链路本地
                "::1/128", "fc00::/7", "fe80::/10",
            )
        ]
    return _BLOCKED_NETWORKS


def is_private_hostname(hostname: str) -> bool:
    """对字面量主机名做私网特征判断（无需 DNS 解析即可拦截的写法）。"""
    h = (hostname or "").lower().strip()
    if not h:
        return True
    if h in ("localhost", "0.0.0.0", "::1", "::", "*"):
        return True
    if h.endswith((".local", ".internal", ".lan", ".home.arpa")):
        return True
    try:
        return _ip_is_blocked(ipaddress.ip_address(h))
    except ValueError:
        pass
    # 形如 10.x / 192.168.x / 169.254.x / 172.16-31.x 的点分写法
    parts = h.split(".")
    if len(parts) >= 2:
        if parts[0] in ("10", "127") or (parts[0] == "192" and parts[1] == "168") or (parts[0] == "169" and parts[1] == "254"):
            return True
        if parts[0] == "172":
            try:
                if 16 <= int(parts[1]) <= 31:
                    return True
            except ValueError:
                pass
    return False


def _ip_is_blocked(ip: ipaddress.IPv4Address | ipaddress.IPv6Address) -> bool:
    for network in get_blocked_networks():
        if ip in network:
            return True
    return False


def validate_url_sync(url: str, allow_private: bool = False) -> tuple[bool, str]:
    """同步版 SSRF 校验。仅在非协程上下文使用；协程内请用 validate_url_async。"""
    try:
        parsed = urlparse(url)
        if parsed.scheme.lower() not in ALLOWED_SCHEMES:
            return False, f"URL scheme '{parsed.scheme}' not allowed, only http/https permitted"
        hostname = parsed.hostname
        if not hostname:
            return False, "URL has no hostname"
        if not allow_private:
            if is_private_hostname(hostname):
                return False, f"hostname '{hostname}' is a private/internal address"
            try:
                resolved = socket.getaddrinfo(hostname, None)
            except socket.gaierror:
                return False, f"Cannot resolve hostname: {hostname}"
            if not resolved:
                return False, f"No DNS records found for hostname: {hostname}"
            for _family, _type, _proto, _canonname, sockaddr in resolved:
                try:
                    ip = ipaddress.ip_address(sockaddr[0])
                except ValueError:
                    continue
                if _ip_is_blocked(ip):
                    return False, f"URL resolves to internal IP {ip}"
        return True, ""
    except Exception as e:
        logger.debug("validate_url_sync: ignored exception: %s", e)
        return False, f"URL validation error: {e}"


async def validate_url_async(url: str, allow_private: bool | None = None) -> tuple[bool, str]:
    """异步 SSRF 校验：DNS 解析走 loop.getaddrinfo，不阻塞事件循环。

    allow_private=None 时读取设置 PROTOFORGE_FORWARD_ALLOW_PRIVATE（默认 False）。
    """
    try:
        parsed = urlparse(url)
        if parsed.scheme.lower() not in ALLOWED_SCHEMES:
            return False, f"URL scheme '{parsed.scheme}' not allowed, only http/https permitted"
        hostname = parsed.hostname
        if not hostname:
            return False, "URL has no hostname"
        if allow_private is None:
            try:
                from protoforge.config import get_settings
                allow_private = bool(getattr(get_settings(), "forward_allow_private", False))
            except Exception as e:
                logger.debug("forward allow_private default fallback: %s", e)
                allow_private = False
        if not allow_private:
            if is_private_hostname(hostname):
                return False, f"hostname '{hostname}' is a private/internal address"
            loop = asyncio.get_running_loop()
            try:
                resolved = await loop.getaddrinfo(hostname, None)
            except socket.gaierror:
                return False, f"Cannot resolve hostname: {hostname}"
            if not resolved:
                return False, f"No DNS records found for hostname: {hostname}"
            for _family, _type, _proto, _canonname, sockaddr in resolved:
                try:
                    ip = ipaddress.ip_address(sockaddr[0])
                except ValueError:
                    continue
                if _ip_is_blocked(ip):
                    return False, (
                        f"URL resolves to internal IP {ip}. "
                        "Set PROTOFORGE_FORWARD_ALLOW_PRIVATE=true to allow intranet targets."
                    )
        return True, ""
    except Exception as e:
        logger.debug("validate_url_async: ignored exception: %s", e)
        return False, f"URL validation error: {e}"
