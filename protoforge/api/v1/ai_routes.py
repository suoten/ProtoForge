"""AI 点表导入 API（v1.13.1）：LLM 解析说明书文本 → 设备配置 / 一键建设备。

POST /ai/extract-points          {text, protocol_hint?} → 结构化配置（不落库）
POST /ai/create-device-from-text {text, name?, device_id?, protocol_hint?} → 创建+自动启动

LLM 默认本地 Ollama（OpenAI 兼容 /v1），配置见 protoforge/ai_extract.py。
创建走 device_routes.create_device 同一管道（校验/落库/回滚/webhook 完全一致）。

PERF-02: AIClient 底层是同步 httpx，本地 Ollama 推理一次 10-60s+。此前直接在
async def 路由中调用会冻结与所有工业协议共享的事件循环（虚拟 PLC 集体失联）。
现统一通过 asyncio.to_thread 移入线程池执行，并用信号量限制并发数。
"""

import asyncio
import logging
import re
from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from pydantic import ValidationError

from protoforge.ai_analyze import analyze_debug_logs
from protoforge.ai_extract import MAX_TEXT_CHARS, extract_device_config
from protoforge.api.v1._helpers import _get_log_bus
from protoforge.api.v1.auth import require_operator, require_user
from protoforge.models.device import DeviceConfig

router = APIRouter()
logger = logging.getLogger(__name__)

# PERF-02: 限制并发 AI 调用数，防止密码爆破式请求耗尽线程池
_AI_SEMAPHORE = asyncio.Semaphore(2)


def _ai_unavailable(result: dict[str, Any]) -> HTTPException:
    """LLM 不可用/失败 → 502，detail 带完整配置指引（前端弹窗直接展示）。"""
    msg = str(result.get("error", "LLM 解析失败"))
    hint = str(result.get("hint", "")).strip()
    if hint:
        msg += f"　→　{hint}"
    return HTTPException(status_code=502, detail=msg,
                         headers={"X-ProtoForge-AI-Hint": hint})


def _do_extract(body: dict[str, Any]) -> dict[str, Any]:
    text = str(body.get("text", "")).strip()
    if not text:
        raise HTTPException(status_code=400, detail="text 不能为空")
    if len(text) > MAX_TEXT_CHARS:
        raise HTTPException(status_code=400,
                            detail=f"text 超长（>{MAX_TEXT_CHARS} 字符），请先分段")
    result = extract_device_config(text, protocol_hint=str(body.get("protocol_hint", "")))
    if not result.get("ok"):
        raise _ai_unavailable(result)
    return result


@router.post("/ai/extract-points")
async def extract_points(body: dict[str, Any],
                         _user: dict[str, Any] = Depends(require_operator)):
    """解析说明书/寄存器表文本为设备配置 JSON（仅返回，不创建设备）。"""
    async with _AI_SEMAPHORE:
        return await asyncio.to_thread(_do_extract, body)


@router.post("/ai/analyze-logs")
async def analyze_logs(body: dict[str, Any],
                       _user: dict[str, Any] = Depends(require_user)):
    """AI 调试排障（v1.13.4）：拉取调试日志 → LLM 结构化诊断（每条结论带日志出处）。

    body: {count?, protocol?, device_id?, direction?, message_type?, question?}
    """
    # PERF-02: 非数字 count 此前直接 500，改为显式 400
    try:
        count = int(body.get("count", 200))
    except (TypeError, ValueError) as e:
        raise HTTPException(status_code=400, detail=f"count 必须是整数，收到: {body.get('count')!r}") from e
    count = max(1, min(count, 1000))
    protocol = str(body.get("protocol", "")).strip() or None
    device_id = str(body.get("device_id", "")).strip() or None
    direction = str(body.get("direction", "")).strip() or None
    message_type = str(body.get("message_type", "")).strip() or None

    log_bus = _get_log_bus()
    entries = log_bus.get_recent(count=count * 5, protocol=protocol, device_id=device_id)
    if direction:
        entries = [e for e in entries if e.get("direction") == direction]
    if message_type:
        entries = [e for e in entries if message_type in e.get("message_type", "")]
    entries = entries[-count:]

    async with _AI_SEMAPHORE:
        result = await asyncio.to_thread(analyze_debug_logs, entries, str(body.get("question", "")))
    if not result.get("ok"):
        raise _ai_unavailable(result)
    return result


@router.post("/ai/create-device-from-text")
async def create_device_from_text(body: dict[str, Any],
                                  _user: dict[str, Any] = Depends(require_operator)):
    """一步到位：LLM 解析文本 → 创建并自动启动仿真设备（复用 /devices 创建管道）。"""
    # 延迟导入避免循环依赖（device_routes 不依赖本模块）
    from protoforge.api.v1.device_routes import create_device as _create_device_route

    async with _AI_SEMAPHORE:
        result = await asyncio.to_thread(_do_extract, body)
    device = result["device"]
    name = str(body.get("name", "")).strip() or device["name"]
    device_id = str(body.get("device_id", "")).strip() or (
        "ai-" + re.sub(r"[^a-zA-Z0-9_-]+", "-", name).strip("-").lower()[:40]
        or f"ai-{int(__import__('time').time())}")

    config = DeviceConfig(
        id=device_id,
        name=name,
        protocol=device["protocol"],
        points=device["points"],
        protocol_config=device.get("protocol_config") or {},
    )
    try:
        resp = await _create_device_route(config, _user=_user)
    except ValidationError as e:
        raise HTTPException(status_code=400,
                            detail=f"LLM 提取结果未通过设备配置校验：{e}") from e
    return {"ok": True, "device": resp, "device_id": device_id,
            "point_count": len(device["points"]), "model": result.get("model"),
            "notes": result.get("notes", [])}
