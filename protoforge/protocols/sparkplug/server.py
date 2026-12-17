"""MQTT Sparkplug B protocol server (EoN node).

基于 MQTT 3.1.1 的 Eclipse Tahu Sparkplug B 规范（EoN 边缘节点仿真），
纯 asyncio 实现最小 MQTT 客户端（CONNECT/CONNACK/SUBSCRIBE/PUBLISH QoS0/
PING），零第三方依赖——设备作为 EoN 节点拨出连接外部 MQTT Broker
（EMQX/Mosquitto/阿里云 IoT/内置 Broker），发布 Sparkplug B protobuf 载荷：

  - NBIRTH（上线声明：bdSeq + 全部点位指标，seq=0）
  - NDATA（周期数据，seq 递增）
  - NDEATH（MQTT Will，连接断开时 Broker 自动代发 → 上位机看到真实离线）
  - NCMD rebirth 订阅响应（Ignition/SCADA 请求重新声明）
  - DCMD 命令写入（上位机写点位 → 行为层 + DeviceInstance 一致性）

主题结构 spBv1.0/{group_id}/{NBIRTH|NDATA|NDEATH|NCMD|DCMD}/{edge_node_id}。
proto 编码手写实现 sparkplug_b.proto 线格式（Metric/Payload/STATE 字段号
与 Eclipse Tahu 规范一致），不引入 protobuf 运行时依赖。
"""

from __future__ import annotations

import asyncio
import contextlib
import logging
import struct
import time
from typing import Any

from protoforge.models.device import DeviceConfig, PointValue
from protoforge.protocols.base import ProtocolErrorCategory, ProtocolServer, ProtocolStatus, shutdown_server_task
from protoforge.protocols.behavior import StandardDeviceBehavior

logger = logging.getLogger(__name__)

SPB_VERSION_PREFIX = "spBv1.0"

# MetricType（Eclipse Tahu sparkplug_b.proto）
MT_UNKNOWN, MT_BOOLEAN, MT_INT32, MT_INT64, MT_FLOAT, MT_DOUBLE, MT_STRING = 0, 1, 2, 3, 4, 5, 6

_DT_TO_METRIC_TYPE: dict[str, int] = {
    "bool": MT_BOOLEAN,
    "int16": MT_INT32, "uint16": MT_INT32, "int32": MT_INT32, "uint32": MT_INT32,
    "int64": MT_INT64, "uint64": MT_INT64,
    "float32": MT_FLOAT, "float64": MT_DOUBLE,
    "string": MT_STRING,
}


# ---------------------------------------------------------------------------
#  protobuf wire format（sparkplug_b.proto 手写实现）
# ---------------------------------------------------------------------------
def _pb_varint(value: int) -> bytes:
    out = bytearray()
    v = value & 0xFFFFFFFFFFFFFFFF  # int32/int64 负数按二补码 64 位无符号 varint
    while True:
        byte = v & 0x7F
        v >>= 7
        if v:
            out.append(byte | 0x80)
        else:
            out.append(byte)
            return bytes(out)


def _pb_tag(field_num: int, wire_type: int) -> bytes:
    return _pb_varint((field_num << 3) | wire_type)


def _pb_uint64(field_num: int, value: int) -> bytes:
    return _pb_tag(field_num, 0) + _pb_varint(value)


def _pb_ld(field_num: int, data: bytes) -> bytes:
    return _pb_tag(field_num, 2) + _pb_varint(len(data)) + data


def _encode_metric(alias: int, name: str, mtype: int, value: Any, ts_ms: int) -> bytes:
    b = bytearray()
    b += _pb_uint64(1, alias)
    b += _pb_ld(2, name.encode("utf-8"))
    b += _pb_uint64(3, ts_ms)
    b += _pb_uint64(4, mtype)
    if mtype == MT_BOOLEAN:
        b += _pb_uint64(10, 1 if value in (True, 1, "1", "true", "on", "yes") else 0)
    elif mtype == MT_INT32:
        b += _pb_uint64(6, int(value))
    elif mtype == MT_INT64:
        b += _pb_uint64(7, int(value))
    elif mtype == MT_FLOAT:
        b += _pb_tag(8, 5) + struct.pack("<f", float(value))
    elif mtype == MT_DOUBLE:
        b += _pb_tag(9, 1) + struct.pack("<d", float(value))
    elif mtype == MT_STRING:
        b += _pb_ld(11, str(value).encode("utf-8"))
    else:  # MT_UNKNOWN 兜底：字符串化
        b += _pb_ld(11, str(value).encode("utf-8"))
    return bytes(b)


def encode_payload(metrics: list[bytes], seq: int | None = None, ts_ms: int | None = None) -> bytes:
    b = bytearray()
    b += _pb_uint64(1, ts_ms if ts_ms is not None else int(time.time() * 1000))
    for m in metrics:
        b += _pb_ld(2, m)
    if seq is not None:
        b += _pb_uint64(3, seq)
    return bytes(b)


def encode_bdseq_metric(bd_seq: int, ts_ms: int) -> bytes:
    return _encode_metric(0, "bdSeq", MT_INT64, int(bd_seq), ts_ms)


def _pb_iter(data: bytes):
    """protobuf 通用字段迭代器：yield (field_num, wire_type, value)。"""
    i = 0
    n = len(data)
    while i < n:
        key, shift = 0, 0
        while True:
            byte = data[i]
            i += 1
            key |= (byte & 0x7F) << shift
            if not byte & 0x80:
                break
            shift += 7
        field_num, wire_type = key >> 3, key & 0x07
        if wire_type == 0:  # varint
            value, shift = 0, 0
            while True:
                byte = data[i]
                i += 1
                value |= (byte & 0x7F) << shift
                if not byte & 0x80:
                    break
                shift += 7
            yield field_num, wire_type, value
        elif wire_type == 1:  # 64-bit
            yield field_num, wire_type, data[i:i + 8]
            i += 8
        elif wire_type == 2:  # length-delimited
            length, shift = 0, 0
            while True:
                byte = data[i]
                i += 1
                length |= (byte & 0x7F) << shift
                if not byte & 0x80:
                    break
                shift += 7
            yield field_num, wire_type, data[i:i + length]
            i += length
        elif wire_type == 5:  # 32-bit
            yield field_num, wire_type, data[i:i + 4]
            i += 4
        else:
            raise ValueError(f"unsupported protobuf wire type {wire_type}")


def decode_metrics(payload: bytes) -> list[dict[str, Any]]:
    """解析 Payload → [{alias,name,type,value}]（DCMD/rebirth 解析用）。"""
    out: list[dict[str, Any]] = []
    for fn, wt, val in _pb_iter(payload):
        if fn == 2 and wt == 2:
            metric: dict[str, Any] = {}
            for mfn, mwt, mval in _pb_iter(val):
                if mfn == 1 and mwt == 0:
                    metric["alias"] = mval
                elif mfn == 2 and mwt == 2:
                    metric["name"] = mval.decode("utf-8", errors="replace")
                elif mfn == 4 and mwt == 0:
                    metric["type"] = mval
                elif mfn == 6 and mwt == 0:
                    v = mval & 0xFFFFFFFF  # int32：截 32 位后按二补码取值
                    metric["value"] = v - (1 << 32) if v >= (1 << 31) else v
                elif mfn == 7 and mwt == 0:
                    v = mval
                    metric["value"] = v - (1 << 64) if v >= (1 << 63) else v
                elif mfn == 8 and mwt == 5:
                    metric["value"] = struct.unpack("<f", mval)[0]
                elif mfn == 9 and mwt == 1:
                    metric["value"] = struct.unpack("<d", mval)[0]
                elif mfn == 10 and mwt == 0:
                    metric["value"] = bool(mval)
                elif mfn == 11 and mwt == 2:
                    metric["value"] = mval.decode("utf-8", errors="replace")
            out.append(metric)
    return out


# ---------------------------------------------------------------------------
#  最小 MQTT 3.1.1 客户端（CONNECT/CONNACK/SUBSCRIBE/SUBACK/PUBLISH QoS0/PING）
# ---------------------------------------------------------------------------
def _mqtt_remaining_len(n: int) -> bytes:
    out = bytearray()
    while True:
        byte = n % 128
        n //= 128
        if n:
            byte |= 0x80
        out.append(byte)
        if not n:
            return bytes(out)


def _mqtt_bytes(s: str) -> bytes:
    raw = s.encode("utf-8")
    return struct.pack(">H", len(raw)) + raw


CONNACK_ERRORS = {
    1: "协议版本不被 Broker 支持（需要 MQTT 3.1.1 Broker）",
    2: "ClientID 被 Broker 拒绝（identifier rejected）",
    3: "Broker 不可用（服务未就绪）",
    4: "用户名或密码错误（bad user name or password）",
    5: "未授权（not authorized）",
}


class _MqttMiniClient:
    """拨出型 MQTT 客户端：一个 EoN 节点一条连接（Will 即 NDEATH）。"""

    def __init__(self, host: str, port: int, client_id: str, *,
                 username: str = "", password: str = "", keepalive: int = 60,
                 will_topic: str = "", will_payload: bytes = b"",
                 on_message=None, on_disconnected=None):
        self.host = host
        self.port = port
        self.client_id = client_id
        self.username = username
        self.password = password
        self.keepalive = keepalive
        self.will_topic = will_topic
        self.will_payload = will_payload
        self.on_message = on_message
        self.on_disconnected = on_disconnected
        self._reader: asyncio.StreamReader | None = None
        self._writer: asyncio.StreamWriter | None = None
        self._pid = 0
        self._reader_task: asyncio.Task | None = None
        self._closing = False

    async def connect(self) -> None:
        self._reader, self._writer = await asyncio.wait_for(
            asyncio.open_connection(self.host, self.port), timeout=10)
        flags = 0x02  # clean session
        payload = _mqtt_bytes(self.client_id)
        if self.will_topic:
            flags |= 0x04  # will flag, will QoS=0
            payload += _mqtt_bytes(self.will_topic) + struct.pack(">H", len(self.will_payload)) + self.will_payload
        if self.username:
            flags |= 0x80
            payload += _mqtt_bytes(self.username)
        if self.password:
            flags |= 0x40
            payload += _mqtt_bytes(self.password)
        body = _mqtt_bytes("MQTT") + bytes([0x04, flags]) + struct.pack(">H", self.keepalive) + payload
        self._writer.write(bytes([0x10]) + _mqtt_remaining_len(len(body)) + body)
        await self._writer.drain()
        ptype, body = await self._read_packet(timeout=10)
        if ptype != 2:
            raise ConnectionError(f"MQTT broker did not return CONNACK (packet type {ptype:#x})")
        rc = body[1] if len(body) > 1 else 0
        if rc != 0:
            reason = CONNACK_ERRORS.get(rc, f"unknown return code {rc}")
            raise ConnectionError(f"MQTT CONNACK refused rc={rc}: {reason}")
        self._closing = False
        self._reader_task = asyncio.create_task(self._run())

    async def _read_packet(self, timeout: float = 15) -> tuple[int, bytes]:
        first = await asyncio.wait_for(self._reader.readexactly(1), timeout=timeout)
        ptype = first[0] >> 4
        multiplier, value = 1, 0
        while True:
            byte = (await asyncio.wait_for(self._reader.readexactly(1), timeout=timeout))[0]
            value += (byte & 0x7F) * multiplier
            multiplier *= 128
            if not byte & 0x80:
                break
        body = await asyncio.wait_for(self._reader.readexactly(value), timeout=timeout) if value else b""
        return ptype, body

    async def subscribe(self, topic: str) -> None:
        self._pid += 1
        pid = self._pid & 0xFFFF or 1
        body = struct.pack(">H", pid) + _mqtt_bytes(topic) + b"\x00"
        self._writer.write(bytes([0x82]) + _mqtt_remaining_len(len(body)) + body)
        await self._writer.drain()

    async def publish(self, topic: str, payload: bytes) -> None:
        body = _mqtt_bytes(topic) + payload
        self._writer.write(bytes([0x30]) + _mqtt_remaining_len(len(body)) + body)  # QoS0
        await self._writer.drain()

    async def _run(self) -> None:
        ping_interval = max(5, self.keepalive // 2)
        try:
            while not self._closing:
                try:
                    ptype, body = await self._read_packet(timeout=ping_interval)
                except asyncio.TimeoutError:
                    self._writer.write(bytes([0xC0, 0x00]))  # PINGREQ
                    await self._writer.drain()
                    continue
                if ptype == 3:  # PUBLISH QoS0
                    tlen = struct.unpack(">H", body[0:2])[0]
                    topic = body[2:2 + tlen].decode("utf-8", errors="replace")
                    payload = body[2 + tlen:]
                    if self.on_message:
                        with contextlib.suppress(Exception):
                            result = self.on_message(topic, payload)
                            if asyncio.iscoroutine(result):
                                await result
                elif ptype in (8, 9, 13):  # SUBACK(8/9)/PINGRESP
                    continue  # SUBACK/SUBACK 0x90/PINGRESP
                elif ptype == 14:  # DISCONNECT from broker
                    break
        except (asyncio.IncompleteReadError, ConnectionError, OSError):
            pass
        except asyncio.CancelledError:
            pass
        finally:
            if self.on_disconnected and not self._closing:
                with contextlib.suppress(Exception):
                    result = self.on_disconnected()
                    if asyncio.iscoroutine(result):
                        await result

    async def disconnect(self) -> None:
        self._closing = True
        if self._reader_task:
            self._reader_task.cancel()
            with contextlib.suppress(asyncio.CancelledError, Exception):
                await self._reader_task
        if self._writer:
            with contextlib.suppress(Exception):
                self._writer.write(bytes([0xE0, 0x00]))  # DISCONNECT
                await self._writer.drain()
                self._writer.close()
                await asyncio.wait_for(self._writer.wait_closed(), timeout=3)
        self._writer = None
        self._reader = None

    async def abort(self) -> None:
        """直接断 TCP（不发 DISCONNECT 包）—— Broker 由此触发 Will（NDEATH）。"""
        self._closing = True
        if self._reader_task:
            self._reader_task.cancel()
            with contextlib.suppress(asyncio.CancelledError, Exception):
                await self._reader_task
        if self._writer:
            with contextlib.suppress(Exception):
                self._writer.close()
                await asyncio.wait_for(self._writer.wait_closed(), timeout=3)
        self._writer = None
        self._reader = None


class SparkplugDeviceBehavior(StandardDeviceBehavior):
    """Sparkplug EoN 设备行为 — 点位即指标（alias 按点位顺序稳定分配）。"""


class SparkplugServer(ProtocolServer):
    """MQTT Sparkplug B EoN 节点（拨出连接外部 Broker，发布 protobuf 指标）。"""

    protocol_name = "sparkplug"
    protocol_display_name = "Sparkplug B"
    protocol_description = "MQTT Sparkplug B (Eclipse Tahu) - EoN 边缘节点仿真，NBIRTH/NDATA/NDEATH/DCMD protobuf 载荷，Ignition/SCADA 直接接入"
    protocol_version = "1.0"

    def __init__(self):
        super().__init__()
        self._behaviors: dict[str, SparkplugDeviceBehavior] = {}
        self._device_configs: dict[str, DeviceConfig] = {}
        self._edge_ids: dict[str, str] = {}
        self._publish_intervals: dict[str, float] = {}
        self._broker_host = "127.0.0.1"
        self._broker_port = 1883
        self._username = ""
        self._password = ""
        self._group_id = "protoforge"
        self._running = False
        self._device_tasks: dict[str, asyncio.Task] = {}
        self._clients: dict[str, _MqttMiniClient] = {}
        self._bd_seq: dict[str, int] = {}
        self._online: dict[str, bool] = {}
        self._aliases: dict[str, dict[str, int]] = {}  # device_id -> point -> alias
        self._alias_metrics: dict[str, dict[int, str]] = {}  # device_id -> alias -> point

    # ------------------------------------------------------------------
    # lifecycle
    # ------------------------------------------------------------------
    async def start(self, config: dict[str, Any]) -> None:
        self._status = ProtocolStatus.STARTING
        self._apply_connection_limit(config)
        self._broker_host = str(config.get("broker_host", "127.0.0.1")).strip()
        if not self._broker_host:
            raise ValueError("broker_host is required: 填写要连接的 MQTT Broker 地址（如 192.168.1.100 或 EMQX 服务器 IP）")
        self._broker_port = int(config.get("broker_port", 1883))
        if not 1 <= self._broker_port <= 65535:
            raise ValueError(f"broker_port {self._broker_port} out of range 1-65535")
        self._username = str(config.get("username", ""))
        self._password = str(config.get("password", ""))
        self._group_id = str(config.get("group_id", "protoforge")).strip() or "protoforge"
        self._running = True
        self._status = ProtocolStatus.RUNNING
        logger.info("Sparkplug B server started: broker=%s:%d group=%s",
                    self._broker_host, self._broker_port, self._group_id)
        self._log_debug("system", "server_start",
                        f"Sparkplug B EoN started (broker={self._broker_host}:{self._broker_port}, group={self._group_id})",
                        detail={"broker": f"{self._broker_host}:{self._broker_port}", "group_id": self._group_id})

    async def stop(self) -> None:
        try:
            self._running = False
            for task in self._device_tasks.values():
                task.cancel()
            for task in self._device_tasks.values():
                with contextlib.suppress(asyncio.CancelledError, Exception):
                    await task
            self._device_tasks.clear()
            for client in self._clients.values():
                with contextlib.suppress(Exception):
                    await client.disconnect()
            self._clients.clear()
            self._online.clear()
        except Exception as e:
            logger.warning("Sparkplug server stop error: %s", e)
        finally:
            self._status = ProtocolStatus.STOPPED
            logger.info("Sparkplug B server stopped")
            self._log_debug("system", "server_stop", "Sparkplug B server stopped")

    # ------------------------------------------------------------------
    # topic helpers
    # ------------------------------------------------------------------
    def _topics(self, edge: str) -> dict[str, str]:
        return {
            "nbirth": f"{SPB_VERSION_PREFIX}/{self._group_id}/NBIRTH/{edge}",
            "ndata": f"{SPB_VERSION_PREFIX}/{self._group_id}/NDATA/{edge}",
            "ndeath": f"{SPB_VERSION_PREFIX}/{self._group_id}/NDEATH/{edge}",
            "ncmd": f"{SPB_VERSION_PREFIX}/{self._group_id}/NCMD/{edge}",
            "dcmd": f"{SPB_VERSION_PREFIX}/{self._group_id}/DCMD/{edge}",
        }

    # ------------------------------------------------------------------
    # per-device publish loop
    # ------------------------------------------------------------------
    async def _device_loop(self, device_id: str) -> None:
        behavior = self._behaviors[device_id]
        edge = self._edge_ids[device_id]
        interval = self._publish_intervals[device_id]
        topics = self._topics(edge)
        next_publish = 0.0
        while self._running:
            await asyncio.sleep(0.5)
            state = self.get_device_state_string(device_id)
            should_online = state in ("run", "starting", "program", "maintenance")
            try:
                if should_online and not self._online.get(device_id):
                    await self._connect_and_birth(device_id, edge, topics)
                    next_publish = time.monotonic() + interval
                elif not should_online and self._online.get(device_id):
                    await self._graceful_death(device_id, topics)
                    next_publish = 0.0
                if self._online.get(device_id) and time.monotonic() >= next_publish:
                    metrics = self._collect_metrics(device_id)
                    seq = self._next_seq(device_id)
                    await self._clients[device_id].publish(topics["ndata"],
                                                           encode_payload(metrics, seq=seq))
                    self._log_debug("send", "ndata",
                                    f"Sparkplug NDATA -> {topics['ndata']} (seq={seq}, {len(metrics)} metrics)",
                                    device_id=device_id, detail={"edge": edge, "seq": seq})
                    next_publish = time.monotonic() + interval
            except asyncio.CancelledError:
                raise
            except Exception as e:
                # 连接断开：Will 已由 Broker 代发；置离线后由下轮重连（指数退避）
                self._online[device_id] = False
                self.record_protocol_error(ProtocolErrorCategory.NETWORK, f"sparkplug publish error: {e}")
                self._log_debug("system", "sparkplug_reconnect",
                                f"Sparkplug connection error ({device_id}/{edge}): {e} — retrying in 5s",
                                device_id=device_id)
                next_publish = 0.0
                await asyncio.sleep(5)

    def _next_seq(self, device_id: str) -> int:
        # seq 存于 bd_seq 高位之外单独计数：用 _bd_seq 命名空间会造成混淆，独立自增
        seq = getattr(self, "_seq_counters", None)
        if seq is None:
            seq = self._seq_counters = {}
        seq[device_id] = (seq.get(device_id, -1) + 1) % 256
        return seq[device_id]

    async def _connect_and_birth(self, device_id: str, edge: str, topics: dict[str, str]) -> None:
        self._bd_seq[device_id] = (self._bd_seq.get(device_id, 0) + 1) % 256
        bd_seq = self._bd_seq[device_id]
        ts = int(time.time() * 1000)
        old = self._clients.get(device_id)
        if old:
            with contextlib.suppress(Exception):
                await old.disconnect()
        client = _MqttMiniClient(
            self._broker_host, self._broker_port,
            f"protoforge-{device_id}",
            username=self._username, password=self._password,
            will_topic=topics["ndeath"],
            will_payload=encode_payload([encode_bdseq_metric(bd_seq, ts)]),
            on_message=lambda topic, payload, d=device_id: self._on_cmd(d, topic, payload),
        )
        await client.connect()
        self._clients[device_id] = client
        # NBIRTH seq=0；后续 NDATA 从 1 递增（Sparkplug B 序列号契约）
        self._seq_counters = getattr(self, "_seq_counters", {})
        self._seq_counters[device_id] = 0
        birth_metrics = [encode_bdseq_metric(bd_seq, ts)] + self._collect_metrics(device_id)
        await client.publish(topics["nbirth"], encode_payload(birth_metrics, seq=0, ts_ms=ts))
        with contextlib.suppress(Exception):
            await client.subscribe(topics["ncmd"])
            await client.subscribe(topics["dcmd"])
        self._online[device_id] = True
        self._log_debug("send", "nbirth",
                        f"Sparkplug NBIRTH -> {topics['nbirth']} (bdSeq={bd_seq}, {len(birth_metrics) - 1} metrics)",
                        device_id=device_id, detail={"edge": edge, "bdSeq": bd_seq})

    async def _graceful_death(self, device_id: str, topics: dict[str, str]) -> None:
        """设备停止 = 真实离线语义（v1.18）：主动断开触发 Broker Will 代发 NDEATH。"""
        client = self._clients.get(device_id)
        if client:
            with contextlib.suppress(Exception):
                # 必须走 abort（裸断 TCP）：DISCONNECT 包是优雅下线，Broker 不会触发 Will
                await client.abort()
        self._clients.pop(device_id, None)
        self._online[device_id] = False
        self._log_debug("send", "ndeath",
                        f"Sparkplug device stopped — NDEATH via MQTT Will ({topics['ndeath']})",
                        device_id=device_id)

    def _collect_metrics(self, device_id: str) -> list[bytes]:
        behavior = self._behaviors[device_id]
        ts = int(time.time() * 1000)
        cfg = self._device_configs[device_id]
        aliases = self._aliases.setdefault(device_id, {})
        metrics = []
        for idx, p in enumerate(cfg.points):
            aliases.setdefault(p.name, idx + 1)
            mtype = _DT_TO_METRIC_TYPE.get(p.data_type.value, MT_STRING)
            value = behavior.get_value(p.name)
            metrics.append(_encode_metric(aliases[p.name], p.name, mtype, value, ts))
        return metrics

    # ------------------------------------------------------------------
    # command handling (NCMD rebirth / DCMD writes)
    # ------------------------------------------------------------------
    def _on_cmd(self, device_id: str, topic: str, payload: bytes) -> None:
        if not topic.startswith(f"{SPB_VERSION_PREFIX}/{self._group_id}/"):
            return
        parts = topic.split("/")
        if len(parts) < 4:
            return
        msg_type = parts[2]
        metrics = decode_metrics(payload)
        if msg_type == "NCMD":
            for m in metrics:
                if m.get("name") == "rebirth" and m.get("value"):
                    asyncio.get_running_loop().create_task(self._do_rebirth(device_id))
        elif msg_type == "DCMD":
            behavior = self._behaviors.get(device_id)
            if not behavior:
                return
            alias_map = self._alias_metrics.setdefault(
                device_id, {v: k for k, v in self._aliases.get(device_id, {}).items()})
            for m in metrics:
                name = m.get("name") or alias_map.get(m.get("alias", -1))
                if not name or m.get("value") is None:
                    continue
                value = m["value"]
                behavior.on_write(name, value)
                asyncio.get_running_loop().create_task(self._fire_write(device_id, name, value))
                self._log_debug("recv", "dcmd",
                                f"Sparkplug DCMD write {name}={value}",
                                device_id=device_id, detail={"metric": name, "value": value})

    async def _fire_write(self, device_id: str, point_name: str, value: Any) -> None:
        if not self._on_write:
            return
        try:
            await self._on_write(device_id, point_name, value)
        except Exception as e:
            logger.debug("Sparkplug DCMD write callback error for %s.%s: %s", device_id, point_name, e)

    async def _do_rebirth(self, device_id: str) -> None:
        edge = self._edge_ids.get(device_id)
        if not edge:
            return
        try:
            await self._connect_and_birth(device_id, edge, self._topics(edge))
            self._log_debug("recv", "rebirth",
                            f"Sparkplug rebirth command — NBIRTH republished (device {device_id})",
                            device_id=device_id)
        except Exception as e:
            logger.warning("Sparkplug rebirth failed for %s: %s", device_id, e)

    # ------------------------------------------------------------------
    # device registry / engine API
    # ------------------------------------------------------------------
    async def create_device(self, device_config: DeviceConfig) -> str:
        self._device_configs[device_config.id] = device_config
        self._behaviors[device_config.id] = SparkplugDeviceBehavior(device_config.points)
        # 设备级 edge_node_id 由协议配置透传（engine 组装 protocol_config 时合并）
        dev_cfg = getattr(device_config, "protocol_config", None) or {}
        edge = str(dev_cfg.get("edge_node_id", "")).strip() or device_config.id
        self._edge_ids[device_config.id] = edge
        try:
            interval = float(dev_cfg.get("publish_interval", 5))
        except (TypeError, ValueError):
            interval = 5.0
        self._publish_intervals[device_config.id] = max(0.5, min(interval, 3600))
        self._aliases[device_config.id] = {p.name: i + 1 for i, p in enumerate(device_config.points)}
        self._alias_metrics[device_config.id] = {v: k for k, v in self._aliases[device_config.id].items()}
        self._update_default_device(device_config.id)
        if self._running:
            self._device_tasks[device_config.id] = asyncio.create_task(self._device_loop(device_config.id))
        self._log_debug("system", "device_create",
                        f"Sparkplug EoN device created: {device_config.name} (edge={edge}, "
                        f"{len(device_config.points)} metrics, publish every {self._publish_intervals[device_config.id]}s)",
                        device_id=device_config.id)
        logger.info("Sparkplug device created: %s (edge=%s)", device_config.id, edge)
        return device_config.id

    async def remove_device(self, device_id: str) -> None:
        task = self._device_tasks.pop(device_id, None)
        if task:
            task.cancel()
            with contextlib.suppress(asyncio.CancelledError, Exception):
                await task
        client = self._clients.pop(device_id, None)
        if client:
            with contextlib.suppress(Exception):
                await client.disconnect()
        self._behaviors.pop(device_id, None)
        self._device_configs.pop(device_id, None)
        self._edge_ids.pop(device_id, None)
        self._publish_intervals.pop(device_id, None)
        self._aliases.pop(device_id, None)
        self._alias_metrics.pop(device_id, None)
        self._online.pop(device_id, None)
        self._bd_seq.pop(device_id, None)
        self._clear_default_device(device_id)
        self._log_debug("system", "device_remove", f"Sparkplug device removed: {device_id}", device_id=device_id)

    def _ensure_loop(self, device_id: str) -> None:
        if self._running and device_id not in self._device_tasks:
            self._device_tasks[device_id] = asyncio.create_task(self._device_loop(device_id))

    async def read_points(self, device_id: str) -> list[PointValue]:
        behavior = self._behaviors.get(device_id)
        if not behavior:
            return []
        results = []
        for point_name in behavior._values:
            val = behavior.get_value(point_name)
            results.append(PointValue(name=point_name, value=val,
                                      timestamp=time.time(), quality="good", simulated=True))
        return results

    async def write_point(self, device_id: str, point_name: str, value: Any) -> bool:
        behavior = self._behaviors.get(device_id)
        if not behavior:
            return False
        behavior.on_write(point_name, value)
        self._log_debug("recv", "point_write", f"Sparkplug write {point_name}={value}", device_id=device_id)
        return True

    async def sync_point_value(self, device_id: str, point_name: str, value: Any) -> None:
        behavior = self._behaviors.get(device_id)
        if behavior:
            behavior.set_value(point_name, value)

    def get_config_schema(self) -> dict[str, Any]:
        return {
            "type": "object",
            "properties": {
                "broker_host": {"type": "string", "default": "127.0.0.1",
                                "description": "MQTT broker address to connect (EMQX/Mosquitto/built-in broker)"},
                "broker_port": {"type": "integer", "default": 1883,
                                "description": "MQTT broker port (1883)"},
                "username": {"type": "string", "default": "",
                             "description": "MQTT username (optional)"},
                "password": {"type": "string", "default": "",
                             "description": "MQTT password (optional)"},
                "group_id": {"type": "string", "default": "protoforge",
                             "description": "Sparkplug group id (topic: spBv1.0/{group}/.../edge)"},
            },
        }
