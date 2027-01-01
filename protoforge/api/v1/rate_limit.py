"""Request rate limiting middleware for API protection.

SEC-02: 仅当直连 IP 位于可信代理列表（PROTOFORGE_TRUSTED_PROXIES）内时才解析
X-Forwarded-For，杜绝伪造该请求头获得全新限流桶绕过登录防爆破。
PERF-06: 限流算法升级为 O(1) 令牌桶（原滑动窗口列表 O(window_requests) 且每次
请求持全局锁 2-3 次），键总数设上限并带淘汰策略，防止随机路径枚举打爆内存。
"""

import heapq
import ipaddress
import threading
import time

from fastapi import Request
from fastapi.responses import JSONResponse

# 限流桶最大键数：超出后淘汰最早过期的键，防止攻击者用随机路径/伪造 IP 撑爆内存
_MAX_BUCKETS = 10_000


class RateLimiter:
    """O(1) 令牌桶限流器：容量 = max_requests， refill_rate = max_requests / window_seconds。"""

    def __init__(self, max_requests: int = 100, window_seconds: int = 60, cleanup_interval: int = 300):
        self._max_requests = max_requests
        self._window_seconds = max(window_seconds, 1)
        self._refill_rate = max_requests / self._window_seconds
        self._buckets: dict[str, tuple[float, float]] = {}  # key -> (tokens, last_refill_ts)
        self._lock = threading.Lock()

    def _refill(self, tokens: float, last_ts: float, now: float) -> float:
        return min(self._max_requests, tokens + (now - last_ts) * self._refill_rate)

    def try_acquire(self, key: str) -> tuple[bool, int, int]:
        """单次锁操作完成：尝试取令牌并返回 (allowed, remaining, retry_after)。"""
        now = time.time()
        with self._lock:
            if key not in self._buckets and len(self._buckets) >= _MAX_BUCKETS:
                # PERF-06: 淘汰约 10% 最久未充值的桶（heapq.nsmallest 为 O(n log k)，
                # 优于全排序 O(n log n)）
                sample = heapq.nsmallest(
                    _MAX_BUCKETS // 10, self._buckets.items(), key=lambda kv: kv[1][1],
                )
                for k, _ in sample:
                    del self._buckets[k]
            tokens, last_ts = self._buckets.get(key, (float(self._max_requests), now))
            tokens = self._refill(tokens, last_ts, now)
            if tokens >= 1.0:
                self._buckets[key] = (tokens - 1.0, now)
                return True, int(tokens - 1.0), 0
            self._buckets[key] = (tokens, now)
            retry = int((1.0 - tokens) / self._refill_rate) + 1
            return False, 0, retry

    # 兼容旧接口（部分测试/调用方可能仍引用）
    def is_allowed(self, key: str) -> bool:
        allowed, _, _ = self.try_acquire(key)
        return allowed

    def get_remaining(self, key: str) -> int:
        now = time.time()
        with self._lock:
            if key not in self._buckets:
                return self._max_requests
            tokens, last_ts = self._buckets[key]
            return int(self._refill(tokens, last_ts, now))

    def get_retry_after(self, key: str) -> int:
        now = time.time()
        with self._lock:
            if key not in self._buckets:
                return 0
            tokens, last_ts = self._buckets[key]
            tokens = self._refill(tokens, last_ts, now)
            if tokens >= 1.0:
                return 0
            return int((1.0 - tokens) / self._refill_rate) + 1


def _get_rate_limits():
    try:
        from protoforge.config import get_settings
        s = get_settings()
        return (
            RateLimiter(max_requests=getattr(s, 'rate_limit_max_requests', 100), window_seconds=getattr(s, 'rate_limit_window_seconds', 60)),
            RateLimiter(max_requests=getattr(s, 'rate_limit_auth_max_requests', 10), window_seconds=getattr(s, 'rate_limit_auth_window_seconds', 60)),
        )
    except Exception as e:
        import logging
        logging.getLogger(__name__).warning("Failed to load rate limit settings, using defaults: %s", e)
        return RateLimiter(max_requests=100, window_seconds=60), RateLimiter(max_requests=10, window_seconds=60)

_default_limiter, _auth_limiter = _get_rate_limits()

# SEC-02: 可信反向代理网段列表，惰性加载并缓存；运行时更新设置后自动刷新。
# 支持单个 IP 与 CIDR 网段（如 10.0.0.0/8），非法条目忽略。
_trusted_proxies_cache: tuple[tuple[ipaddress.IPv4Network | ipaddress.IPv6Network, ...], float] = ((), 0.0)


def _get_trusted_proxy_networks() -> tuple[ipaddress.IPv4Network | ipaddress.IPv6Network, ...]:
    global _trusted_proxies_cache
    networks, loaded_at = _trusted_proxies_cache
    now = time.time()
    if now - loaded_at < 30:
        return networks
    try:
        from protoforge.config import get_settings
        raw = getattr(get_settings(), "trusted_proxies", "") or ""
        parsed: list[ipaddress.IPv4Network | ipaddress.IPv6Network] = []
        for item in raw.split(","):
            item = item.strip()
            if not item:
                continue
            try:
                # strict=False：允许写 10.0.0.1/8 这类主机位不为零的网段
                parsed.append(ipaddress.ip_network(item, strict=False))
            except ValueError:
                # 兼容裸 IP 写法：尝试按单主机网段处理
                try:
                    parsed.append(ipaddress.ip_network(f"{item}/32", strict=False))
                except ValueError:
                    pass
        networks = tuple(parsed)
    except Exception:
        networks = ()
    _trusted_proxies_cache = (networks, now)
    return networks


def _ip_is_trusted(ip: ipaddress.IPv4Address | ipaddress.IPv6Address) -> bool:
    return any(ip in network for network in _get_trusted_proxy_networks())


def get_client_ip(request: Request) -> str:
    """获取客户端真实 IP。SEC-02: 仅当直连来源是显式配置的可信反向代理（支持
    CIDR 网段）时才解析 X-Forwarded-For，并从右向左逐跳跳过可信代理、取首个
    不可信 IP 作为客户端地址（适配 CDN→Nginx→后端多层链路）；否则一律使用
    TCP 直连地址——防止攻击者随机伪造 XFF 头获得无限个新限流桶。"""
    direct_ip = request.client.host if request.client else "unknown"
    try:
        direct = ipaddress.ip_address(direct_ip)
    except ValueError:
        return direct_ip
    if not _ip_is_trusted(direct):
        return direct_ip

    forwarded = request.headers.get("X-Forwarded-For", "")
    if not forwarded:
        return direct_ip
    hops = [h.strip() for h in forwarded.split(",") if h.strip()]
    if not hops:
        return direct_ip
    # 从右向左回溯：跳过所有可信代理，首个不可信 IP 即客户端真实地址
    for hop in reversed(hops):
        try:
            ip = ipaddress.ip_address(hop)
        except ValueError:
            # 非法格式：保守起见返回直连地址（不可信请求头不作为限流键）
            return direct_ip
        if _ip_is_trusted(ip):
            continue
        return str(ip)
    # XFF 全部为可信代理（自身测试链路）：取最左侧一跳
    return hops[0]


async def rate_limit_middleware(request: Request, call_next):
    path = request.url.path
    client_ip = get_client_ip(request)

    # FIXED: 改为精确匹配，避免change-password被login的startswith误匹配
    # PERF-06: 默认桶按 全局+客户端IP 计数（不再包含动态 path），随机路径枚举
    # 无法再无限创建限流键打爆内存。
    if path in ("/api/v1/auth/login", "/api/v1/auth/register", "/api/v1/auth/change-password"):
        limiter = _auth_limiter
        key = f"auth:{client_ip}"
    else:
        limiter = _default_limiter
        key = f"api:{client_ip}"

    allowed, remaining, retry_after = limiter.try_acquire(key)
    if not allowed:
        return JSONResponse(
            status_code=429,
            content={
                "code": 429,
                "error_code": "RATE_LIMITED",
                "message": "Too many requests, please try again later",
                "detail": "Too many requests, please try again later",
                "data": None,
                "retry_after": retry_after,
                "timestamp": int(time.time() * 1000),
            },
            headers={"Retry-After": str(retry_after)},
        )

    response = await call_next(request)
    response.headers["X-RateLimit-Limit"] = str(limiter._max_requests)
    response.headers["X-RateLimit-Remaining"] = str(remaining)
    return response
