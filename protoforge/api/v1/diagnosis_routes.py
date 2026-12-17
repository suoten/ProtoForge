"""工控报文免费诊断 API（匿名可访问，引流漏斗入口）。

三个端点：
  GET  /diagnosis/protocols   支持字段级解析的协议清单
  POST /diagnosis/frame       粘贴 Hex / base64 报文 → 字段解析 + 疑似死因
  POST /diagnosis/pcap        上传经典 pcap → 流重组 + 帧切分 + 同上

匿名放行靠 auth.py 的 _PUBLIC_PREFIXES 白名单；滥用防护依赖全局
rate_limit_middleware（100 次/分钟/IP）与 2MB 文件、20 帧解码上限。

行动 CTA（48h 商业救火联系方式）由前端按 locale 渲染，后端不返回文案。
"""

import base64
import binascii
import logging
from typing import Any

from fastapi import APIRouter, File, HTTPException, UploadFile

from protoforge.testing.diagnosis import detect_protocol, diagnose_frames
from protoforge.testing.frame_decoder import decode_frame, supported_protocols
from protoforge.testing.packet_capture import MAX_FILE_BYTES, parse_pcap, split_frames

router = APIRouter()
logger = logging.getLogger(__name__)

MAX_HEX_TOTAL = 64 * 1024        # 粘贴 Hex 总量上限
MAX_FRAMES_DECODED = 20          # 单次请求最多解码的帧数
MAX_FRAME_BYTES = 4096           # 单帧字节上限


def _decode_hex_to_bytes(hex_text: str) -> bytes:
    cleaned = "".join(ch for ch in str(hex_text) if ch not in " \t\r\n:-")
    try:
        return binascii.unhexlify(cleaned)
    except (binascii.Error, ValueError) as e:
        raise HTTPException(status_code=400, detail=f"hex 解析失败: {e}") from e


def _split_hex_lines(hex_text: str) -> list[str]:
    """按行切分粘贴的 Hex（每行视为一帧；空行跳过）。"""
    lines = [ln.strip() for ln in str(hex_text).replace(";", "\n").splitlines()]
    return [ln for ln in lines if ln]


def _build_response(frames_raw: list[tuple[str, bytes]], protocol: str) -> dict[str, Any]:
    """统一组装诊断响应：frames + suspicions + truncated。"""
    frames: list[dict[str, Any]] = []
    truncated = False
    for idx, (proto, raw) in enumerate(frames_raw[:MAX_FRAMES_DECODED]):
        try:
            result = decode_frame(proto, raw)
            result["frame_index"] = idx
            frames.append(result)
        except ValueError:
            continue
        except Exception as e:  # 解码器兜底：单帧失败不炸服务
            logger.exception("diagnosis decode error: %s", e)
            frames.append({"protocol": proto, "frame_index": idx,
                           "hex": raw.hex(" "), "length": len(raw),
                           "summary": "解码器内部错误", "fields": [],
                           "errors": [f"解码器内部错误: {e}"]})
    truncated = len(frames_raw) > MAX_FRAMES_DECODED
    suspicions = diagnose_frames(frames)
    if not frames and frames_raw:
        suspicions.append({"code": "no_frames", "count": len(frames_raw), "frames": [],
                           "title": {"zh": "没有识别出可解析的帧",
                                     "en": "No parsable frames recognised"},
                           "detail": {"zh": "试试直接指定协议，或确认报文来自这 9 种协议之一。",
                                      "en": "Try selecting a protocol explicitly, or confirm the "
                                            "traffic belongs to one of the 9 supported protocols."}})
    resp: dict[str, Any] = {
        "protocol": protocol,
        "total_frames": len(frames_raw),
        "frames": frames,
        "suspicions": suspicions,
        "truncated": truncated,
    }
    return resp


@router.get("/diagnosis/protocols")
async def list_diagnosis_protocols():
    """列出支持字段级解析的协议（免登录）。"""
    return {"protocols": supported_protocols()}


@router.post("/diagnosis/frame")
async def diagnose_frame(body: dict[str, Any]):
    """粘贴 Hex / base64 报文诊断（免登录）。

    body::

        {"protocol": "auto" | "modbus_tcp" | ...,
         "hex": "54 1D ...",            # 每行一帧；空格/冒号分隔均可
         "data_base64": "..."}          # 与 hex 二选一
    """
    protocol = str(body.get("protocol", "auto")).strip().lower() or "auto"
    if protocol != "auto" and protocol not in supported_protocols():
        raise HTTPException(status_code=400, detail=(
            f"Unsupported protocol: {protocol}. Supported: "
            f"{', '.join(supported_protocols())}, or 'auto'"))
    hex_text = body.get("hex", "")
    if hex_text:
        if len(str(hex_text)) > MAX_HEX_TOTAL:
            raise HTTPException(status_code=400, detail=f"hex 输入超过 {MAX_HEX_TOTAL // 1024}KB 上限")
        lines = _split_hex_lines(hex_text)
        frames_raw: list[tuple[str, bytes]] = []
        for ln in lines:
            frame_bytes = _decode_hex_to_bytes(ln)
            if not frame_bytes:
                continue
            if len(frame_bytes) > MAX_FRAME_BYTES:
                frame_bytes = frame_bytes[:MAX_FRAME_BYTES]
            if protocol == "auto":
                proto, best = detect_protocol(frame_bytes)
                frames_raw.append((proto or "modbus_tcp", frame_bytes))
            else:
                frames_raw.append((protocol, frame_bytes))
            if len(frames_raw) >= MAX_FRAMES_DECODED * 2:
                break
        return _build_response(frames_raw, protocol)
    if body.get("data_base64"):
        try:
            raw = base64.b64decode(body["data_base64"])
        except Exception as e:
            raise HTTPException(status_code=400, detail=f"base64 解析失败: {e}") from e
        if len(raw) > MAX_FRAME_BYTES:
            raw = raw[:MAX_FRAME_BYTES]
        if protocol == "auto":
            proto, _best = detect_protocol(raw)
            protocol_used = proto or "modbus_tcp"
        else:
            protocol_used = protocol
        return _build_response([(protocol_used, raw)], protocol)
    raise HTTPException(status_code=400, detail="hex 或 data_base64 必须提供其一")


@router.post("/diagnosis/pcap")
async def diagnose_pcap(file: UploadFile = File(...)):
    """上传经典 pcap 抓包诊断（免登录，≤2MB，最多解码 20 帧）。"""
    data = await file.read()
    if len(data) > MAX_FILE_BYTES:
        raise HTTPException(status_code=400, detail=f"抓包文件超过 {MAX_FILE_BYTES // 1024 // 1024}MB 上限")
    if not data:
        raise HTTPException(status_code=400, detail="空文件")
    try:
        parsed = parse_pcap(data)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e
    except Exception as e:
        logger.exception("pcap parse error: %s", e)
        raise HTTPException(status_code=500, detail=f"抓包解析内部错误: {e}") from e

    frames_raw: list[tuple[str, bytes]] = []
    # TCP 流：先按协议帧结构切分，再逐帧自动识别
    for stream in parsed["tcp_streams"]:
        if len(frames_raw) >= MAX_FRAMES_DECODED:
            break
        best_frames: list[bytes] = []
        best_score = -100
        for proto in supported_protocols():
            chunks = split_frames(stream, proto)
            if not chunks or chunks == [stream]:
                continue
            score = sum(_chunk_score(proto, c) for c in chunks[:MAX_FRAMES_DECODED])
            if score > best_score:
                best_frames, best_score = chunks, score
        chosen = best_frames if best_score > 0 else [stream]
        for chunk in chosen:
            if len(frames_raw) >= MAX_FRAMES_DECODED:
                break
            chunk = chunk[:MAX_FRAME_BYTES]
            proto, _best = detect_protocol(chunk)
            frames_raw.append((proto or "modbus_tcp", chunk))
    # UDP：每个载荷独立识别
    for payload in parsed["udp_payloads"]:
        if len(frames_raw) >= MAX_FRAMES_DECODED:
            break
        payload = payload[:MAX_FRAME_BYTES]
        proto, _best = detect_protocol(payload)
        frames_raw.append((proto or "modbus_tcp", payload))

    resp = _build_response(frames_raw, "auto")
    resp["source"] = {"packets": parsed["packets"], "linktype": parsed["linktype"],
                      "tcp_streams": len(parsed["tcp_streams"]),
                      "udp_payloads": len(parsed["udp_payloads"]),
                      "warnings": parsed["warnings"]}
    return resp


def _chunk_score(protocol: str, chunk: bytes) -> int:
    from protoforge.testing.diagnosis import score_decode
    try:
        return score_decode(decode_frame(protocol, chunk))
    except Exception:
        return -100
