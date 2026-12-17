"""Atlas Copco Open Protocol (MIDS) protocol server implementation.

Open Protocol R2.8.0 over TCP（拧紧控制器侧服务端，控制器默认端口 4545），
供 node-open-protocol / ToolsTalk / MES 集成客户端零硬件联调。

帧结构：20 字节 ASCII 头 + 载荷 + NUL 结束符（线上长度 = length + 1）。
  length(4, 含头不含 NUL) MID(4) revision(3, 空格=1) noAckFlag(1, 空格=需应答)
  stationID(2) spindleID(2) sequenceNumber(2) messageParts(1) messageNumber(1)

Implemented MIDs:
  会话：0001 comm start -> 0002 / 0003 comm stop -> 0004 / 9999 keepalive 原样回
  订阅：0060 last tightening 订阅 -> 0005 接受 / 0061 推送 -> 0062 应答 / 0063 退订 -> 0005
  请求：0010 -> 0011 PsetID 列表 / 0030 -> 0031 JobID 列表
        0064 -> 0065 旧拧紧结果（回 0 条）/ 0080 -> 0081 控制器日期时间
  命令：0018 选择程序（在列表内 -> 0005 接受，否则 0004 命令错误）
        0038 选择 Job（同上）/ 0050 VIN 下载（存入设备 -> 0005 接受）
  未知 / 未实现 MID -> 0005 协议错误（载荷 = 4 位出错 MID），帧级损坏先 0005 后断开

拧紧仿真：auto_tighten_seconds > 0 周期自动拧紧，或写 tightening_trigger 点位
单次触发；每次拧紧按配置目标值加抖动生成转矩/角度（nok_rate 概率造 NOK），
更新 torque / angle / tightening_status / batch_counter / tightening_id 等点位，
并向所有已订阅会话推送 MID 0061（23 字段定长 ASCII，转矩/角度按 x100 定点整数）。
"""

from __future__ import annotations

import asyncio
import contextlib
import logging
import random
import time
from typing import Any

from protoforge.models.device import DeviceConfig, PointValue
from protoforge.protocols.behavior import (
    ProtocolErrorCategory,
    ProtocolServer,
    ProtocolStatus,
    StandardDeviceBehavior,
)
from protoforge.protocols.base import shutdown_server_task

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
#  frame codec
# ---------------------------------------------------------------------------

HEADER_SIZE = 20
MAX_FRAME_LEN = 9999
READ_TIMEOUT = 120.0
NUL = bytes([0])

# MID 0002 comm start ack（rev 1）定长字段
ACK_SUPPLIER_CODE = "PFT"
ACK_OPEN_PROTOCOL_VERSION = "OpenProtocol R2.8.0"
ACK_CONTROLLER_SOFTWARE = "ProtoForge v1.19.0"
ACK_TOOL_SOFTWARE = "ToolSim 1.0.0"
ACK_RBU_TYPE = "ProtoForge Simulator"


class FrameError(ValueError):
    """帧头/帧长非法（协议层损坏）。"""


def build_frame(mid: int, revision: int = 1, payload: bytes = b"",
                no_ack: bool = False, station: int = 1, spindle: int = 1) -> bytes:
    """构造一帧：20 字节 ASCII 头 + 载荷 + NUL。length 含头不含 NUL。"""
    length = HEADER_SIZE + len(payload)
    header = (
        f"{length:04d}{mid:04d}{int(revision):03d}"
        + ("1" if no_ack else " ")
        + f"{int(station) % 100:02d}{int(spindle) % 100:02d}"
        + "    "  # sequenceNumber(2) + messageParts(1) + messageNumber(1)
    )
    return header.encode("ascii") + payload + NUL


def parse_frame(data: bytes) -> tuple[int, int, bool, int, int, bytes]:
    """解析一帧，返回 (mid, revision, no_ack, station, spindle, payload)。

    头非法（长度不足/length 越界）抛 FrameError；载荷不校验字段内容。
    """
    if len(data) < HEADER_SIZE:
        raise FrameError(f"frame shorter than header ({len(data)} bytes)")
    try:
        length = int(data[0:4])
        mid = int(data[4:8])
    except ValueError as e:
        raise FrameError(f"non-numeric header fields: {e}") from None
    if not HEADER_SIZE <= length <= MAX_FRAME_LEN:
        raise FrameError(f"length out of range: {length}")
    rev_txt = data[8:11].decode("ascii", "replace").strip()
    revision = int(rev_txt) if rev_txt.isdigit() else 1
    no_ack = data[11:12] != b" "
    station = _safe_int(data[12:14], 1)
    spindle = _safe_int(data[14:16], 1)
    payload = data[HEADER_SIZE:length]
    return mid, revision, no_ack, station, spindle, payload


def _safe_int(raw: bytes, default: int) -> int:
    txt = raw.decode("ascii", "replace").strip()
    return int(txt) if txt.isdigit() else default


def _pad(value: Any, width: int) -> bytes:
    text = "" if value is None else str(value)
    return text.encode("ascii", "replace")[:width].ljust(width, b" ")


def _num(value: Any, width: int) -> bytes:
    """非负整数定宽 ASCII，溢出/非法截断归零。"""
    try:
        n = int(round(float(value)))
    except (TypeError, ValueError):
        n = 0
    if n < 0:
        n = 0
    return str(n).zfill(width)[-width:].encode("ascii")


def _fixed(value: Any, width: int) -> bytes:
    """物理量 x100 定点整数（Open Protocol 转矩/角度惯例）。"""
    try:
        n = int(round(float(value) * 100))
    except (TypeError, ValueError):
        n = 0
    if n < 0:
        n = 0
    return str(n).zfill(width)[-width:].encode("ascii")


def _to_float(value: Any, default: float) -> float:
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


def build_mid_0002(cell_id: Any, channel_id: Any, controller_name: str,
                   controller_serial: str = "PF00000001") -> bytes:
    """MID 0002 comm start ack，rev 1 定长 125 字节。"""
    return (
        _num(cell_id, 4)
        + _num(channel_id, 2)
        + _pad(controller_name, 25)
        + _pad(ACK_SUPPLIER_CODE, 3)
        + _pad(ACK_OPEN_PROTOCOL_VERSION, 19)
        + _pad(ACK_CONTROLLER_SOFTWARE, 19)
        + _pad(ACK_TOOL_SOFTWARE, 19)
        + _pad(ACK_RBU_TYPE, 24)
        + _pad(controller_serial, 10)
    )


def build_mid_0061(result: dict[str, Any]) -> bytes:
    """MID 0061 last tightening result，rev 1 定长 211 字节（23 个键值字段）。"""
    return b"".join([
        b"01" + _num(result.get("cell_id", 1), 4),
        b"02" + _num(result.get("channel_id", 1), 2),
        b"03" + _pad(result.get("controller_name", ""), 25),
        b"04" + _pad(result.get("vin", ""), 25),
        b"05" + _num(result.get("job_id", 0), 2),
        b"06" + _num(result.get("pset_id", 1), 3),
        b"07" + _num(result.get("batch_size", 0), 4),
        b"08" + _num(result.get("batch_counter", 0), 4),
        b"09" + _num(result.get("tightening_status", 1), 1),
        b"10" + _num(result.get("torque_status", 1), 1),
        b"11" + _num(result.get("angle_status", 1), 1),
        b"12" + _fixed(result.get("torque_min", 0), 6),
        b"13" + _fixed(result.get("torque_max", 0), 6),
        b"14" + _fixed(result.get("torque_final_target", 0), 6),
        b"15" + _fixed(result.get("torque", 0), 6),
        b"16" + _num(result.get("angle_min", 0), 5),
        b"17" + _num(result.get("angle_max", 0), 5),
        b"18" + _num(result.get("angle_final_target", 0), 5),
        b"19" + _num(result.get("angle", 0), 5),
        b"20" + _pad(result.get("time_stamp", ""), 19),
        b"21" + _pad(result.get("last_change", ""), 19),
        b"22" + _num(result.get("batch_status", 0), 1),
        b"23" + _num(result.get("tightening_id", 0), 10),
    ])


# MID 常量
MID_COMM_START = 1
MID_COMM_START_ACK = 2
MID_COMM_STOP = 3
MID_COMM_STOP_ACK = 4
MID_CMD_ERROR = 4
MID_PROTOCOL_ERROR = 5
MID_PROTOCOL_ERROR_ACK = 6
MID_PSET_ID_UPLOAD = 10
MID_PSET_ID_REPLY = 11
MID_SELECT_PSET = 18
MID_JOB_ID_UPLOAD = 30
MID_JOB_ID_REPLY = 31
MID_SELECT_JOB = 38
MID_VIN_DOWNLOAD = 50
MID_SUB_LAST_TIGHTENING = 60
MID_LAST_TIGHTENING = 61
MID_LAST_TIGHTENING_ACK = 62
MID_UNSUB_LAST_TIGHTENING = 63
MID_OLD_RESULT_REQ = 64
MID_OLD_RESULT_REPLY = 65
MID_READ_TIME = 80
MID_TIME_REPLY = 81
MID_KEEPALIVE = 9999

# 0018 / 0038 接受时回 MID 0005，载荷 = 被接受的 MID（协议惯例）
Accepted = MID_PROTOCOL_ERROR


class AtlasOpenBehavior(StandardDeviceBehavior):
    """Atlas Copco 设备行为 — 点位即控制器数据（torque/angle/批次/VIN...）。"""


class _Session:
    """单条客户端连接的会话状态。"""

    def __init__(self, writer: asyncio.StreamWriter):
        self.writer = writer
        self.subscribed_last = False
        self.device_id: str | None = None
        self.station = 1
        self.spindle = 1


class AtlasOpenServer(ProtocolServer):
    """Atlas Copco Open Protocol server（拧紧控制器仿真，TCP 4545）。"""

    protocol_name = "atlas_open"
    protocol_display_name = "Atlas Copco Open Protocol"
    protocol_description = (
        "Atlas Copco Open Protocol (MIDS) - Atlas Copco 拧紧控制器开放协议，"
        "TCP 4545，支持 comm start/keepalive、last tightening 结果订阅推送（MID 0061）、"
        "Pset/Job 列表与选择、VIN 下载、拧紧结果仿真，供 node-open-protocol/ToolsTalk/MES 客户端联调"
    )
    protocol_version = "1.0"

    def __init__(self):
        super().__init__()
        self._behaviors: dict[str, AtlasOpenBehavior] = {}
        self._device_configs: dict[str, DeviceConfig] = {}
        self._host = "0.0.0.0"
        self._port = 4545
        self._server_task: asyncio.Task | None = None
        self._server_running = False
        self._sessions: list[_Session] = []
        self._auto_tasks: dict[str, asyncio.Task] = {}
        self._device_state: dict[str, dict[str, Any]] = {}

    # ------------------------------------------------------------------
    # lifecycle
    # ------------------------------------------------------------------
    async def start(self, config: dict[str, Any]) -> None:
        self._status = ProtocolStatus.STARTING
        self._apply_connection_limit(config)
        self._host = config.get("host", "0.0.0.0")
        self._port = int(config.get("port", 4545))
        self._validate_port(self._port)
        self._server_running = True
        self._server_task = asyncio.create_task(self._serve())
        for device_id in list(self._device_configs):
            self._ensure_auto_task(device_id)
        self._status = ProtocolStatus.RUNNING
        logger.info("Atlas Copco Open Protocol server started on %s:%d", self._host, self._port)
        self._log_debug("system", "server_start",
                        f"Atlas Copco Open Protocol server started {self._host}:{self._port}",
                        detail={"host": self._host, "port": self._port})

    async def stop(self) -> None:
        try:
            self._server_running = False
            if self._server_task:
                self._server_task.cancel()
                await shutdown_server_task(self._server_task)
            for task in self._auto_tasks.values():
                task.cancel()
            self._auto_tasks.clear()
            for session in list(self._sessions):
                with contextlib.suppress(Exception):
                    session.writer.close()
            self._sessions.clear()
        except Exception as e:
            logger.warning("Atlas Copco Open Protocol server stop error: %s", e)
        finally:
            self._status = ProtocolStatus.STOPPED
            logger.info("Atlas Copco Open Protocol server stopped")
            self._log_debug("system", "server_stop", "Atlas Copco Open Protocol server stopped")

    async def _serve(self) -> None:
        try:
            server = await asyncio.start_server(self._handle_connection, self._host, self._port)
            async with server:
                await server.serve_forever()
        except asyncio.CancelledError:
            pass
        except Exception as e:
            logger.exception("Atlas Copco Open Protocol server error: %s", e)
            self._status = ProtocolStatus.ERROR

    # ------------------------------------------------------------------
    # connection handling
    # ------------------------------------------------------------------
    async def _handle_connection(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        if not self._connection_gate(writer):
            return
        self.on_client_connect()
        peer = writer.get_extra_info("peername", default=("?", "?"))
        session = _Session(writer)
        self._sessions.append(session)
        self._log_debug("recv", "connection",
                        f"Open Protocol client connected: {peer[0]}:{peer[1]}")
        try:
            while self._server_running:
                head = await asyncio.wait_for(reader.readexactly(4), timeout=READ_TIMEOUT)
                try:
                    length = int(head)
                except ValueError as e:
                    raise FrameError(f"non-numeric length field: {e}") from None
                if not HEADER_SIZE <= length <= MAX_FRAME_LEN:
                    raise FrameError(f"length out of range: {length}")
                rest = await asyncio.wait_for(reader.readexactly(length + 1 - 4), timeout=30)
                if rest[-1:] != NUL:
                    raise FrameError("frame not NUL terminated")
                mid, revision, no_ack, station, spindle, payload = parse_frame(head + rest[:-1])
                session.station, session.spindle = station, spindle
                if not self.should_drop_frame():
                    await self._dispatch(session, mid, revision, no_ack, station, spindle, payload)
        except FrameError as e:
            self.record_protocol_error(ProtocolErrorCategory.FRAME_PARSE,
                                       f"Open Protocol frame error: {e}")
            with contextlib.suppress(Exception):
                self._send(session, MID_PROTOCOL_ERROR, payload=b"0000")
            self._log_debug("recv", "frame_error", f"Open Protocol malformed frame: {e}")
        except asyncio.IncompleteReadError:
            pass
        except asyncio.TimeoutError:
            self._log_debug("recv", "timeout", "Open Protocol connection read timeout")
        except Exception:
            logger.exception("Open Protocol connection handler error from %s", peer)
            self.record_protocol_error(ProtocolErrorCategory.NETWORK, "connection handler error")
        finally:
            with contextlib.suppress(Exception):
                self._sessions.remove(session)
            with contextlib.suppress(Exception):
                writer.close()
            self.on_client_disconnect()
            self._log_debug("send", "disconnected",
                            f"Open Protocol client disconnected: {peer[0]}:{peer[1]}")

    def _send(self, session: _Session, mid: int, payload: bytes = b"",
              revision: int = 1, no_ack: bool = False) -> None:
        session.writer.write(build_frame(mid, revision=revision, payload=payload,
                                         no_ack=no_ack, station=session.station,
                                         spindle=session.spindle))

    # ------------------------------------------------------------------
    # MID dispatch
    # ------------------------------------------------------------------
    async def _dispatch(self, session: _Session, mid: int, revision: int, no_ack: bool,
                        station: int, spindle: int, payload: bytes) -> None:
        device_id = session.device_id or self._default_device_id
        if device_id and device_id in self._behaviors and device_id in self._device_configs:
            session.device_id = device_id
        else:
            device_id = session.device_id

        if mid == MID_COMM_START:
            device_id = session.device_id or self._default_device_id
            pc = self._device_protocol_cfg(device_id)
            name = str(pc.get("controller_name", "ProtoForge Tightening Controller"))
            ack = build_mid_0002(pc.get("cell_id", 1), pc.get("channel_id", 1), name,
                                 controller_serial=str(pc.get("controller_serial", "PF00000001"))[:10])
            self._send(session, MID_COMM_START_ACK, payload=ack, revision=1)
            self._log_debug("send", "mid_0002",
                            f"Communication start acknowledged ({len(ack)} bytes payload)")
            return

        if mid == MID_COMM_STOP:
            self._send(session, MID_COMM_STOP_ACK, revision=revision)
            self._log_debug("send", "mid_0004", "Communication stop acknowledged")
            return

        if mid == MID_KEEPALIVE:
            self._send(session, MID_KEEPALIVE, payload=payload, revision=revision, no_ack=True)
            self._log_debug("send", "mid_9999", "Keepalive echoed")
            return

        if mid == MID_SUB_LAST_TIGHTENING:
            session.subscribed_last = True
            self._send(session, Accepted, payload=b"0060", revision=revision)
            self._log_debug("send", "mid_0005",
                            "Client subscribed to last tightening result (MID 0060 accepted)")
            return

        if mid == MID_UNSUB_LAST_TIGHTENING:
            session.subscribed_last = False
            self._send(session, Accepted, payload=b"0063", revision=revision)
            self._log_debug("send", "mid_0005", "Client unsubscribed from last tightening (MID 0063)")
            return

        if mid == MID_LAST_TIGHTENING_ACK:
            self._log_debug("recv", "mid_0062", "Client acknowledged MID 0061 result push")
            return

        if mid in (MID_PROTOCOL_ERROR, MID_PROTOCOL_ERROR_ACK):
            self._log_debug("recv", f"mid_{mid:04d}",
                            f"Client protocol-error ack: accepted MID {payload.decode('ascii', 'replace').strip()}")
            return

        if mid == MID_PSET_ID_UPLOAD:
            self._send(session, MID_PSET_ID_REPLY,
                       payload=self._build_pset_list(device_id), revision=revision)
            self._log_debug("send", "mid_0011", "PsetID list sent")
            return

        if mid == MID_JOB_ID_UPLOAD:
            self._send(session, MID_JOB_ID_REPLY,
                       payload=self._build_job_list(device_id), revision=revision)
            self._log_debug("send", "mid_0031", "JobID list sent")
            return

        if mid == MID_SELECT_PSET:
            pset_txt = payload.decode("ascii", "replace").strip()
            pset_id = int(pset_txt) if pset_txt.isdigit() else -1
            if pset_id in self._pset_ids(device_id):
                state = self._device_state.setdefault(device_id or "", {})
                state["pset_id"] = pset_id
                behavior = self._behaviors.get(device_id or "")
                if behavior and "pset_id" in behavior._values:
                    behavior.set_value("pset_id", pset_id)
                self._send(session, Accepted, payload=b"0018", revision=revision)
                self._log_debug("send", "mid_0005", f"Parameter set {pset_id} selected")
            else:
                self._send(session, MID_CMD_ERROR, revision=revision)
                self._log_debug("send", "mid_0004",
                                f"Parameter set select rejected: {pset_txt} not in list")
            return

        if mid == MID_SELECT_JOB:
            job_txt = payload.decode("ascii", "replace").strip()
            job_id = int(job_txt) if job_txt.isdigit() else -1
            job_ids = self._job_ids(device_id)
            if job_ids and job_id in job_ids:
                state = self._device_state.setdefault(device_id or "", {})
                state["job_id"] = job_id
                behavior = self._behaviors.get(device_id or "")
                if behavior and "job_id" in behavior._values:
                    behavior.set_value("job_id", job_id)
                self._send(session, Accepted, payload=b"0038", revision=revision)
                self._log_debug("send", "mid_0005", f"Job {job_id} selected")
            else:
                self._send(session, MID_CMD_ERROR, revision=revision)
                self._log_debug("send", "mid_0004", f"Job select rejected: {job_txt} not in list")
            return

        if mid == MID_VIN_DOWNLOAD:
            vin = payload.decode("ascii", "replace").strip().strip("\x00").strip()
            state = self._device_state.setdefault(device_id or "", {})
            state["vin"] = vin[:25]
            behavior = self._behaviors.get(device_id or "")
            if behavior and "vin" in behavior._values:
                behavior.set_value("vin", state["vin"])
            self._send(session, Accepted, payload=b"0050", revision=revision)
            self._log_debug("send", "mid_0005", f"VIN downloaded: {state['vin']}")
            return

        if mid == MID_OLD_RESULT_REQ:
            self._send(session, MID_OLD_RESULT_REPLY, payload=b"0", revision=revision)
            self._log_debug("send", "mid_0065", "Old tightening results: 0 available")
            return

        if mid == MID_READ_TIME:
            now = time.localtime()
            stamp = time.strftime("%y%m%d%H%M%S", now).encode("ascii")
            self._send(session, MID_TIME_REPLY, payload=stamp, revision=revision)
            self._log_debug("send", "mid_0081", "Controller date/time sent")
            return

        # 未知 / 未实现 MID：协议错误 + 出错 MID
        self.record_protocol_error(ProtocolErrorCategory.FRAME_PARSE,
                                   f"unhandled Open Protocol MID {mid:04d}")
        self._send(session, MID_PROTOCOL_ERROR, payload=f"{mid:04d}".encode("ascii"),
                   revision=revision)
        self._log_debug("send", "mid_0005", f"Protocol error reply for MID {mid:04d}")

    # ------------------------------------------------------------------
    # config helpers
    # ------------------------------------------------------------------
    def _device_protocol_cfg(self, device_id: str | None) -> dict[str, Any]:
        cfg = self._device_configs.get(device_id or "")
        pc = dict(cfg.protocol_config) if cfg and cfg.protocol_config else {}
        return pc

    def _pset_ids(self, device_id: str | None) -> list[int]:
        raw = str(self._device_protocol_cfg(device_id).get("pset_list", "1,2,3") or "1,2,3")
        ids = []
        for part in raw.replace(";", ",").split(","):
            part = part.strip()
            if part.isdigit():
                ids.append(int(part))
        return ids or [1]

    def _job_ids(self, device_id: str | None) -> list[int]:
        raw = str(self._device_protocol_cfg(device_id).get("job_list", "1") or "")
        ids = []
        for part in raw.replace(";", ",").split(","):
            part = part.strip()
            if part.isdigit():
                ids.append(int(part))
        return ids

    def _build_pset_list(self, device_id: str | None) -> bytes:
        ids = self._pset_ids(device_id)[:999]
        payload = str(len(ids)).zfill(3).encode("ascii")
        for pid in ids:
            payload += str(pid).zfill(3).encode("ascii")
        return payload

    def _build_job_list(self, device_id: str | None) -> bytes:
        ids = self._job_ids(device_id)[:99]
        payload = str(len(ids)).zfill(2).encode("ascii")
        for jid in ids:
            payload += str(jid).zfill(2).encode("ascii")
        return payload

    # ------------------------------------------------------------------
    # tightening simulation
    # ------------------------------------------------------------------
    def _ensure_auto_task(self, device_id: str) -> None:
        old = self._auto_tasks.pop(device_id, None)
        if old:
            old.cancel()
        seconds = _to_float(self._device_protocol_cfg(device_id).get("auto_tighten_seconds", 0), 0)
        if seconds > 0 and self._server_running:
            self._auto_tasks[device_id] = asyncio.create_task(self._auto_loop(device_id, seconds))

    async def _auto_loop(self, device_id: str, seconds: float) -> None:
        try:
            while self._server_running and device_id in self._behaviors:
                await asyncio.sleep(seconds)
                if not self._server_running or device_id not in self._behaviors:
                    break
                await self._simulate_tightening(device_id, trigger="auto")
        except asyncio.CancelledError:
            pass

    async def _simulate_tightening(self, device_id: str | None, trigger: str = "manual") -> dict | None:
        behavior = self._behaviors.get(device_id or "")
        if not behavior:
            return None
        pc = self._device_protocol_cfg(device_id)
        state = self._device_state.setdefault(device_id or "", {})

        torque_target = _to_float(pc.get("torque_target", 8.0), 8.0)
        torque_min = _to_float(pc.get("torque_min", 7.0), 7.0)
        torque_max = _to_float(pc.get("torque_max", 9.0), 9.0)
        angle_target = _to_float(pc.get("angle_target", 60.0), 60.0)
        angle_min = _to_float(pc.get("angle_min", 50.0), 50.0)
        angle_max = _to_float(pc.get("angle_max", 70.0), 70.0)
        nok_rate = max(0.0, min(100.0, _to_float(pc.get("nok_rate", 0), 0)))

        torque = torque_target * (1 + random.uniform(-0.015, 0.015))
        angle = angle_target * (1 + random.uniform(-0.04, 0.04))
        if nok_rate > 0 and random.random() * 100 < nok_rate:
            torque = torque_max + max(0.1, (torque_max - torque_min) * 0.3)

        torque_status = 1 if torque_min <= torque <= torque_max else (0 if torque < torque_min else 2)
        angle_status = 1 if angle_min <= angle <= angle_max else (0 if angle < angle_min else 2)
        tightening_status = 1 if torque_status == 1 and angle_status == 1 else 0

        batch_size = max(0, int(_to_float(pc.get("batch_size", 0), 0)))
        if batch_size > 0:
            counter = min(batch_size, int(state.get("batch_counter", 0)) + 1)
            state["batch_counter"] = counter
            batch_status = 1 if counter >= batch_size else 0
        else:
            counter, batch_status = 0, 2

        tightening_id = int(state.get("tightening_id", 1000000000)) + 1
        state["tightening_id"] = tightening_id
        pset_id = int(state.get("pset_id", _to_float(pc.get("pset_id", 1), 1)))
        job_id = int(state.get("job_id", _to_float(pc.get("job_id", 0), 0)))
        vin = str(state.get("vin", pc.get("vin", "") or ""))
        stamp = time.strftime("%Y-%m-%d:%H:%M:%S", time.localtime())

        result = {
            "cell_id": pc.get("cell_id", 1), "channel_id": pc.get("channel_id", 1),
            "controller_name": str(pc.get("controller_name", "ProtoForge Tightening Controller")),
            "vin": vin, "job_id": job_id, "pset_id": pset_id,
            "batch_size": batch_size, "batch_counter": counter,
            "tightening_status": tightening_status,
            "torque_status": torque_status, "angle_status": angle_status,
            "torque_min": torque_min, "torque_max": torque_max,
            "torque_final_target": torque_target, "torque": torque,
            "angle_min": angle_min, "angle_max": angle_max,
            "angle_final_target": angle_target, "angle": angle,
            "time_stamp": stamp, "last_change": stamp,
            "batch_status": batch_status, "tightening_id": tightening_id,
        }

        # 推送给所有订阅会话（仅绑定到该设备的会话）
        frame = build_frame(MID_LAST_TIGHTENING, revision=1, payload=build_mid_0061(result))
        pushed = 0
        for session in list(self._sessions):
            if session.subscribed_last and session.device_id in (None, device_id):
                with contextlib.suppress(Exception):
                    session.writer.write(frame)
                pushed += 1

        # 点位同步（引擎侧数值联动）
        updates = {
            "torque": round(torque, 2), "angle": round(angle, 1),
            "tightening_status": tightening_status,
            "torque_status": torque_status, "angle_status": angle_status,
            "batch_counter": counter, "batch_status": batch_status,
            "tightening_id": tightening_id, "pset_id": pset_id,
            "job_id": job_id, "vin": vin,
            "torque_target": torque_target, "angle_target": angle_target,
        }
        for name, val in updates.items():
            if name in behavior._values:
                behavior.set_value(name, val)

        self._log_debug("send", "mid_0061",
                        f"Tightening result pushed: torque={torque:.2f} status={tightening_status} "
                        f"subscribers={pushed}",
                        device_id=device_id, detail={"tightening_id": tightening_id,
                                                     "torque": round(torque, 2), "angle": round(angle, 1)})
        return result

    # ------------------------------------------------------------------
    # device registry / engine API
    # ------------------------------------------------------------------
    async def create_device(self, device_config: DeviceConfig) -> str:
        self._device_configs[device_config.id] = device_config
        self._behaviors[device_config.id] = AtlasOpenBehavior(device_config.points)
        self._update_default_device(device_config.id)
        self._ensure_auto_task(device_config.id)
        self._log_debug("system", "device_create",
                        f"Atlas Copco device created: {device_config.name} "
                        f"({len(device_config.points)} points)",
                        device_id=device_config.id)
        logger.info("Atlas Copco device created: %s (%d points)",
                    device_config.id, len(device_config.points))
        return device_config.id

    async def remove_device(self, device_id: str) -> None:
        self._behaviors.pop(device_id, None)
        self._device_configs.pop(device_id, None)
        self._device_state.pop(device_id, None)
        task = self._auto_tasks.pop(device_id, None)
        if task:
            task.cancel()
        self._clear_default_device(device_id)
        self._log_debug("system", "device_remove", f"Atlas Copco device removed: {device_id}",
                        device_id=device_id)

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
        self._log_debug("recv", "point_write", f"Open Protocol write {point_name}={value}",
                        device_id=device_id)
        if point_name == "tightening_trigger" and value not in (0, False, "", None):
            await self._simulate_tightening(device_id, trigger="point_write")
        return True

    async def sync_point_value(self, device_id: str, point_name: str, value: Any) -> None:
        behavior = self._behaviors.get(device_id)
        if behavior:
            behavior.set_value(point_name, value)
            if point_name == "tightening_trigger" and value not in (0, False, "", None):
                await self._simulate_tightening(device_id, trigger="sync")

    def get_config_schema(self) -> dict[str, Any]:
        return {
            "type": "object",
            "properties": {
                "host": {"type": "string", "default": "0.0.0.0",
                         "description": "Listen address"},
                "port": {"type": "integer", "default": 4545,
                         "description": "Open Protocol TCP port (Atlas Copco controllers default 4545)"},
            },
        }
