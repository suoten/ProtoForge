"""ARCH-03: 统一的 JWT 密钥持久化存储（单一事实源，原子落盘）。

此前 config.py 与 core/auth.py 各自维护一套读写 data/.jwt_secret 的逻辑，
使用两把不同的锁，且直接 open(..., "w") 写入——多进程同时启动时可能读到
半写入的空文件并生成不同密钥，导致部分用户登录态随机失效（401）。
"""

import logging
import os
import secrets
import threading
from pathlib import Path

logger = logging.getLogger(__name__)

_SECRET_MIN_LENGTH = 32
_lock = threading.Lock()


def _atomic_write(path: Path, content: str) -> None:
    """临时文件 + fsync + os.replace 原子写入，杜绝半写入文件。"""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = path.with_name(path.name + ".tmp")
    with open(tmp_path, "w", encoding="utf-8") as f:
        f.write(content)
        f.flush()
        os.fsync(f.fileno())
    os.replace(str(tmp_path), str(path))
    try:
        os.chmod(path, 0o600)
    except OSError as e:
        logger.debug("Could not set secret file permissions: %s", e)


def load_or_create_secret(path: str | Path) -> str:
    """从 path 加载 JWT 密钥；不存在或无效时生成新密钥并原子落盘。"""
    with _lock:
        p = Path(path)
        try:
            if p.exists():
                saved = p.read_text(encoding="utf-8").strip()
                if saved and len(saved) >= _SECRET_MIN_LENGTH:
                    return saved
        except Exception as e:
            logger.debug("Could not read persistent JWT secret: %s", e)
        new_key = secrets.token_urlsafe(_SECRET_MIN_LENGTH)
        try:
            _atomic_write(p, new_key)
            logger.info("Generated and saved new JWT secret to %s", p)
        except Exception as e:
            logger.warning("Could not persist JWT secret: %s. Tokens will invalidate on restart.", e)
        return new_key
