"""抓包文件解析与 TCP 流帧切分（工控报文免费诊断用，纯标准库，无 scapy 依赖）。

支持经典 pcap（v1，含纳秒变体）；pcapng 明确提示另存为 pcap。
链路层支持 Ethernet (LINKTYPE 1) 与 Raw IP (LINKTYPE 101)，其余给出警告并尝试
启发式 IPv4 扫描。TCP 按 (协议, 源, 目的, 源端口, 目的端口) 重组为流缓冲，
UDP 每个报文独立为一个候选帧。

安全边界：调用方限制文件 ≤2MB；本模块所有循环都有帧数/字节上限，恶意输入
只会提前截断，不会无界消耗资源。
"""

from __future__ import annotations

import struct
from typing import Any

MAX_FILE_BYTES = 2 * 1024 * 1024   # 2MB 抓包文件上限
MAX_PACKETS = 500                  # 最多扫描的数据包数
MAX_STREAMS = 50                   # 最多重组的 TCP 流数
MAX_FRAME_BYTES = 4096             # 单帧上限（超长切分即终止）
MAX_SPLIT_FRAMES = 100             # 单流最多切出的候选帧数

_PCAP_MAGICS = {
    b"\xa1\xb2\xc3\xd4": ">",
    b"\xd4\xc3\xb2\xa1": "<",
    b"\xa1\xb2\x3c\x4d": "<",   # 纳秒
    b"\x4d\x3c\xb2\xa1": ">",
}
_PCAPNG_MAGIC = b"\x0a\x0d\x0d\x0a"


def parse_pcap(data: bytes) -> dict[str, Any]:
    """解析经典 pcap，返回 {tcp_streams, udp_payloads, packets, linktype, warnings}。

    tcp_streams: 每条 TCP 流按捕获顺序拼接的载荷字节串
    udp_payloads: 每个 UDP 报文的载荷
    """
    if len(data) > MAX_FILE_BYTES:
        raise ValueError(f"抓包文件超过 {MAX_FILE_BYTES // 1024 // 1024}MB 上限")
    if data[:4] == _PCAPNG_MAGIC:
        raise ValueError("暂不支持 pcapng 格式：请在 Wireshark 中 另存为 → pcap 格式 后重新上传")
    endian = _PCAP_MAGICS.get(data[:4])
    if endian is None:
        raise ValueError("不是有效的 pcap 文件（magic 头不匹配）")
    if len(data) < 24:
        raise ValueError("pcap 全局头不完整")
    _v_maj, _v_min, _tz, _sig, _snap, linktype = struct.unpack(endian + "HHiIII", data[4:24])

    tcp_streams: dict[tuple[str, int, str, int, int], bytearray] = {}
    udp_payloads: list[bytes] = []
    warnings: list[str] = []
    packets = 0
    pos = 24
    n = len(data)
    while pos + 16 <= n and packets < MAX_PACKETS:
        _ts, _tus, incl_len, _orig = struct.unpack(endian + "IIII", data[pos:pos + 16])
        if incl_len == 0 or incl_len > 262144 or pos + 16 + incl_len > n:
            warnings.append("记录长度异常，已停止扫描（文件可能截断）")
            break
        packet = data[pos + 16:pos + 16 + incl_len]
        pos += 16 + incl_len
        packets += 1
        _extract_packet(packet, linktype, tcp_streams, udp_payloads, warnings)
    else:
        if packets >= MAX_PACKETS:
            warnings.append(f"抓包超过 {MAX_PACKETS} 包，仅扫描前 {MAX_PACKETS} 包")

    if linktype not in (1, 101):
        warnings.append(f"链路层类型 {linktype} 非以太网/Raw-IP，按启发式解析，结果可能不准")

    return {
        "tcp_streams": [bytes(s) for s in tcp_streams.values()][:MAX_STREAMS],
        "udp_payloads": udp_payloads[:MAX_STREAMS],
        "packets": packets,
        "linktype": linktype,
        "warnings": warnings,
    }


def _extract_packet(packet: bytes, linktype: int,
                    tcp_streams: dict, udp_payloads: list, warnings: list) -> None:
    """从单个链路层帧中提取 IPv4 TCP/UDP 载荷。"""
    if linktype == 1:
        if len(packet) < 14:
            return
        ethertype = struct.unpack(">H", packet[12:14])[0]
        off = 14
        if ethertype == 0x8100 and len(packet) >= 18:  # VLAN tag
            ethertype = struct.unpack(">H", packet[16:18])[0]
            off = 18
        if ethertype != 0x0800:
            return
        ip = packet[off:]
    elif linktype == 101:
        ip = packet
    else:
        # 启发式：在帧内寻找 IPv4 头（version=4, IHL>=5, 版本/IHL 半字节合法）
        ip = None
        for i in range(0, min(len(packet), 64)):
            b = packet[i]
            if b >> 4 == 4 and (b & 0x0F) >= 5:
                ip = packet[i:]
                break
        if ip is None:
            return
    _handle_ip(ip, tcp_streams, udp_payloads)


def _handle_ip(ip: bytes, tcp_streams: dict, udp_payloads: list) -> None:
    if len(ip) < 20:
        return
    if ip[0] >> 4 != 4:
        return
    ihl = (ip[0] & 0x0F) * 4
    if ihl < 20 or len(ip) < ihl:
        return
    total_len = struct.unpack(">H", ip[2:4])[0]
    if total_len < ihl:
        return
    ip = ip[:min(total_len, len(ip))]
    proto = ip[9]
    src = ".".join(str(b) for b in ip[12:16])
    dst = ".".join(str(b) for b in ip[16:20])
    l4 = ip[ihl:]
    if proto == 6:
        if len(l4) < 20:
            return
        sport, dport = struct.unpack(">HH", l4[0:4])
        tcp_hl = (l4[12] >> 4) * 4
        if tcp_hl < 20 or len(l4) < tcp_hl:
            return
        payload = l4[tcp_hl:]
        if not payload:
            return
        key = (src, sport, dst, dport, proto)
        buf = tcp_streams.setdefault(key, bytearray())
        if len(buf) + len(payload) > MAX_STREAMS * MAX_FRAME_BYTES:
            return
        buf.extend(payload)
    elif proto == 17:
        if len(l4) < 8:
            return
        sport, dport, ulen = struct.unpack(">HHH", l4[0:6])
        payload = l4[8:min(ulen, len(l4))] if ulen >= 8 else l4[8:]
        if payload:
            udp_payloads.append(payload)


# ---------------------------------------------------------------------------
#  按协议帧结构切分流缓冲
# ---------------------------------------------------------------------------

def split_frames(buffer: bytes, protocol: str) -> list[bytes]:
    """按指定协议的帧结构把 TCP 流缓冲切成候选帧（尽力而为，不完整尾巴也保留）。"""
    if not buffer:
        return []
    splitter = _SPLITTERS.get(protocol)
    if splitter is None:
        return [buffer]
    return splitter(buffer)


def _split_length_prefixed(buffer: bytes, len_off: int, endian: str, length_add: int,
                           min_len: int, max_len: int) -> list[bytes]:
    """通用长度前缀切分：total = 声明长度字段 + length_add。

    modbus_tcp: length 字段(偏移4)不含 MBAP 头 6 字节 → add=6；
    s7(TPKT): length 字段(偏移2)即整帧长 → add=0。
    失步时逐字节前移重扫，直到帧数上限。
    """
    frames: list[bytes] = []
    pos = 0
    n = len(buffer)
    while pos < n and len(frames) < MAX_SPLIT_FRAMES:
        if n - pos < len_off + 2:
            frames.append(buffer[pos:])
            break
        declared = struct.unpack(endian + "H", buffer[pos + len_off:pos + len_off + 2])[0]
        total = declared + length_add
        if total < min_len or total > max_len:
            pos += 1  # 失步：从下一个字节重新扫描
            continue
        end = pos + total
        if end > n:
            frames.append(buffer[pos:])   # 截断尾巴
            break
        frames.append(buffer[pos:end])
        pos = end
    return frames


def _split_modbus_tcp(buffer: bytes) -> list[bytes]:
    # MBAP: tx(2) proto(2) length(2, = 6 之后的字节数) → 帧长 = 6 + length
    return _split_length_prefixed(buffer, 6, 4, ">", 7, 300, _total_ofs=6)


def _split_s7(buffer: bytes) -> list[bytes]:
    # TPKT length 字段 = 整帧长
    return _split_length_prefixed(buffer, 4, 2, ">", 7, 2000, _total_ofs=0)


def _split_fins(buffer: bytes) -> list[bytes]:
    frames: list[bytes] = []
    pos = 0
    n = len(buffer)
    while pos < n and len(frames) < MAX_SPLIT_FRAMES:
        if n - pos < 8 or buffer[pos:pos + 4] != b"FINS":
            frames.append(buffer[pos:])
            break
        body = struct.unpack(">I", buffer[pos + 4:pos + 8])[0]
        total = 8 + body
        if body <= 0 or body > 4096:
            frames.append(buffer[pos:])
            break
        frames.append(buffer[pos:min(pos + total, n)])
        pos += total
    return frames


def _split_iec104(buffer: bytes) -> list[bytes]:
    frames: list[bytes] = []
    pos = 0
    n = len(buffer)
    while pos < n and len(frames) < MAX_SPLIT_FRAMES:
        if buffer[pos] != 0x68:
            # 失步：跳到下一个 0x68
            nxt = buffer.find(b"\x68", pos + 1, pos + 512)
            if nxt < 0:
                frames.append(buffer[pos:])
                break
            pos = nxt
            continue
        if n - pos < 2:
            frames.append(buffer[pos:])
            break
        apdu = buffer[pos + 1]
        total = 2 + apdu
        if apdu < 4 or apdu > 253:
            pos += 1
            continue
        frames.append(buffer[pos:min(pos + total, n)])
        pos += total
    return frames


def _split_mc(buffer: bytes) -> list[bytes]:
    frames: list[bytes] = []
    pos = 0
    n = len(buffer)
    while pos < n and len(frames) < MAX_SPLIT_FRAMES:
        if n - pos < 11:
            frames.append(buffer[pos:])
            break
        subheader = struct.unpack(">H", buffer[pos:pos + 2])[0]
        if subheader != 0x5000:
            pos += 1
            continue
        rdlen = struct.unpack("<H", buffer[pos + 7:pos + 9])[0]
        total = 11 + rdlen
        if rdlen < 4 or total > 4096:
            pos += 1
            continue
        frames.append(buffer[pos:min(pos + total, n)])
        pos += total
    return frames


def _split_mewtocol(buffer: bytes) -> list[bytes]:
    parts = buffer.split(b"\r")
    frames: list[bytes] = []
    for i, part in enumerate(parts):
        if not part:
            continue
        frames.append(part + (b"\r" if i < len(parts) - 1 else b""))
        if len(frames) >= MAX_SPLIT_FRAMES:
            break
    return frames or [buffer]


def _split_0x68_0x16(buffer: bytes) -> list[bytes]:
    frames: list[bytes] = []
    pos = 0
    n = len(buffer)
    while pos < n and len(frames) < MAX_SPLIT_FRAMES:
        if buffer[pos] != 0x68:
            nxt = buffer.find(b"\x68", pos + 1, pos + 512)
            if nxt < 0:
                frames.append(buffer[pos:])
                break
            pos = nxt
            continue
        end = buffer.find(b"\x16", pos + 2, min(pos + 256, n))
        if end < 0:
            frames.append(buffer[pos:])
            break
        frames.append(buffer[pos:end + 1])
        pos = end + 1
    return frames


_SPLITTERS: dict[str, Any] = {
    "modbus_tcp": lambda b: _split_length_prefixed(b, 4, ">", 6, 7, 300),
    "s7": lambda b: _split_length_prefixed(b, 2, ">", 0, 7, 2000),
    "fins": _split_fins,
    "iec104": _split_iec104,
    "mc": _split_mc,
    "mewtocol": _split_mewtocol,
    "dlt645": _split_0x68_0x16,
    "cjt188": _split_0x68_0x16,
    "modbus_rtu": _split_0x68_0x16,   # 串口流量常被网关透传，先用 0x68..0x16 启发式
}
