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
    global _SECRET_KEY
    with _SECRET_KEY_LOCK:  # FIXED: 添加锁保护，避免并发读写_SECRET_KEY
        try:
            key_dir = os.path.dirname(_SECRET_KEY_FILE)
            os.makedirs(key_dir, exist_ok=True)
            if os.path.exists(_SECRET_KEY_FILE):
                with open(_SECRET_KEY_FILE) as f:
                    saved = f.read().strip()
                if saved and len(saved) >= _SECRET_KEY_MIN_LENGTH:
                    _SECRET_KEY = saved
                    return saved
        except Exception as e:
            logger.debug("Could not load persistent JWT secret: %s", e)
        new_key = _generate_secret_key()
        _SECRET_KEY = new_key
        try:
            key_dir = os.path.dirname(_SECRET_KEY_FILE)
            os.makedirs(key_dir, exist_ok=True)
            with open(_SECRET_KEY_FILE, "w") as f:
                f.write(new_key)
            try:
                os.chmod(_SECRET_KEY_FILE, 0o600)
            except OSError as chmod_err:
                logger.debug("Could not set JWT secret file permissions: %s", chmod_err)
            logger.info("Generated and saved new JWT secret to %s", _SECRET_KEY_FILE)
        except Exception as e:
            logger.warning("Could not persist JWT secret: %s. Tokens will invalidate on restart.", e)
        return new_key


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


def create_refresh_token(user_id: str, expires_in: int | None = None) -> str:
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
    }
    return jwt.encode(payload, get_secret_key(), algorithm="HS256")


def verify_token(token: str) -> dict | None:
    try:
        payload = jwt.decode(token, get_secret_key(), algorithms=["HS256"])
        return payload
    except jwt.ExpiredSignatureError:
        logger.debug("Token expired")
        return None
    except jwt.InvalidTokenError as e:
        logger.debug("Invalid token: %s", e)
        return None


def verify_token_with_reason(token: str) -> tuple[dict | None, str | None]:
    try:
        payload = jwt.decode(token, get_secret_key(), algorithms=["HS256"])
        return payload, None
    except jwt.ExpiredSignatureError:
        return None, "token_expired"
    except jwt.InvalidTokenError as e:
        return None, f"token_invalid:{e}"


def verify_refresh_token(token: str) -> str | None:
    payload = verify_token(token)
    if not payload:
        return None
    if payload.get("type") != "refresh":
        return None
    return payload.get("sub")


@dataclass
class User:
    id: str
    username: str
    password_hash: str
    role: str = "user"
    created_at: float = field(default_factory=time.time)
    login_attempts: int = 0
    locked_until: float = 0.0

    def to_dict(self, include_hash: bool = False) -> dict[str, Any]:
        d = {
            "id": self.id,
            "username": self.username,
            "role": self.role,
            "created_at": self.created_at,
            "login_attempts": self.login_attempts,
            "locked_until": self.locked_until,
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


class UserManager:
    def __init__(self):
        self._users: dict[str, User] = {}
        self._users_by_id: dict[str, User] = {}
        self._token_versions: dict[str, int] = {}
        self._db = None
        # FIXED-P1: 添加异步锁保护 _users/_users_by_id 并发访问，防止 TOCTOU 竞态
        self._users_lock = asyncio.Lock()
        default_password: str | None = None
        try:
            from protoforge.config import get_settings
            default_password = get_settings().admin_password
            if not default_password:
                default_password = None
        except Exception as e:
            logger.warning("Failed to load admin password from config: %s", e)
            default_password = None
        pw_from_config = bool(default_password)
        self._admin_password_file: str | None = None
        self._admin_password_generated = False
        if not default_password:
            # FIXED(Issue#6): 此前无 PROTOFORGE_ADMIN_PASSWORD 时**每次启动都重新
            # 随机生成密码并覆盖 data/.admin_password**——用户重启一次服务，
            # 上次记录的密码就作废，admin/admin 也不可用（高频登录失败根因）。
            # 现改为：已有密码文件则沿用；首次启动才生成并落盘。
            from protoforge.core.paths import app_root as _app_root
            pw_file = os.path.join(str(_app_root()), "data", ".admin_password")
            self._admin_password_file = pw_file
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
                try:
                    os.makedirs(os.path.dirname(pw_file), exist_ok=True)
                    with open(pw_file, "w", encoding="utf-8") as f:
                        f.write(default_password)
                    try:
                        os.chmod(pw_file, 0o600)
                    except OSError as chmod_err:
                        logger.debug("Could not set admin password file permissions: %s", chmod_err)
                    self._admin_password_generated = True
                    logger.warning(
                        "SECURITY: No admin password configured. A random password has been generated "
                        "and saved to %s. Set PROTOFORGE_ADMIN_PASSWORD environment variable for explicit control.",
                        pw_file,
                    )
                except Exception as e:
                    logger.warning("Could not save admin password to file: %s. Check the file manually after startup.", e)
        elif default_password == "admin":  # noqa: S105
            logger.warning(
                "SECURITY: Using default admin password 'admin'. "
                "Set PROTOFORGE_ADMIN_PASSWORD environment variable to change it in production!"
            )
        # v1.17.1: 配置(.env PROTOFORGE_ADMIN_PASSWORD)显式设置密码时，同步写入
        # data/.admin_password——保证"打开密码文件看到的密码"永远与实际生效密码
        # 一致。此前配置密码优先级高于文件且不同步，用户按文件内容登录必失败
        # （高频求助：便携版按 admin password 文件内容打不开）。
        if pw_from_config and default_password:
            try:
                from protoforge.core.paths import app_root as _app_root_sync
                sync_file = os.path.join(str(_app_root_sync()), "data", ".admin_password")
                os.makedirs(os.path.dirname(sync_file), exist_ok=True)
                existing_synced = ""
                try:
                    with open(sync_file, "r", encoding="utf-8") as f:
                        existing_synced = f.read().strip()
                except Exception as e:
                    logger.debug("Could not read existing admin password file: %s", e)
                if existing_synced != default_password:
                    with open(sync_file, "w", encoding="utf-8") as f:
                        f.write(default_password)
                    try:
                        os.chmod(sync_file, 0o600)
                    except OSError as chmod_err:
                        logger.debug("Could not set admin password file permissions: %s", chmod_err)
                    logger.info(
                        "Admin password source is config (PROTOFORGE_ADMIN_PASSWORD); "
                        "synced to %s so the file always matches the effective password.",
                        sync_file,
                    )
            except Exception as e:
                logger.warning("Failed to sync admin password file from config: %s", e)
        # FIXED-P1: 记录本次启动生效的 admin 密码（环境变量优先，否则为自动生成值）。
        # restore_from_db 会用它同步数据库中的 admin 哈希，保证“启动横幅/配置的密码
        # 永远可用”，否则 DB 里留存的是首次启动的旧密码，横幅显示的新密码登录必 401。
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
                    # FIXED-P1: 启动时同步 admin 密码：环境变量 PROTOFORGE_ADMIN_PASSWORD（或
                    # 自动生成的密码）是权威来源。此前仅 PROTOFORGE_RESET_ADMIN_PASSWORD=true
                    # 才同步，导致 DB 里永远是首次启动的旧密码，而启动横幅显示的是新密码，
                    # 用户按横幅输入“正确密码”也报 401。现在每次启动都同步，横幅/配置密码永远可用。
                    try:
                        from protoforge.config import get_settings
                        settings = get_settings()
                        effective_pw = getattr(self, "_effective_admin_password", None) or settings.admin_password
                        if effective_pw and not verify_password(effective_pw, user.password_hash):
                            user.password_hash = hash_password(effective_pw)
                            user.login_attempts = 0
                            user.locked_until = 0.0
                            await self._persist_user(user)
                            logger.info(
                                "Admin password synchronized from PROTOFORGE_ADMIN_PASSWORD "
                                "(or auto-generated password shown in the startup banner)"
                            )
                    except Exception as e:
                        logger.warning("Failed to synchronize admin password: %s", e)
                    self._users["admin"] = user
                    self._users_by_id["admin"] = user
                else:
                    self._users[user.username] = user
                    self._users_by_id[user.id] = user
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

            if not verify_password(password, user.password_hash):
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
                password_hash=hash_password(password),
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
        user = self._users.get(username)
        if not user:
            return False
        if user.role == "admin":
            admin_count = sum(1 for u in self._users.values() if u.role == "admin")
            if admin_count <= 1:
                return False
        # FIXED-P1: 加锁保护删除操作的原子性
        async with self._users_lock:
            if username in self._users:
                user = self._users[username]
                if self._db:
                    try:
                        await self._db.delete_user(username)
                    except Exception as e:
                        logger.exception("Failed to delete user %s from DB: %s", username, e)
                        raise RuntimeError(f"Failed to delete user: {e}") from e
                del self._users[username]
                self._users_by_id.pop(user.id, None)
                return True
            return False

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

    async def change_password(self, username: str, old_password: str, new_password: str) -> tuple[bool, str]:
        user = self._users.get(username)
        if not user or not verify_password(old_password, user.password_hash):
            return False, "Current password is incorrect"
        ok, msg = _is_password_strong(new_password)
        if not ok:
            return False, msg
        old_hash = user.password_hash
        user.password_hash = hash_password(new_password)
        if self._db:
            try:
                await self._db.save_user(user.to_dict(include_hash=True))
            except Exception as e:
                logger.exception("Failed to update user password for %s: %s", username, e)
                user.password_hash = old_hash
                return False, "Password update failed, please try again later"
        return True, ""

    async def reset_login_attempts(self, username: str) -> bool:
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
        user = self._users.get(username)
        if not user:
            return False, "User not found"
        ok, msg = _is_password_strong(new_password)
        if not ok:
            return False, msg
        old_hash = user.password_hash
        old_attempts = user.login_attempts
        old_locked = user.locked_until
        user.password_hash = hash_password(new_password)
        user.login_attempts = 0
        user.locked_until = 0.0
        if self._db:
            try:
                await self._db.save_user(user.to_dict(include_hash=True))
            except Exception as e:
                logger.exception("Failed to reset user password for %s: %s", username, e)
                user.password_hash = old_hash
                user.login_attempts = old_attempts
                user.locked_until = old_locked
                return False, "Password reset failed, please try again later"
        return True, ""

    async def update_user_role(self, username: str, new_role: str) -> bool:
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
        self._token_versions[user.id] = self._token_versions.get(user.id, 0) + 1
        if self._db:
            try:
                await self._db.save_user(user.to_dict(include_hash=True))
            except Exception as e:
                logger.exception("Failed to update user role for %s: %s", username, e)
                user.role = old_role
                self._token_versions[user.id] = self._token_versions.get(user.id, 0) - 1
                _swallowed = False
                return _swallowed
        return True

    def get_token_version(self, user_id: str) -> int:
        return self._token_versions.get(user_id, 0)


user_manager = UserManager()
