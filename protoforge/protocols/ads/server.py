"""Beckhoff ADS protocol server implementation.

AMS/ADS over TCP（TwinCAT ADS 协议），供 pyads 等 ADS 客户端零硬件联调。
AMA 报文头 34 字节：目标 NetID:Port(8) + 源 NetID:Port(8) + 命令 ID(2) +
状态标志(4) + 数据长度(4) + 错误码(4) + InvokeID(4)，多字节均小端。

Implements:
  - ADS ReadDeviceInfo (0x01)：版本 + 设备名（AMS 串：3 字节长度前缀）
  - ADS ReadState (0x04)：adsState=5(RUN)
  - ADS Read (0x02)：按句柄/直读 VALBYHND(0xF005)
  - ADS Write (0x03)：VALBYHND(0xF005) 写值 / RELEASEHND(0xF006) 释放句柄
  - ADS ReadWrite (0x05)：HNDBYNAME(0xF003) 符号名→句柄（pyads read_by_name/
    write_by_name 的第一步），报文级回显
  - 错误码沿用 Beckhoff 惯例：1810 符号不存在 / 1801 越界 / 1803 访问被拒 /
    7 服务不支持

点位以符号名暴露（point.name），值编码按 data_type 小端（bool=1 字节、
int16/uint16=2、int32/uint32/float32=4、float64=8、string=AMS 串）。
"""

from __future__ import annotations

import asyncio
import contextlib
import logging
import struct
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
#  AMS / ADS constants
# ---------------------------------------------------------------------------

AMS_HEADER_SIZE = 34

STATE_FLAG_REQUEST = 0x00000004
STATE_FLAG_RESPONSE = 0x00000005

ADS_CMD_READ_DEVICE_INFO = 0x01
ADS_CMD_READ = 0x02
ADS_CMD_WRITE = 0x03
ADS_CMD_READ_STATE = 0x04
ADS_CMD_READ_WRITE = 0x05

ADS_STATE_RUN = 5

ADSIGRP_SYM_VALBYHND = 0xF005   # 按句柄读写符号值
ADSIGRP_SYM_RELEASEHND = 0xF006  # 释放符号句柄
ADSIGRP_SYM_HNDBYNAME = 0xF003   # 符号名 → 句柄

ADS_NO_ERROR = 0
ADS_ERR_SERVICE_NOT_SUPPORTED = 7
ADS_ERR_DEVICE_INVALIDSIZE = 1801
ADS_ERR_DEVICE_INVALIDACCESS = 1803
ADS_ERR_DEVICE_NOTSYMBOL = 1810

# data_type → (struct 格式, 字节数)；string 用 AMS 串单独编码
_DT_FMT: dict[str, tuple[str, int]] = {
    "bool": ("<B", 1),
    "int16": ("<h", 2),
    "uint16": ("<H", 2),
    "int32": ("<i", 4),
    "uint32": ("<I", 4),
    "float32": ("<f", 4),
    "float64": ("<d", 8),
}


def _encode_ams_string(s: str) -> bytes:
    data = str(s).encode("utf-8")
    return struct.pack("<I", len(data))[:3] + data


def _decode_ams_string(data: bytes) -> str | None:
    if len(data) < 3:
        return None
    length = data[0] | data[1] << 8 | data[2] << 16
    return data[3:3 + length].decode("utf-8", errors="replace")


def _encode_value(data_type: str, value: Any, length: int | None = None) -> bytes:
    """按 data_type 小端编码；length 指定时截断/补零（pyads 字符串读缓冲更大）。"""
    if data_type == "string":
        raw = _encode_ams_string("" if value is None else str(value))
        if length is None:
            return raw
        return raw[:length].ljust(length, b"\x00")
    fmt_size = _DT_FMT.get(data_type, ("<f", 4))
    fmt, size = fmt_size
    try:
        if data_type == "bool":
            raw = struct.pack(fmt, 1 if value in (True, 1, "1", "true", "on", "yes") else 0)
        elif data_type.startswith("float"):
            raw = struct.pack(fmt, float(value))
        else:
            raw = struct.pack(fmt, int(value))
    except (TypeError, ValueError, struct.error):
        raw = b"\x00" * size
    if length is not None:
        return raw[:length].ljust(length, b"\x00")
    return raw


def _decode_value(data_type: str, data: bytes) -> Any:
    if data_type == "string":
        s = _decode_ams_string(data)
        return s if s is not None else ""
    fmt, size = _DT_FMT.get(data_type, ("<f", 4))
    if len(data) < size:
        data = data.ljust(size, b"\x00")
    try:
        v = struct.unpack(fmt, data[:size])[0]
    except struct.error:
        return 0
    if data_type == "bool":
        return bool(v)
    return int(v) if "i" in fmt or "I" in fmt or "B" in fmt else float(v)


class AdsDeviceBehavior(StandardDeviceBehavior):
    """ADS 设备行为 — 符号名即点位名，句柄由服务器层管理。"""


class AdsServer(ProtocolServer):
    """Beckhoff ADS server（TwinCAT PLC runtime 仿真，ADS over TCP 48898）。"""

    protocol_name = "ads"
    protocol_display_name = "Beckhoff ADS"
    protocol_description = "Beckhoff TwinCAT ADS/AMS 协议 - 倍福 PLC 标准32位软件接口，供 pyads/TwinCAT 客户端联调"
    protocol_version = "1.0"

    def __init__(self):
        super().__init__()
        self._behaviors: dict[str, AdsDeviceBehavior] = {}
        self._device_configs: dict[str, DeviceConfig] = {}
        self._host = "0.0.0.0"
        self._port = 48898
        self._ads_port = 851  # 对外呈现的 AMS 端口号（TwinCAT3 runtime 惯例）
        self._device_name = "ProtoForge ADS Simulator"
        self._server_task: asyncio.Task | None = None
        self._server_running = False
        # 符号句柄表：handle → (device_id, point_name)
        self._handles: dict[int, tuple[str, str]] = {}
        self._next_handle = 0x1000
        # 设备内符号名 → (device_id, point_name, point_config)
        self._symbol_map: dict[str, tuple[str, str, Any]] = {}

    # ------------------------------------------------------------------
    # lifecycle
    # ------------------------------------------------------------------
    async def start(self, config: dict[str, Any]) -> None:
        self._status = ProtocolStatus.STARTING
        self._apply_connection_limit(config)
        self._host = config.get("host", "0.0.0.0")
        self._port = int(config.get("port", 48898))
        self._validate_port(self._port)
        self._ads_port = int(config.get("ads_port", 851))
        if not 1 <= self._ads_port <= 65535:
            raise ValueError(f"ads_port {self._ads_port} out of range 1-65535")
        self._device_name = str(config.get("device_name", self._device_name))[:64]
        self._server_running = True
        self._server_task = asyncio.create_task(self._serve())
        self._status = ProtocolStatus.RUNNING
        logger.info("Beckhoff ADS server started on %s:%d (ads_port=%d)", self._host, self._port, self._ads_port)
        self._log_debug("system", "server_start",
                        f"Beckhoff ADS server started {self._host}:{self._port} (AMS port={self._ads_port})",
                        detail={"host": self._host, "port": self._port, "ads_port": self._ads_port})

    async def stop(self) -> None:
        try:
            self._server_running = False
            if self._server_task:
                self._server_task.cancel()
                await shutdown_server_task(self._server_task)
            self._handles.clear()
        except Exception as e:
            logger.warning("Beckhoff ADS server stop error: %s", e)
        finally:
            self._status = ProtocolStatus.STOPPED
            logger.info("Beckhoff ADS server stopped")
            self._log_debug("system", "server_stop", "Beckhoff ADS server stopped")

    async def _serve(self) -> None:
        try:
            server = await asyncio.start_server(self._handle_connection, self._host, self._port)
            async with server:
                await server.serve_forever()
        except asyncio.CancelledError:
            pass
        except Exception as e:
            logger.exception("Beckhoff ADS server error: %s", e)
            self._status = ProtocolStatus.ERROR

    # ------------------------------------------------------------------
    # AMS framing
    # ------------------------------------------------------------------
    async def _handle_connection(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        if not self._connection_gate(writer):
            return
        self.on_client_connect()
        peer = writer.get_extra_info("peername", default=("?", "?"))
        self._log_debug("recv", "connection", f"ADS client connected: {peer[0]}:{peer[1]}")
        try:
            while self._server_running:
                head = await asyncio.wait_for(reader.readexactly(AMS_HEADER_SIZE), timeout=120)
                target_net = head[0:6]
                target_port = struct.unpack("<H", head[6:8])[0]
                _source_net = head[8:14]
                source_port = struct.unpack("<H", head[14:16])[0]
                cmd = struct.unpack("<H", head[16:18])[0]
                flags = struct.unpack("<I", head[18:22])[0]
                data_len = struct.unpack("<I", head[22:26])[0]
                invoke_id = struct.unpack("<I", head[30:34])[0]

                if data_len > 4096:
                    self.record_protocol_error(ProtocolErrorCategory.FRAME_PARSE, f"ADS payload too large {data_len}")
                    break
                data = await asyncio.wait_for(reader.readexactly(data_len), timeout=30) if data_len else b""

                # pyads 以目标 NetID:Port 路由 —— 端口不匹配视为找错了 PLC，回错误码
                if target_port != self._ads_port:
                    self._send_response(writer, cmd, source_port, invoke_id,
                                        struct.pack("<I", ADS_ERR_DEVICE_NOTSYMBOL))
                    continue

                payload = await self._dispatch(cmd, data)
                self._send_response(writer, cmd, source_port, invoke_id, payload)
        except asyncio.IncompleteReadError:
            pass
        except asyncio.TimeoutError:
            self._log_debug("recv", "timeout", "ADS connection read timeout")
        except Exception:
            logger.exception("ADS connection handler error from %s", peer)
            self.record_protocol_error(ProtocolErrorCategory.NETWORK, "connection handler error")
        finally:
            with contextlib.suppress(Exception):
                writer.close()
            self.on_client_disconnect()
            self._log_debug("send", "disconnected", f"ADS client disconnected: {peer[0]}:{peer[1]}")

    def _send_response(self, writer: asyncio.StreamWriter, cmd: int,
                       source_port: int, invoke_id: int, payload: bytes) -> None:
        """构造 AMS 响应包：目标端口回源端口，状态标志 Response，InvokeID 原样回显。"""
        head = bytearray(AMS_HEADER_SIZE)
        head[0:6] = b"\x01\x01\x01\x01\x01\x01"  # 目标 NetID（客户端不校验内容）
        struct.pack_into("<H", head, 6, source_port)
        head[8:14] = b"\x01\x01\x01\x01\x01\x01"  # 源 NetID
        struct.pack_into("<H", head, 14, self._ads_port)
        struct.pack_into("<H", head, 16, cmd)
        struct.pack_into("<I", head, 18, STATE_FLAG_RESPONSE)
        struct.pack_into("<I", head, 22, len(payload))
        struct.pack_into("<I", head, 26, ADS_NO_ERROR)  # 报文级错误码
        struct.pack_into("<I", head, 30, invoke_id)
        writer.write(bytes(head) + payload)

    # ------------------------------------------------------------------
    # command dispatch
    # ------------------------------------------------------------------
    async def _dispatch(self, cmd: int, data: bytes) -> bytes:
        if cmd == ADS_CMD_READ_DEVICE_INFO:
            return self._resp_device_info()
        if cmd == ADS_CMD_READ_STATE:
            return struct.pack("<IHH", ADS_NO_ERROR, ADS_STATE_RUN, 0)
        if cmd == ADS_CMD_READ:
            return self._resp_read(data)
        if cmd == ADS_CMD_WRITE:
            return await self._resp_write(data)
        if cmd == ADS_CMD_READ_WRITE:
            return await self._resp_read_write(data)
        self.record_protocol_error(ProtocolErrorCategory.FRAME_PARSE, f"unknown ADS command {cmd:#x}")
        return struct.pack("<I", ADS_ERR_SERVICE_NOT_SUPPORTED)

    def _resp_device_info(self) -> bytes:
        # result + version(major/minor/build) + 设备名（AMS 串）
        return struct.pack("<IBBH", ADS_NO_ERROR, 3, 1, 19) + _encode_ams_string(self._device_name)

    def _resp_read(self, data: bytes) -> bytes:
        if len(data) < 12:
            return struct.pack("<I", ADS_ERR_SERVICE_NOT_SUPPORTED)
        idx_group, idx_offset, length = struct.unpack("<III", data[0:12])
        value, err = self._read_symbol(idx_group, idx_offset, length)
        if err:
            return struct.pack("<I", err)
        return struct.pack("<I", ADS_NO_ERROR) + value

    async def _resp_write(self, data: bytes) -> bytes:
        if len(data) < 12:
            return struct.pack("<I", ADS_ERR_SERVICE_NOT_SUPPORTED)
        idx_group, idx_offset, length = struct.unpack("<III", data[0:12])
        payload = data[12:12 + length]
        if idx_group == ADSIGRP_SYM_RELEASEHND:
            self._handles.pop(idx_offset, None)
            return struct.pack("<I", ADS_NO_ERROR)
        err = await self._write_symbol(idx_group, idx_offset, payload)
        return struct.pack("<I", err)

    async def _resp_read_write(self, data: bytes) -> bytes:
        if len(data) < 16:
            return struct.pack("<I", ADS_ERR_SERVICE_NOT_SUPPORTED)
        idx_group, idx_offset, read_len, write_len = struct.unpack("<IIII", data[0:16])
        write_data = data[16:16 + write_len]

        if idx_group == ADSIGRP_SYM_HNDBYNAME:
            # pyads read_by_name/write_by_name 第一步：符号名 → 句柄
            name = _decode_ams_string(write_data)
            handle = self._open_handle(name) if name else None
            if handle is None:
                self._log_debug("recv", "ads_symbol_unknown", f"ADS symbol not found: {name}")
                return struct.pack("<I", ADS_ERR_DEVICE_NOTSYMBOL)
            self._log_debug("send", "ads_handle_open", f"ADS open handle {name!r} -> {handle}",
                            detail={"symbol": name, "handle": handle})
            return struct.pack("<II", ADS_NO_ERROR, handle) + b"\x00" * max(0, read_len - 4)

        if idx_group == ADSIGRP_SYM_VALBYHND and write_len:
            err = await self._write_symbol(idx_group, idx_offset, write_data)
            read_out = self._read_symbol(idx_group, idx_offset, read_len)[0] if not err and read_len else b""
            return struct.pack("<I", err) + read_out

        return struct.pack("<I", ADS_ERR_SERVICE_NOT_SUPPORTED)

    # ------------------------------------------------------------------
    # symbol / handle management
    # ------------------------------------------------------------------
    def _resolve_symbol(self, name: str) -> tuple[str, str, Any] | None:
        entry = self._symbol_map.get(name)
        if entry:
            return entry
        # 兼容 PLC 风格全限定名（Main.speed → speed）
        short = name.rsplit(".", 1)[-1]
        return self._symbol_map.get(short)

    def _open_handle(self, name: str | None) -> int | None:
        if not name:
            return None
        if not self._resolve_symbol(name):
            return None
        self._next_handle += 1
        entry = self._resolve_symbol(name)
        handle = self._next_handle
        self._handles[handle] = (entry[0], entry[1])
        return handle

    def _entry_by_ref(self, idx_group: int, idx_offset: int) -> tuple[str, str, Any] | None:
        """按句柄（VALBYHND）解析符号；句柄未知时按创建顺序把 offset 当符号序号直读。"""
        if idx_group == ADSIGRP_SYM_VALBYHND:
            ref = self._handles.get(idx_offset)
            if ref:
                entry = self._symbol_map.get(ref[1])
                if entry and entry[1] == ref[1]:
                    return entry
            # pyads 直读固定偏移的场景：把 offset 视为符号创建序号
            ordered = list(self._symbol_map.values())
            if 0 <= idx_offset < len(ordered):
                return ordered[idx_offset]
        return None

    def _read_symbol(self, idx_group: int, idx_offset: int, length: int) -> tuple[bytes, int]:
        entry = self._entry_by_ref(idx_group, idx_offset)
        if not entry:
            return b"", ADS_ERR_DEVICE_NOTSYMBOL
        _dev_id, _point_name, point = entry
        if length <= 0:
            return b"", ADS_ERR_DEVICE_INVALIDSIZE
        behavior = self._behaviors.get(entry[0])
        value = behavior.get_value(entry[1]) if behavior else 0
        dt = point.data_type.value if hasattr(point.data_type, "value") else str(point.data_type)
        return _encode_value(dt, value, length), ADS_NO_ERROR

    async def _write_symbol(self, idx_group: int, idx_offset: int, payload: bytes) -> int:
        entry = self._entry_by_ref(idx_group, idx_offset)
        if not entry:
            return ADS_ERR_DEVICE_NOTSYMBOL
        dev_id, point_name, point = entry
        if point.access not in ("w", "rw"):
            self._log_debug("recv", "ads_write_rejected",
                            f"ADS write rejected: {dev_id}.{point_name} is read-only",
                            device_id=dev_id, detail={"symbol": point_name, "reason": "read_only"})
            return ADS_ERR_DEVICE_INVALIDACCESS
        dt = point.data_type.value if hasattr(point.data_type, "value") else str(point.data_type)
        value = _decode_value(dt, payload)
        behavior = self._behaviors.get(dev_id)
        if behavior:
            behavior.on_write(point_name, value)
        await self._fire_write_callback(dev_id, point_name, value)
        self._log_debug("recv", "ads_write", f"ADS write {dev_id}.{point_name} = {value}",
                        device_id=dev_id, detail={"symbol": point_name, "value": value})
        return ADS_NO_ERROR

    async def _fire_write_callback(self, device_id: str, point_name: str, value: Any) -> None:
        if not self._on_write:
            return
        try:
            await self._on_write(device_id, point_name, value)
        except Exception as e:
            logger.debug("ADS external write callback error for %s.%s: %s", device_id, point_name, e)

    # ------------------------------------------------------------------
    # device registry / engine API
    # ------------------------------------------------------------------
    async def create_device(self, device_config: DeviceConfig) -> str:
        self._device_configs[device_config.id] = device_config
        behavior = AdsDeviceBehavior(device_config.points)
        self._behaviors[device_config.id] = behavior
        for p in device_config.points:
            self._symbol_map[p.name] = (device_config.id, p.name, p)
        self._update_default_device(device_config.id)
        self._log_debug("system", "device_create",
                        f"ADS device created: {device_config.name} ({len(device_config.points)} symbols)",
                        device_id=device_config.id)
        logger.info("Beckhoff ADS device created: %s (%d symbols)", device_config.id, len(device_config.points))
        return device_config.id

    async def remove_device(self, device_id: str) -> None:
        self._behaviors.pop(device_id, None)
        cfg = self._device_configs.pop(device_id, None)
        if cfg:
            for p in cfg.points:
                self._symbol_map.pop(p.name, None)
        dropped = [h for h, ref in self._handles.items() if ref[0] == device_id]
        for h in dropped:
            self._handles.pop(h, None)
        self._clear_default_device(device_id)
        self._log_debug("system", "device_remove", f"ADS device removed: {device_id}", device_id=device_id)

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
        self._log_debug("recv", "point_write", f"ADS write {point_name}={value}", device_id=device_id)
        return True

    async def sync_point_value(self, device_id: str, point_name: str, value: Any) -> None:
        behavior = self._behaviors.get(device_id)
        if behavior:
            behavior.set_value(point_name, value)

    def get_config_schema(self) -> dict[str, Any]:
        return {
            "type": "object",
            "properties": {
                "host": {"type": "string", "default": "0.0.0.0",
                         "description": "Listen address"},
                "port": {"type": "integer", "default": 48898,
                         "description": "AMS router TCP port (pyads connects to this port)"},
                "ads_port": {"type": "integer", "default": 851,
                             "description": "AMS target port presented by this PLC (TwinCAT3 runtime=851; pyads connect(netid, 851))"},
                "device_name": {"type": "string", "default": "ProtoForge ADS Simulator",
                                "description": "Device name reported by ADS ReadDeviceInfo"},
            },
        }
