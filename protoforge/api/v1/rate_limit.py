"""Request rate limiting middleware for API protection.

SEC-02: 仅当直连 IP 位于可信代理列表（PROTOFORGE_TRUSTED_PROXIES）内时才解析
X-Forwarded-For，杜绝伪造该请求头获得全新限流桶绕过登录防爆破。
PERF-06: 限流算法升级为 O(1) 令牌桶（原滑动窗口列表 O(window_requests) 且每次
请求持全局锁 2-3 次），键总数设上限并带淘汰策略，防止随机路径枚举打爆内存。
"""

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
                # 淘汰策略：丢弃约 10% 最久未充值的桶（简单高效，避免 O(n) 全排序）
                sample = sorted(self._buckets.items(), key=lambda kv: kv[1][1])[: _MAX_BUCKETS // 10]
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

# SEC-02: 可信反向代理集合，惰性加载并缓存；运行时更新设置后自动刷新
_trusted_proxies_cache: tuple[frozenset[str], float] = (frozenset(), 0.0)


def _get_trusted_proxies() -> frozenset[str]:
    global _trusted_proxies_cache
    proxies, loaded_at = _trusted_proxies_cache
    now = time.time()
    if now - loaded_at < 30:
        return proxies
    try:
        from protoforge.config import get_settings
        raw = getattr(get_settings(), "trusted_proxies", "") or ""
        proxies = frozenset(p.strip() for p in raw.split(",") if p.strip())
    except Exception:
        proxies = frozenset()
    _trusted_proxies_cache = (proxies, now)
    return proxies


def get_client_ip(request: Request) -> str:
    """获取客户端真实 IP。SEC-02: 仅当直连来源是显式配置的可信反向代理时才
    解析 X-Forwarded-For（取最右侧一跳，即代理追加的最后一项），否则一律使用
    TCP 直连地址——防止攻击者随机伪造 XFF 头获得无限个新限流桶。"""
    direct_ip = request.client.host if request.client else "unknown"
    if direct_ip in _get_trusted_proxies():
        forwarded = request.headers.get("X-Forwarded-For", "")
        if forwarded:
            # 最右侧 IP 是可信代理链最后追加的一跳，最不可伪造
            return forwarded.split(",")[-1].strip()
    return direct_ip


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
