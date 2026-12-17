"""packet_capture 纯函数测试：pcap 解析 + TCP 流帧切分。"""

import struct

from protoforge.testing.packet_capture import parse_pcap, split_frames


def _tcp_packet(payload: bytes, sport: int = 1234, dport: int = 5020) -> bytes:
    tcp = struct.pack(">HHIIBBHHH", sport, dport, 1, 1, (5 << 4), 0x18, 8192, 0, 0) + payload
    total = 20 + len(tcp)
    ip = struct.pack(">BBHHHBBH4s4s", 0x45, 0, total, 1, 0, 64, 6, 0,
                     bytes([10, 0, 0, 1]), bytes([10, 0, 0, 2]))
    eth = b"\x00" * 6 + b"\x11" * 6 + struct.pack(">H", 0x0800)
    return eth + ip + tcp


def _pcap_file(packets: list[bytes], linktype: int = 1) -> bytes:
    out = struct.pack("<IHHiIII", 0xa1b2c3d4, 2, 4, 0, 0, 65535, linktype)
    for pkt in packets:
        out += struct.pack("<IIII", 1, 0, len(pkt), len(pkt)) + pkt
    return out


def test_parse_pcap_single_tcp_stream():
    payload = bytes.fromhex("541D0000000601030000000A")
    parsed = parse_pcap(_pcap_file([_tcp_packet(payload)]))
    assert parsed["packets"] == 1
    assert parsed["linktype"] == 1
    assert len(parsed["tcp_streams"]) == 1
    assert parsed["tcp_streams"][0] == payload
    assert parsed["warnings"] == []


def test_parse_pcap_reassembles_two_segments():
    parsed = parse_pcap(_pcap_file([_tcp_packet(b"AB"), _tcp_packet(b"CD")]))
    assert parsed["tcp_streams"][0] == b"ABCD"


def test_parse_pcap_udp_payloads():
    tcp = struct.pack(">HHHH", 1234, 5020, 8 + 4, 0) + b"PAYL"
    total = 20 + len(tcp)
    ip = struct.pack(">BBHHHBBH4s4s", 0x45, 0, total, 1, 0, 64, 17, 0,
                     bytes([10, 0, 0, 1]), bytes([10, 0, 0, 2]))
    eth = b"\x00" * 6 + b"\x11" * 6 + struct.pack(">H", 0x0800)
    parsed = parse_pcap(_pcap_file([eth + ip + tcp]))
    assert parsed["udp_payloads"] == [b"PAYL"]


def test_parse_pcap_pcapng_rejected():
    try:
        parse_pcap(b"\x0a\x0d\x0d\x0a" + b"\x00" * 40)
        assert False, "should raise"
    except ValueError as e:
        assert "pcapng" in str(e)


def test_parse_pcap_bad_magic():
    try:
        parse_pcap(b"\x00" * 64)
        assert False, "should raise"
    except ValueError:
        pass


def test_split_modbus_tcp_two_frames():
    f1 = bytes.fromhex("541D0000000601030000000A")
    f2 = bytes.fromhex("541E00000006010300000002")
    frames = split_frames(f1 + f2, "modbus_tcp")
    assert frames == [f1, f2]


def test_split_modbus_tcp_truncated_tail_kept():
    f1 = bytes.fromhex("541D0000000601030000000A")
    frames = split_frames(f1 + b"\x54\x1f\x00", "modbus_tcp")
    assert frames[0] == f1
    assert frames[1] == b"\x54\x1f\x00"


def test_split_s7_tpkt():
    # TPKT: version(1) reserved(1) length(2)=整帧长；最小合法帧 7 字节（COTP CR/CC）
    s7 = bytes([0x03, 0x00, 0x00, 0x07, 0x02, 0xF0, 0x80])
    frames = split_frames(s7 * 2, "s7")
    assert frames == [s7, s7]


def test_split_iec104():
    f1 = bytes.fromhex("680407000000")
    frames = split_frames(f1 * 3, "iec104")
    assert frames == [f1, f1, f1]


def test_split_dlt645_0x68_0x16():
    f1 = bytes.fromhex("68AAAAAAAAAAAA6801010B") + b"\x16"
    frames = split_frames(f1 * 2, "dlt645")
    assert frames == [f1, f1]


def test_split_mewtocol_cr():
    f1 = b"%01#RD00100001ZZ\r"
    frames = split_frames(f1 * 2, "mewtocol")
    assert frames == [f1, f1]


def test_split_unknown_protocol_single_chunk():
    assert split_frames(b"whatever", "unknown_proto") == [b"whatever"]
