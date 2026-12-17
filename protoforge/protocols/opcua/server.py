"""OPC UA 协议服务器实现.

本模块实现了 OPC UA (OPC Unified Architecture) 协议的仿真服务器，
支持以下功能:
    - 标准 OPC UA 地址空间和节点管理
    - 安全通信 (X.509 证书/用户名密码)
    - 订阅与数据变更通知 (Monitored Items)
    - 历史数据访问 (History Read)
    - 设备发现与端点管理

支持与以下真实网关对接:
    - Kepware OPC UA Gateway
    - Matrikon OPC UA Explorer
    - Siemens SIMATIC NET
    - 任何标准 OPC UA 客户端

典型用法::

    server = OpcUaServer()
    await server.start({"host": "0.0.0.0", "port": 4840})
    device_id = await server.create_device(device_config)

:requires: asyncua (pip install asyncua)
"""

import asyncio
import datetime
import ipaddress
import logging
import os
import re
import time
from pathlib import Path
from typing import Any

from protoforge.models.device import DeviceConfig, PointConfig, PointValue
from protoforge.observability.messages import desc, msg
from protoforge.protocols.base import ProtocolServer, ProtocolStatus, externally_cancelled, shutdown_server_task
from protoforge.protocols.behavior import StandardDeviceBehavior
from protoforge.simulation.quality import QualityCode, QualitySystem

logger = logging.getLogger(__name__)

try:
    from asyncua import Server, ua
    ASYNCUA_AVAILABLE = True
except ImportError:
    ASYNCUA_AVAILABLE = False
    logger.warning("asyncua not installed, OPC-UA protocol will not be available")


def _parse_node_id(address: str, default_ns: int) -> tuple[int, Any, bool]:
    """解析 point.address 中的 NodeID 格式，返回 (namespace_index, identifier, is_numeric)。

    支持的格式:
      - "ns=2;s=Node1"   -> (2, "Node1", False)   字符串标识符
      - "ns=3;i=100"     -> (3, 100, True)        数字标识符
      - "Node1"           -> (default_ns, "Node1", False)
      - "100"             -> (default_ns, 100, True)

    Args:
        address: OPC UA 地址字符串
        default_ns: 默认命名空间索引

    Returns:
        (namespace_index, identifier, is_numeric) 三元组
        is_numeric=True 时 identifier 为 int，否则为 str
    """
    m = re.match(r'^ns=(\d+);s=(.+)$', address)
    if m:
        return int(m.group(1)), m.group(2), False
    m = re.match(r'^ns=(\d+);i=(\d+)$', address)
    if m:
        return int(m.group(1)), int(m.group(2)), True
    # 无 ns= 前缀的纯数字 → 数字标识符
    if address.isdigit():
        return default_ns, int(address), True
    return default_ns, address, False


def _ensure_certificates(cert_dir: str | None = None, force: bool = False) -> tuple[str, str]:
    if cert_dir is None:
        cert_dir = str(Path.home() / ".protoforge" / "opcua_certs")
    cert_path = os.path.join(cert_dir, "server_cert.pem")
    key_path = os.path.join(cert_dir, "server_key.pem")

    if not force and os.path.isfile(cert_path) and os.path.isfile(key_path):
        logger.info("OPC-UA certificates already exist at %s", cert_dir)
        return cert_path, key_path

    os.makedirs(cert_dir, exist_ok=True)

    try:
        import datetime

        from cryptography import x509
        from cryptography.hazmat.primitives import hashes, serialization
        from cryptography.hazmat.primitives.asymmetric import rsa
        from cryptography.x509.oid import NameOID

        key = rsa.generate_private_key(public_exponent=65537, key_size=2048)

        subject = issuer = x509.Name([
            x509.NameAttribute(NameOID.COMMON_NAME, "ProtoForge OPC-UA Server"),
            x509.NameAttribute(NameOID.ORGANIZATION_NAME, "ProtoForge"),
        ])

        cert = (
            x509.CertificateBuilder()
            .subject_name(subject)
            .issuer_name(issuer)
            .public_key(key.public_key())
            .serial_number(x509.random_serial_number())
            .not_valid_before(datetime.datetime.now(datetime.timezone.utc))
            .not_valid_after(datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(days=3650))
            .add_extension(
                x509.SubjectAlternativeName([
                    x509.DNSName("localhost"),
                    x509.IPAddress(ipaddress.IPv4Address("0.0.0.0")),
                ]),
                critical=False,
            )
            .sign(key, hashes.SHA256())
        )

        with open(cert_path, "wb") as f:
            f.write(cert.public_bytes(serialization.Encoding.PEM))
        # FIXED-P1: restrict certificate file permissions
        os.chmod(cert_path, 0o644)

        with open(key_path, "wb") as f:
            f.write(key.private_bytes(
                serialization.Encoding.PEM,
                serialization.PrivateFormat.TraditionalOpenSSL,
                serialization.NoEncryption(),  # FIXED-L04: 仿真环境使用明文私钥，生产环境应使用password参数加密
            ))
        # FIXED-P1: restrict private key file permissions to owner-only (0o600)
        os.chmod(key_path, 0o600)

        logger.info("OPC-UA self-signed certificate generated at %s", cert_dir)
    except ImportError:
        logger.warning(
            "cryptography package not installed. Cannot auto-generate OPC-UA certificates. "
            "Install with: pip install cryptography. "
            "You can manually provide certificates via certificate_path/private_key_path config."
        )
        return "", ""
    except Exception as e:
        logger.exception("Failed to generate OPC-UA certificates: %s", e)
        return "", ""

    return cert_path, key_path


class OpcUaDeviceBehavior(StandardDeviceBehavior):  # FIXED: 改继承StandardDeviceBehavior，复用_points/_values/_generators初始化
    def __init__(self, points: list[PointConfig]):
        super().__init__(points)  # FIXED: 调用super().__init__()初始化父类属性
        logger.debug("OpcUaDeviceBehavior initialized with points: %s", list(self._points.keys()))

    # FIXED-P1: 删除有缺陷的 generate_value 覆写，继承 StandardDeviceBehavior 已修复的实现

    def on_write(self, point_name: str, value: Any) -> bool:
        if point_name in self._values:
            self._values[point_name] = value
            self._written_values[point_name] = value
            logger.debug("OpcUaDeviceBehavior.on_write success: %s = %s", point_name, value)
            return True
        logger.warning("OpcUaDeviceBehavior.on_write failed: point '%s' not found in _values. Available keys: %s", point_name, list(self._values.keys()))
        return False

    def set_value(self, point_name: str, value: Any) -> None:
        self._values[point_name] = value

    def get_value(self, point_name: str) -> Any:
        gen = self._generators.get(point_name)
        if gen:
            pt = self._points.get(point_name)
            if pt and hasattr(pt, "generator_type") and pt.generator_type.value != "fixed":
                if point_name in self._written_values:
                    return self._written_values[point_name]
                value = gen.generate()
                self._values[point_name] = value
                return value
        return self._values.get(point_name, 0)


def _make_datavalue(value, variant_type, status_code_int: int, source_ts):
    """构造 DataValue，兼容 asyncua 1.x 与 2.0+。

    FIXED(v1.4.3): asyncua 2.0 将 DataValue 的 StatusCode 字段由 ``StatusCode_``
    改名为 ``StatusCode``（跟随 OPC UA 结构体 CamelCase 命名）。旧代码在 2.0 下
    构造即抛 TypeError，且被调用方的 debug 级日志吞掉，导致所有节点值静默停止
    更新（用户反馈"更新到最新版后正弦波/随机数不再变化"）。
    成功用法的关键字名会被缓存，避免每 tick 异常尝试；Variant 统一用关键字
    传参（两版字段顺序有差异风险）。
    """
    global _DV_STATUSCODE_KW
    from asyncua import ua as asyncua_ua  # 局部导入：与文件其余用法一致，避免模块加载时强依赖
    variant = asyncua_ua.Variant(value, VariantType=variant_type)
    status_code = asyncua_ua.StatusCode(asyncua_ua.UInt32(status_code_int))
    if _DV_STATUSCODE_KW:
        return asyncua_ua.DataValue(variant, SourceTimestamp=source_ts, **{_DV_STATUSCODE_KW: status_code})
    try:
        dv = asyncua_ua.DataValue(variant, SourceTimestamp=source_ts, StatusCode_=status_code)
        _DV_STATUSCODE_KW = "StatusCode_"  # asyncua 1.x
        return dv
    except TypeError:
        dv = asyncua_ua.DataValue(variant, SourceTimestamp=source_ts, StatusCode=status_code)
        _DV_STATUSCODE_KW = "StatusCode"  # asyncua 2.0+
        return dv


_DV_STATUSCODE_KW: str | None = None
_SYNC_ERROR_REPORTED: set[str] = set()


def _report_sync_error(key: str, message: str) -> None:
    """同步错误首次报 warning、后续降为 debug，既不静默也不刷屏。"""
    if key in _SYNC_ERROR_REPORTED:
        logger.debug("%s (repeated)", message)
    else:
        _SYNC_ERROR_REPORTED.add(key)
        logger.warning("%s (后续同类错误降为 debug 日志)", message)


class OpcUaServer(ProtocolServer):
    protocol_name = "opcua"
    protocol_display_name = "OPC-UA"

    def __init__(self):
        super().__init__()
        self._server: Any = None
        self._idx: int = 0
        self._behaviors: dict[str, OpcUaDeviceBehavior] = {}
        self._device_configs: dict[str, DeviceConfig] = {}
        self._device_nodes: dict[str, Any] = {}
        self._point_nodes: dict[str, Any] = {}
        # FIXED(v1.6.23): 地址即路径 —— 地址标识符含 '/' 时自动创建分级文件夹节点
        self._device_folder_cache: dict[tuple, Any] = {}
        self._point_types: dict[str, str] = {}  # FIXED: 存储每个点位的数据类型
        self._resolved_node_ids: dict[str, str] = {}  # 实际创建的 NodeId（"device.point" -> "ns=i;s=..."），供界面一键复制
        self._device_namespaces: dict[str, str] = {}
        self._point_qualities: dict[str, int] = {}  # 点位质量码: key="{device_id}.{point_name}" → QualityCode int
        self._endpoint = "opc.tcp://0.0.0.0:4840/protoforge"
        self._host = "0.0.0.0"
        self._port = 4840
        self._requested_port = 4840
        self._server_task: asyncio.Task | None = None
        self._sync_task: asyncio.Task | None = None  # FIXED-P0: 动态值同步到OPC-UA节点的后台任务
        self._sync_interval: float = 1.0

    @property
    def actual_port(self) -> int:
        """返回协议服务器实际监听的端口"""
        return self._port

    @property
    def requested_port(self) -> int:
        """返回用户配置的端口"""
        return self._requested_port

    def get_resolved_node_ids(self, device_id: str) -> dict[str, str]:
        """返回设备各点位实际创建的 NodeId（"point_name" -> "ns=i;s=..."；设备未启动时为空表）。"""
        prefix = f"{device_id}."
        return {k[len(prefix):]: v for k, v in self._resolved_node_ids.items() if k.startswith(prefix)}

    @staticmethod
    def _get_local_ip() -> str:
        """获取本机局域网IP地址，用于OPC UA endpoint广播。

        FIXED(Issue#15): 旧实现用 UDP connect 8.8.8.8 探测，VPN 虚拟网卡
        （FakeIP 198.18.x.x）会劫持默认路由导致返回不可达地址，
        改用跳过虚拟网段的共享探测工具。
        """
        from protoforge.core.netutils import detect_lan_ip
        return detect_lan_ip()

    async def read_point_history(self, device_id: str, point_name: str) -> list[dict]:
        """读取点位历史数据（HistoricalAccess）。

        :param device_id: 设备 ID
        :param point_name: 点位名称
        :return: 历史数据列表，每项包含 timestamp 和 value
        """
        try:
            from protoforge.engine.registry import get_database
            db = get_database()
            if db is None:
                return []
            return await db.load_timeseries(device_id, point_name)
        except RuntimeError:
            return []
        except Exception as e:
            logger.warning("read_point_history failed for %s/%s: %s", device_id, point_name, e)
            _swallowed = []
            return _swallowed

    def _on_server_task_done(self, task: asyncio.Task) -> None:
        try:
            task.result()
        except asyncio.CancelledError:
            pass
        except Exception as e:
            logger.exception("OPC-UA server task failed: %s", e)
            self._status = ProtocolStatus.ERROR

    async def start(self, config: dict[str, Any]) -> None:
        if not ASYNCUA_AVAILABLE:
            raise RuntimeError("asyncua is not installed. Install with: pip install protoforge[opcua]")

        self._status = ProtocolStatus.STARTING
        host = config.get("host", "0.0.0.0")
        self._requested_port = config.get("port", 4840)
        self._validate_port(self._requested_port)
        port = self._requested_port
        self._host = host
        self._port = port
        # FIX: 始终使用 0.0.0.0 作为 endpoint host，确保 asyncua 绑定到所有网卡接口
        # asyncua 的 set_endpoint() 会解析 URL 中的 host 作为绑定地址
        # 使用 0.0.0.0 可避免与已运行实例的端口冲突，同时允许远程客户端通过任意 IP 连接
        self._endpoint = f"opc.tcp://{host}:{port}/protoforge"

        try:
            self._server = Server()
            await self._server.init()
            self._server.set_endpoint(self._endpoint)

            first_config = next(iter(self._device_configs.values()), None)
            security_mode = "None"
            security_policy = "None"
            if first_config:
                proto_config = first_config.protocol_config or {}
                server_name = proto_config.get("server_name", "ProtoForge OPC-UA Server")
                security_mode = proto_config.get("security_mode", "None")
                security_policy = proto_config.get("security_policy", "None")
            else:
                server_name = "ProtoForge OPC-UA Server"
            self._server.set_server_name(server_name)

            # FIXED: 显式设置安全策略，避免 asyncua 内部注册非开放端点时发出警告
            if ASYNCUA_AVAILABLE:
                try:
                    from asyncua import ua
                    if security_mode == "None":
                        # 仅允许无安全策略，避免 asyncua 尝试注册加密端点
                        self._server.set_security_policy([ua.SecurityPolicyType.NoSecurity])
                    else:
                        # FIXED: 兼容 asyncua 1.1.8 的 SecurityPolicyType 枚举值
                        # asyncua 1.1.8 将 policy 和 mode 合并为单一枚举值，如 Basic256Sha256_SignAndEncrypt
                        # 旧版 Basic256Sha256 / Basic128Rsa15 等不再存在
                        policy_mode_map = {
                            ("Basic128Rsa15", "Sign"): ua.SecurityPolicyType.Basic128Rsa15_Sign,
                            ("Basic128Rsa15", "SignAndEncrypt"): ua.SecurityPolicyType.Basic128Rsa15_SignAndEncrypt,
                            ("Basic256Sha256", "Sign"): ua.SecurityPolicyType.Basic256Sha256_Sign,
                            ("Basic256Sha256", "SignAndEncrypt"): ua.SecurityPolicyType.Basic256Sha256_SignAndEncrypt,
                            ("Aes128Sha256RsaOaep", "Sign"): ua.SecurityPolicyType.Aes128Sha256RsaOaep_Sign,
                            ("Aes128Sha256RsaOaep", "SignAndEncrypt"): ua.SecurityPolicyType.Aes128Sha256RsaOaep_SignAndEncrypt,
                            ("Aes256Sha256RsaPss", "Sign"): ua.SecurityPolicyType.Aes256Sha256RsaPss_Sign,
                            ("Aes256Sha256RsaPss", "SignAndEncrypt"): ua.SecurityPolicyType.Aes256Sha256RsaPss_SignAndEncrypt,
                        }
                        try:
                            cert_path = proto_config.get("certificate_path", "")
                            key_path = proto_config.get("private_key_path", "")
                            if not cert_path or not key_path:
                                cert_path, key_path = _ensure_certificates(
                                    proto_config.get("cert_dir")
                                )
                            if cert_path and key_path:
                                await self._server.load_certificate(cert_path)
                                await self._server.load_private_key(key_path)
                                logger.info("OPC-UA certificates loaded")
                            # 同时注册 NoSecurity 和用户选择的策略，让客户端选择兼容的策略连接
                            policies = [ua.SecurityPolicyType.NoSecurity]
                            selected = policy_mode_map.get((security_policy, security_mode))
                            if selected is not None:
                                policies.append(selected)
                            self._server.set_security_policy(policies)
                            logger.info("OPC-UA security: mode=%s, policy=%s", security_mode, security_policy)
                        except Exception as se:
                            logger.warning("Failed to set OPC-UA security policy: %s, falling back to None", se)
                            self._server.set_security_policy([ua.SecurityPolicyType.NoSecurity])
                except Exception as e:
                    logger.warning("OPC-UA security configuration error: %s", e)

            uri = "urn:protoforge:simulation"
            try:
                self._idx = await self._server.register_namespace(uri)
            except AttributeError:
                try:
                    self._idx = await self._server.nodes.namespace.add(uri)
                except AttributeError:
                    self._idx = await self._server.get_namespace_index(uri)

            # Bug5-FIX: 服务启动后，为所有已注册设备补建OPC-UA节点
            for dev_id, dev_config in list(self._device_configs.items()):
                if dev_id not in self._device_nodes:
                    try:
                        await self._create_opcua_device(dev_config)
                    except Exception as e:
                        logger.warning("Failed to create OPC-UA device nodes for %s on start: %s", dev_id, e)

            self._status = ProtocolStatus.RUNNING
            self._server_task = asyncio.create_task(self._server.start())
            self._server_task.add_done_callback(self._on_server_task_done)
            self._sync_task = asyncio.create_task(self._sync_values_loop())  # FIXED-P0: 启动动态值同步任务
            logger.info("OPC-UA server starting at %s", self._endpoint)
            self._log_debug("system", "server_start",
                            msg("opcua", "service_started", host=self._host, port=self._port))
        except Exception as e:
            self._status = ProtocolStatus.ERROR
            logger.exception("Failed to start OPC-UA server: %s", e)
            raise

    async def stop(self) -> None:
        # FIXED: W10 - 先cancel task再stop server，避免先stop再cancel导致的冲突
        try:
            if self._sync_task:  # FIXED-P0: 取消动态值同步任务
                self._sync_task.cancel()
                try:
                    await self._sync_task
                except asyncio.CancelledError:
                    logger.debug("OPC-UA sync task cancelled")
                except Exception as e:
                    logger.warning("OPC-UA sync task error: %s", e)
            if self._server_task:
                self._server_task.cancel()
                try:
                    await self._server_task
                except asyncio.CancelledError:
                    logger.debug("OPC-UA task cancelled")
                    if externally_cancelled():
                        raise
                except Exception as e:
                    logger.warning("OPC-UA server task error: %s", e)
            if self._server:
                try:
                    await self._server.stop()
                except Exception as e:
                    logger.warning("OPC-UA server stop error: %s", e)
        except Exception as e:
            logger.warning("OPC-UA stop error: %s", e)
        finally:
            self._status = ProtocolStatus.STOPPED
            logger.info("OPC-UA server stopped")
            self._log_debug("system", "server_stop", msg("opcua", "service_stopped"))

    async def _ensure_folder_path(self, device_folder: Any, device_id: str,
                                  segments: list[str], ns_index: int) -> Any:
        """FIXED(v1.6.23): 地址即路径 —— 按路径逐级创建/复用 Folder 节点。

        地址标识符含 '/' 时（如 CPU/State、AI/Channel0/Temp），在设备文件夹下
        自动创建中间模块文件夹，变量挂在末级文件夹下，实现节点分级。
        """
        parent = device_folder
        walked: list[str] = []
        for seg in segments:
            walked.append(seg)
            key = (device_id, tuple(walked))
            node = self._device_folder_cache.get(key)
            if node is None:
                node = await parent.add_folder(ns_index, seg)
                self._device_folder_cache[key] = node
            parent = node
        return parent

    async def create_device(self, device_config: DeviceConfig) -> str:
        behavior = OpcUaDeviceBehavior(device_config.points)
        async with self._behaviors_lock:
            self._behaviors[device_config.id] = behavior
            self._device_configs[device_config.id] = device_config  # FIXED: S6 - move _device_configs write inside _behaviors_lock for consistency
        await self._update_default_device_async(device_config.id)

        proto_config = device_config.protocol_config or {}
        ns = proto_config.get("namespace", "protoforge")
        self._device_namespaces[device_config.id] = ns

        if self._status == ProtocolStatus.RUNNING and self._server:
            await self._create_opcua_device(device_config)

        logger.info("OPC-UA device created: %s (namespace=%s)", device_config.id, ns)
        self._log_debug("system", "device_create",
                        msg("opcua", "device_created", name=device_config.name),
                        device_id=device_config.id)
        return device_config.id

    async def remove_device(self, device_id: str) -> None:
        # FIXED-P1: 将所有共享字典的 pop 操作移入 _behaviors_lock 内，避免与 OPC-UA 回调并发时 RuntimeError
        async with self._behaviors_lock:
            self._behaviors.pop(device_id, None)
            self._device_configs.pop(device_id, None)
            self._device_namespaces.pop(device_id, None)
            # FIXED(v1.6.23): 同步清理分级文件夹缓存
            for _ck in [k for k in self._device_folder_cache if k[0] == device_id]:
                self._device_folder_cache.pop(_ck, None)
            nodes = self._device_nodes.pop(device_id, None)
            if nodes:
                point_nodes = nodes.get("points", {})
                for point_name in list(point_nodes.keys()):
                    point_node_key = f"{device_id}.{point_name}"
                    self._point_nodes.pop(point_node_key, None)
                    self._resolved_node_ids.pop(point_node_key, None)
        await self._clear_default_device_async(device_id)
        # 节点删除操作（网络IO）在锁外执行，避免持锁时间过长
        if nodes:
            point_nodes = nodes.get("points", {})
            for _point_name, point_node in point_nodes.items():
                try:
                    await point_node.delete()
                except Exception as e:
                    logger.warning("OPC-UA point node delete error: %s", e)
            folder_node = nodes.get("folder")
            if folder_node:
                try:
                    await folder_node.delete()
                except Exception as e:
                    logger.warning("OPC-UA folder node delete error: %s", e)
        logger.info("OPC-UA device removed: %s", device_id)
        self._log_debug("system", "device_remove",
                        msg("opcua", "device_removed", id=device_id),
                        device_id=device_id)

    async def read_points(self, device_id: str) -> list[PointValue]:
        behavior = self._behaviors.get(device_id)
        if not behavior:
            return []
        config = self._device_configs.get(device_id)
        if not config:
            return []
        now = time.time()
        result = []
        for point in config.points:
            value = behavior.get_value(point.name)
            point_key = f"{device_id}.{point.name}"
            qcode = self._point_qualities.get(point_key, int(QualityCode.GOOD))
            qstr = QualitySystem.to_string(QualityCode(qcode))
            result.append(PointValue(
                name=point.name,
                value=value,
                timestamp=now,
                quality=qstr,
                quality_code=qcode,
            ))
        return result

    async def write_point(self, device_id: str, point_name: str, value: Any) -> bool:
        behavior = self._behaviors.get(device_id)
        if not behavior:
            logger.warning("OPC-UA write_point: behavior not found for device %s", device_id)
            return False

        # 检查点位是否存在且可写
        config = self._device_configs.get(device_id)
        if config:
            point = next((p for p in config.points if p.name == point_name), None)
            if point is None:
                logger.warning("OPC-UA write_point: point '%s' not found on device %s", point_name, device_id)
                return False
            if point.access not in ("w", "rw"):
                logger.warning("OPC-UA write_point: point '%s' is read-only on device %s", point_name, device_id)
                return False

        # 更新协议层 behavior 内部状态
        success = behavior.on_write(point_name, value)
        if success:
            # 同步写入值到 OPC-UA 节点
            point_node_key = f"{device_id}.{point_name}"
            node = self._point_nodes.get(point_node_key)
            if node:
                try:
                    # FIXED: 使用 asyncua Variant 明确指定类型，避免 BadTypeMismatch 错误
                    from asyncua import ua as asyncua_ua
                    data_type = self._point_types.get(point_node_key, "float32")
                    type_map = {
                        "bool": asyncua_ua.VariantType.Boolean,
                        "int16": asyncua_ua.VariantType.Int16,
                        "uint16": asyncua_ua.VariantType.UInt16,
                        "int32": asyncua_ua.VariantType.Int32,
                        "uint32": asyncua_ua.VariantType.UInt32,
                        "float32": asyncua_ua.VariantType.Float,
                        "float64": asyncua_ua.VariantType.Double,
                        "string": asyncua_ua.VariantType.String,
                    }
                    variant_type = type_map.get(data_type, asyncua_ua.VariantType.Double)
                    await node.set_value(asyncua_ua.Variant(value, VariantType=variant_type))
                except Exception as e:
                    logger.warning("OPC-UA write node value error for %s.%s: %s", device_id, point_name, e)
                    _swallowed = False
                    return _swallowed

            # 通过 on_write 回调传播到 DeviceInstance，确保内部状态一致
            if self._on_write:
                try:
                    await self._on_write(device_id, point_name, value)
                except Exception as e:
                    logger.warning("OPC-UA write_point: on_write callback error for %s.%s: %s", device_id, point_name, e)
        else:
            logger.warning("OPC-UA write_point: behavior.on_write returned False for %s.%s (value=%s)", device_id, point_name, value)
        return success

    async def _sync_values_loop(self) -> None:  # FIXED-P0: 动态值同步到OPC-UA节点，使订阅客户端能收到数据变更通知
        from asyncua import ua as asyncua_ua
        type_map = {
            "bool": asyncua_ua.VariantType.Boolean,
            "int16": asyncua_ua.VariantType.Int16,
            "uint16": asyncua_ua.VariantType.UInt16,
            "int32": asyncua_ua.VariantType.Int32,
            "uint32": asyncua_ua.VariantType.UInt32,
            "float32": asyncua_ua.VariantType.Float,
            "float64": asyncua_ua.VariantType.Double,
            "string": asyncua_ua.VariantType.String,
        }
        while self._status == ProtocolStatus.RUNNING:
            try:
                for device_id, behavior in dict(self._behaviors).items():
                    config = self._device_configs.get(device_id)
                    if not config:
                        continue
                    for point in config.points:
                        if hasattr(point, 'generator_type') and point.generator_type.value == "fixed":
                            continue
                        point_node_key = f"{device_id}.{point.name}"
                        node = self._point_nodes.get(point_node_key)
                        if not node:
                            continue
                        try:
                            value = behavior.get_value(point.name)
                            data_type = self._point_types.get(point_node_key, "float32")
                            variant_type = type_map.get(data_type, asyncua_ua.VariantType.Double)
                            # 获取质量码，默认 GOOD
                            qcode_int = self._point_qualities.get(point_node_key, int(QualityCode.GOOD))
                            # 使用 DataValue 设置值和 OPC UA StatusCode
                            # FIX: 使用 set_value 而非 write_value，确保触发 OPC UA 订阅通知
                            # asyncua 的 write_value 不会触发 MonitoredItem 通知，
                            # 导致 Kepware 等订阅客户端收不到数据变更
                            dv = _make_datavalue(value, variant_type, qcode_int, datetime.datetime.now(datetime.timezone.utc))
                            await node.set_value(dv)
                        except Exception as e:
                            logger.debug("_sync_values_loop: ignored exception: %s", e)
                            _report_sync_error(f"sync-loop:{device_id}.{point.name}",
                                               f"OPC-UA sync value error for {device_id}.{point.name}: {e}")
            except Exception as e:
                logger.warning("OPC-UA sync loop error: %s", e)
            await asyncio.sleep(self._sync_interval)

    def set_point_quality(self, device_id: str, point_name: str, quality_code: int) -> None:
        """设置点位质量码（供引擎/外部系统调用）。

        :param device_id: 设备 ID
        :param point_name: 点位名称
        :param quality_code: OPC UA QualityCode 整数值
        """
        self._point_qualities[f"{device_id}.{point_name}"] = quality_code

    def set_device_quality(self, device_id: str, quality_code: int) -> None:
        """设置设备下所有点位的质量码。

        :param device_id: 设备 ID
        :param quality_code: OPC UA QualityCode 整数值
        """
        config = self._device_configs.get(device_id)
        if not config:
            return
        for point in config.points:
            self._point_qualities[f"{device_id}.{point.name}"] = quality_code

    async def sync_point_value(self, device_id: str, point_name: str, value: Any) -> None:
        """内部同步：将引擎 tick 生成的值同步到 OPC-UA 节点，绕过访问控制检查。

        引擎 tick 循环调用此方法将动态生成的值写入 OPC-UA 节点，
        确保非固定生成器的值能被 Kepware 等订阅客户端实时读到。
        使用 set_value 确保触发 OPC UA 订阅通知（MonitoredItem 通知）。
        """
        behavior = self._behaviors.get(device_id)
        if not behavior:
            return
        # 更新 behavior 内部值（不冻结生成器）
        behavior.set_value(point_name, value)
        # 同步写入到 OPC-UA 节点
        point_node_key = f"{device_id}.{point_name}"
        node = self._point_nodes.get(point_node_key)
        if node:
            try:
                from asyncua import ua as asyncua_ua
                data_type = self._point_types.get(point_node_key, "float32")
                type_map = {
                    "bool": asyncua_ua.VariantType.Boolean,
                    "int16": asyncua_ua.VariantType.Int16,
                    "uint16": asyncua_ua.VariantType.UInt16,
                    "int32": asyncua_ua.VariantType.Int32,
                    "uint32": asyncua_ua.VariantType.UInt32,
                    "float32": asyncua_ua.VariantType.Float,
                    "float64": asyncua_ua.VariantType.Double,
                    "string": asyncua_ua.VariantType.String,
                }
                variant_type = type_map.get(data_type, asyncua_ua.VariantType.Double)
                qcode_int = self._point_qualities.get(point_node_key, int(QualityCode.GOOD))
                dv = _make_datavalue(value, variant_type, qcode_int, datetime.datetime.now(datetime.timezone.utc))
                await node.set_value(dv)
            except Exception as e:
                logger.debug("sync_point_value: ignored exception: %s", e)
                _report_sync_error(f"sync-point:{device_id}.{point_name}",
                                   f"OPC-UA sync_point_value error for {device_id}.{point_name}: {e}")

    def get_config_schema(self) -> dict[str, Any]:
        return {
            "type": "object",
            "properties": {
                "host": {
                    "type": "string",
                    "default": "0.0.0.0",
                    "description": desc("listen_address")},
                "port": {
                    "type": "integer",
                    "default": 4840,
                    "description": desc("listen_port")},
                "security_mode": {
                    "type": "string",
                    "default": "None",
                    "enum": ["None", "Sign", "SignAndEncrypt"],
                    "description": desc("security_mode")},
                "security_policy": {
                    "type": "string",
                    "default": "None",
                    # FIXED-P0: 扩展支持 Modern 安全策略
                    "enum": ["None", "Basic128Rsa15", "Basic256Sha256", "Aes128Sha256RsaOaep", "Aes256Sha256RsaPss"],
                    "description": desc("security_policy", "OPC-UA security policy: None/Sign/SignAndEncrypt")},
                "certificate_path": {
                    "type": "string",
                    "default": "",
                    "description": desc("server_cert_path")},
                "private_key_path": {
                    "type": "string",
                    "default": "",
                    "description": desc("server_key_path")},
                "cert_dir": {
                    "type": "string",
                    "default": "",
                    "description": desc("cert_store_dir")},
            },
        }

    async def _create_opcua_device(self, config: DeviceConfig) -> None:
        if not self._server:
            return
        behavior = self._behaviors.get(config.id)

        # FIX: 使用全局命名空间索引 self._idx 作为默认值，避免注册额外命名空间导致索引不匹配
        # 模板地址通常写 ns=2（因为 start() 中注册的第一个命名空间索引为 2）
        # 只有当用户显式配置了不同的 namespace URI 时才注册新命名空间
        ns_uri = self._device_namespaces.get(config.id, "protoforge")
        if ns_uri == "protoforge" or ns_uri == "urn:protoforge:simulation":
            device_idx = self._idx
        else:
            try:
                device_idx = await self._server.register_namespace(ns_uri)
            except AttributeError:
                try:
                    device_idx = await self._server.nodes.namespace.add(ns_uri)
                except AttributeError:
                    device_idx = await self._server.get_namespace_index(ns_uri)
        logger.info("OPC-UA device %s using namespace index %d (uri=%s)", config.id, device_idx, ns_uri)

        try:
            device_folder = await self._server.nodes.objects.add_object(
                device_idx, config.name
            )
        except Exception as e:
            logger.exception("Failed to create OPC-UA device folder for %s: %s", config.id, e)
            _swallowed = None
            return _swallowed
        point_nodes = {}
        if not ASYNCUA_AVAILABLE:
            logger.warning("asyncua not available, cannot create OPC-UA device nodes")
            return
        from asyncua import ua
        type_map = {
            "bool": ua.VariantType.Boolean,
            "int16": ua.VariantType.Int16,
            "uint16": ua.VariantType.UInt16,
            "int32": ua.VariantType.Int32,
            "uint32": ua.VariantType.UInt32,
            "float32": ua.VariantType.Float,
            "float64": ua.VariantType.Double,
            "string": ua.VariantType.String,
        }
        for point in config.points:
            try:
                value = behavior.get_value(point.name) if behavior else 0
                variant_type = type_map.get(point.data_type.value)
                if variant_type:
                    node_id_str = point.address if point.address else point.name
                    parsed_ns, parsed_id, is_numeric = _parse_node_id(node_id_str, device_idx)
                    # FIXED(v1.6.23): 地址即路径 —— 标识符含 '/' 时按层级自动创建
                    # 模块文件夹节点（如 CPU/State → 设备文件夹/CPU/State），
                    # 支持 PLC 下再分不同模块的多级节点结构
                    _id_str = str(parsed_id)
                    _var_parent = device_folder
                    _bname_text = _id_str if node_id_str.startswith('ns=') else point.name
                    if '/' in _id_str:
                        _segs = [s for s in _id_str.split('/') if s]
                        if len(_segs) > 1:
                            _var_parent = await self._ensure_folder_path(
                                device_folder, config.id, _segs[:-1], parsed_ns)
                            _bname_text = _segs[-1]
                    # FIX: NodeId 唯一化 - 仅对非 ns= 格式的地址加设备ID前缀避免多设备冲突。
                    # 当用户显式指定 ns=X;s=Y 时，直接使用该 NodeId，不加前缀，
                    # 确保 EdgeLite 等外部客户端可以用模板中配置的地址直接访问节点。
                    if not node_id_str.startswith('ns='):
                        unique_id = f"{config.id}.{point.name}"
                        ua_node_id = ua.NodeId(unique_id, parsed_ns, ua.NodeIdType.String)
                        ua_bname = ua.QualifiedName(_bname_text, parsed_ns)
                    else:
                        if is_numeric:
                            ua_node_id = ua.NodeId(int(parsed_id), parsed_ns, ua.NodeIdType.Numeric)
                        else:
                            ua_node_id = ua.NodeId(str(parsed_id), parsed_ns, ua.NodeIdType.String)
                        ua_bname = ua.QualifiedName(_bname_text, parsed_ns)
                    try:
                        if variant_type:
                            node = await _var_parent.add_variable(
                                ua_node_id, ua_bname, ua.Variant(value, VariantType=variant_type)
                            )
                        else:
                            node = await _var_parent.add_variable(
                                ua_node_id, ua_bname, value
                            )
                    except Exception as create_err:
                        # fallback: 自动分配 NodeId，用 point.name 作为 BrowseName
                        logger.warning("OPC-UA add_variable failed for %s.%s (id=%s): %s, auto-assigning NodeId",
                                       config.id, point.name, parsed_id, create_err)
                        node = await device_folder.add_variable(
                            device_idx, point.name, ua.Variant(value, VariantType=variant_type)
                        )
                else:
                    node_id_str = point.address if point.address else point.name
                    parsed_ns, parsed_id, is_numeric = _parse_node_id(node_id_str, device_idx)
                    # FIXED(v1.6.23): 字符串数据类型同样支持地址即路径分级
                    _id_str = str(parsed_id)
                    _var_parent = device_folder
                    _bname_text = _id_str if node_id_str.startswith('ns=') else point.name
                    if '/' in _id_str:
                        _segs = [s for s in _id_str.split('/') if s]
                        if len(_segs) > 1:
                            _var_parent = await self._ensure_folder_path(
                                device_folder, config.id, _segs[:-1], parsed_ns)
                            _bname_text = _segs[-1]
                    if is_numeric:
                        ua_node_id = ua.NodeId(int(parsed_id), parsed_ns, ua.NodeIdType.Numeric)
                    else:
                        ua_node_id = ua.NodeId(str(parsed_id), parsed_ns, ua.NodeIdType.String)
                    ua_bname = ua.QualifiedName(_bname_text, parsed_ns)
                    try:
                        node = await _var_parent.add_variable(
                            ua_node_id, ua_bname, value
                        )
                    except Exception as create_err:
                        logger.warning("OPC-UA add_variable failed for %s.%s (ns=%d, id=%s): %s, trying point.name as bname",
                                       config.id, point.name, parsed_ns, parsed_id, create_err)
                        ua_bname_fb = ua.QualifiedName(point.name, parsed_ns)
                        try:
                            node = await device_folder.add_variable(
                                ua_node_id, ua_bname_fb, value
                            )
                        except Exception as e:
                            logger.debug("_create_opcua_device: ignored exception: %s", e)
                            node = await device_folder.add_variable(
                                device_idx, point.name, value
                            )
                if point.access and "w" in point.access:
                    await node.set_writable()
                try:
                    await self._server.historize_node_data_change(node)
                except Exception as hist_err:
                    logger.debug("OPC-UA historize_node_data_change failed (point=%s): %s", point.name, hist_err)
                point_nodes[point.name] = node
                self._point_nodes[f"{config.id}.{point.name}"] = node
                # 登记"设备创建后客户端真正该访问的 NodeId"（含 fallback 路径），界面一键复制用
                try:
                    self._resolved_node_ids[f"{config.id}.{point.name}"] = node.nodeid.to_string()
                except Exception:
                    self._resolved_node_ids[f"{config.id}.{point.name}"] = str(getattr(node, "nodeid", point.address))
                self._point_types[f"{config.id}.{point.name}"] = point.data_type.value
                # FIX: 记录实际创建的 NodeId，方便用户排查
                actual_nid = node.nodeid
                logger.info("OPC-UA node created: %s.%s -> NodeId=%s (BrowseName=%s)",
                            config.id, point.name, actual_nid, point.name)
            except Exception as e:
                logger.warning("Failed to create OPC-UA point %s.%s: %s", config.id, point.name, e)
        self._device_nodes[config.id] = {"folder": device_folder, "points": point_nodes}
