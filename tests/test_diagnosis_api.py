"""工控报文免费诊断 API 测试（/diagnosis/*，匿名可访问）。"""

import base64
import struct

import pytest


MODBUS_FRAME = "54 1D 00 00 00 06 01 03 00 00 00 0A"
MODBUS_EXCEPTION = "54 1D 00 00 00 03 01 83 02"
RTU_BAD_CRC = "01 03 00 00 00 0A 00 00"


# ---------------------------------------------------------------------------
#  粘贴 Hex
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_diagnosis_frame_auto_detect(client):
    resp = await client.post("/api/v1/diagnosis/frame", json={
        "protocol": "auto", "hex": MODBUS_FRAME})
    assert resp.status_code == 200
    data = resp.json()
    assert data["total_frames"] == 1
    assert data["frames"][0]["protocol"] == "modbus_tcp"
    assert data["frames"][0]["frame_index"] == 0
    assert data["frames"][0]["summary"]
    assert data["truncated"] is False


@pytest.mark.asyncio
async def test_diagnosis_frame_explicit_protocol(client):
    resp = await client.post("/api/v1/diagnosis/frame", json={
        "protocol": "modbus_tcp", "hex": MODBUS_FRAME})
    assert resp.status_code == 200
    data = resp.json()
    assert data["protocol"] == "modbus_tcp"
    assert any(f["name"] == "Unit ID" for f in data["frames"][0]["fields"])


@pytest.mark.asyncio
async def test_diagnosis_frame_base64(client):
    raw = bytes.fromhex("680407000000")
    resp = await client.post("/api/v1/diagnosis/frame", json={
        "protocol": "auto", "data_base64": base64.b64encode(raw).decode()})
    assert resp.status_code == 200
    assert "STARTDT_ACT" in resp.json()["frames"][0]["summary"]


@pytest.mark.asyncio
async def test_diagnosis_frame_bad_crc_suspicion(client):
    """坏 CRC 的 RTU 帧 → 输出 modbus_crc 疑似死因。"""
    resp = await client.post("/api/v1/diagnosis/frame", json={
        "protocol": "modbus_rtu", "hex": RTU_BAD_CRC})
    assert resp.status_code == 200
    data = resp.json()
    assert data["frames"][0]["errors"]
    codes = [s["code"] for s in data["suspicions"]]
    assert "modbus_crc" in codes
    suspicion = next(s for s in data["suspicions"] if s["code"] == "modbus_crc")
    assert suspicion["title"]["zh"] and suspicion["title"]["en"]
    assert suspicion["detail"]["zh"] and suspicion["detail"]["en"]


@pytest.mark.asyncio
async def test_diagnosis_frame_exception_code_suspicion(client):
    """Modbus 异常响应 → modbus_exception 疑似死因（地址越界）。"""
    resp = await client.post("/api/v1/diagnosis/frame", json={
        "protocol": "modbus_tcp", "hex": MODBUS_EXCEPTION})
    assert resp.status_code == 200
    codes = [s["code"] for s in resp.json()["suspicions"]]
    assert "modbus_exception" in codes


@pytest.mark.asyncio
async def test_diagnosis_frame_multiline_and_colon(client):
    two_frames = MODBUS_FRAME + "\n" + "68:04:07:00:00:00"
    resp = await client.post("/api/v1/diagnosis/frame", json={
        "protocol": "auto", "hex": two_frames})
    assert resp.status_code == 200
    data = resp.json()
    assert data["total_frames"] == 2
    protocols = {f["protocol"] for f in data["frames"]}
    assert protocols == {"modbus_tcp", "iec104"}


@pytest.mark.asyncio
async def test_diagnosis_frame_validation(client):
    # 非法 hex
    resp = await client.post("/api/v1/diagnosis/frame", json={"protocol": "auto", "hex": "ZZ"})
    assert resp.status_code == 400
    # 不支持的协议
    resp = await client.post("/api/v1/diagnosis/frame", json={"protocol": "nope", "hex": "00"})
    assert resp.status_code == 400
    assert "Supported" in resp.text
    # 缺数据
    resp = await client.post("/api/v1/diagnosis/frame", json={"protocol": "auto"})
    assert resp.status_code == 400
    # hex 超 64KB
    resp = await client.post("/api/v1/diagnosis/frame", json={
        "protocol": "auto", "hex": "00 " * (64 * 1024 + 8)})
    assert resp.status_code == 400


@pytest.mark.asyncio
async def test_diagnosis_protocols_anonymous(client):
    """免登录可访问（引流漏斗核心要求）。"""
    resp = await client.get("/api/v1/diagnosis/protocols")
    assert resp.status_code == 200
    protocols = resp.json()["protocols"]
    assert "modbus_tcp" in protocols and len(protocols) >= 9


# ---------------------------------------------------------------------------
#  pcap 上传
# ---------------------------------------------------------------------------

def _tcp_packet(payload: bytes, sport: int = 1234, dport: int = 5020) -> bytes:
    tcp = struct.pack(">HHIIBBHHH", sport, dport, 1, 1, (5 << 4), 0x18, 8192, 0, 0) + payload
    total = 20 + len(tcp)
    ip = struct.pack(">BBHHHBBH4s4s", 0x45, 0, total, 1, 0, 64, 6, 0,
                     bytes([192, 168, 1, 1]), bytes([192, 168, 1, 2]))
    eth = b"\x00" * 6 + b"\x11" * 6 + struct.pack(">H", 0x0800)
    return eth + ip + tcp


def _pcap_file(packets: list[bytes]) -> bytes:
    out = struct.pack("<IHHiIII", 0xa1b2c3d4, 2, 4, 0, 0, 65535, 1)
    for pkt in packets:
        out += struct.pack("<IIII", 1, 0, len(pkt), len(pkt)) + pkt
    return out


@pytest.mark.asyncio
async def test_diagnosis_pcap_modbus(client):
    payload = bytes.fromhex("541D0000000601030000" + "000A")
    pcap = _pcap_file([_tcp_packet(payload)])
    resp = await client.post("/api/v1/diagnosis/pcap", files={
        "file": ("capture.pcap", pcap, "application/octet-stream")})
    assert resp.status_code == 200
    data = resp.json()
    assert data["source"]["packets"] == 1
    assert data["total_frames"] >= 1
    assert data["frames"][0]["protocol"] == "modbus_tcp"
    assert data["frames"][0]["summary"]


@pytest.mark.asyncio
async def test_diagnosis_pcap_two_frames_one_stream(client):
    f1 = bytes.fromhex("541D0000000601030000" + "000A")
    f2 = bytes.fromhex("541E0000000601030000" + "0002")
    pcap = _pcap_file([_tcp_packet(f1 + f2)])
    resp = await client.post("/api/v1/diagnosis/pcap", files={
        "file": ("capture.pcap", pcap, "application/octet-stream")})
    assert resp.status_code == 200
    data = resp.json()
    assert data["total_frames"] == 2


@pytest.mark.asyncio
async def test_diagnosis_pcap_rejects_pcapng(client):
    resp = await client.post("/api/v1/diagnosis/pcap", files={
        "file": ("capture.pcapng", b"\x0a\x0d\x0d\x0a" + b"\x00" * 40,
                 "application/octet-stream")})
    assert resp.status_code == 400
    assert "pcapng" in resp.text
