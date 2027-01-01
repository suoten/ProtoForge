"""ProtoForge 一键升级（v1.17.0）。

三种安装形态三种升级路径（install_kind）：
- ``portable``（PyInstaller 便携包）：下载新便携 zip → 解压校验 → 生成
  update.ps1（放在程序目录外）→ 分离启动 → ps1 停旧进程 / 换目录 /
  保留 data/ → 重启新版本；
- ``pip``：后台执行 ``pip install -U protoforge-sim``，完成后提示重启服务；
- ``docker`` / ``source``：不提供一键升级，仅返回手动命令。

安全设计（对应"升级后不能用了"的担忧）：
- data/ 目录先移出再换包，换完立即移回；任何一步失败自动回滚到 .old；
- zip 先完整下载到本地并校验内部结构（必须含 ProtoForge/ProtoForge.exe），
  校验不过不动现有目录；
- 下载/解压全部发生在程序目录之外的暂存位置，中途断电不影响现有安装；
- 提示支持"跳过此版本"（data/update_prefs.json）——当前版本好用可以不升级，
  已跳过的版本不再弹横幅/托盘通知。

下载源优先级：Gitee 发行版附件（国内快）→ GitHub Release 资产 →
PROTOFORGE_UPDATE_MIRROR 环境变量配置的镜像前缀。
所有网络/文件异常一律静默降级为 failed 状态，绝不影响主服务。
"""

from __future__ import annotations

import asyncio
import json
import logging
import os
import shutil
import subprocess
import sys
import threading
import zipfile
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)

GITEE_RELEASE_API = "https://gitee.com/api/v5/repos/suoten/ProtoForge/releases/latest"
ASSET_NAME_TEMPLATE = "ProtoForge-v{version}-win64-portable.zip"
ZIP_ROOT = "ProtoForge"  # build_desktop.py 打包根目录名
MIRROR_ENV = "PROTOFORGE_UPDATE_MIRROR"  # 例: https://ghproxy.cn/

# SEC-07: 自更新供应链安全约束
_TRUSTED_DOWNLOAD_HOSTS = {
    "github.com", "objects.githubusercontent.com", "gitee.com", "download.gitee.com",
}
_MAX_DOWNLOAD_BYTES = 2 * 1024 * 1024 * 1024        # 下载体积上限 2GB
_MAX_ZIP_UNCOMPRESSED = 4 * 1024 * 1024 * 1024      # 解压总体积上限 4GB（防 zip bomb）
_MAX_ZIP_FILE_SIZE = 1 * 1024 * 1024 * 1024         # 单文件解压体积上限 1GB
_MAX_ZIP_FILE_COUNT = 50_000                        # 条目数上限

_CREATE_DETACHED = 0x00000008 | 0x00000200  # DETACHED_PROCESS | CREATE_NEW_PROCESS_GROUP


# ---------------------------------------------------------------------------
# 安装形态识别
# ---------------------------------------------------------------------------

def install_kind() -> str:
    """当前安装形态: portable / pip / docker / source。"""
    if os.environ.get("PF_DOCKER") == "1" or Path("/.dockerenv").exists():
        return "docker"
    if getattr(sys, "frozen", False):
        return "portable"
    try:
        pkg_dir = Path(__file__).resolve().parent.parent.parent
        if pkg_dir.parent.name == "site-packages":
            return "pip"
    except (OSError, ValueError):
        pass
    return "source"


def can_one_click() -> bool:
    return install_kind() in ("portable", "pip")


# ---------------------------------------------------------------------------
# "跳过此版本"偏好（当前版本好用可以不升级）
# ---------------------------------------------------------------------------

def _prefs_path() -> Path:
    from protoforge.core.paths import app_root
    return app_root() / "data" / "update_prefs.json"


def get_dismissed_version() -> str | None:
    try:
        return json.loads(_prefs_path().read_text(encoding="utf-8")).get("dismissed_version")
    except Exception as e:  # 偏好读取失败按"未跳过"降级，不影响版本检查主流程
        logger.debug("get_dismissed_version: ignored exception: %s", e)
        return None


def set_dismissed_version(version: str | None) -> None:
    """记录/清除跳过的版本（version=None 清除）。"""
    path = _prefs_path()
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        if version is None:
            path.unlink(missing_ok=True)
        else:
            path.write_text(json.dumps({"dismissed_version": str(version)}, ensure_ascii=False),
                            encoding="utf-8")
    except Exception as e:  # 偏好写失败不影响主流程
        logger.debug("set_dismissed_version ignored: %s", e)


# ---------------------------------------------------------------------------
# 升级状态机（模块级单例，路由层轮询读取）
# ---------------------------------------------------------------------------

_state: dict[str, Any] = {
    "state": "idle",            # idle/downloading/downloaded/applying/ready/failed
    "target_version": None,
    "progress": 0.0,            # 0-100
    "downloaded": 0,
    "total": None,
    "source": None,             # gitee/github/mirror
    "error": None,
    "message": "",
    "install_kind": install_kind(),
}
_lock = threading.Lock()
_download_task: asyncio.Task | None = None


def get_state() -> dict[str, Any]:
    with _lock:
        return dict(_state)


def _set_state(**kwargs: Any) -> None:
    with _lock:
        _state.update(kwargs)


# ---------------------------------------------------------------------------
# 下载源解析
# ---------------------------------------------------------------------------

def _mirror_prefix() -> str:
    return os.environ.get(MIRROR_ENV, "").strip().rstrip("/") + "/" \
        if os.environ.get(MIRROR_ENV, "").strip() else ""


def _trusted_mirror_hosts() -> frozenset[str]:
    """SEC-07: 可信镜像主机白名单（PROTOFORGE_TRUSTED_MIRRORS，逗号分隔）。

    优先读环境变量（与 PROTOFORGE_UPDATE_MIRROR 读取方式一致），
    其次读设置项。
    """
    raw = os.environ.get("PROTOFORGE_TRUSTED_MIRRORS", "").strip()
    if not raw:
        try:
            from protoforge.config import get_settings
            raw = getattr(get_settings(), "trusted_mirrors", "") or ""
        except Exception as e:
            logger.debug("trusted mirror hosts read ignored: %s", e)
            raw = ""
    return frozenset(h.strip().lower() for h in raw.split(",") if h.strip())


def _is_trusted_download_url(url: str) -> bool:
    """SEC-07: 强制 https 且仅允许受信任域名，杜绝明文 http 下载链路被劫持注入恶意包。"""
    try:
        from urllib.parse import urlparse
        parsed = urlparse(url)
        return parsed.scheme == "https" and (parsed.hostname or "").lower() in _TRUSTED_DOWNLOAD_HOSTS
    except Exception as e:
        logger.debug("trusted url check ignored: %s", e)
        return False


def _is_trusted_mirror_url(url: str) -> bool:
    """SEC-07: 镜像 URL 单独校验——https 且主机在官方域或 PROTOFORGE_TRUSTED_MIRRORS 白名单内。

    此前只检查 mirrored.startswith("https://")，任何 https 恶意镜像均可绕过白名单。
    """
    try:
        from urllib.parse import urlparse
        parsed = urlparse(url)
        host = (parsed.hostname or "").lower()
        return parsed.scheme == "https" and host in (_TRUSTED_DOWNLOAD_HOSTS | _trusted_mirror_hosts())
    except Exception as e:
        logger.debug("trusted mirror url check ignored: %s", e)
        return False


async def find_portable_asset(version: str) -> tuple[str, str] | None:
    """返回 (下载 URL, 来源标签)；Gitee 附件优先 → GitHub 资产 → 镜像前缀。

    version 为不带 v 前缀的版本号。
    """
    import httpx

    asset_name = ASSET_NAME_TEMPLATE.format(version=version)
    headers = {"User-Agent": "protoforge-self-update"}

    # 1) Gitee 发行版附件（国内直连快）
    try:
        async with httpx.AsyncClient(trust_env=False, timeout=10) as client:
            resp = await client.get(GITEE_RELEASE_API, headers=headers)
            if resp.status_code == 200:
                tag = (resp.json().get("tag_name") or "").lstrip("vV")
                if tag == version:
                    for a in resp.json().get("assets") or []:
                        name = a.get("name") or ""
                        url = a.get("browser_download_url") or ""
                        if name == asset_name and _is_trusted_download_url(url):  # SEC-07: 仅 https + 受信任域名
                            return url, "gitee"
    except Exception as e:
        logger.debug("gitee release lookup ignored: %s", e)

    # 2) GitHub Release 资产
    from protoforge.core.version_check import RELEASES_API
    gh_url = f"https://github.com/suoten/ProtoForge/releases/download/v{version}/{asset_name}"
    try:
        async with httpx.AsyncClient(trust_env=False, timeout=10) as client:
            resp = await client.get(RELEASES_API, headers=headers)
            if resp.status_code == 200:
                release = resp.json()
                tag = (release.get("tag_name") or "").lstrip("vV")
                if tag == version:
                    for a in release.get("assets") or []:
                        if (a.get("name") or "") == asset_name:
                            url = a.get("browser_download_url") or gh_url
                            if _mirror_prefix():
                                mirrored = _mirror_prefix() + url
                                # SEC-07: 必须对 mirrored 本身做域名白名单校验——
                                # 此前只校验原始 url，任何 https:// 恶意镜像均可绕过
                                if _is_trusted_download_url(url) and _is_trusted_mirror_url(mirrored):
                                    return mirrored, "mirror"
                                logger.warning(
                                    "SEC-07: mirror URL rejected (host not in PROTOFORGE_TRUSTED_MIRRORS "
                                    "or not https), falling back to official source"
                                )
                            if _is_trusted_download_url(url):
                                return url, "github"
    except Exception as e:
        logger.debug("github release lookup ignored: %s", e)

    # 3) 配置了镜像时按约定 URL 直下（SEC-07: 镜像必须 https 且主机在可信白名单）
    if _mirror_prefix():
        mirrored = _mirror_prefix() + gh_url
        if _is_trusted_download_url(gh_url) and _is_trusted_mirror_url(mirrored):
            return mirrored, "mirror"
        logger.warning("SEC-07: mirror URL rejected (host not whitelisted or not https), self-update via mirror rejected")
    return None


# ---------------------------------------------------------------------------
# 下载 → 校验 → 解压 → 生成换目录脚本
# ---------------------------------------------------------------------------

def _work_dir() -> Path:
    from protoforge.core.paths import app_root
    return app_root().parent  # 程序目录的同级（换目录操作要求同卷）


def _zip_path() -> Path:
    return _work_dir() / f"{ZIP_ROOT}-update.zip"


def _staging_dir() -> Path:
    return _work_dir() / f"{ZIP_ROOT}.new"


def _verify_zip(zip_path: Path) -> bool:
    """校验 zip 结构与安全性：根目录必须有 ProtoForge/ProtoForge.exe。

    SEC-07: 额外防护——拒绝符号链接条目（防 symlink 逃逸）、限制条目数与
    解压总体积/单文件体积（防 zip bomb）。
    """
    try:
        with zipfile.ZipFile(zip_path) as zf:
            names = zf.namelist()
            if f"{ZIP_ROOT}/ProtoForge.exe" not in names:
                return False
            if len(names) > _MAX_ZIP_FILE_COUNT:
                logger.warning("SEC-07: zip entries %d exceed limit", len(names))
                return False
            total_uncompressed = 0
            for info in zf.infolist():
                n = info.filename
                if n.startswith("/") or ".." in Path(n).parts or (n and n[1:3] == ":\\"):
                    return False
                # SEC-07: 符号链接条目 = 潜在逃逸路径，一律拒绝
                if (info.external_attr >> 16) & 0o170000 == 0o120000:
                    logger.warning("SEC-07: zip contains symlink entry: %s", n)
                    return False
                if info.file_size > _MAX_ZIP_FILE_SIZE:
                    logger.warning("SEC-07: zip entry %s too large: %d bytes", n, info.file_size)
                    return False
                total_uncompressed += info.file_size
            if total_uncompressed > _MAX_ZIP_UNCOMPRESSED:
                logger.warning("SEC-07: zip total uncompressed size %d exceeds limit", total_uncompressed)
                return False
            return True
    except Exception as e:
        logger.warning("self update zip verify failed: %s", e)
        return False


async def _resolve_trusted_url(url: str, headers: dict, timeout: float = 30.0) -> str:
    """SEC-07: 手动跟随重定向并逐跳校验目标域名受信任，返回最终安全 URL。

    GitHub/Gitee 资产下载会 302 到 CDN（objects.githubusercontent.com 等），
    不能简单 follow_redirects=False（会彻底断掉下载）；改为每一跳都强制
    https + 域名白名单（官方域 ∪ PROTOFORGE_TRUSTED_MIRRORS ∪ 源站主机），
    防止下载链路被 302 劫持到恶意主机。
    """
    import httpx
    from urllib.parse import urljoin, urlparse

    current = url
    origin_host = (urlparse(url).hostname or "").lower()
    allowed_hosts = _TRUSTED_DOWNLOAD_HOSTS | _trusted_mirror_hosts() | {origin_host}
    async with httpx.AsyncClient(trust_env=False, timeout=timeout, follow_redirects=False) as client:
        for _hop in range(6):
            req = client.build_request("GET", current, headers=headers)
            resp = await client.send(req, stream=True)
            if 300 <= resp.status_code < 400 and resp.headers.get("location"):
                next_url = urljoin(current, resp.headers["location"])
                parsed = urlparse(next_url)
                host = (parsed.hostname or "").lower()
                await resp.aclose()
                if parsed.scheme != "https" or host not in allowed_hosts:
                    raise RuntimeError(
                        f"SEC-07: 重定向目标不受信任，已中止下载（{next_url}）。"
                        "如为自有镜像，请将其主机名加入 PROTOFORGE_TRUSTED_MIRRORS。"
                    )
                current = next_url
                continue
            await resp.aclose()
            return current
    raise RuntimeError("SEC-07: 重定向次数超限，已中止下载")


async def _fetch_and_verify_sha256(url: str, zip_path: Path) -> tuple[bool, str]:
    """SEC-07: 若发布资产附带 .sha256 校验文件则强制校验哈希；无校验文件时明确告警。"""
    import hashlib

    import httpx

    headers = {"User-Agent": "protoforge-self-update"}
    try:
        sha_url = f"{url}.sha256"
        # SEC-07: 逐跳校验重定向目标域名后再取校验文件
        sha_url = await _resolve_trusted_url(sha_url, headers, timeout=15.0)
        async with httpx.AsyncClient(trust_env=False, timeout=15, follow_redirects=False) as client:
            resp = await client.get(sha_url, headers=headers)
            if resp.status_code != 200:
                return False, f"SHA-256 checksum file not available (HTTP {resp.status_code})"
            expected = resp.text.strip().split()[0].lower()
        if len(expected) != 64:
            return False, "invalid SHA-256 checksum format"
        h = hashlib.sha256()
        with open(zip_path, "rb") as f:
            for chunk in iter(lambda: f.read(1024 * 1024), b""):
                h.update(chunk)
        actual = h.hexdigest()
        if actual != expected:
            return False, f"SHA-256 mismatch: expected {expected}, got {actual}"
        return True, "ok"
    except Exception as e:
        return False, f"SHA-256 verification error: {e}"


async def download_and_stage(version: str) -> None:
    """后台任务：下载 → 校验 → 解压到 <app>.new → 生成换目录脚本 → ready。"""
    try:
        found = await find_portable_asset(version)
        if not found:
            raise RuntimeError(f"v{version} 的便携包资产未找到（发行版可能还没出包）")
        url, source = found
        _set_state(state="downloading", target_version=version, source=source,
                   progress=0.0, downloaded=0, total=None, error=None,
                   message=f"正在从 {source} 下载 v{version} 便携包")

        import httpx
        zip_path = _zip_path()
        zip_path.parent.mkdir(parents=True, exist_ok=True)
        got = 0
        headers = {"User-Agent": "protoforge-self-update"}
        # SEC-07: 先逐跳校验重定向链（禁用自动跟随），再对最终受信任 URL 流式下载
        final_url = await _resolve_trusted_url(url, headers, timeout=30.0)
        async with httpx.AsyncClient(trust_env=False, timeout=30, follow_redirects=False) as client:
            async with client.stream("GET", final_url, headers=headers) as resp:
                if resp.status_code != 200:
                    raise RuntimeError(f"下载失败: HTTP {resp.status_code}")
                total = int(resp.headers.get("Content-Length") or 0) or None
                if total and total > _MAX_DOWNLOAD_BYTES:
                    raise RuntimeError(f"下载体积 {total} 字节超过安全上限，已中止（防异常/恶意包）")
                _set_state(total=total)
                with open(zip_path, "wb") as f:
                    async for chunk in resp.aiter_bytes(256 * 1024):
                        f.write(chunk)
                        got += len(chunk)
                        if got > _MAX_DOWNLOAD_BYTES:
                            raise RuntimeError("下载体积超过安全上限，已中止（防异常/恶意包）")
                        pct = (got / total * 100.0) if total else 0.0
                        _set_state(downloaded=got, total=total, progress=round(pct, 1))
        if not _verify_zip(zip_path):
            zip_path.unlink(missing_ok=True)
            raise RuntimeError("下载的包结构校验未通过（缺少 ProtoForge.exe 或包含可疑路径/条目）")

        # SEC-07: SHA-256 校验——发布资产附带 .sha256 时强制比对；校验失败即中止，
        # 防止镜像污染或下载链路被劫持后执行恶意可执行文件（等同 RCE）。
        sha_ok, sha_msg = await _fetch_and_verify_sha256(url, zip_path)
        if not sha_ok:
            logger.warning("SEC-07: SHA-256 verification not passed: %s", sha_msg)
            # NEW-03: 修正此前自相矛盾的提示文案（fail-closed 是正确行为，但旧文案
            # "跳过哈希校验继续" 会误导用户以为升级将继续进行）
            _set_state(message="SHA-256 校验未通过，正在中止升级以保障安全")
            zip_path.unlink(missing_ok=True)
            raise RuntimeError(f"升级已中止：SHA-256 校验未通过（{sha_msg}）。当前版本未受影响。")

        # 解压到暂存目录 <app>.new
        staging = _staging_dir()
        if staging.exists():
            shutil.rmtree(staging, ignore_errors=True)
        with zipfile.ZipFile(zip_path) as zf:
            zf.extractall(staging)
        if not (staging / ZIP_ROOT / "ProtoForge.exe").exists():
            raise RuntimeError("解压后未找到 ProtoForge.exe")
        zip_path.unlink(missing_ok=True)

        # 生成换目录脚本（放在程序目录的同级，脚本自身不被换掉）
        ps1 = _write_update_ps1(version)
        _set_state(state="ready", progress=100.0, message="新版本已就绪，应用后将自动重启",
                   error=None, ps1=str(ps1))
    except Exception as e:
        logger.warning("self update download failed: %s", e)
        _set_state(state="failed", error=str(e), message="升级准备失败，当前版本未受影响")
        _cleanup_staging()


def _cleanup_staging() -> None:
    shutil.rmtree(_staging_dir(), ignore_errors=True)
    _zip_path().unlink(missing_ok=True)


def _write_update_ps1(version: str) -> Path:
    """生成换目录 PowerShell 脚本（UTF-8 BOM，中文路径安全）。"""
    from protoforge.core.paths import app_root
    app = app_root()
    ps1 = app.parent / f"{ZIP_ROOT.lower()}_update_v{version}.ps1"
    # 注意: data 目录在 exe 旁边（便携"配置随目录走"），换目录时必须保留
    script = f"""$ErrorActionPreference = 'Stop'
$log  = '{app.parent / (ZIP_ROOT.lower() + "_update.log")}'
$cur  = '{app}'
$new  = '{app}.new'
$old  = '{app}.old'
$dataBak = '{app}.data.bak'
function Log($m) {{ Add-Content -Path $log -Value ("[" + (Get-Date -Format 'HH:mm:ss') + '] ' + $m) }}
try {{
    Log "=== self update to v{version} start ==="
    if (-not (Test-Path "$new\\ProtoForge.exe")) {{ throw "staging incomplete: ProtoForge.exe missing" }}
    # 1. data 目录先移出（任何失败都不碰旧安装）
    if (Test-Path "$cur\\data") {{ Move-Item "$cur\\data" $dataBak -Force }}
    # 2. 停止当前进程（本脚本已与响应解耦）
    Get-Process '{ZIP_ROOT}' -ErrorAction SilentlyContinue | Stop-Process -Force
    Start-Sleep -Seconds 1
    # 3. 换目录
    if (Test-Path $old) {{ Remove-Item $old -Recurse -Force }}
    Rename-Item $cur $old
    Rename-Item $new $cur
    # 4. data 移回
    if (Test-Path $dataBak) {{ Move-Item $dataBak "$cur\\data" }}
    if (-not (Test-Path "$cur\\ProtoForge.exe")) {{ throw "swap failed: exe missing after swap" }}
    # 5. 重启
    Start-Process -FilePath "$cur\\ProtoForge.exe" -WorkingDirectory $cur
    Log "update finished OK"
}} catch {{
    Log ("FAILED: " + $_.Exception.Message)
    # 回滚：新目录已顶上则换回旧的
    if ((Test-Path $old) -and (-not (Test-Path "$cur\\ProtoForge.exe"))) {{
        if (Test-Path $cur) {{ Remove-Item $cur -Recurse -Force -ErrorAction SilentlyContinue }}
        Rename-Item $old $cur
    }}
    if ((Test-Path $dataBak) -and (-not (Test-Path "$cur\\data"))) {{
        Move-Item $dataBak "$cur\\data" -Force -ErrorAction SilentlyContinue
    }}
    if (Test-Path $new) {{ Remove-Item $new -Recurse -Force -ErrorAction SilentlyContinue }}
    try {{ Start-Process -FilePath "$cur\\ProtoForge.exe" -WorkingDirectory $cur }} catch {{}}
    Log "rolled back to previous version"
}}
"""
    ps1.write_text(script, encoding="utf-8-sig")
    return ps1


def apply_portable_update() -> dict[str, Any]:
    """分离启动换目录脚本；2 秒后脚本停进程换包重启（响应已先行返回）。"""
    if sys.platform != "win32":
        raise RuntimeError("便携包一键升级仅支持 Windows")
    st = get_state()
    if st["state"] != "ready":
        raise RuntimeError(f"当前状态不可应用升级: {st['state']}")
    ps1 = Path(st["ps1"])
    if not ps1.exists():
        raise RuntimeError("升级脚本不存在，请重新下载")
    _set_state(state="applying", message="正在切换到新版本，服务将自动重启")
    subprocess.Popen(
        ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(ps1)],
        creationflags=_CREATE_DETACHED, close_fds=True,
        cwd=str(ps1.parent),
    )
    return {"ok": True, "message": "升级脚本已启动，服务将在数秒内自动重启"}


# ---------------------------------------------------------------------------
# pip 安装形态
# ---------------------------------------------------------------------------

async def pip_upgrade() -> None:
    """后台 pip 升级 protoforge-sim（仅 pip 形态）。"""
    try:
        _set_state(state="downloading", message="正在通过 pip 升级 protoforge-sim",
                   progress=0.0, error=None)
        proc = await asyncio.create_subprocess_exec(
            sys.executable, "-m", "pip", "install", "-U", "protoforge-sim",
            stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.STDOUT,
        )
        out, _ = await asyncio.wait_for(proc.communicate(), timeout=600)
        if proc.returncode == 0:
            _set_state(state="ready", progress=100.0,
                       message="pip 升级完成，请重启 ProtoForge 服务生效",
                       error=None, ps1=None)
        else:
            raise RuntimeError(f"pip 退出码 {proc.returncode}: {(out or b'')[-500:].decode(errors='replace')}")
    except Exception as e:
        logger.warning("pip upgrade failed: %s", e)
        _set_state(state="failed", error=str(e), message="pip 升级失败，当前版本未受影响")


def start_download(version: str) -> dict[str, Any]:
    """入口：按安装形态启动后台升级准备任务。"""
    global _download_task
    with _lock:
        if _state["state"] in ("downloading", "applying"):
            raise RuntimeError(f"升级正在进行中（{_state['state']}），请稍候")
    kind = install_kind()
    if kind == "docker":
        raise RuntimeError("Docker 部署请使用 docker pull suoten/protoforge:latest 升级")
    if kind == "source":
        raise RuntimeError("源码运行请 git pull 后重启升级")
    _set_state(state="downloading", target_version=version, error=None, message="")
    if kind == "portable":
        _download_task = asyncio.create_task(download_and_stage(version))
    else:
        _download_task = asyncio.create_task(pip_upgrade())
    return {"ok": True, "kind": kind, "version": version}
