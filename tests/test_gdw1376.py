"""Q/GDW 376.1-2009 tests: golden frames (CS/build/parse) + dial-out E2E (v1.19.0).

黄金报文来自公开真实抓帧（CSDN baiHoo_chen/博客园路合华 376.1 解析 + CSDN klo220
抄表示例），CS 算术和（控制域 C 起至用户数据末字节 mod 256）逐字节验证：
登录 88 / 心跳 8C / 主站确认 B8、B9 / 复位 FC+29 / 参数设置 F1 / 参数回读 6B /
控制 67。同一终端的 AFN=04 设置参数与 AFN=0A 回读的 56B 参数体逐字节一致亦经
抓帧对验证（透传存储设计的依据）。
"""

import asyncio
import contextlib

import pytest

from protoforge.models.device import DataType, DeviceConfig, PointConfig
from protoforge.protocols.gdw1376.server import (
    AFN_ACK,
    AFN_CLASS1,
    C_TERM_ACK,
    C_TERM_RESP,
    FN_DENY,
    FN_METER_ENERGY,
    Gdw1376Server,
    build_frame,
    checksum,
    decode_energy_5b,
    decode_fn_list,
    encode_energy_5b,
    enc_fn,
    meter_time_5b,
    parse_frame,
)

# ---------------------------------------------------------------------------
#  黄金帧（终端 03 44 / 0004 / 00 与 主站 03 44 / 0007 / 02 两台真实终端）
# ---------------------------------------------------------------------------
G_LOGIN = bytes.fromhex(
    "68 32 00 32 00 68 C9 03 44 04 00 00 02 71 00 00 01 00 88 16".replace(" ", ""))
G_LOGIN_ACK = bytes.fromhex(
    "68 32 00 32 00 68 0B 03 44 04 00 00 00 61 00 00 01 00 B8 16".replace(" ", ""))
G_HEARTBEAT = bytes.fromhex(
    "68 32 00 32 00 68 C9 03 44 04 00 00 02 72 00 00 04 00 8C 16".replace(" ", ""))
G_HB_ACK = bytes.fromhex(
    "68 32 00 32 00 68 0B 03 44 04 00 00 00 62 00 00 01 00 B9 16".replace(" ", ""))
# 主站 0344/0007/02：复位（AFN=01 F2 数据区初始化 + 16B PW + Tp）
G_RESET_REQ = bytes.fromhex(
    "68 8A 00 8A 00 68 41 03 44 07 00 02 01 F1 00 00 02 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 "
    "C1 37 58 10 17 00 FC 16".replace(" ", ""))
G_RESET_ACK = bytes.fromhex(
    "68 4A 00 4A 00 68 80 03 44 07 00 02 00 E1 00 00 01 00 C1 37 58 10 17 00 29 16".replace(" ", ""))
# 主站 0344/0007/02：AFN=04 设置终端参数（F10 电能表/交采配置，2 台装置，56B 参数体 + 16B PW + Tp）
G_SETPARAM_REQ = bytes.fromhex(
    "68 6A 01 6A 01 68 4A 03 44 07 00 02 04 F4 00 00 02 01 02 00 01 00 01 00 01 02 00 00 00 00 00 00 00 00 00 00 00 00 04 09 01 00 00 00 00 00 00 02 00 02 00 42 01 01 00 00 00 00 00 00 00 00 00 00 00 04 09 01 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 04 10 00 09 17 00 34 16".replace(" ", ""))
G_SETPARAM_ACK = bytes.fromhex(
    "68 4A 00 4A 00 68 88 03 44 07 00 02 00 E4 00 00 01 00 04 10 00 09 17 00 F1 16".replace(" ", ""))
# 主站 0344/0007/02：AFN=0A 查询参数（F10）-> 终端回读同一 56B 参数体
G_QUERY_REQ = bytes.fromhex(
    "68 62 00 62 00 68 4B 03 44 07 00 02 0A E5 00 00 02 01 02 00 01 00 02 00 05 11 00 09 17 00 C8 16".replace(" ", ""))
G_QUERY_RESP = bytes.fromhex(
    "68 2A 01 2A 01 68 88 03 44 07 00 02 0A E5 00 00 02 01 02 00 01 00 01 00 01 02 00 00 00 00 00 00 00 00 00 00 00 00 04 09 01 00 00 00 00 00 00 02 00 02 00 42 01 01 00 00 00 00 00 00 00 00 00 00 00 04 09 01 00 00 00 00 00 00 05 11 00 09 17 00 6B 16".replace(" ", ""))
# 主站 0344/0007/02：AFN=05 控制命令（F31 跳闸，含 PW + Tp）
G_CTRL_REQ = bytes.fromhex(
    "68 A2 00 A2 00 68 4A 03 44 07 00 02 05 F1 00 00 40 03 37 56 08 17 A6 11 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 01 37 56 08 17 00 E3 16".replace(" ", ""))
G_CTRL_ACK = bytes.fromhex(
    "68 4A 00 4A 00 68 88 03 44 07 00 02 00 E1 00 00 01 00 01 37 56 08 17 00 67 16".replace(" ", ""))


# ---------------------------------------------------------------------------
#  CS / Fn 编解码 / BCD
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("frame", [G_LOGIN, G_LOGIN_ACK, G_HEARTBEAT, G_HB_ACK,
                                   G_RESET_REQ, G_RESET_ACK, G_SETPARAM_REQ, G_SETPARAM_ACK,
                                   G_QUERY_REQ, G_QUERY_RESP, G_CTRL_REQ, G_CTRL_ACK])
def test_checksum_golden_frames(frame):
    assert checksum(frame[6:-2]) == frame[-2]


def test_fn_codec():
    assert enc_fn(1) == bytes.fromhex("0100")
    assert enc_fn(3) == bytes.fromhex("0400")
    assert enc_fn(10) == bytes.fromhex("0201")
    assert enc_fn(31) == bytes.fromhex("4003")
    assert enc_fn(129) == bytes.fromhex("0110")
    assert decode_fn_list(0x01, 0x00) == [1]
    assert decode_fn_list(0x04, 0x00) == [3]
    assert decode_fn_list(0x07, 0x00) == [1, 2, 3]
    assert decode_fn_list(0x40, 0x03) == [31]
    assert decode_fn_list(0x01, 0x10) == [129]


def test_energy_bcd_golden():
    # klo220 抓帧：正向有功总电能示值 11.38 kWh -> 00 38 11 00 00
    assert encode_energy_5b(11.38) == bytes.fromhex("0038110000")
    assert decode_energy_5b(bytes.fromhex("0038110000")) == 11.38
    assert encode_energy_5b(12345.67) == bytes.fromhex("0067452301")
    assert decode_energy_5b(bytes.fromhex("0067452301")) == 12345.67


def test_meter_time_5b_format():
    raw = meter_time_5b()
    assert len(raw) == 5
    for b in raw:  # 分 时 日 月 年，逐字节 BCD
        assert b >> 4 <= 9 and b & 0x0F <= 9


# ---------------------------------------------------------------------------
#  黄金帧解析与重建
# ---------------------------------------------------------------------------

def test_parse_golden_terminal_frames():
    msg = parse_frame(G_LOGIN)
    assert msg["control"] == 0xC9 and msg["dir"] and msg["prm"]
    assert msg["region_bcd"] == bytes.fromhex("0344")
    assert msg["terminal_addr"] == 4 and msg["msa"] == 0
    assert msg["afn"] == 0x02 and msg["seq"] == 0x71
    assert msg["fir"] and msg["fin"] and msg["con"] and not msg["tpv"]
    assert msg["payload"] == bytes.fromhex("00000100")  # p0 + F1 登录
    assert decode_fn_list(msg["payload"][2], msg["payload"][3]) == [1]

    hb = parse_frame(G_HEARTBEAT)
    assert hb["seq"] == 0x72 and hb["payload"] == bytes.fromhex("00000400")
    assert decode_fn_list(hb["payload"][2], hb["payload"][3]) == [3]


def test_parse_golden_master_frames():
    ack = parse_frame(G_LOGIN_ACK)
    assert ack["control"] == 0x0B and not ack["dir"] and not ack["prm"]
    assert ack["afn"] == AFN_ACK and ack["seq"] == 0x61
    assert ack["pseq"] == 1  # RSEQ = 登录帧 PSEQ
    assert decode_fn_list(ack["payload"][2], ack["payload"][3]) == [1]

    reset = parse_frame(G_RESET_REQ)
    assert reset["control"] == 0x41 and reset["prm"] and not reset["dir"]
    assert reset["afn"] == 0x01 and reset["tpv"] and reset["con"]
    assert reset["msa"] == 2 and reset["terminal_addr"] == 7
    assert reset["payload"][:4] == bytes.fromhex("00000200")
    assert reset["payload"][-6:] == bytes.fromhex("C13758101700")  # Tp 回送

    q = parse_frame(G_QUERY_RESP)
    assert q["afn"] == 0x0A and q["tpv"] and q["seq"] == 0xE5
    assert len(q["payload"][4:-6]) == 56  # 参数体


def test_build_login_heartbeat_golden_exact():
    """按黄金帧参数重建登录/心跳帧，逐字节一致（含 L 域与 CS）。"""
    server = Gdw1376Server()
    server._device_configs["d1"] = DeviceConfig(
        id="d1", name="t", protocol="gdw1376", points=[],
        protocol_config={"region_code": "4403", "terminal_addr": 4})
    addr = server._addr5("d1")
    assert addr == bytes.fromhex("0344040000")
    login = build_frame(0xC9, addr, 0x02, 0x71, b"\x00\x00" + enc_fn(1))
    hb = build_frame(0xC9, addr, 0x02, 0x72, b"\x00\x00" + enc_fn(3))
    assert login == G_LOGIN
    assert hb == G_HEARTBEAT


def test_handle_reset_setparam_ctrl_query_golden_exact():
    """主站请求 -> 终端应答逐字节复现抓帧：复位/设置参数/控制/参数回读。"""

    async def scenario():
        server = Gdw1376Server()
        server._device_configs["d1"] = DeviceConfig(
            id="d1", name="t", protocol="gdw1376", points=[],
            protocol_config={"region_code": "4403", "terminal_addr": 7})
        assert await server._handle_master_frame("d1", G_RESET_REQ) == G_RESET_ACK
        assert await server._handle_master_frame("d1", G_SETPARAM_REQ) == G_SETPARAM_ACK
        # 参数体已存储（剥除 16B PW）：AFN=0A 回读逐字节复现抓帧应答
        assert await server._handle_master_frame("d1", G_QUERY_REQ) == G_QUERY_RESP
        assert await server._handle_master_frame("d1", G_CTRL_REQ) == G_CTRL_ACK

    asyncio.run(scenario())


def test_handle_master_ack_and_deny_no_reply():
    async def scenario():
        server = Gdw1376Server()
        server._device_configs["d1"] = DeviceConfig(
            id="d1", name="t", protocol="gdw1376", points=[],
            protocol_config={"region_code": "4403", "terminal_addr": 4})
        assert await server._handle_master_frame("d1", G_LOGIN_ACK) is None
        assert await server._handle_master_frame("d1", G_HB_ACK) is None
        assert "d1" in server._logged_in
        # 未存参数的查询 -> AFN=00 F2 否认
        resp = await server._handle_master_frame("d1", G_QUERY_REQ)
        msg = parse_frame(resp)
        assert msg["afn"] == AFN_ACK and msg["control"] == C_TERM_ACK
        assert decode_fn_list(msg["payload"][2], msg["payload"][3]) == [FN_DENY]

    asyncio.run(scenario())


# ---------------------------------------------------------------------------
#  AFN=0C F129 抄表应答
# ---------------------------------------------------------------------------

def _f129_request() -> bytes:
    payload = b"\x01\x01" + enc_fn(FN_METER_ENERGY) + bytes.fromhex("010000000000")
    return build_frame(0x4B, bytes.fromhex("0344040000"), AFN_CLASS1, 0x71, payload)


def test_f129_energy_response_structure():
    async def scenario():
        server = Gdw1376Server()
        server._device_configs["d1"] = DeviceConfig(
            id="d1", name="t", protocol="gdw1376", points=[],
            protocol_config={"region_code": "4403", "terminal_addr": 4,
                             "energy_kwh": 12345.67, "tariff_count": 4})
        resp = await server._handle_master_frame("d1", _f129_request())
        msg = parse_frame(resp)
        assert msg["control"] == C_TERM_RESP and msg["afn"] == AFN_CLASS1
        assert msg["seq"] == 0x61  # RSEQ=1 回显请求 PSEQ，无 Tp
        req = parse_frame(_f129_request())
        assert msg["payload"][:4] == req["payload"][:4]  # DA/DT 原样回显
        content = msg["payload"][4:]
        assert len(content) == 5 + 1 + 5 * 5  # 抄表时间 + M + 总/4 费率
        m = content[5]
        assert m == 4
        values = [decode_energy_5b(content[6 + i * 5:11 + i * 5]) for i in range(5)]
        assert values[0] == 12345.67
        assert values[1] == pytest.approx(7407.40, abs=0.01)    # 60%
        assert values[2] == pytest.approx(2469.13, abs=0.01)    # 20%
        assert values[3] == pytest.approx(1234.57, abs=0.01)    # 10%
        assert values[4] == pytest.approx(1234.57, abs=0.01)    # 10%

    asyncio.run(scenario())


def test_f129_energy_point_override():
    """设备点位 energy_kwh 优先于静态参数（可被生成器驱动实时变化）。"""
    async def scenario():
        server = Gdw1376Server()
        server._device_configs["d1"] = DeviceConfig(
            id="d1", name="t", protocol="gdw1376",
            points=[PointConfig(name="energy_kwh", address="0", data_type=DataType.FLOAT32,
                                access="rw", fixed_value=999.99)],
            protocol_config={"region_code": "4403", "terminal_addr": 4,
                             "energy_kwh": 12345.67, "tariff_count": 4})
        from protoforge.protocols.gdw1376.server import Gdw1376Behavior
        server._behaviors["d1"] = Gdw1376Behavior(server._device_configs["d1"].points)
        resp = await server._handle_master_frame("d1", _f129_request())
        msg = parse_frame(resp)
        assert decode_energy_5b(msg["payload"][10:15]) == 999.99

    asyncio.run(scenario())


def test_unsupported_class1_fn_denied():
    async def scenario():
        server = Gdw1376Server()
        server._device_configs["d1"] = DeviceConfig(
            id="d1", name="t", protocol="gdw1376", points=[],
            protocol_config={"region_code": "4403", "terminal_addr": 4})
        req = build_frame(0x4B, bytes.fromhex("0344040000"), AFN_CLASS1, 0x71,
                          b"\x01\x01" + enc_fn(33))  # F33 未实现
        msg = parse_frame(await server._handle_master_frame("d1", req))
        assert msg["afn"] == AFN_ACK
        assert decode_fn_list(msg["payload"][2], msg["payload"][3]) == [FN_DENY]

    asyncio.run(scenario())


# ---------------------------------------------------------------------------
#  帧解析错误
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("bad", [
    G_LOGIN[:12],                                          # 过短
    bytes.fromhex("683300320068C903440400000271000001008816"),   # 双 L 不一致
    bytes.fromhex("683100310068C903440400000271000001008816"),   # 协议标识位 != 0b10
    G_LOGIN[:-1] + b"\x17",                                # 结束符非 16H
    bytes.fromhex("683200320068C903440400000271000001008788"),   # 长度不自洽
    G_LOGIN[:-2] + b"\x89\x16",                            # CS 错
])
def test_parse_frame_errors(bad):
    with pytest.raises(Exception):
        parse_frame(bad)


def test_extract_frame_stream_resync():
    buf = b"\x00\x68" + G_HEARTBEAT + b"\x68\x99\x00" + G_LOGIN
    frames = []

    def read():
        nonlocal buf
        for _ in range(64):  # resync 逐字节推进直至出帧
            frame, buf = Gdw1376Server._extract_frame(buf)
            if frame is not None:
                frames.append(frame)
                return True
        return False

    assert read() and frames[-1] == G_HEARTBEAT
    assert read() and frames[-1] == G_LOGIN
    assert buf == b""


# ---------------------------------------------------------------------------
#  拨出 E2E
# ---------------------------------------------------------------------------

def _device_config(port: int) -> DeviceConfig:
    points = [
        PointConfig(name="energy_kwh", address="0", data_type=DataType.FLOAT32,
                    access="rw", fixed_value=999.99),
    ]
    return DeviceConfig(
        id="term-1", name="Collector", protocol="gdw1376", points=points,
        protocol_config={"region_code": "4403", "terminal_addr": 4,
                         "heartbeat_interval": 0.3, "tariff_count": 4},
    )


class _Master:
    """假主站前置机：收集上行帧，回发确认/请求。"""

    def __init__(self):
        self.received: asyncio.Queue = asyncio.Queue()
        self.conn_count = 0
        self.connected: asyncio.Queue = asyncio.Queue()
        self.writer = None

    async def handle(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        self.conn_count += 1
        self.connected.put_nowait(self.conn_count)
        self.writer = writer
        buf = b""
        try:
            while True:
                chunk = await reader.read(4096)
                if not chunk:
                    return
                buf += chunk
                while True:
                    frame, buf = Gdw1376Server._extract_frame(buf)
                    if frame is None:
                        break
                    self.received.put_nowait(frame)
        except Exception:
            return
        finally:
            with contextlib.suppress(Exception):
                writer.close()


def test_gdw1376_dialout_e2e():
    """全链路：拨出 -> 登录/心跳 -> 复位/设置参数/回读/控制逐字节应答 -> F129 抄表 -> 断线重连。"""

    async def scenario():
        master = _Master()
        master_server = await asyncio.start_server(master.handle, "127.0.0.1", 0)
        port = master_server.sockets[0].getsockname()[1]
        server = Gdw1376Server()
        await server.start({"center_host": "127.0.0.1", "center_port": port})
        try:
            await server.create_device(_device_config(port))

            async def next_frame(predicate, timeout=5):
                """读取上行帧直到谓词匹配（跳过心跳等周期帧）。"""
                while True:
                    frame = await asyncio.wait_for(master.received.get(), timeout=timeout)
                    if predicate(frame):
                        return frame

            # 第一次连接 + 登录帧（PSEQ=1）
            assert await asyncio.wait_for(master.connected.get(), timeout=5) == 1
            login = await next_frame(lambda f: parse_frame(f)["afn"] == 0x02
                                     and parse_frame(f)["payload"] == bytes.fromhex("00000100"))
            assert login == G_LOGIN
            master.writer.write(G_LOGIN_ACK)
            await master.writer.drain()

            # 心跳（PSEQ=2，0.3s 周期）
            hb = await next_frame(lambda f: parse_frame(f)["payload"] == bytes.fromhex("00000400"))
            assert hb == G_HEARTBEAT
            master.writer.write(G_HB_ACK)
            await master.writer.drain()

            # 复位 -> 逐字节复现抓帧应答（跳过周期心跳）
            master.writer.write(G_RESET_REQ)
            await master.writer.drain()
            assert await next_frame(lambda f: f == G_RESET_ACK) == G_RESET_ACK

            # 设置参数 -> 确认；回读 -> 逐字节复现抓帧应答
            master.writer.write(G_SETPARAM_REQ)
            await master.writer.drain()
            assert await next_frame(lambda f: f == G_SETPARAM_ACK) == G_SETPARAM_ACK
            master.writer.write(G_QUERY_REQ)
            await master.writer.drain()
            assert await next_frame(lambda f: f == G_QUERY_RESP) == G_QUERY_RESP

            # 控制命令 -> 确认
            master.writer.write(G_CTRL_REQ)
            await master.writer.drain()
            assert await next_frame(lambda f: f == G_CTRL_ACK) == G_CTRL_ACK

            # AFN=0C F129 抄表 -> 点位 energy_kwh 驱动（999.99 kWh）
            master.writer.write(_f129_request())
            await master.writer.drain()
            resp = await next_frame(lambda f: parse_frame(f)["afn"] == AFN_CLASS1)
            msg = parse_frame(resp)
            assert msg["afn"] == AFN_CLASS1 and msg["control"] == C_TERM_RESP
            values = [decode_energy_5b(msg["payload"][10 + i * 5:15 + i * 5]) for i in range(5)]
            assert values[0] == 999.99
            assert msg["payload"][9] == 4

            # 未实现 AFN（0D 历史）-> AFN=00 F2 否认
            req = build_frame(0x4B, bytes.fromhex("0344040000"), 0x0D, 0x71, b"\x01\x01" + enc_fn(1))
            master.writer.write(req)
            await master.writer.drain()
            deny = await next_frame(lambda f: parse_frame(f)["afn"] == AFN_ACK)
            dmsg = parse_frame(deny)
            assert dmsg["control"] == C_TERM_ACK
            assert decode_fn_list(dmsg["payload"][2], dmsg["payload"][3]) == [FN_DENY]

            # 主站断开 -> 自动重连并重新登录
            master.writer.close()
            assert await asyncio.wait_for(master.connected.get(), timeout=10) == 2
            login2 = await next_frame(lambda f: parse_frame(f)["afn"] == 0x02)
            assert parse_frame(login2)["payload"] == bytes.fromhex("00000100")
        finally:
            master_server.close()
            with contextlib.suppress(Exception):
                await master_server.wait_closed()
            await asyncio.wait_for(server.stop(), timeout=10)

    asyncio.run(scenario())
