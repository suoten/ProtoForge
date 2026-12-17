"""疑似死因规则库 + 自动协议识别打分（工控报文免费诊断）。

输入 frame_decoder.decode_frame 的结果列表，输出结构化疑似死因（中英双语），
并支持在未指定协议时对 9 种协议逐一试解、按解码质量自动择优。

规则只基于解码器已输出的 errors / 异常码 —— 不重复实现协议校验，保证与
黄金用例门禁背书的解码器一致。
"""

from __future__ import annotations

from typing import Any

from protoforge.testing.frame_decoder import decode_frame, supported_protocols

# 错误文案模式 → (code, title_zh, title_en, detail_zh, detail_en)
_ERROR_RULES: list[tuple[str, str, str, str, str, str]] = [
    ("CRC 校验失败", "modbus_crc",
     "Modbus RTU CRC 校验失败",
     "Modbus RTU CRC check failed",
     "先核对串口参数（波特率/数据位/校验位/停止位）是否与从站一致；CRC 为低字节在前，"
     "计算范围是从站地址到数据域末尾。若参数一致仍失败，多半是抓包错位或 485 总线干扰。",
     "Verify serial params (baudrate/data bits/parity/stop bits) against the slave. "
     "CRC is little-endian, computed over addr..data end. If params match, suspect "
     "frame misalignment or RS-485 interference."),
    ("CS 校验失败", "cs_sum",
     "校验和 CS 不匹配",
     "Checksum (CS) mismatch",
     "DL/T 645 与 CJ/T 188 的数据域按规约需 +0x33 隐藏后传输——确认算校验时的数据域是"
     "原始值还是隐藏值；此外网关改写过帧也会导致 CS 不符。",
     "DL/T 645 and CJ/T 188 transmit the data field +0x33 masked. Make sure the checksum "
     "covers the correct representation; gateway-rewritten frames also break CS."),
    ("BCC 校验失败", "bcc_xor",
     "MEWTOCOL BCC 校验失败",
     "MEWTOCOL BCC check failed",
     "BCC 是从起始符 '%' 到 BCC 之前所有字符的异或；帧内任何字符（含站号）被网关改动都会失配。",
     "BCC is the XOR of all bytes from '%' up to (not including) BCC. Any character "
     "rewritten in transit breaks it."),
    ("MBAP length", "mbap_length",
     "MBAP 长度字段与实际帧长不符",
     "MBAP length field does not match actual frame",
     "常见于：网关分包/粘包、抓包截断，或把 RTU 帧直接塞进了 TCP。检查中转设备是否"
     "按完整 Modbus TCP 帧转发。",
     "Typically gateway fragmentation/coalescing, capture truncation, or a raw RTU "
     "frame stuffed into TCP. Check whether the intermediary forwards full Modbus/TCP frames."),
    ("Protocol ID 应为 0", "mbap_proto_id",
     "MBAP Protocol ID 不为 0",
     "MBAP Protocol ID is not 0",
     "标准 Modbus TCP 该字段恒为 0；非 0 说明中间网关/代理改写或占用此字段做透传标记。",
     "Standard Modbus/TCP keeps this at 0. Non-zero means an intermediary rewrites "
     "or uses this field as a tunnel marker."),
    ("TPKT length", "tpkt_length",
     "TPKT 长度与实际不符",
     "TPKT length does not match actual data",
     "S7 单帧常超过一个 MTU，需要 TCP 流重组后再看；若已重组仍不符，多为抓包截断。",
     "S7 frames often exceed one MTU — reassemble the TCP stream first. If it still "
     "mismatches, the capture is likely truncated."),
    ("APDU length", "apdu_length",
     "IEC 104 APDU 长度不符",
     "IEC 104 APDU length mismatch",
     "104 APDU 最长 253+2 字节；长度不符常见于帧错位或抓包截断。",
     "104 APDU is at most 253+2 bytes. Mismatch usually means misalignment or truncated capture."),
    ("≠ 0x68", "start_0x68",
     "起始字节不是 0x68",
     "Start byte is not 0x68",
     "104 / DL/T 645 / CJ/T 188 都以 0x68 起始：先确认协议选对了；若选对了，多半是"
     "0/1 基偏移导致帧错位（把第二个字节当成了帧头）。",
     "104, DL/T 645 and CJ/T 188 all start with 0x68. Confirm the protocol; if correct, "
     "this is typically 0/1-based offset misalignment."),
    ("结束符", "end_0x16",
     "帧结束符不是 0x16",
     "Frame end byte is not 0x16",
     "数据域长度 L 与实际字节数不符——常见于长度算错，或 645/188 的 +0x33 隐藏未处理。",
     "The declared data length L does not match the byte count — often a wrong length "
     "calculation, or the 645/188 +0x33 masking was not handled."),
    ("剩余字节", "asdu_tail",
     "ASDU 尾部有剩余字节",
     "Trailing bytes after ASDU objects",
     "多信息对象未展开或 SQ 压缩编址——属信息性提示，帧本身可能没问题。",
     "Multiple information objects or SQ-compressed addressing — informational; the frame "
     "itself may be fine."),
    ("body length 声明", "fins_body",
     "FINS/TCP body 长度不符",
     "FINS/TCP body length mismatch",
     "TCP 分段或抓包截断：FINS 长帧需流重组后再看。",
     "TCP segmentation or truncated capture — reassemble the stream for long FINS frames."),
    ("子头", "mc_subheader",
     "MC 帧子头不是 0x5000",
     "MC frame subheader is not 0x5000",
     "不是 3E 二进制帧：三菱还有 4E/3C/ASCII 帧格式，或抓到了纯 ASCII 终端数据。",
     "Not a 3E binary frame — Mitsubishi also uses 4E/3C/ASCII formats, or the capture "
     "contains plain ASCII terminal data."),
    ("缺少 FINS magic", "fins_magic",
     "缺少 FINS/TCP magic 头",
     "Missing FINS/TCP magic header",
     "这不是 FINS over TCP：欧姆龙还有 UDP FINS 与串口 FINS，载荷不带 'FINS' 头。",
     "Not FINS over TCP — Omron UDP/serial FINS payloads do not carry the 'FINS' header."),
    ("非 MEWTOCOL", "mewtocol_ascii",
     "不是 MEWTOCOL ASCII 帧",
     "Not a MEWTOCOL ASCII frame",
     "松下 MEWTOCOL 帧以 '%' 起始、CR 结尾；二进制数据说明协议选错。",
     "MEWTOCOL frames start with '%' and end with CR; binary data indicates the wrong protocol."),
    ("帧不是 ASCII", "mewtocol_ascii",
     "含非 ASCII 字节",
     "Contains non-ASCII bytes",
     "MEWTOCOL 是纯 ASCII 协议：非 ASCII 说明抓到的是二进制帧（协议选错）。",
     "MEWTOCOL is pure ASCII — non-ASCII bytes mean this is a binary frame (wrong protocol)."),
]

_MB_EXCEPTIONS = {
    1: ("功能码不支持", "Illegal function"),
    2: ("地址越界（0/1 基偏移最常见）", "Illegal data address (check 0/1-based offset)"),
    3: ("数据类型/长度不支持", "Illegal data value"),
    4: ("从站执行失败", "Slave device failure"),
    5: ("确认（ACK）", "Acknowledge"),
    6: ("从站忙", "Slave busy"),
    8: ("存储奇偶错误", "Memory parity error"),
    10: ("网关不可达", "Gateway unavailable"),
    11: ("网关目标无响应", "Gateway target no response"),
}


def score_decode(result: dict[str, Any]) -> int:
    """给单帧解码结果打分：无错且摘要可信者得分高，失步/截断者扣分。"""
    score = 0
    if not result.get("errors"):
        score += 4
    summary = result.get("summary", "")
    for bad in ("非", "不完整", "截断", "缺", "不足"):
        if bad in summary:
            score -= 5
            break
    score += min(len(result.get("fields", [])), 4)
    return score


def detect_protocol(data: bytes) -> tuple[str | None, dict[str, Any] | None]:
    """自动识别协议：逐一试解，返回 (最佳协议, 解码结果)。全部失败返回 (None, None)。"""
    best_proto: str | None = None
    best_result: dict[str, Any] | None = None
    best_score = -100
    for proto in supported_protocols():
        try:
            result = decode_frame(proto, data)
        except ValueError:
            continue
        score = score_decode(result)
        if score > best_score:
            best_proto, best_result, best_score = proto, result, score
    return best_proto, best_result


def _iter_fields(fields: list[dict[str, Any]]):
    """深度优先遍历字段树（含 children）。"""
    for fld in fields:
        yield fld
        yield from _iter_fields(fld.get("children", []))


def diagnose_frames(frames: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """对解码结果列表跑死因规则，聚合输出（同 code 合并，记录帧序号）。"""
    aggregated: dict[str, dict[str, Any]] = {}
    for idx, frame in enumerate(frames):
        causes: list[tuple[str, str, str, str, str]] = []
        for err in frame.get("errors", []):
            for pattern, code, tz, te, dz, de in _ERROR_RULES:
                if pattern in err:
                    causes.append((code, tz, te, dz, de))
                    break
        # Modbus 异常响应：从异常码给死因（Exception Code 可能在 PDU 子字段里）
        for fld in _iter_fields(frame.get("fields", [])):
            if fld.get("name") == "Exception Code":
                try:
                    exc = int(fld.get("value", "0x00"), 16)
                except ValueError:
                    continue
                zh, en = _MB_EXCEPTIONS.get(exc, (f"异常码 {exc}", f"Exception code {exc}"))
                causes.append(("modbus_exception",
                               f"Modbus 从站返回异常：{zh}",
                               f"Modbus exception response: {en}",
                               "从站明确拒绝了请求——读不到数据时优先核对寄存器地址偏移与功能码。",
                               "The slave explicitly rejected the request — when data is missing, "
                               "check register offset and function code first."))
        for code, tz, te, dz, de in causes:
            item = aggregated.get(code)
            if item is None:
                aggregated[code] = {"code": code, "count": 1, "frames": [idx],
                                    "title": {"zh": tz, "en": te},
                                    "detail": {"zh": dz, "en": de}}
            else:
                item["count"] += 1
                if idx not in item["frames"]:
                    item["frames"].append(idx)
    return list(aggregated.values())
