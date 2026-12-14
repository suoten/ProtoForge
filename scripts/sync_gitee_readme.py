#!/usr/bin/env python3
"""推送 GitHub 后，将 Gitee 仓库首页 README 覆写为中文版（平台即语言策略）。

背景：GitHub 与 Gitee 共用同一 git 历史，两边默认渲染的都是 README.md。
出海改造后 README.md 已改为英文默认（GitHub 主阵地），但 Gitee 用户是国内
工控人群——本脚本通过 Gitee API 在推送后单独覆写 Gitee 侧的 README.md
内容（基于 README_zh-CN.md），本地仓库与 GitHub 保持单一英文历史。

用法（需要环境变量 GITEE_TOKEN，私人令牌，scope: projects）::

    python scripts/sync_gitee_readme.py

可选参数::

    --branch master   # Gitee 目标分支，默认 master
    --repo suoten/ProtoForge

逻辑：
1. 读取 README_zh-CN.md（中文完整版）；
2. 将其头部的 "English" 链接替换为指向 GitHub 仓库（Gitee 上无本地英文文件）；
3. Gitee API PUT 覆写 README.md（base64 内容 + commit message 自动标注）。
未配置 GITEE_TOKEN 时优雅跳过（与 sync_gitee_releases.py 同约定）。
"""

import base64
import os
import sys

import httpx

REPO_DEFAULT = "suoten/ProtoForge"
BRANCH_DEFAULT = "master"
ZH_SOURCE = "README_zh-CN.md"
API = "https://gitee.com/api/v5"


def _token() -> str:
    tok = os.environ.get("GITEE_TOKEN", "").strip()
    if not tok:
        print("! 未配置 GITEE_TOKEN 环境变量，跳过 Gitee README 覆写")
        print("  创建私人令牌: https://gitee.com/profile/personal_access_tokens (scope: projects)")
        return ""
    return tok


def _zh_content_for_gitee() -> str:
    base = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    path = os.path.join(base, ZH_SOURCE)
    with open(path, encoding="utf-8") as f:
        s = f.read()
    # Gitee 上没有 README.md=英文文件的语境，English 链接指向 GitHub 仓库首页
    s = s.replace("[English](README.md)", "[English (GitHub 默认)](https://github.com/suoten/ProtoForge)")
    return s


def main() -> int:
    token = _token()
    if not token:
        return 0

    repo = REPO_DEFAULT
    branch = BRANCH_DEFAULT
    args = sys.argv[1:]
    if "--repo" in args:
        repo = args[args.index("--repo") + 1]
    if "--branch" in args:
        branch = args[args.index("--branch") + 1]

    content = _zh_content_for_gitee()
    payload = {
        "access_token": token,
        "content": base64.b64encode(content.encode("utf-8")).decode("ascii"),
        "branch": branch,
        "message": "docs: 首页 README 同步为中文版（平台即语言策略，本地/GitHub 为英文默认）",
    }

    url = f"{API}/repos/{repo}/contents/README.md"
    with httpx.Client(timeout=30) as client:
        # 先取现有文件 sha（Gitee 更新接口需要）
        sha = ""
        try:
            r = client.get(url, params={"access_token": token, "ref": branch})
            if r.status_code == 200:
                sha = r.json().get("sha", "")
        except httpx.HTTPError as e:
            print(f"! 读取 Gitee README 现状失败：{e}")

        if sha:
            payload["sha"] = sha

        r = client.put(url, json=payload)
        if r.status_code in (200, 201):
            print(f"✅ Gitee {repo} README.md 已覆写为中文版 (branch={branch})")
            return 0
        print(f"! Gitee 覆写失败 HTTP {r.status_code}: {r.text[:300]}")
        return 1


if __name__ == "__main__":
    sys.exit(main())
