"""Application configuration using pydantic-settings with env var support."""

import contextlib
import logging
import os
import secrets
import sys
import threading
from pathlib import Path
from typing import Any

from pydantic import field_validator
from pydantic_settings import BaseSettings

logger = logging.getLogger(__name__)

# FIXED(v1.6.0): .env 路径走 app_root（冻结模式 = exe 旁），与数据目录同处，
# 原包相对路径在 PyInstaller 下会读写只读的 _internal
_ENV_FILE = Path(__file__).parent.parent / ".env"
try:
    from protoforge.core.paths import app_root as _app_root
    _ENV_FILE = _app_root() / ".env"
except Exception as e:  # pragma: no cover - paths 模块不可用时退回原行为
    logger.debug("<module>: ignored exception: %s", e)
    pass


class Settings(BaseSettings):
    # SEC-10: 默认仅监听本机回环地址，避免管理口与 31 处协议服务默认全网卡暴露。
    # Docker/服务器部署通过 PROTOFORGE_HOST=0.0.0.0 显式开放。
    host: str = "127.0.0.1"
    port: int = 8000
    db_path: str = "data/protoforge.db"
    jwt_secret: str = ""
    demo_mode: bool = False
    log_level: str = "info"
    cors_origins: str = ""  # FIXED: default empty for security; set PROTOFORGE_CORS_ORIGINS for production
    no_auth: bool = False
    admin_password: str = ""  # FIXED: default empty; auto-generates random password if unset
    reset_admin_password: bool = False  # 设为 true 时，启动时用 PROTOFORGE_ADMIN_PASSWORD 重置 admin 密码
    # SEC-01: 默认关闭自助注册。需要开放时设 PROTOFORGE_ALLOW_REGISTRATION=true，
    # 或由管理员在「用户管理」中创建账号。
    allow_registration: bool = False
    # SEC-02: 可信反向代理列表（逗号分隔）。仅当直连 IP 在列表内时才解析
    # X-Forwarded-For，防止伪造该请求头绕过限流。
    trusted_proxies: str = ""
    # SEC-07: 自更新镜像主机白名单（逗号分隔）。配置 PROTOFORGE_UPDATE_MIRROR 时，
    # 镜像主机名必须出现在此列表中，否则回退官方源（防止任意 https 恶意镜像）。
    trusted_mirrors: str = ""
    # SEC-08: 报文转发/集成目标是否允许内网地址。默认禁止，防止 SSRF 探测内网与云元数据。
    forward_allow_private: bool = False
    grpc_port: int = 0  # 0 = gRPC disabled; set to a positive port (e.g. 50051) to activate
    failover_role: str = ""
    failover_primary: str = ""
    failover_standby: str = ""
    failover_interval: int = 10

    influxdb_url: str = ""
    influxdb_token: str = ""
    influxdb_org: str = "default"
    influxdb_bucket: str = "protoforge"

    edgelite_url: str = ""
    edgelite_username: str = "admin"
    edgelite_password: str = ""
    protoforge_public_host: str = ""
    tick_interval: float = 1.0

    access_token_expires: int = 1800  # 30 minutes (security best practice)
    refresh_token_expires: int = 604800
    max_login_attempts: int = 5
    lockout_duration: int = 300
    min_password_length: int = 8  # FIXED: raised from 4 to 8 for security

    http_timeout: float = 10.0
    http_timeout_short: float = 5.0
    http_timeout_long: float = 30.0

    # PERF-06: 内存热缓冲默认从 50000 降至 1000——完整历史可直接查询数据库，
    # 常驻 5 万条 AuditEntry 对象在长时间高频运行下白白占用数十 MB 内存
    audit_max_entries: int = 1000
    event_bus_max_history: int = 5000
    event_bus_subscriber_queue: int = 1000
    log_bus_max_entries: int = 10000
    log_bus_subscriber_queue: int = 1000
    recorder_max_messages: int = 100000
    recorder_max_message_size: int = 1024 * 1024  # 1MB
    recorder_queue_size: int = 50000
    webhook_queue_size: int = 5000
    webhook_rate_limit_seconds: float = 5.0
    webhook_auto_disable_threshold: int = 50
    forward_queue_size: int = 10000
    forward_batch_size: int = 100
    forward_flush_interval: float = 5.0
    forward_retry_count: int = 3
    generator_max_complexity: int = 5000
    generator_max_memory_kb: int = 50_000
    generator_max_list_size: int = 10_000
    generator_max_string_length: int = 10_000
    generator_max_range_size: int = 100_000
    generator_max_call_args: int = 10
    failover_max_failures: int = 3
    test_max_reports: int = 1000
    rate_limit_max_requests: int = 100
    rate_limit_window_seconds: int = 60
    rate_limit_auth_max_requests: int = 10
    rate_limit_auth_window_seconds: int = 60

    modbus_tcp_port: int = 5020
    modbus_rtu_port: str = "COM1" if sys.platform == "win32" else "/dev/ttyUSB0"
    modbus_rtu_host: str = ""  # FIXED: modbus_rtu_host默认值与modbus_rtu_port重复(均为COM1/ttyUSB0)，改为空字符串表示未配置
    opcua_port: int = 4840
    mqtt_port: int = 1883
    http_port: int = 18080  # 8080 与 EdgeLite Go API 默认端口冲突，同机联调必撞
    gb28181_port: int = 5060
    bacnet_port: int = 47808
    s7_port: int = 102
    mc_port: int = 5000
    fins_port: int = 9600
    ab_port: int = 44818
    opcda_port: int = 51340
    fanuc_port: int = 8193
    mtconnect_port: int = 7878
    toledo_port: int = 1701
    profinet_port: int = 34964
    ethercat_port: int = 34980
    iec104_port: int = 2404
    iec61850_port: int = 1020  # v1.22.10: 102 与 Siemens S7 冲突（同特权端口），改 1020
    coap_port: int = 5683
    dds_port: int = 7400
    dlt645_port: int = 37120
    cjt188_port: int = 37121
    dnp3_port: int = 20000  # v1.16.0: DNP3 TCP outstation
    custom_tcp_port: int = 38000
    custom_udp_port: int = 38001
    s7plus_port: int = 10202
    mewtocol_port: int = 2049
    ads_port: int = 48898  # v1.19.0: Beckhoff ADS/AMS router
    atlas_open_port: int = 4545  # v1.19.0: Atlas Copco Open Protocol
    dlt698_port: int = 8899  # v1.19.0: DL/T 698.45 面向对象电表协议

    # FIXED: 添加配置验证器
    @field_validator("port")
    @classmethod
    def validate_port(cls, v: int) -> int:
        if v < 1 or v > 65535:
            raise ValueError(f"port must be between 1 and 65535, got {v}")
        return v

    @field_validator("grpc_port")
    @classmethod
    def validate_grpc_port(cls, v: int) -> int:
        if v < 0 or v > 65535:
            raise ValueError(f"grpc_port must be between 0 and 65535, got {v}")
        return v

    @field_validator("log_level")
    @classmethod
    def validate_log_level(cls, v: str) -> str:
        valid_levels = {"debug", "info", "warning", "error", "critical"}
        if v.lower() not in valid_levels:
            raise ValueError(f"log_level must be one of {valid_levels}, got {v}")
        return v.lower()

    @field_validator("edgelite_url")
    @classmethod
    def validate_edgelite_url(cls, v: str) -> str:
        if v and not v.startswith(("http://", "https://")):
            raise ValueError(f"edgelite_url must start with http:// or https://, got {v}")
        return v

    @field_validator("tick_interval")
    @classmethod
    def validate_tick_interval(cls, v: float) -> float:
        if v <= 0:
            raise ValueError(f"tick_interval must be positive, got {v}")
        if v > 60:
            raise ValueError(f"tick_interval must be at most 60 seconds, got {v}")
        return v

    @field_validator("min_password_length")
    @classmethod
    def validate_min_password_length(cls, v: int) -> int:
        if v < 4:
            raise ValueError(f"min_password_length must be at least 4, got {v}")
        if v > 128:
            raise ValueError(f"min_password_length must be at most 128, got {v}")
        return v

    @field_validator("http_timeout", "http_timeout_short", "http_timeout_long")
    @classmethod
    def validate_http_timeout(cls, v: float) -> float:
        if v <= 0:
            raise ValueError(f"http_timeout must be positive, got {v}")
        if v > 300:
            raise ValueError(f"http_timeout must be at most 300 seconds, got {v}")
        return v

    @property
    def protocol_ports(self) -> dict[str, Any]:
        return {
            "modbus_tcp": {"port": self.modbus_tcp_port, "host": self.host},
            "modbus_rtu": {"port": self.modbus_rtu_port, "host": self.modbus_rtu_host},
            "opcua": {"port": self.opcua_port, "host": self.host},
            "mqtt": {"port": self.mqtt_port, "host": self.host},
            "http": {"port": self.http_port, "host": self.host},
            "gb28181": {"port": self.gb28181_port, "host": self.host},
            "bacnet": {"port": self.bacnet_port, "host": self.host},
            "s7": {"port": self.s7_port, "host": self.host},
            "mc": {"port": self.mc_port, "host": self.host},
            "fins": {"port": self.fins_port, "host": self.host},
            "ab": {"port": self.ab_port, "host": self.host},
            "opcda": {"port": self.opcda_port, "host": self.host},
            "fanuc": {"port": self.fanuc_port, "host": self.host},
            "mtconnect": {"port": self.mtconnect_port, "host": self.host},
            "toledo": {"port": self.toledo_port, "host": self.host},
            "profinet": {"port": self.profinet_port, "host": self.host},
            "ethercat": {"port": self.ethercat_port, "host": self.host},
            "iec104": {"port": self.iec104_port, "host": self.host},
            "iec61850": {"port": self.iec61850_port, "host": self.host},
            "coap": {"port": self.coap_port, "host": self.host},
            "dds": {"port": self.dds_port, "host": self.host},
            "dlt645": {"port": self.dlt645_port, "host": self.host},
            "cjt188": {"port": self.cjt188_port, "host": self.host},
            "dnp3": {"port": self.dnp3_port, "host": self.host},
            "custom_tcp": {"port": self.custom_tcp_port, "host": self.host},
            "custom_udp": {"port": self.custom_udp_port, "host": self.host},
            "s7plus": {"port": self.s7plus_port, "host": self.host},
            "mewtocol": {"port": self.mewtocol_port, "host": self.host},
            "ads": {"port": self.ads_port, "host": self.host},
            "atlas_open": {"port": self.atlas_open_port, "host": self.host},
            "dlt698": {"port": self.dlt698_port, "host": self.host},
        }

    model_config = {
        "env_prefix": "PROTOFORGE_",
        "env_file": str(_ENV_FILE),
        "env_file_encoding": "utf-8",
        "extra": "ignore",
    }


_settings: Settings | None = None
_settings_overrides: dict[str, Any] = {}
_settings_lock = threading.RLock()


def get_settings() -> Settings:
    global _settings
    with _settings_lock:
        if _settings is None:
            _settings = Settings()
            if not _settings.jwt_secret:
                # JWT_SECRET 为空时，尝试从持久化文件加载（防止重启后 token 全部失效 → 401）
                # ARCH-03: 收敛到 core.secret_store 单一实现，临时文件 + os.replace 原子落盘
                from protoforge.core.paths import app_root as _app_root
                from protoforge.core.secret_store import load_or_create_secret
                _jwt_file = _app_root() / "data" / ".jwt_secret"
                if not _jwt_file.exists():
                    _jwt_file.parent.mkdir(parents=True, exist_ok=True)
                _settings.jwt_secret = load_or_create_secret(_jwt_file)
            if _settings_overrides:
                for key, value in _settings_overrides.items():
                    if hasattr(_settings, key):
                        setattr(_settings, key, value)
    return _settings


def _validate_setting(key: str, value: Any) -> str | None:
    if key == "port" or key == "http_port":
        try:
            p = int(value)
            if not (1 <= p <= 65535):
                return f"Port must be between 1 and 65535, got: {p}"  # FIXED: hardcoded Chinese
        except (ValueError, TypeError):
            return f"Port must be an integer, got: {value}"  # FIXED: hardcoded Chinese
    if key.endswith("_port") and key != "modbus_rtu_port":
        try:
            p = int(value)
            if not (1 <= p <= 65535):
                return f"Port must be between 1 and 65535, got: {p}"  # FIXED: hardcoded Chinese
            # FIXED: 端口冲突校验 — 检查新端口是否与已有协议端口冲突
            conflict = _check_port_conflict(key, p)
            if conflict:
                return f"Port {p} conflicts with {conflict}"
        except (ValueError, TypeError):
            return f"Port must be an integer, got: {value}"  # FIXED: hardcoded Chinese
    if key == "log_level":
        valid_levels = {"debug", "info", "warning", "error", "critical"}
        if str(value).lower() not in valid_levels:
            return f"Log level must be one of {', '.join(valid_levels)}, got: {value}"  # FIXED: hardcoded Chinese
    if key == "tick_interval":
        try:
            v = float(value)
        except (TypeError, ValueError):
            return f"tick_interval must be a number, got: {value}"  # FIXED: hardcoded Chinese
        if v <= 0 or v > 60:
            return "tick_interval must be > 0 and <= 60 seconds (0.05~0.5 for high-frequency data)"  # FIXED: hardcoded Chinese
    if key == "host" and value and (not isinstance(value, str) or not value.strip()):
        return "Host address cannot be empty"  # FIXED: hardcoded Chinese
    return None


def _check_port_conflict(current_key: str, port: int) -> str | None:
    """Check if port conflicts with any other configured protocol port."""
    s = get_settings()
    port_keys = [attr for attr in dir(s) if attr.endswith("_port") and attr != "modbus_rtu_port" and attr != current_key]
    for pk in port_keys:
        try:
            existing = int(getattr(s, pk, 0))
            if existing == port:
                return pk
        except (ValueError, TypeError):
            continue
    return None


class ConfigValidationError(Exception):
    def __init__(self, errors: list[str]):
        self.errors = errors
        super().__init__("; ".join(errors))


# v1.6.0: 白名单提升为模块级常量（单一事实源，测试直接 import 对比，
# 不再从函数源码反解）。新增可运行时更新的设置项时在此登记。
UPDATABLE_SETTINGS_KEYS = frozenset({
    "host", "port", "db_path", "demo_mode",
    "log_level", "cors_origins", "tick_interval",
    "influxdb_url", "influxdb_token", "influxdb_org", "influxdb_bucket",
    "edgelite_url", "edgelite_username", "edgelite_password",
    "protoforge_public_host",
    # v1.25.0: 安全相关可运行时更新项（更新走两阶段校验 + 换行符拒绝）
    "allow_registration", "trusted_proxies", "forward_allow_private",
    # v1.25.4 (SEC-07): 自更新可信镜像主机白名单
    "trusted_mirrors",
})


def update_settings(updates: dict[str, Any]) -> dict[str, Any]:
    global _settings, _settings_overrides
    s = get_settings()
    changed = {}
    errors = []
    allowed_keys = UPDATABLE_SETTINGS_KEYS
    with _settings_lock:
        # FIXED(v1.4.1): 前端"系统设置→协议端口"以 protocol_ports 字典提交（GET /settings 也按字典返回），
        # 但下方循环只接受 {proto}_port 形式的键——该字典此前被静默丢弃，导致用户反馈
        # "协议端口修改保存不生效"（界面提示保存成功，实际未入库）。在此展开为
        # 逐协议 {proto}_port 键，走统一的校验/冲突检查/持久化。
        if isinstance(updates.get("protocol_ports"), dict):
            updates = {**updates}
            proto_ports = updates.pop("protocol_ports")
            for proto, value in proto_ports.items():
                field = f"{proto}_port"
                if hasattr(s, field):
                    try:
                        updates[field] = int(value)
                    except (TypeError, ValueError):
                        updates[field] = value  # 非数字交由下方校验给出明确报错
        # BUG-02: 两阶段提交——先完成全部字段校验，全部通过后才写内存单例。
        # 此前边校验边改内存，第二个字段校验失败时第一个字段已被脏改且不回滚，
        # 造成"界面提示保存失败但部分设置已生效"的诡异状态。
        validated: dict[str, Any] = {}
        for key, value in updates.items():
            if key.endswith("_port") or key in allowed_keys:
                if value == "***":
                    continue
                # BUG-02: 拒绝包含换行符的值，防止向 .env 注入额外环境变量
                if isinstance(value, str) and ("\n" in value or "\r" in value):
                    errors.append(f"{key}: newlines are not allowed in setting values")
                    continue
                validation_error = _validate_setting(key, value)
                if validation_error:
                    errors.append(validation_error)
                    continue
                validated[key] = value
        if errors:
            raise ConfigValidationError(errors)
        for key, value in validated.items():
            _settings_overrides[key] = value
            if hasattr(s, key):
                old_val = getattr(s, key)
                if old_val != value:
                    setattr(s, key, value)
                    changed[key] = {"old": old_val, "new": value}
        _save_env()
    return changed


def _save_env() -> None:
    """Save settings overrides to .env file."""
    with _settings_lock:
        prefix = "PROTOFORGE_"
        lines = []
        try:
            overrides_snapshot = dict(_settings_overrides)
            if _ENV_FILE.exists():
                content = _ENV_FILE.read_text(encoding="utf-8")
                content = content.replace("\r\n", "\n")
                for line in content.splitlines():
                    if "=" in line:
                        key = line.split("=", 1)[0].strip()
                        field_name = key[len(prefix):].lower() if key.startswith(prefix) else key.lower()
                        if field_name in overrides_snapshot:
                            lines.append(f"{key}={overrides_snapshot[field_name]}")
                        else:
                            lines.append(line)
                    else:
                        lines.append(line)

            existing_keys = set()
            for line in lines:
                if "=" in line:
                    existing_keys.add(line.split("=", 1)[0].strip())

            for key, value in overrides_snapshot.items():
                env_key = f"{prefix}{key.upper()}"
                if env_key not in existing_keys:
                    lines.append(f"{env_key}={value}")

            _ENV_FILE.parent.mkdir(parents=True, exist_ok=True)
            # BUG-02: 临时文件 + os.replace 原子写入，避免并发/中断产生半写入的 .env；
            # 值已在校验层拒绝换行，此处再做一次防御性剥离。
            safe_lines = []
            for line in lines:
                key_part, _, value_part = line.partition("=")
                safe_lines.append(f"{key_part}={str(value_part).replace(chr(10), ' ').replace(chr(13), ' ')}" if "=" in line else line)
            tmp_path = _ENV_FILE.with_suffix(".env.tmp")
            tmp_path.write_text("\n".join(safe_lines) + "\n", encoding="utf-8")
            os.replace(str(tmp_path), str(_ENV_FILE))
        except (OSError, PermissionError) as e:
            logger.warning("Failed to save .env file: %s", e)


def get_protocol_port_map() -> dict[str, Any]:
    return get_settings().protocol_ports


def get_all_settings_dict() -> dict[str, Any]:
    s = get_settings()
    return {
        "host": s.host,
        "port": s.port,
        "db_path": s.db_path,
        "demo_mode": s.demo_mode,
        "log_level": s.log_level,
        "tick_interval": s.tick_interval,
        "cors_origins": s.cors_origins,
        "influxdb_url": s.influxdb_url,
        "influxdb_token": "***" if s.influxdb_token else "",
        "influxdb_org": s.influxdb_org,
        "influxdb_bucket": s.influxdb_bucket,
        "edgelite_url": s.edgelite_url,
        "edgelite_username": s.edgelite_username,
        "edgelite_password": "***" if s.edgelite_password else "",
        "protoforge_public_host": s.protoforge_public_host or "",
        # NEW-02: 回显 v1.25.0 新增的 3 个安全开关，管理员在设置页可确认当前策略
        "allow_registration": s.allow_registration,
        "trusted_proxies": s.trusted_proxies or "",
        "forward_allow_private": s.forward_allow_private,
        "protocol_ports": {k: v["port"] for k, v in s.protocol_ports.items()},
    }
