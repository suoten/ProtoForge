"""Module: rtp streamer."""

import asyncio
import hashlib
import hmac
import json
import logging
import os
import struct

logger = logging.getLogger(__name__)


class SrtpCryptoSuite:
    AES_CM_128_HMAC_SHA1_80 = "AES_CM_128_HMAC_SHA1_80"
    AES_CM_128_HMAC_SHA1_32 = "AES_CM_128_HMAC_SHA1_32"


class SrtpContext:
    SRTP_AES_128_KEY_LEN = 16
    SRTP_SALT_LEN = 14
    SRTP_AUTH_TAG_LEN_80 = 10
    SRTP_AUTH_TAG_LEN_32 = 4

    def __init__(self, master_key: bytes, master_salt: bytes,
                 crypto_suite: str = SrtpCryptoSuite.AES_CM_128_HMAC_SHA1_80):
        self._master_key = master_key[:self.SRTP_AES_128_KEY_LEN]
        self._master_salt = master_salt[:self.SRTP_SALT_LEN]
        self._crypto_suite = crypto_suite
        self._auth_tag_len = (
            self.SRTP_AUTH_TAG_LEN_80
            if crypto_suite == SrtpCryptoSuite.AES_CM_128_HMAC_SHA1_80
            else self.SRTP_AUTH_TAG_LEN_32
        )
        self._enc_key = self._derive_key(0x00)
        self._auth_key = self._derive_key(0x01)
        self._salt = self._derive_key(0x02)
        self._aes_cipher = None
        try:
            from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes
            self._aes_cipher = Cipher
            self._aes_algo = algorithms
            self._aes_mode = modes
        except ImportError:
            logger.warning("cryptography library not installed, SRTP encryption disabled")

    def _derive_key(self, label: int) -> bytes:
        key_id = bytes([label]) + self._master_salt
        prf_input = key_id + bytes(16 - len(key_id))
        return hmac.new(self._master_key, prf_input, hashlib.sha1).digest()[:16]

    def _compute_iv(self, ssrc: int, roc: int, seq: int) -> bytes:
        salt = self._salt[:14]
        iv = bytearray(16)
        ssrc_bytes = struct.pack(">I", ssrc)
        roc_bytes = struct.pack(">I", roc)
        seq_bytes = struct.pack(">H", seq)
        iv[0:4] = ssrc_bytes
        iv[4:6] = roc_bytes
        iv[6:8] = seq_bytes
        for i in range(14):
            iv[i] ^= salt[i]
        return bytes(iv)

    def _get_roc(self, seq: int) -> int:
        return 0

    def encrypt_rtp(self, rtp_packet: bytes) -> bytes:
        if not self._aes_cipher:
            return rtp_packet
        header = rtp_packet[:12]
        payload = rtp_packet[12:]
        byte0 = rtp_packet[0]
        csrc_count = byte0 & 0x0F
        header_len = 12 + csrc_count * 4
        header = rtp_packet[:header_len]
        payload = rtp_packet[header_len:]
        seq = struct.unpack(">H", rtp_packet[2:4])[0]
        ssrc = struct.unpack(">I", rtp_packet[8:12])[0]
        roc = self._get_roc(seq)
        iv = self._compute_iv(ssrc, roc, seq)
        cipher = self._aes_cipher(self._aes_algo.AES(self._enc_key), self._aes_mode.CTR(iv))  # type: ignore[attr-defined]
        encryptor = cipher.encryptor()
        encrypted_payload = encryptor.update(payload) + encryptor.finalize()
        encrypted_packet = header + encrypted_payload
        auth_input = encrypted_packet + struct.pack(">I", roc)
        auth_tag = hmac.new(self._auth_key, auth_input, hashlib.sha1).digest()[:self._auth_tag_len]
        return encrypted_packet + auth_tag

    @property
    def auth_tag_len(self) -> int:
        return self._auth_tag_len

    @property
    def crypto_suite_name(self) -> str:
        return self._crypto_suite

    @staticmethod
    def generate_master_key_salt() -> tuple[bytes, bytes]:
        master_key = os.urandom(16)
        master_salt = os.urandom(14)
        return master_key, master_salt


class BitWriter:
    def __init__(self):
        self._bits = []

    def write_bits(self, value: int, num_bits: int) -> None:
        for i in range(num_bits - 1, -1, -1):
            self._bits.append((value >> i) & 1)

    def write_ue(self, value: int) -> None:
        code = value + 1
        num_bits = code.bit_length()
        for _ in range(num_bits - 1):
            self._bits.append(0)
        self.write_bits(code, num_bits)

    def write_se(self, value: int) -> None:
        if value > 0:
            self.write_ue(2 * value - 1)
        elif value < 0:
            self.write_ue(-2 * value)
        else:
            self.write_ue(0)

    def byte_align(self) -> None:
        remainder = len(self._bits) % 8
        if remainder != 0:
            for _ in range(8 - remainder):
                self._bits.append(0)

    def write_rbsp_trailing(self) -> None:
        self._bits.append(1)
        self.byte_align()

    def to_bytes(self) -> bytes:
        self.byte_align()
        result = bytearray()
        for i in range(0, len(self._bits), 8):
            byte_val = 0
            for j in range(8):
                byte_val = byte_val << 1 | self._bits[i + j] if i + j < len(self._bits) else byte_val << 1
            result.append(byte_val)
        return bytes(result)


def _generate_sps(width: int = 352, height: int = 288) -> bytes:
    w_mbs = width // 16
    h_mbs = height // 16
    bw = BitWriter()
    bw.write_bits(66, 8)
    bw.write_bits(0xC0, 8)
    bw.write_bits(30, 8)
    bw.write_ue(0)
    bw.write_ue(0)
    bw.write_ue(0)
    bw.write_ue(0)
    bw.write_ue(0)
    bw.write_bits(0, 1)
    bw.write_ue(w_mbs - 1)
    bw.write_ue(h_mbs - 1)
    bw.write_bits(1, 1)
    bw.write_bits(1, 1)
    bw.write_bits(0, 1)
    bw.write_bits(0, 1)
    bw.write_rbsp_trailing()
    return b'\x00\x00\x00\x01\x67' + bw.to_bytes()


def _generate_pps() -> bytes:
    bw = BitWriter()
    bw.write_ue(0)
    bw.write_ue(0)
    bw.write_bits(0, 1)
    bw.write_bits(0, 1)
    bw.write_ue(0)
    bw.write_ue(0)
    bw.write_ue(0)
    bw.write_bits(0, 1)
    bw.write_bits(0, 2)
    bw.write_se(0)
    bw.write_se(0)
    bw.write_se(0)
    bw.write_bits(0, 1)
    bw.write_bits(0, 1)
    bw.write_bits(0, 1)
    bw.write_rbsp_trailing()
    return b'\x00\x00\x00\x01\x68' + bw.to_bytes()


def _generate_idr_slice(width: int = 352, height: int = 288) -> bytes:
    w_mbs = width // 16
    h_mbs = height // 16
    total_mbs = w_mbs * h_mbs
    bw = BitWriter()
    bw.write_ue(0)
    bw.write_ue(7)
    bw.write_ue(0)
    bw.write_bits(0, 4)
    bw.write_ue(0)
    bw.write_bits(0, 4)
    bw.write_bits(0, 1)
    bw.write_bits(0, 1)
    bw.write_se(0)
    for _ in range(total_mbs):
        bw.write_ue(1)
    bw.write_rbsp_trailing()
    return b'\x00\x00\x00\x01\x65' + bw.to_bytes()


def _add_emulation_prevention(data: bytes) -> bytes:
    result = bytearray()
    i = 0
    while i < len(data):
        if i + 2 < len(data) and data[i] == 0 and data[i + 1] == 0 and data[i + 2] in (0, 1, 2, 3):
            result.append(data[i])
            result.append(data[i + 1])
            result.append(0x03)
            result.append(data[i + 2])
            i += 3
        else:
            result.append(data[i])
            i += 1
    return bytes(result)


def generate_h264_iframe(width: int = 352, height: int = 288) -> bytes:
    sps = b'\x00\x00\x00\x01\x67' + _add_emulation_prevention(_generate_sps(width, height)[5:])
    pps = b'\x00\x00\x00\x01\x68' + _add_emulation_prevention(_generate_pps()[5:])
    idr = b'\x00\x00\x00\x01\x65' + _add_emulation_prevention(_generate_idr_slice(width, height)[5:])
    return sps + pps + idr


class _BitstreamWriter:
    """简易位流写入器，用于H.264 P帧编码。"""

    def __init__(self) -> None:
        self._bits: list[int] = []

    def write_bits(self, value: int, num_bits: int) -> None:
        for i in range(num_bits - 1, -1, -1):
            self._bits.append((value >> i) & 1)

    def write_ue(self, value: int) -> None:
        """写入无符号 Exp-Golomb 编码值。"""
        val = value + 1
        n = val.bit_length()
        # 前导零
        for _ in range(n - 1):
            self._bits.append(0)
        # 值的二进制表示
        for i in range(n - 1, -1, -1):
            self._bits.append((val >> i) & 1)

    def write_rbsp_trailing(self) -> None:
        """写入 RBSP 尾部：1 位 stop bit + 填充零至字节对齐。"""
        self._bits.append(1)
        while len(self._bits) % 8 != 0:
            self._bits.append(0)

    def to_bytes(self) -> bytes:
        result = bytearray()
        for i in range(0, len(self._bits), 8):
            byte = 0
            for j in range(8):
                byte = byte << 1 | self._bits[i + j] if i + j < len(self._bits) else byte << 1
            result.append(byte)
        return bytes(result)


def generate_h264_pframe(width: int = 352, height: int = 288) -> bytes:  # FIXED-P1: 生成P帧，大幅降低码率
    mb_w = (width + 15) // 16
    mb_h = (height + 15) // 16
    total_mbs = mb_w * mb_h
    bw = _BitstreamWriter()
    bw.write_bits(1, 1)  # first_mb_in_slice
    bw.write_ue(total_mbs - 1)
    bw.write_ue(0)  # slice_type P
    bw.write_ue(0)  # pic_parameter_set_id
    bw.write_bits(0, 1)  # frame_num
    bw.write_bits(0, 1)  # field_pic_flag
    bw.write_bits(0, 1)  # bottom_field_flag
    bw.write_bits(0, 1)  # idr_pic_id
    bw.write_bits(0, 1)  # pic_order_cnt_lsb
    for _ in range(total_mbs):
        bw.write_ue(0)  # mb_skip_run = 1 macroblock skipped
    bw.write_rbsp_trailing()
    return b'\x00\x00\x00\x01\x61' + _add_emulation_prevention(bw.to_bytes())


def _load_sample_stream() -> tuple[list[bytes], list[bytes]] | None:
    """加载预编码 H.264 测试信号资产（真实 ffmpeg 编码，可被任意解码器解析）。

    返回 (关键帧列表, P帧列表)；资产缺失或损坏时返回 None（调用方回退到合成帧）。
    """
    try:
        base = os.path.join(os.path.dirname(os.path.abspath(__file__)), "assets")
        with open(os.path.join(base, "sample_h264_index.json"), "r", encoding="utf-8") as f:
            index = json.load(f)
        with open(os.path.join(base, "sample_h264.bin"), "rb") as f:
            data = f.read()
        iframes = [data[e["offset"]:e["offset"] + e["size"]] for e in index["iframes"]]
        pframes = [data[e["offset"]:e["offset"] + e["size"]] for e in index["pframes"]]
        if iframes and pframes:
            return iframes, pframes
    except (OSError, KeyError, ValueError):
        pass
    return None


def _split_h264_nals(frame: bytes) -> list[bytes]:
    """按 AnnexB 起始码切分帧字节为 NAL 列表（每个 NAL 保留自身起始码）。"""
    nals = []
    positions = []
    i = 0
    while i < len(frame) - 3:
        if frame[i:i + 4] == b"\x00\x00\x00\x01":
            positions.append((i, 4))
            i += 4
        elif frame[i:i + 3] == b"\x00\x00\x01":
            positions.append((i, 3))
            i += 3
        else:
            i += 1
    for idx, (pos, sc_len) in enumerate(positions):
        end = positions[idx + 1][0] if idx + 1 < len(positions) else len(frame)
        nals.append(frame[pos:end])
    if not nals:
        nals = [frame]
    return nals


def _crc32_mpeg(data: bytes) -> int:
    """MPEG-2 CRC32（多项式 0x04C11DB7，MSB first，初值 0xFFFFFFFF，无反转）。"""
    crc = 0xFFFFFFFF
    for byte in data:
        crc ^= byte << 24
        for _ in range(8):
            crc = ((crc << 1) ^ 0x04C11DB7) & 0xFFFFFFFF if crc & 0x80000000 else (crc << 1) & 0xFFFFFFFF
    return crc


def _build_psm() -> bytes:
    """构建 Program Stream Map（stream_id 0xBC），声明 0xE0 = H264（stream_type 0x1B）。

    ZLM 的 ireader ps_demuxer 在无 PSM 时把 0xE0 上报为 MPEG2 → getCodecByMpegId
    拿到 CodecInvalid 后静默丢弃，H264 轨道永远建不起来（wvp 点播收流超时的根因）。

    FIXED(wvp-GB28181-pro 实测): ES map 每个条目必须是 4 字节 —— stream_type(8) +
    elementary_stream_id(8) + elementary_stream_info_length(16)。此前缺 2 字节长度字段，
    ireader psm_read 把 CRC 高位当成 info_length（超出 section 边界 → MPEG_ERROR_INVALID_DATA），
    PSM 整个被拒收，0xE0 依旧映射不到 H264。
    """
    es_map = b"\x1b\xe0" + b"\x00\x00"  # stream_type=0x1B(H264), id=0xE0, ES_info_length=0
    psm_payload = (
        b"\xe0\x01"  # single_extension_stream_flag '0' + reserved + version=1（ver 每次变更才需重发）
        + b"\x00\x00"  # program_stream_map_info_length = 0
        + len(es_map).to_bytes(2, "big")  # elementary_stream_map_length
        + es_map
    )
    # 按 ISO 13818-1，CRC 覆盖从 start code 起到 CRC 前的全部字节（ireader 注释断言同口径）；
    # section length 字段 = payload + 4（CRC 本身）
    section = b"\x00\x00\x01\xbc" + (len(psm_payload) + 4).to_bytes(2, "big") + psm_payload
    crc = _crc32_mpeg(section).to_bytes(4, "big")
    return section + crc


def _build_ps_header(scr: float = 0.0) -> bytes:
    """MPEG-2 Program Pack Header（ISO 13818-1 2.5.3.2，共 14 字节）。

    FIXED(wvp-GB28181-pro 实测): 原编码把 SCR 高位放在 byte0 的 bit7-5，导致 byte0
    最高两位不是 '01'，ireader pack_header_read 走 MPEG-1 分支（按 30bit SCR 读），
    pack 边界失步 → 后续 PSM/PES 全部错位。MPEG-2 要求 byte0 = '01'+SCR[32:30]+marker+SCR[29:28]。
    """
    scr_base = int(scr * 90000) % (2 ** 33)
    scr_ext = int((scr * 90000 - int(scr * 90000)) * 300) % 300
    # 按 ireader mpeg-pack-header.c 的提取口径精确构造：
    #   byte0 = '01' + SCR[32:30] + marker + SCR[29:28]（最高两位必须是 '01' 才走 MPEG-2 分支）
    #   v64 (8 字节) = SCR[27:15]13 + marker + SCR[14:0]15 + marker + ext[8:0]9 + marker + rate22 + 2markers
    #   最后 1 字节 stuffing = 0xF8
    b0 = 0x40 | ((scr_base >> 30) & 0x07) << 3 | 0x04 | ((scr_base >> 28) & 0x03)
    v64 = (
        (((scr_base >> 15) & 0x1FFF) << 51)
        | (0x1 << 50)
        | ((scr_base & 0x7FFF) << 35)
        | (0x1 << 34)
        | ((scr_ext & 0x1FF) << 25)
        | (0x1 << 24)
        | ((5000 & 0x3FFFFF) << 2)
        | 0x03
    )
    return b"\x00\x00\x01\xba" + bytes([b0]) + v64.to_bytes(8, "big") + b"\xf8"


def _build_ps_system_header() -> bytes:
    """System Header（00 00 01 BB）。

    FIXED(wvp-GB28181-pro 实测): 原实现的 stream_info_length 字段误写 0xFFFF（应为 0），
    ireader system_header_parse 按该长度跳过 65535 字节 → I 帧所在包 demux 失步，SPS/PPS/IDR
    全部错位丢失，H264 track 永远建不起来。System Header 在 ISO 13818-1 中是可选结构，
    真实相机流（海康/大华）也普遍省略，codec 映射由 PSM 完成 —— 干脆不发，消除失步隐患。
    """
    return b""


def _build_pes_packet(stream_id: int, pts: float, payload: bytes) -> bytes:
    pes_start_code = b'\x00\x00\x01'
    pts_val = int(pts * 90000) % (2 ** 33)
    pts_32 = pts_val & 0xFFFFFFFF
    pts_bit32 = (pts_val >> 32) & 0x01
    pts_bytes = struct.pack('>I', pts_32)
    p1 = 0x21 | (pts_bit32 << 1) | ((pts_bytes[0] >> 6) & 0x02)
    p2 = ((pts_bytes[0] & 0x3F) << 2) | 0x01 | ((pts_bytes[1] >> 6) & 0x02)
    p3 = ((pts_bytes[1] & 0x3F) << 2) | 0x01 | ((pts_bytes[2] >> 6) & 0x02)
    p4 = ((pts_bytes[2] & 0x3F) << 2) | 0x01 | ((pts_bytes[3] >> 6) & 0x02)
    p5 = ((pts_bytes[3] & 0x3F) << 2) | 0x01
    pts_data = bytes([p1, p2, p3, p4, p5])
    pes_header = bytes([0x80, 0x80, 0x05]) + pts_data
    pes_packet_length = len(pes_header) + len(payload)
    return (pes_start_code + struct.pack('>B', stream_id) +
            struct.pack('>H', pes_packet_length) + pes_header + payload)


def build_ps_frame(h264_data: bytes, pts: float = 0.0, include_system_header: bool = False) -> bytes:
    ps_header = _build_ps_header(pts)
    system_header = _build_ps_system_header() if include_system_header else b''
    pes_packet = _build_pes_packet(0xE0, pts, h264_data)
    return ps_header + system_header + pes_packet


def build_rtp_packet(payload: bytes, seq: int, timestamp: int, ssrc: int,
                     marker: bool = True, payload_type: int = 96) -> bytes:
    version = 2
    padding = 0
    extension = 0
    csrc_count = 0
    byte0 = (version << 6) | (padding << 5) | (extension << 4) | csrc_count
    byte1 = (int(marker) << 7) | payload_type
    header = struct.pack('>BBHII', byte0, byte1, seq & 0xFFFF,
                         timestamp & 0xFFFFFFFF, ssrc & 0xFFFFFFFF)
    return header + payload


class RtpStreamer:
    def __init__(self, dest_ip: str, dest_port: int, ssrc: int,
                 width: int = 352, height: int = 288, fps: int = 25,
                 srtp_context: SrtpContext | None = None,
                 gop_size: int = 25):  # FIXED-P1: GOP间隔，默认25帧(1秒@25fps)
        self._dest_ip = dest_ip
        self._dest_port = dest_port
        self._ssrc = ssrc
        self._width = width
        self._height = height
        self._fps = fps
        self._seq = 0
        self._rtp_timestamp = 0
        self._transport: asyncio.DatagramTransport | None = None
        self._running = False
        self._paused = False
        self._scale = 1.0
        self._task: asyncio.Task[None] | None = None
        # FIXED(A5联调回归): 优先使用 ffmpeg 预编码的真实 H.264 码流资产（测试信号），
        # 手写合成 SPS/PPS/IDR 无法通过任何解码器校验（ZLM/ffmpeg 均报 slice 错误）；
        # 资产缺失时回退到旧合成帧（仅保底探活，不可解码出画面）
        sample = _load_sample_stream()
        if sample:
            self._iframes, self._pframes = sample
        else:
            self._iframes = [generate_h264_iframe(width, height)]
            self._pframes = [generate_h264_pframe(width, height)]
        self._gop_size = max(1, gop_size)  # FIXED-P1: GOP间隔
        self._frame_count = 0
        self._pframe_idx = 0
        self._on_debug_log = None
        self._srtp_context = srtp_context

    def set_debug_callback(self, callback):
        self._on_debug_log = callback

    def _log(self, direction: str, msg_type: str, summary: str, detail: dict | None = None):
        if self._on_debug_log:
            self._on_debug_log(direction, msg_type, summary, detail)

    @property
    def is_running(self) -> bool:
        return self._running

    @property
    def dest_addr(self) -> str:
        return f"{self._dest_ip}:{self._dest_port}"

    @property
    def frame_count(self) -> int:
        return self._frame_count

    async def start(self) -> None:
        if self._running:
            return
        loop = asyncio.get_running_loop()
        try:
            self._transport, _ = await loop.create_datagram_endpoint(
                asyncio.DatagramProtocol,
                local_addr=('0.0.0.0', 0),
            )
        except Exception as e:
            self._log("out", "rtp_error", f"RTP transport creation failed: {e}")
            raise
        self._running = True
        self._task = asyncio.create_task(self._stream_loop())
        srtp_info = ""
        if self._srtp_context:
            srtp_info = f", SRTP={self._srtp_context.crypto_suite_name}"
        self._log("out", "rtp_start",
                  f"RTP video stream started -> {self._dest_ip}:{self._dest_port}{srtp_info}",
                  {"ssrc": self._ssrc, "fps": self._fps,
                   "resolution": f"{self._width}x{self._height}",
                   "srtp": self._srtp_context is not None})

    async def stop(self) -> None:
        self._running = False
        if self._task:
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                logger.debug("RTP streamer task cancelled")
        if self._transport:
            self._transport.close()
            self._transport = None
        self._log("out", "rtp_stop",
                  f"RTP视频流停止 (共推送{self._frame_count}帧)",
                  {"total_frames": self._frame_count})

    def pause(self) -> None:
        """暂停发流（MANSRTSP PAUSE）。RTP 序列/时间戳保持，恢复后继续。"""
        self._paused = True
        self._log("out", "rtp_pause", f"RTP stream paused (frame_count={self._frame_count})",
                  {"frames": self._frame_count})

    def resume(self) -> None:
        """恢复发流（MANSRTSP RESUME/PLAY）。"""
        self._paused = False
        self._log("out", "rtp_resume", f"RTP stream resumed (frame_count={self._frame_count})",
                  {"frames": self._frame_count})

    def set_scale(self, scale: float) -> None:
        """回放倍速（MANSRTSP SCALE，限制在 0.0625x~16x）。"""
        if scale <= 0:
            return
        self._scale = max(0.0625, min(16.0, scale))
        self._log("out", "rtp_scale", f"RTP playback scale -> {self._scale}x",
                  {"scale": self._scale})

    @property
    def paused(self) -> bool:
        return self._paused

    async def _stream_loop(self) -> None:
        timestamp_increment = 90000 // self._fps
        try:
            while self._running:
                if self._paused:  # MANSRTSP PAUSE：挂起发流，帧计数/时间戳不推进
                    await asyncio.sleep(0.05)
                    continue
                frame_interval = 1.0 / (self._fps * self._scale)  # 循环内计算，支持 SCALE 倍速
                pts = self._frame_count / self._fps
                is_key_frame = (self._frame_count % self._gop_size == 0)  # FIXED-P1: 按GOP间隔发送I帧
                if is_key_frame:
                    h264_data = self._iframes[(self._frame_count // self._gop_size) % len(self._iframes)]
                else:
                    h264_data = self._pframes[self._pframe_idx % len(self._pframes)]
                    self._pframe_idx += 1
                # FIXED(A5联调回归): 按 GB28181 真实设备结构组包 —— pack header + system header（仅I帧）
                # + 每个 NAL 独立 PES（原实现整帧单 PES，ZLM 自带 PS 解析器无法为拼接 NAL 建 H264 轨道）
                nals = _split_h264_nals(h264_data)
                ps_frame = _build_ps_header(pts)
                if is_key_frame:
                    ps_frame += _build_psm()  # 声明 0xE0=H264：无 PSM 时 ZLM/ireader 按 MPEG2 处理并丢弃
                    ps_frame += _build_ps_system_header()
                for nal in nals:
                    ps_frame += _build_pes_packet(0xE0, pts, nal)
                mtu = 1400
                if len(ps_frame) <= mtu:
                    packet = build_rtp_packet(
                        ps_frame, self._seq, self._rtp_timestamp,
                        self._ssrc, marker=True,
                    )
                    self._seq = (self._seq + 1) & 0xFFFF
                    if self._srtp_context:
                        packet = self._srtp_context.encrypt_rtp(packet)
                    if self._transport:
                        try:
                            self._transport.sendto(packet, (self._dest_ip, self._dest_port))
                        except Exception as e:
                            logger.debug("RTP sendto error: %s", e)
                else:
                    offset = 0
                    while offset < len(ps_frame):
                        chunk = ps_frame[offset:offset + mtu]
                        is_last = (offset + mtu) >= len(ps_frame)
                        packet = build_rtp_packet(
                            chunk, self._seq, self._rtp_timestamp,
                            self._ssrc, marker=is_last,
                        )
                        self._seq = (self._seq + 1) & 0xFFFF
                        if self._srtp_context:
                            packet = self._srtp_context.encrypt_rtp(packet)
                        if self._transport:
                            try:
                                self._transport.sendto(packet, (self._dest_ip, self._dest_port))
                            except Exception as e:
                                logger.debug("RTP sendto error: %s", e)
                                break
                        offset += mtu
                        if not is_last:
                            await asyncio.sleep(0.0005)

                self._rtp_timestamp = (self._rtp_timestamp + timestamp_increment) & 0xFFFFFFFF
                self._frame_count += 1

                if self._frame_count % 25 == 0:
                    self._log("out", "rtp_stats",
                              f"RTP stream stats: {self._frame_count} frames, {self._width}x{self._height}@{self._fps}fps",
                              {"frames": self._frame_count, "seq": self._seq,
                               "dest": f"{self._dest_ip}:{self._dest_port}"})

                await asyncio.sleep(frame_interval)
        except asyncio.CancelledError:
            logger.debug("RTP streamer task cancelled")
        except Exception as e:
            self._log("out", "rtp_error", f"RTP stream error: {e}")
            logger.exception("RTP stream error: %s", e)
