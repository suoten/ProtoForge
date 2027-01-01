"""admin 密码文件与配置密码一致性回归（v1.17.1）。

用户求助场景（便携版按 data/.admin_password 文件内容登录失败）：
.env 设置 PROTOFORGE_ADMIN_PASSWORD 时其优先级高于密码文件且旧版
不同步文件——文件内容成为"无效的旧密码"。修复后：配置密码会在启动时
自动同步写入密码文件，保证"打开文件看到的密码 = 实际生效密码"。
"""

import os
from types import SimpleNamespace

import pytest

from protoforge.core.auth import UserManager, verify_password


class _FakeSettings:
    def __init__(self, admin_password: str):
        self.admin_password = admin_password


@pytest.fixture()
def isolated_env(monkeypatch, tmp_path):
    """隔离 app_root 到临时目录 + 按需打桩 get_settings。"""
    app = tmp_path / "ProtoForge"
    (app / "data").mkdir(parents=True)
    import protoforge.core.paths as paths_mod
    monkeypatch.setattr(paths_mod, "app_root", lambda: app)

    import protoforge.config as config_mod
    holder = {"settings": _FakeSettings("")}
    monkeypatch.setattr(config_mod, "get_settings",
                        lambda: holder["settings"])
    holder["app_root"] = app
    return holder


def _pw_file(holder):
    return holder["app_root"] / "data" / ".admin_password"


def test_config_password_not_written_to_file(isolated_env):
    """SEC-06: 配置密码生效时**不再**向磁盘写入明文副本（v1.17.1 的
    "文件密码 = 生效密码" 约定已废弃——.env/环境变量本身就是密码来源，
    再落一份明文只会扩大泄露面）。生效密码仍可通过登录验证。"""
    isolated_env["settings"] = _FakeSettings("envpw123")
    um = UserManager()
    assert not _pw_file(isolated_env).exists()
    assert um._effective_admin_password == "envpw123"
    admin = um._users["admin"]
    assert verify_password("envpw123", admin.password_hash)


def test_config_password_change_resyncs_on_restart(isolated_env):
    """重启时改了配置密码 → 生效密码跟随更新（无明文文件参与）。"""
    isolated_env["settings"] = _FakeSettings("oldpw")
    UserManager()
    assert not _pw_file(isolated_env).exists()

    isolated_env["settings"] = _FakeSettings("newpw456")
    um = UserManager()
    assert not _pw_file(isolated_env).exists()
    assert um._effective_admin_password == "newpw456"
    assert verify_password("newpw456", um._users["admin"].password_hash)


def test_file_reused_when_no_config_password(isolated_env):
    """未配置密码时沿用已有文件（issue #6 修复行为保持不变）。"""
    _pw_file(isolated_env).write_text("filepw", encoding="utf-8")
    um = UserManager()
    assert um._effective_admin_password == "filepw"
    assert verify_password("filepw", um._users["admin"].password_hash)
    # 文件不被覆盖
    assert _pw_file(isolated_env).read_text(encoding="utf-8") == "filepw"


def test_generated_password_written_to_file(isolated_env):
    """首次启动（无配置密码、无文件）生成随机密码并落盘。"""
    um = UserManager()
    pw = _pw_file(isolated_env).read_text(encoding="utf-8")
    assert pw and um._effective_admin_password == pw
    assert verify_password(pw, um._users["admin"].password_hash)
    # Windows 下 chmod 可能无效，仅要求文件存在且内容非空
