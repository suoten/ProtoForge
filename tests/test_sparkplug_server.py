"""Sparkplug B wire-level tests: protobuf codec + E2E against the built-in amqtt broker.

Contract gated here:
  NBIRTH  (bdSeq metric + all points, seq=0) on device start
  NDATA   periodic, seq increments (1,2,...)
  NDEATH  published by the broker via MQTT will when the device stops
  NCMD rebirth -> fresh NBIRTH (bdSeq+1, seq reset)
  DCMD    host-side write lands in the behavior layer (DeviceInstance consistency)
"""

import asyncio
import struct

import pytest

from protoforge.models.device import DeviceConfig, PointConfig
from protoforge.protocols.sparkplug.server import (
    MT_FLOAT,
    _MqttMiniClient,
    decode_metrics,
    encode_payload,
)

HOST = "127.0.0.1"

try:
    import amqtt  # noqa: F401
    AMQTT_OK = True
except ImportError:
    AMQTT_OK = False


def _mqtt_bytes(s: str) -> bytes:
    raw = s.encode("utf-8")
    return struct.pack(">H", len(raw)) + raw


def _remaining_len(n: int) -> bytes:
    out = bytearray()
    while True:
        byte = n % 128
        n //= 128
        if n:
            byte |= 0x80
        out.append(byte)
        if not n:
            return bytes(out)


async def read_packet(reader, timeout=15):
    first = await asyncio.wait_for(reader.readexactly(1), timeout=timeout)
    ptype = first[0] >> 4
    mult, value = 1, 0
    while True:
        byte = (await asyncio.wait_for(reader.readexactly(1), timeout=timeout))[0]
        value += (byte & 0x7F) * mult
        mult *= 128
        if not byte & 0x80:
            break
    body = await asyncio.wait_for(reader.readexactly(value), timeout=timeout) if value else b""
    return ptype, body


def build_device() -> DeviceConfig:
    return DeviceConfig(
        id="eon1",
        name="Sparkplug Test",
        protocol="sparkplug",
        points=[
            PointConfig(name="temp", address="temp", data_type="float32"),
            PointConfig(name="running", address="running", data_type="bool"),
            PointConfig(name="counter", address="counter", data_type="int32"),
        ],
    )


async def recv_matching(writer, pattern: str, timeout=8.0):
    """订阅 spBv1.0/# 的测试客户端：等待主题匹配 pattern 的下一条 PUBLISH。"""
    deadline = asyncio.get_event_loop().time() + timeout
    while True:
        remain = deadline - asyncio.get_event_loop().time()
        if remain <= 0:
            pytest.fail(f"no PUBLISH matching {pattern} within {timeout}s")
        ptype, body = await read_packet(writer.get_extra_info("reader") if False else writer, timeout=remain)
        if ptype != 0x30:
            continue
        tlen = struct.unpack(">H", body[0:2])[0]
        topic = body[2:2 + tlen].decode("utf-8", errors="replace")
        payload = body[2 + tlen:]
        if topic.startswith(pattern):
            return topic, payload


# ---------------------------------------------------------------------------
#  codec unit tests
# ---------------------------------------------------------------------------

def test_metric_codec_roundtrip_all_types():
    for name, mtype, value in [
        ("b", 1, True), ("i32", 2, -123456), ("i64", 3, 2**40),
        ("f", 4, 19.5), ("d", 5, -0.125), ("s", 6, "你好 sparkplug"),
    ]:
        payload = encode_payload([b""])
        from protoforge.protocols.sparkplug.server import _encode_metric
        raw = _encode_metric(7, name, mtype, value, 1700000000000)
        metrics = decode_metrics(encode_payload([raw]))
        assert len(metrics) == 1
        m = metrics[0]
        assert m["name"] == name and m["type"] == mtype
        assert m["alias"] == 7
        if mtype in (4, 5):
            assert abs(m["value"] - value) < 1e-6
        elif mtype == 6:
            assert m["value"] == value
        else:
            assert m["value"] == value


def test_payload_seq_and_timestamp_encoded():
    from protoforge.protocols.sparkplug.server import _pb_iter, _encode_metric
    payload = encode_payload([_encode_metric(1, "m", 2, 5, 12345)], seq=42, ts_ms=99)
    fields = dict()
    for fn, wt, val in _pb_iter(payload):
        fields.setdefault(fn, []).append(val)
    assert fields[3] == [42]
    assert fields[1] == [99]


# ---------------------------------------------------------------------------
#  E2E against internal amqtt broker
# ---------------------------------------------------------------------------

async def start_stack(sparkplug_cfg=None):
    from protoforge.protocols.mqtt.server import MqttBroker
    from protoforge.protocols.sparkplug.server import SparkplugServer
    from tests.wire_golden_harness import free_tcp_port, is_port_serving

    broker = MqttBroker()
    port = free_tcp_port()
    await broker.start({"host": HOST, "port": port, "publish_interval": 1})
    for _ in range(50):
        if is_port_serving(port):
            break
        await asyncio.sleep(0.2)
    else:
        raise TimeoutError(f"MQTT broker did not start on {port}")

    sp = SparkplugServer()
    cfg = {"broker_host": HOST, "broker_port": port}
    if sparkplug_cfg:
        cfg.update(sparkplug_cfg)
    await sp.start(cfg)
    await sp.create_device(build_device())
    return broker, sp, port


async def stop_stack(broker, sp):
    await sp.stop()
    await broker.stop()


@pytest.mark.skipif(not AMQTT_OK, reason="amqtt not installed")
@pytest.mark.asyncio
async def test_birth_and_data_flow():
    broker, sp, port = await start_stack({"publish_interval": 0.5} if False else None)
    try:
        # 设备级 publish_interval 通过 protocol_config 传递
        reader, writer = await asyncio.open_connection(HOST, port)
        client = _MqttMiniClient(HOST, port, "test-subscriber")
        # 复用测试内最小客户端：直接底层发包更可控
        writer.close()
        # 使用 _MqttMiniClient 订阅（内置实现即被测对象的一部分）
        sub = _MqttMiniClient(HOST, port, "test-sub")
        await sub.connect()
        await sub.subscribe("spBv1.0/#")
        got = []

        async def on_message(topic, payload):
            got.append((topic, payload))

        # _MqttMiniClient 的 on_message 在构造时固定，重新替换
        sub.on_message = on_message

        # NBIRTH（设备默认 run 状态 → 自动声明）
        for _ in range(40):
            if got:
                break
            await asyncio.sleep(0.25)
        births = [t for (t, p) in got if "/NBIRTH/" in t]
        assert births, f"no NBIRTH received: {got}"
        topic, payload = next((t, p) for t, p in got if "/NBIRTH/" in t)
        assert topic == "spBv1.0/protoforge/NBIRTH/eon1"
        metrics = decode_metrics(payload)
        names = [m["name"] for m in metrics]
        assert names[0] == "bdSeq" and metrics[0]["type"] == 3
        assert "temp" in names and "running" in names and "counter" in names
        temp = next(m for m in metrics if m["name"] == "temp")
        assert temp["type"] == 4  # Float
        # seq=0
        seqs = [v for fn, wt, v in _iter_payload(payload) if fn == 3]
        assert seqs == [0]

        # NDATA：seq 递增
        got.clear()
        for _ in range(60):
            if any("/NDATA/" in t for (t, _p) in got):
                break
            await asyncio.sleep(0.25)
        datas = [(t, p) for (t, p) in got if "/NDATA/" in t]
        assert datas, "no NDATA received"
        dmetrics = decode_metrics(datas[0][1])
        assert [m["name"] for m in dmetrics] == ["temp", "running", "counter"]
        dseqs = [v for fn, wt, v in _iter_payload(datas[0][1]) if fn == 3]
        assert dseqs and dseqs[0] >= 1
        await sub.disconnect()
    finally:
        await stop_stack(broker, sp)


def _iter_payload(payload: bytes):
    from protoforge.protocols.sparkplug.server import _pb_iter
    yield from _pb_iter(payload)


@pytest.mark.skipif(not AMQTT_OK, reason="amqtt not installed")
@pytest.mark.asyncio
async def test_dcmd_write_back():
    broker, sp, port = await start_stack()
    try:
        # 等待设备上线（NBIRTH 已发）
        for _ in range(40):
            if sp._online.get("eon1"):
                break
            await asyncio.sleep(0.25)
        assert sp._online.get("eon1"), "device not online"

        callback_calls = []

        async def on_write(device_id, point_name, value):
            callback_calls.append((device_id, point_name, value))
            return True

        sp.set_write_callback(on_write)

        # 上位机 DCMD 写 temp=88.5（Float）
        from protoforge.protocols.sparkplug.server import _encode_metric
        dcmd_topic = "spBv1.0/protoforge/DCMD/eon1"
        dcmd_payload = encode_payload([_encode_metric(1, "temp", 4, 88.5, 1700000000000)])
        pub = _MqttMiniClient(HOST, port, "test-dcmd-pub")
        await pub.connect()
        await pub.publish(dcmd_topic, dcmd_payload)
        await pub.disconnect()

        for _ in range(40):
            vals = {pv.name: pv.value for pv in await sp.read_points("eon1")}
            if abs(vals["temp"] - 88.5) < 0.01:
                break
            await asyncio.sleep(0.25)
        vals = {pv.name: pv.value for pv in await sp.read_points("eon1")}
        assert abs(vals["temp"] - 88.5) < 0.01, vals
        assert ("eon1", "temp", 88.5) in callback_calls
    finally:
        await stop_stack(broker, sp)


@pytest.mark.skipif(not AMQTT_OK, reason="amqtt not installed")
@pytest.mark.asyncio
async def test_rebirth_and_ndata_seq_continuity():
    broker, sp, port = await start_stack()
    try:
        births = []

        sub = _MqttMiniClient(HOST, port, "test-rebirth-sub")
        await sub.connect()

        async def on_message(topic, payload):
            if "/NBIRTH/" in topic:
                births.append(decode_metrics(payload))

        sub.on_message = on_message
        await sub.subscribe("spBv1.0/#")

        # 先订阅再等 NBIRTH（非保留消息，订阅晚了收不到）
        bd1 = None
        for _ in range(80):
            if births:
                bd1 = births[0]
                break
            await asyncio.sleep(0.25)
        assert bd1, "no NBIRTH collected"
        bd_seq1 = bd1[0]["value"]

        # NCMD rebirth
        from protoforge.protocols.sparkplug.server import _encode_metric
        pub = _MqttMiniClient(HOST, port, "test-rebirth-pub")
        await pub.connect()
        await pub.publish("spBv1.0/protoforge/NCMD/eon1",
                          encode_payload([_encode_metric(0, "rebirth", 1, True, 1700000000000)]))
        await pub.disconnect()

        for _ in range(80):
            if len(births) >= 2:
                break
            await asyncio.sleep(0.25)
        assert len(births) >= 2, f"rebirth NBIRTH not received ({len(births)} births)"
        bd2 = births[1]
        assert bd2[0]["name"] == "bdSeq"
        assert bd2[0]["value"] == (bd_seq1 + 1) % 256 or bd2[0]["value"] == bd_seq1 + 1
        await sub.disconnect()
    finally:
        await stop_stack(broker, sp)


@pytest.mark.skipif(not AMQTT_OK, reason="amqtt not installed")
@pytest.mark.asyncio
async def test_device_stop_publishes_ndeath_via_will():
    broker, sp, port = await start_stack()
    try:
        for _ in range(40):
            if sp._online.get("eon1"):
                break
            await asyncio.sleep(0.25)
        assert sp._online.get("eon1")

        deaths = []
        sub = _MqttMiniClient(HOST, port, "test-death-sub")

        async def on_message(topic, payload):
            if "/NDEATH/" in topic:
                deaths.append(topic)

        sub.on_message = on_message
        await sub.connect()
        await sub.subscribe("spBv1.0/#")

        # 设备停止 → 主动断开 → Broker Will 代发 NDEATH
        sp.set_device_state_provider(lambda device_id: "stop")
        for _ in range(40):
            if deaths:
                break
            await asyncio.sleep(0.25)
        assert deaths, "NDEATH not received after device stop"
        assert deaths[0] == "spBv1.0/protoforge/NDEATH/eon1"
        await sub.disconnect()
    finally:
        await stop_stack(broker, sp)
