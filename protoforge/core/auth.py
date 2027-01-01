"""User authentication, JWT management, and role-based access control."""

import asyncio
import logging
import os
import re
import secrets
import threading  # FIXED: _SECRET_KEY_LOCK需要threading.Lock
import time
import uuid
from dataclasses import dataclass, field
from typing import Any

import bcrypt
import jwt

logger = logging.getLogger(__name__)

_USERNAME_MAX_LENGTH = 63
_SECRET_KEY_MIN_LENGTH = 32
# Token过期时间从config读取(get_settings().access_token_expires / refresh_token_expires)

# 直接使用 bcrypt 库，不再依赖 passlib（passlib 已停止维护且与 bcrypt>=4.1 不兼容）
_BCRYPT_ROUNDS = 12

_VALID_USERNAME_PATTERN = re.compile(r'^[a-zA-Z0-9][a-zA-Z0-9_.-]{0,' + str(_USERNAME_MAX_LENGTH) + r'}$')

_SECRET_KEY: str = ""
# FIXED(v1.6.0): 走 app_root（冻结模式 = exe 旁 data/），原包相对路径会写进只读 _internal
try:
    from protoforge.core.paths import app_root as _app_root
    _SECRET_KEY_FILE = os.path.join(str(_app_root()), "data", ".jwt_secret")
except Exception as e:  # pragma: no cover - paths 模块不可用时退回原行为
    logger.debug("<module>: ignored exception: %s", e)
    _SECRET_KEY_FILE = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(__file__))), "data", ".jwt_secret")
_SECRET_KEY_LOCK = threading.Lock()  # FIXED: 添加锁保护，避免并发读写_SECRET_KEY


def _generate_secret_key() -> str:
    return secrets.token_urlsafe(_SECRET_KEY_MIN_LENGTH)


def _load_persistent_secret_key() -> str:
    """ARCH-03: 收敛到 core.secret_store 单一实现（原子落盘 + 统一锁）。"""
    global _SECRET_KEY
    with _SECRET_KEY_LOCK:
        try:
            from protoforge.core.secret_store import load_or_create_secret
            _SECRET_KEY = load_or_create_secret(_SECRET_KEY_FILE)
        except Exception as e:
            logger.warning("Could not load/persist JWT secret via secret_store: %s. Tokens will invalidate on restart.", e)
            _SECRET_KEY = _generate_secret_key()
        return _SECRET_KEY


def set_secret_key(key: str) -> None:
    global _SECRET_KEY
    if not key or len(key.strip()) < _SECRET_KEY_MIN_LENGTH:
        _load_persistent_secret_key()
        if not _SECRET_KEY:
            logger.warning(
                "JWT secret not configured. Using auto-generated key. "
                "Set PROTOFORGE_JWT_SECRET in your .env for explicit control."
            )
    else:
        _SECRET_KEY = key


def get_secret_key() -> str:
    global _SECRET_KEY
    if not _SECRET_KEY:
        _load_persistent_secret_key()
    return _SECRET_KEY


def create_token(user_id: str, username: str, role: str = "user", expires_in: int | None = None, token_version: int = 0) -> str:
    if expires_in is None:
        from protoforge.config import get_settings
        expires_in = get_settings().access_token_expires
    now = time.time()
    payload = {
        "sub": user_id,
        "username": username,
        "role": role,
        "ver": token_version,
        "iat": int(now),
        "exp": int(now + expires_in),
        "jti": uuid.uuid4().hex,
        "type": "access",
    }
    return jwt.encode(payload, get_secret_key(), algorithm="HS256")


def create_refresh_token(user_id: str, expires_in: int | None = None, token_version: int = 0) -> str:
    if expires_in is None:
        from protoforge.config import get_settings
        expires_in = get_settings().refresh_token_expires
    now = time.time()
    payload = {
        "sub": user_id,
        "iat": int(now),
        "exp": int(now + expires_in),
        "jti": uuid.uuid4().hex,
        "type": "refresh",
        # SEC-04: refresh token 携带签发时的 token_version，改密/降权后旧 refresh token 失效
        "ver": token_version,
    }
    return jwt.encode(payload, get_secret_key(), algorithm="HS256")


def verify_token(token: str) -> dict | None:
    """验证 access token。SEC-03: 强制校验 type=access，防止 refresh_token 冒充 access_token。"""
    try:
        payload = jwt.decode(token, get_secret_key(), algorithms=["HS256"])
        if payload.get("type") != "access":
            logger.debug("Token type mismatch: expected 'access', got %r", payload.get("type"))
            return None
        return payload
    except jwt.ExpiredSignatureError:
        logger.debug("Token expired")
        return None
    except jwt.InvalidTokenError as e:
        logger.debug("Invalid token: %s", e)
        return None


def verify_token_with_reason(token: str) -> tuple[dict | None, str | None]:
    """SEC-03: 强制校验 type=access，杜绝 refresh_token 冒充 access_token 调用业务 API。"""
    try:
        payload = jwt.decode(token, get_secret_key(), algorithms=["HS256"])
        if payload.get("type") != "access":
            return None, "token_type_invalid"
        return payload, None
    except jwt.ExpiredSignatureError:
        return None, "token_expired"
    except jwt.InvalidTokenError as e:
        return None, f"token_invalid:{e}"


def verify_refresh_token(token: str) -> str | None:
    payload = _verify_refresh_payload(token)
    if not payload:
        return None
    return payload.get("sub")


def _verify_refresh_payload(token: str) -> dict | None:
    """校验 refresh token 并返回完整 payload（含 ver），供刷新接口做 token_version 比对。"""
    try:
        payload = jwt.decode(token, get_secret_key(), algorithms=["HS256"])
    except jwt.InvalidTokenError as e:
        logger.debug("Invalid refresh token: %s", e)
        return None
    if payload.get("type") != "refresh":
        return None
    return payload


@dataclass
class User:
    id: str
    username: str
    password_hash: str
    role: str = "user"
    created_at: float = field(default_factory=time.time)
    login_attempts: int = 0
    locked_until: float = 0.0
    # SEC-04: token_version 持久化到数据库，改密/降权/删号即踢下线，重启不丢吊销状态
    token_version: int = 0

    def to_dict(self, include_hash: bool = False) -> dict[str, Any]:
        d = {
            "id": self.id,
            "username": self.username,
            "role": self.role,
            "created_at": self.created_at,
            "login_attempts": self.login_attempts,
            "locked_until": self.locked_until,
            "token_version": self.token_version,
        }
        if include_hash:
            d["password_hash"] = self.password_hash
        return d

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "User":
        pw_hash = data.get("password_hash", "")
        if not pw_hash or not isinstance(pw_hash, str) or not pw_hash.startswith("$"):
            logger.warning("User '%s' has invalid/missing password_hash, marking as locked", data.get("username", "?"))
            pw_hash = "!"  # bcrypt验证必定失败,阻止空密码登录
        return cls(
            id=data["id"],
            username=data["username"],
            password_hash=pw_hash,
            role=data.get("role", "user"),
            created_at=data.get("created_at", time.time()),
            login_attempts=data.get("login_attempts", 0),
            locked_until=data.get("locked_until", 0.0),
            token_version=int(data.get("token_version", 0) or 0),
        )


def hash_password(password: str) -> str:
    """使用 bcrypt 对密码进行哈希，返回 str 类型的哈希值。"""
    return bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt(rounds=_BCRYPT_ROUNDS)).decode("utf-8")


def verify_password(password: str, password_hash: str) -> bool:
    """验证密码是否与 bcrypt 哈希匹配。"""
    try:
        return bcrypt.checkpw(password.encode("utf-8"), password_hash.encode("utf-8"))
    except Exception as e:
        logger.debug("Password verification failed: %s", e)
        _swallowed = False
        return _swallowed


# PERF-01: bcrypt cost=12 单次约 250-400ms，同步调用会冻结与全部工业协议共享的
# asyncio 事件循环（虚拟 PLC 集体超时）。所有 async 路径统一走线程池执行。
async def hash_password_async(password: str) -> str:
    return await asyncio.to_thread(hash_password, password)


async def verify_password_async(password: str, password_hash: str) -> bool:
    return await asyncio.to_thread(verify_password, password, password_hash)


def _is_password_strong(password: str) -> tuple[bool, str]:
    from protoforge.config import get_settings
    min_length = get_settings().min_password_length
    if len(password) < min_length:
        return False, f"Password must be at least {min_length} characters"
    has_upper = any(c.isupper() for c in password)
    has_lower = any(c.islower() for c in password)
    has_digit = any(c.isdigit() for c in password)
    has_special = any(not c.isalnum() for c in password)
    categories = sum([has_upper, has_lower, has_digit, has_special])
    if categories < 3:
        missing = []
        if not has_upper:
            missing.append("uppercase")
        if not has_lower:
            missing.append("lowercase")
        if not has_digit:
            missing.append("digit")
        if not has_special:
            missing.append("special character")
        return False, f"Password must contain at least 3 of: uppercase, lowercase, digit, special character. Missing: {', '.join(missing)}"
    return True, ""


_MAX_LOGIN_ATTEMPTS = None
_LOCKOUT_DURATION = None


def _get_max_login_attempts() -> int:
    global _MAX_LOGIN_ATTEMPTS
    if _MAX_LOGIN_ATTEMPTS is None:
        from protoforge.config import get_settings
        _MAX_LOGIN_ATTEMPTS = get_settings().max_login_attempts
    return _MAX_LOGIN_ATTEMPTS


def _get_lockout_duration() -> int:
    global _LOCKOUT_DURATION
    if _LOCKOUT_DURATION is None:
        from protoforge.config import get_settings
        _LOCKOUT_DURATION = get_settings().lockout_duration
    return _LOCKOUT_DURATION


def _admin_pw_dir() -> str:
    """admin 密码文件/状态文件所在目录（<app_root>/data）。"""
    try:
        from protoforge.core.paths import app_root as _app_root
        return os.path.join(str(_app_root()), "data")
    except Exception:
        return os.path.join(os.getcwd(), "data")


def _write_admin_password_file(pw_file: str, password: str) -> bool:
    """原子写入 admin 明文密码文件（0600，Windows 下 chmod 可能无效）。

    v1.17.1 约定：配置密码/生成密码启动时同步写入文件，保证"打开文件看到的
    密码 = 实际生效密码"。写入失败不阻断启动。
    """
    try:
        os.makedirs(os.path.dirname(pw_file), exist_ok=True)
        tmp = pw_file + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            f.write(password)
        os.replace(tmp, pw_file)
        try:
            os.chmod(pw_file, 0o600)
        except OSError as chmod_err:
            logger.debug("Could not set admin password file permissions: %s", chmod_err)
        return True
    except Exception as e:
        logger.warning("Could not save admin password to file: %s. Check the file manually after startup.", e)
        return False


def _read_admin_state() -> str:
    """读取密码来源状态：'user'（用户已在 UI 手动改密）或 ''（未知/配置驱动）。"""
    try:
        state_file = os.path.join(_admin_pw_dir(), ".admin_password_state")
        if os.path.exists(state_file):
            with open(state_file, "r", encoding="utf-8") as f:
                return f.read().strip()
    except Exception as e:
        logger.debug("Could not read admin password state: %s", e)
    return ""


def _write_admin_state(state: str) -> None:
    """记录密码来源状态（'user' 或 'config'），失败不阻断主流程。"""
    try:
        state_file = os.path.join(_admin_pw_dir(), ".admin_password_state")
        os.makedirs(os.path.dirname(state_file), exist_ok=True)
        tmp = state_file + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            f.write(state)
        os.replace(tmp, state_file)
    except Exception as e:
        logger.debug("Could not write admin password state: %s", e)


class UserManager:
    def __init__(self):
        self._users: dict[str, User] = {}
        self._users_by_id: dict[str, User] = {}
        self._token_versions: dict[str, int] = {}
        self._db = None
        # FIXED-P1: 添加异步锁保护 _users/_users_by_id 并发访问，防止 TOCTOU 竞态
        self._users_lock = asyncio.Lock()
        default_password: str | None = None
        pw_from_config = False
        try:
            from protoforge.config import get_settings
            cfg_pw = get_settings().admin_password
            if cfg_pw:
                default_password = cfg_pw
                pw_from_config = True
        except Exception as e:
            logger.warning("Failed to load admin password from config: %s", e)
            default_password = None
        pw_file = os.path.join(str(_admin_pw_dir()), ".admin_password")
        self._admin_password_file: str | None = pw_file
        self._admin_password_generated = False
        self._admin_password_unknown = False  # SEC-06: True 表示密码事实源在 DB（无明文可用）
        # 密码来源状态文件：v1.17.1 约定（配置密码启动时同步文件与 DB）与 SEC-06 安全
        # 目标（用户在 Web 界面改密后不被 .env 旧配置回滚）的调和方案——状态为 "user"
        # 表示用户已手动改密，此后配置密码仅在接受显式重置标志时才重新生效。
        admin_state = _read_admin_state()
        if pw_from_config:
            try:
                from protoforge.config import get_settings
                force_reset = bool(getattr(get_settings(), "reset_admin_password", False))
            except Exception:
                force_reset = False
            if admin_state == "user" and not force_reset:
                logger.warning(
                    "SECURITY: PROTOFORGE_ADMIN_PASSWORD is ignored because the admin "
                    "password was changed via the Web UI. To force-reset it with this "
                    "config value, set PROTOFORGE_RESET_ADMIN_PASSWORD=true and restart."
                )
                pw_from_config = False
                default_password = None  # 回退到文件沿用/生成路径（文件内是用户改后的密码）
            else:
                # v1.17.1 约定保留状态标记，但 SEC-06 不再把配置明文密码写入
                # data/.admin_password——配置密码本身已在 .env/环境变量中，再落一份
                # 明文副本只会扩大泄露面（多用户主机/备份打包 data/ 即泄露口令）。
                # 若磁盘上存在旧版本遗留的密码文件且来源为 config，顺手清理。
                _write_admin_state("config")
                try:
                    if os.path.exists(pw_file):
                        os.remove(pw_file)
                        logger.info(
                            "SEC-06: Removed stale plaintext admin password file "
                            "(effective password comes from PROTOFORGE_ADMIN_PASSWORD)."
                        )
                except Exception as e:
                    logger.debug("Could not remove stale admin password file: %s", e)
                if default_password == "admin":  # noqa: S105
                    logger.warning(
                        "SECURITY: Using default admin password 'admin'. "
                        "Set PROTOFORGE_ADMIN_PASSWORD environment variable to change it in production!"
                    )
        if not default_password:
            # SEC-06: 用户已在 Web UI 改密（state=="user"）——数据库中的 bcrypt
            # 哈希是唯一事实源，不再读取/生成任何明文密码文件。忘记密码走
            # PROTOFORGE_RESET_ADMIN_PASSWORD=true 显式重置。
            if admin_state == "user":
                self._admin_password_unknown = True
                try:
                    if os.path.exists(pw_file):
                        os.remove(pw_file)
                        logger.info(
                            "SEC-06: Removed stale plaintext admin password file "
                            "(password source is now the database hash)."
                        )
                except Exception as e:
                    logger.debug("Could not remove stale admin password file: %s", e)
            else:
                # FIXED(Issue#6): 此前无 PROTOFORGE_ADMIN_PASSWORD 时**每次启动都重新
                # 随机生成密码并覆盖 data/.admin_password**——用户重启一次服务，
                # 上次记录的密码就作废，admin/admin 也不可用（高频登录失败根因）。
                # 现改为：已有密码文件则沿用；首次启动才生成并落盘。
                reused = False
                try:
                    if os.path.exists(pw_file):
                        with open(pw_file, "r", encoding="utf-8") as f:
                            existing = f.read().strip()
                        if existing:
                            default_password = existing
                            reused = True
                            logger.warning(
                                "SECURITY: No PROTOFORGE_ADMIN_PASSWORD configured. "
                                "Reusing the existing admin password from %s "
                                "(kept from a previous start).",
                                pw_file,
                            )
                except Exception as e:
                    logger.debug("Could not read existing admin password file: %s", e)
                if not reused:
                    default_password = secrets.token_urlsafe(16)
                    if _write_admin_password_file(pw_file, default_password):
                        self._admin_password_generated = True
                        logger.warning(
                            "SECURITY: No admin password configured. A random password has been generated "
                            "and saved to %s. Set PROTOFORGE_ADMIN_PASSWORD environment variable for explicit control.",
                            pw_file,
                        )
                    else:
                        logger.warning("Could not save admin password to file: %s. Check the file manually after startup.", pw_file)
        # FIXED-P1: 记录本次启动生效的 admin 密码（环境变量优先，否则为自动生成值）。
        # restore_from_db 会用它同步数据库中的 admin 哈希，保证“启动横幅/配置的密码
        # 永远可用”，否则 DB 里留存的是首次启动的旧密码，横幅显示的新密码登录必 401。
        # SEC-06: 密码来源为 DB（用户 Web UI 改密）时 effective 为 None，
        # restore_from_db 将保留 DB 哈希不动。
        if getattr(self, "_admin_password_unknown", False):
            self._effective_admin_password = None
            admin_user = User(
                id="admin", username="admin", password_hash="!", role="admin",  # noqa: S105
            )
        else:
            self._effective_admin_password = default_password
            admin_hash = hash_password(default_password)
            admin_user = User(
                id="admin", username="admin", password_hash=admin_hash, role="admin",
            )
        self._users["admin"] = admin_user
        self._users_by_id["admin"] = admin_user

    def set_database(self, db) -> None:
        self._db = db

    def get_user_by_id(self, user_id: str) -> User | None:
        return self._users_by_id.get(user_id)

    def get_user_by_username(self, username: str) -> User | None:
        return self._users.get(username)

    async def restore_from_db(self) -> None:
        if not self._db:
            return
        try:
            users = await self._db.load_all_users()
            for u in users:
                user = User.from_dict(u)
                if user.username == "admin":
                    # 生效密码（配置/文件/生成）verify 失败时同步 DB 哈希：
                    # - 配置来源：v1.17.1 约定，配置密码重启 resync 到 DB
                    #   （用户改密后的防回滚由 __init__ 的 "user" 状态拒绝采用
                    #   配置密码来保证，而非在此拒绝同步）
                    # - 文件/生成来源：issue #6 语义，文件密码即本次生效密码
                    # - 显式 PROTOFORGE_RESET_ADMIN_PASSWORD=true：强制重置
                    # - DB 哈希无效（损坏/占位符）：修复后可登录
                    try:
                        from protoforge.config import get_settings
                        settings = get_settings()
                        force_reset = bool(getattr(settings, "reset_admin_password", False))
                    except Exception:
                        force_reset = False
                    effective_pw = getattr(self, "_effective_admin_password", None)
                    hash_invalid = not user.password_hash or not user.password_hash.startswith("$")
                    if effective_pw and (force_reset or hash_invalid):
                        should_sync = True
                    elif effective_pw:
                        should_sync = not await verify_password_async(effective_pw, user.password_hash)
                    else:
                        should_sync = False
                    if should_sync:
                        user.password_hash = await hash_password_async(effective_pw)
                        user.login_attempts = 0
                        user.locked_until = 0.0
                        await self._persist_user(user)
                        logger.info(
                            "Admin password synchronized from the effective startup password "
                            "(reason: %s)",
                            "explicit reset flag" if force_reset
                            else "invalid stored hash" if hash_invalid
                            else "effective password differs from stored hash",
                        )
                    self._users["admin"] = user
                    self._users_by_id["admin"] = user
                else:
                    self._users[user.username] = user
                    self._users_by_id[user.id] = user
                # SEC-04: 从 DB 恢复持久化的 token_version，服务重启不丢吊销状态
                self._token_versions[user.id] = user.token_version
            logger.info("Restored %d users from database", len(users))
        except Exception as e:
            logger.warning("Failed to restore users: %s", e)

    async def authenticate(self, username: str, password: str) -> tuple[User | None, str]:
        async with self._users_lock:
            user = self._users.get(username)
            if not user:
                return None, "invalid_credentials"

            if user.locked_until > time.time():
                remaining = int(user.locked_until - time.time())
                logger.warning("User %s is locked until %.0f", username, user.locked_until)
                return None, f"account_locked:{remaining}"

            if not await verify_password_async(password, user.password_hash):
                user.login_attempts += 1
                max_attempts = _get_max_login_attempts()
                lockout_dur = _get_lockout_duration()
                if user.login_attempts >= max_attempts:
                    user.locked_until = time.time() + lockout_dur
                    logger.warning("User %s locked for %d seconds due to failed logins", username, lockout_dur)
                await self._persist_user(user)
                return None, "invalid_credentials"

            user.login_attempts = 0
            user.locked_until = 0.0
            try:
                await self._persist_user(user)
            except RuntimeError as e:
                logger.exception("Failed to persist login state for %s after successful auth: %s", username, e)
            return user, ""

    async def _persist_user(self, user: User) -> None:
        if not self._db:
            return
        try:
            await self._db.save_user(user.to_dict(include_hash=True))
        except Exception as e:
            logger.exception("Failed to persist user %s: %s", user.username, e)
            raise RuntimeError(f"Failed to persist user: {e}") from e

    async def create_user(self, username: str, password: str, role: str = "user") -> User | None:
        if not username or not isinstance(username, str):
            raise ValueError("Username must be a non-empty string")
        if not _VALID_USERNAME_PATTERN.match(username):
            raise ValueError(
                f"Username '{username}' is invalid. "
                "Must start with alphanumeric, contain only letters, digits, '_', '.', '-', max 64 chars"
            )
        if username.lower() in ("root", "system", "administrator", "null", "undefined"):
            raise ValueError(f"Username '{username}' is reserved and cannot be used")
        # FIXED-P1: 加锁保护检查+创建的原子性，防止并发创建同名用户
        async with self._users_lock:
            if username in self._users:
                return None
            ok, msg = _is_password_strong(password)
            if not ok:
                logger.warning("Password too weak for user %s: %s", username, msg)
                raise ValueError(msg)
            user = User(
                id=uuid.uuid4().hex[:12],
                username=username,
                password_hash=await hash_password_async(password),
                role=role,
            )
            if self._db:
                try:
                    await self._db.save_user(user.to_dict(include_hash=True))
                except Exception as e:
                    logger.exception("Failed to persist user %s: %s", username, e)
                    raise RuntimeError(f"Failed to create user: {e}") from e
            self._users[username] = user
            self._users_by_id[user.id] = user
            return user

    async def delete_user(self, username: str) -> bool:
        if username == "admin":
            return False
        # BUG-03: 存在性检查、最后管理员统计、DB 写入与内存更新全部放入同一临界区，
        # 防止两名管理员并发删除/降权导致系统失去所有管理员。
        async with self._users_lock:
            user = self._users.get(username)
            if not user:
                return False
            if user.role == "admin":
                admin_count = sum(1 for u in self._users.values() if u.role == "admin")
                if admin_count <= 1:
                    return False
            if self._db:
                try:
                    await self._db.delete_user(username)
                except Exception as e:
                    logger.exception("Failed to delete user %s from DB: %s", username, e)
                    raise RuntimeError(f"Failed to delete user: {e}") from e
            del self._users[username]
            self._users_by_id.pop(user.id, None)
            # SEC-04: 删号即吊销该用户全部会话
            self._token_versions.pop(user.id, None)
            return True

    def list_users(self) -> list[dict]:
        return [
            {
                "id": u.id,
                "username": u.username,
                "role": u.role,
                "created_at": u.created_at,
                "login_attempts": u.login_attempts,
                "locked": bool(u.locked_until and u.locked_until > time.time()),
            }
            for u in self._users.values()
        ]

    async def _bump_token_version(self, user: User) -> None:
        """SEC-04: 递增并持久化 token_version，使该用户所有已签发令牌立即失效。"""
        user.token_version = int(user.token_version) + 1
        self._token_versions[user.id] = user.token_version

    async def change_password(self, username: str, old_password: str, new_password: str) -> tuple[bool, str]:
        # BUG-03: 加锁保证检查+写入原子性；PERF-01: bcrypt 在线程池执行
        async with self._users_lock:
            user = self._users.get(username)
            if not user or not await verify_password_async(old_password, user.password_hash):
                return False, "Current password is incorrect"
            ok, msg = _is_password_strong(new_password)
            if not ok:
                return False, msg
            old_hash = user.password_hash
            user.password_hash = await hash_password_async(new_password)
            await self._bump_token_version(user)  # SEC-04: 改密即踢下线所有旧会话
            if self._db:
                try:
                    await self._db.save_user(user.to_dict(include_hash=True))
                except Exception as e:
                    logger.exception("Failed to update user password for %s: %s", username, e)
                    user.password_hash = old_hash
                    user.token_version -= 1
                    self._token_versions[user.id] = user.token_version
                    return False, "Password update failed, please try again later"
            # SEC-06: admin 改密成功后删除明文密码文件，仅保留数据库中的 bcrypt
            # 哈希——任何能读 data/ 目录（或拿到备份包）的人不再能获得明文口令。
            # 忘记密码可通过 PROTOFORGE_RESET_ADMIN_PASSWORD=true 显式重置。
            if username == "admin" and self._admin_password_file:
                try:
                    if os.path.exists(self._admin_password_file):
                        os.remove(self._admin_password_file)
                        logger.info(
                            "SEC-06: Plaintext admin password file removed after "
                            "Web UI password change. For emergency reset, set "
                            "PROTOFORGE_RESET_ADMIN_PASSWORD=true and restart."
                        )
                except Exception as e:
                    logger.debug("Could not remove admin password file: %s", e)
                _write_admin_state("user")
                # 明文来源已失效，改由 DB 哈希作为事实源
                self._effective_admin_password = None
                self._admin_password_unknown = True
            return True, ""

    async def reset_login_attempts(self, username: str) -> bool:
        # BUG-03: 与其他账户操作一样纳入 _users_lock 临界区，
        # 防止解锁与并发登录失败时的计数互相覆盖
        async with self._users_lock:
            user = self._users.get(username)
            if not user:
                return False
            user.login_attempts = 0
            user.locked_until = 0.0
            if self._db:
                try:
                    await self._db.save_user(user.to_dict(include_hash=True))
                except Exception as e:
                    logger.warning("Failed to reset login attempts: %s", e)
            return True

    async def admin_reset_password(self, username: str, new_password: str) -> tuple[bool, str]:
        # BUG-03: 加锁保证原子性；SEC-04: 重置密码即吊销旧会话
        async with self._users_lock:
            user = self._users.get(username)
            if not user:
                return False, "User not found"
            ok, msg = _is_password_strong(new_password)
            if not ok:
                return False, msg
            old_hash = user.password_hash
            old_attempts = user.login_attempts
            old_locked = user.locked_until
            user.password_hash = await hash_password_async(new_password)
            user.login_attempts = 0
            user.locked_until = 0.0
            await self._bump_token_version(user)
            if self._db:
                try:
                    await self._db.save_user(user.to_dict(include_hash=True))
                except Exception as e:
                    logger.exception("Failed to reset user password for %s: %s", username, e)
                    user.password_hash = old_hash
                    user.login_attempts = old_attempts
                    user.locked_until = old_locked
                    user.token_version -= 1
                    self._token_versions[user.id] = user.token_version
                    return False, "Password reset failed, please try again later"
            # SEC-06: admin 密码被管理员重置后同样删除明文文件并标记来源为 "user"
            # （与 change_password 一致：明文副本不再落盘，DB 哈希是唯一事实源）
            if username == "admin" and self._admin_password_file:
                try:
                    if os.path.exists(self._admin_password_file):
                        os.remove(self._admin_password_file)
                        logger.info(
                            "SEC-06: Plaintext admin password file removed after "
                            "admin password reset."
                        )
                except Exception as e:
                    logger.debug("Could not remove admin password file: %s", e)
                _write_admin_state("user")
                self._effective_admin_password = None
                self._admin_password_unknown = True
            return True, ""

    async def update_user_role(self, username: str, new_role: str) -> bool:
        # BUG-03: 最后管理员检查与写入放进同一临界区，防并发降权失去所有管理员
        async with self._users_lock:
            user = self._users.get(username)
            if not user:
                return False
            if new_role not in ("admin", "operator", "viewer", "user", "guest"):
                return False
            if user.role == "admin" and new_role != "admin":
                admin_count = sum(1 for u in self._users.values() if u.role == "admin")
                if admin_count <= 1:
                    return False
            old_role = user.role
            user.role = new_role
            await self._bump_token_version(user)  # SEC-04: 角色变更即吊销旧会话
            if self._db:
                try:
                    await self._db.save_user(user.to_dict(include_hash=True))
                except Exception as e:
                    logger.exception("Failed to update user role for %s: %s", username, e)
                    user.role = old_role
                    user.token_version -= 1
                    self._token_versions[user.id] = user.token_version
                    _swallowed = False
                    return _swallowed
            return True

    def get_token_version(self, user_id: str) -> int:
        return self._token_versions.get(user_id, 0)


user_manager = UserManager()
