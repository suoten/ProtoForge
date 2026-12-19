"""DL/T 645-1997 wire-level tests (spec_version="1997" mode).

Golden frames from real 1997 meter captures:
  request read 9010 (当前正向有功总电能):
    68 27 49 62 60 01 00 68 01 02 43 C3 0C 16
  answer (value 0.00 kWh):
    68 27 49 62 60 01 00 68 81 06 43 C3 33 33 33 33 5C 16
  error answer (unknown DI, 错误信息字 02):
    68 27 49 62 60 01 00 68 C1 01 35 FA 16
  request read 9010, second capture:
    FE 68 66 33 03 06 18 00 68 01 02 43 C3 93 16

1997 frame rules:
  read request C=0x01 (D4~D0 5-bit function code), answer C=0x81, error C=0xC1
  DI is 2 bytes (DI1 DI0), wire order DI0 first, +33H scrambled
  response data = DI(2) + value BCD; energy XXXXXX.XX (4B)
  broadcast address 999999999999
"""

import asyncio

import pytest

from protoforge.models.device import DeviceConfig, PointConfig
from protoforge.protocols.dlt645.server import DLT645Server
from tests.wire_golden_harness import free_tcp_port

HOST = "127.0.0.1"
METER_ADDR = "000160624927"  # real capture: wire 27 49 62 60 01 00
METER_ADDR_BYTES = bytes([0x27, 0x49, 0x62, 0x60, 0x01, 0x00])

G_READ_9010 = bytes.fromhex("682749626001006801024 3C30C16".replace(" ", ""))
G_ANSWER_9010_ZERO = bytes.fromhex("68274962600100688106 43C333333333 5C16".replace(" ", ""))
G_ERROR_UNKNOWN_DI = bytes.fromhex("6827496260010068C101 35 FA16".replace(" ", ""))
G_READ_9010_ADDR2 = bytes.fromhex("FE686633030618 00680102 43C3 93 16".replace(" ", ""))


def cs(body: bytes) -> int:
    """CS = sum of frame from leading 0x68 through last data byte, mod 256."""
    return (0x68 + sum(body)) & 0xFF


def enc(data: bytes) -> bytes:
    return bytes((b + 0x33) & 0xFF for b in data)


def read_97_frame(addr_bytes: bytes, di1di0: bytes) -> bytes:
    """Master 1997 read request: C=0x01, L=2, DATA = DI0 DI1 (+33)."""
    data = enc(bytes([di1di0[1], di1di0[0]]))
    body = addr_bytes + bytes([0x68, 0x01, len(data)]) + data
    return b"\x68" + body + bytes([cs(body)]) + b"\x16"


async def start_server(points, meter_addr=METER_ADDR):
    server = DLT645Server()
    port = free_tcp_port()
    await server.start({"host": HOST, "port": port})
    await asyncio.sleep(0.1)
    await server.create_device(DeviceConfig(
        id="dev-645-97",
        name="DLT645-1997 Golden",
        protocol="dlt645",
        points=points,
        protocol_config={"meter_address": meter_addr, "spec_version": "1997"},
    ))
    return server, port


async def teardown(server, writer=None):
    if writer is not None:
        writer.close()
        try:
            await asyncio.wait_for(writer.wait_closed(), timeout=3)
        except (asyncio.TimeoutError, ConnectionError):
            pass
    await asyncio.wait_for(server.stop(), timeout=10)


async def exchange(port, request: bytes) -> bytes:
    reader, writer = await asyncio.open_connection(HOST, port)
    writer.write(request)
    await writer.drain()
    head = await asyncio.wait_for(reader.readexactly(10), timeout=5)
    assert head[0] == 0x68 and head[7] == 0x68, f"bad frame head: {head.hex(' ')}"
    data_len = head[9]
    rest = await asyncio.wait_for(reader.readexactly(data_len + 2), timeout=5)
    writer.close()
    return head + rest


def expected_97_answer(addr_bytes: bytes, di1di0: bytes, value_bytes: bytes) -> bytes:
    data = enc(bytes([di1di0[1], di1di0[0]]) + value_bytes)
    body = addr_bytes + bytes([0x68, 0x81, len(data)]) + data
    return b"\x68" + body + bytes([cs(body)]) + b"\x16"


# ---------------------------------------------------------------------------
# unit: DI codec + formatting
# ---------------------------------------------------------------------------

def test_di97_name_map_and_wire_order():
    from protoforge.protocols.dlt645.server import DLT645DeviceBehavior, DI97_NAME_MAP
    behavior = DLT645DeviceBehavior(None, spec_version="1997")
    assert behavior.get_data_type_for_di(bytes.fromhex("9010")) == "energy"
    assert behavior.get_data_type_for_di(bytes.fromhex("b611")) == "voltage"
    assert behavior.get_data_type_for_di(bytes.fromhex("b621")) == "current"
    assert behavior.get_data_type_for_di(bytes.fromhex("b630")) == "power"
    assert behavior.get_data_type_for_di(bytes.fromhex("b650")) == "power_factor"
    assert behavior.get_data_type_for_di(bytes.fromhex("a010")) == "demand"
    for name in DI97_NAME_MAP:
        di = behavior.get_di(name)
        assert len(di) == 2, f"{name} must map to a 2-byte 1997 DI"
    # wire order is DI0 first: 9010 -> 10 90 (real capture 43 C3 after +33)
    di = DI97_NAME_MAP["total_active_energy"]
    assert enc(bytes([di[1], di[0]])) == bytes([0x43, 0xC3])


def test_format_97_value_bytes():
    from protoforge.protocols.dlt645.server import _format_data_value_97
    assert _format_data_value_97(220.5, "voltage") == bytes([0x05, 0x22])
    assert _format_data_value_97(12.345, "current") == bytes([0x45, 0x23, 0x01])
    assert _format_data_value_97(1.2345, "power") == bytes([0x45, 0x23, 0x01])
    assert _format_data_value_97(1122.33, "energy") == bytes([0x33, 0x22, 0x11, 0x00])
    assert _format_data_value_97(0.986, "power_factor") == bytes([0x86, 0x09])
    # negative: bit7 of the first transmitted byte
    neg = _format_data_value_97(-0.4331, "power")
    assert neg == bytes([0xB1, 0x43, 0x00])


def test_parse_address_1997_vs_2007():
    from protoforge.protocols.dlt645.server import DLT645DeviceBehavior
    assert DLT645DeviceBehavior._parse_address("9010", "", "1997") == bytes.fromhex("9010")
    assert DLT645DeviceBehavior._parse_address("0xB611", "", "1997") == bytes.fromhex("B611")
    assert DLT645DeviceBehavior._parse_address("", "total_active_energy", "1997") == bytes.fromhex("9010")
    assert DLT645DeviceBehavior._parse_address("", "voltage_a", "1997") == bytes.fromhex("B611")
    assert DLT645DeviceBehavior._parse_address("", "power_factor", "1997") == bytes.fromhex("B650")
    assert DLT645DeviceBehavior._parse_address("", "total_active_power", "1997") == bytes.fromhex("B630")
    # 2007 mode unchanged
    assert DLT645DeviceBehavior._parse_address("00010000", "", "2007") == bytes.fromhex("00010000")
    assert DLT645DeviceBehavior._parse_address("", "total_active_energy", "2007") == bytes.fromhex("00010000")


# ---------------------------------------------------------------------------
# unit: spec_version validation
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_invalid_spec_version_rejected():
    server = DLT645Server()
    with pytest.raises(ValueError):
        await server.create_device(DeviceConfig(
            id="bad-spec", name="bad", protocol="dlt645", points=[],
            protocol_config={"spec_version": "2005"},
        ))
    await asyncio.wait_for(server.stop(), timeout=10)


# ---------------------------------------------------------------------------
# wire: real-capture golden frames
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_real_capture_read_9010_answer_zero():
    """Real capture pair: request -> answer with 0.00 kWh, byte-exact."""
    server, port = await start_server([
        PointConfig(name="total_active_energy", address="9010", data_type="float32"),
    ])
    try:
        await server.sync_point_value("dev-645-97", "total_active_energy", 0.0)
        resp = await exchange(port, G_READ_9010)
        assert resp == G_ANSWER_9010_ZERO, \
            f"answer mismatch:\n got {resp.hex(' ')}\n exp {G_ANSWER_9010_ZERO.hex(' ')}"
    finally:
        await teardown(server)


@pytest.mark.asyncio
async def test_real_capture_error_unknown_di():
    """Real capture: unknown DI -> C=0xC1, data 0x35 (02+33), byte-exact."""
    server, port = await start_server([
        PointConfig(name="total_active_energy", address="9010", data_type="float32"),
    ])
    try:
        # read DI 9090 (no point) — request built with the same real-capture layout
        req = read_97_frame(METER_ADDR_BYTES, bytes.fromhex("9090"))
        resp = await exchange(port, req)
        assert resp == G_ERROR_UNKNOWN_DI, \
            f"error answer mismatch:\n got {resp.hex(' ')}\n exp {G_ERROR_UNKNOWN_DI.hex(' ')}"
    finally:
        await teardown(server)


@pytest.mark.asyncio
async def test_real_capture_request_from_second_meter_is_answered():
    """Second real capture (FE-prefixed, addr 66 33 03 06 18 00) answered byte-exact
    for the same value -> full golden round trip."""
    addr2 = "001806033366"
    addr_bytes = bytes([0x66, 0x33, 0x03, 0x06, 0x18, 0x00])
    server, port = await start_server([
        PointConfig(name="total_active_energy", address="9010", data_type="float32"),
    ], meter_addr=addr2)
    try:
        await server.sync_point_value("dev-645-97", "total_active_energy", 1122.33)
        resp = await exchange(port, G_READ_9010_ADDR2)
        expected = expected_97_answer(addr_bytes, bytes.fromhex("9010"),
                                      bytes([0x33, 0x22, 0x11, 0x00]))
        assert resp == expected, \
            f"answer mismatch:\n got {resp.hex(' ')}\n exp {expected.hex(' ')}"
    finally:
        await teardown(server)


# ---------------------------------------------------------------------------
# wire: variable items + sign bit
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_read_voltage_current_power_pf_demand_97():
    server, port = await start_server([
        PointConfig(name="voltage_a", address="B611", data_type="float32"),
        PointConfig(name="current_a", address="B621", data_type="float32"),
        PointConfig(name="total_active_power", address="B630", data_type="float32"),
        PointConfig(name="power_factor", address="B650", data_type="float32"),
        PointConfig(name="total_active_demand", address="A010", data_type="float32"),
    ])
    try:
        await server.sync_point_value("dev-645-97", "voltage_a", 220.5)
        await server.sync_point_value("dev-645-97", "current_a", 12.345)
        await server.sync_point_value("dev-645-97", "total_active_power", 1.2345)
        await server.sync_point_value("dev-645-97", "power_factor", 0.986)
        await server.sync_point_value("dev-645-97", "total_active_demand", 1.2345)

        cases = [
            (bytes.fromhex("B611"), bytes([0x05, 0x22])),
            (bytes.fromhex("B621"), bytes([0x45, 0x23, 0x01])),
            (bytes.fromhex("B630"), bytes([0x45, 0x23, 0x01])),
            (bytes.fromhex("B650"), bytes([0x86, 0x09])),
            (bytes.fromhex("A010"), bytes([0x45, 0x23, 0x01])),
        ]
        for di, value_bytes in cases:
            resp = await exchange(port, read_97_frame(METER_ADDR_BYTES, di))
            expected = expected_97_answer(METER_ADDR_BYTES, di, value_bytes)
            assert resp == expected, \
                f"DI {di.hex()} mismatch:\n got {resp.hex(' ')}\n exp {expected.hex(' ')}"
    finally:
        await teardown(server)


@pytest.mark.asyncio
async def test_negative_power_sets_sign_bit_first_byte():
    server, port = await start_server([
        PointConfig(name="total_active_power", address="B630", data_type="float32"),
    ])
    try:
        await server.sync_point_value("dev-645-97", "total_active_power", -0.4331)
        resp = await exchange(port, read_97_frame(METER_ADDR_BYTES, bytes.fromhex("B630")))
        expected = expected_97_answer(METER_ADDR_BYTES, bytes.fromhex("B630"),
                                      bytes([0xB1, 0x43, 0x00]))
        assert resp == expected, \
            f"negative power mismatch:\n got {resp.hex(' ')}\n exp {expected.hex(' ')}"
    finally:
        await teardown(server)


@pytest.mark.asyncio
async def test_cross_spec_reads_are_rejected_with_abnormal_answer():
    """2007-style C=0x11 read on a 1997 device -> abnormal C=0xD1; symmetric for
    1997-style C=0x01 read on a default 2007 device."""
    server, port = await start_server([
        PointConfig(name="total_active_energy", address="9010", data_type="float32"),
    ])
    try:
        # 2007-style read frame (C=0x11, 4-byte DI)
        data = enc(bytes.fromhex("00010000"))
        body = METER_ADDR_BYTES + bytes([0x68, 0x11, len(data)]) + data
        resp = await exchange(port, b"\x68" + body + bytes([cs(body)]) + b"\x16")
        assert resp[8] == 0xD1, f"expected 0xD1 abnormal, got {resp[8]:#x}"

        # 1997-style read on a 2007 device
        server2 = DLT645Server()
        port2 = free_tcp_port()
        await server2.start({"host": HOST, "port": port2})
        await asyncio.sleep(0.1)
        await server2.create_device(DeviceConfig(
            id="dev-645-07", name="DLT645-2007", protocol="dlt645",
            points=[PointConfig(name="total_active_energy", address="00010000", data_type="float32")],
            protocol_config={"meter_address": METER_ADDR},
        ))
        # 1997-style read on a 2007 device -> abnormal C = 0x01|0xC0 = 0xC1
        try:
            resp2 = await exchange(port2, read_97_frame(METER_ADDR_BYTES, bytes.fromhex("9010")))
            assert resp2[8] == 0xC1, f"expected 0xC1 abnormal, got {resp2[8]:#x}"
        finally:
            await teardown(server2)
    finally:
        await teardown(server)


@pytest.mark.asyncio
async def test_broadcast_read_address_still_works_in_1997_mode():
    """C=0x15 broadcast read address (practical extension) works in 1997 mode."""
    server, port = await start_server([
        PointConfig(name="total_active_energy", address="9010", data_type="float32"),
    ])
    try:
        broadcast = bytes([0x99] * 6)
        body = broadcast + bytes([0x68, 0x15, 0x00])
        resp = await exchange(port, b"\x68" + body + bytes([cs(body)]) + b"\x16")
        assert resp[8] == 0x95
        assert enc(METER_ADDR_BYTES) == resp[10:10 + 6]
    finally:
        await teardown(server)
