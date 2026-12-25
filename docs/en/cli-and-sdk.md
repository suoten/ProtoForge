> [← Back to README](../../README.md) · [完整中文文档 / Full Chinese docs](../../README_zh-CN.md)

# CLI & SDK

## 🛠 CLI Commands

| Command | Description |
| --- | --- |
| `protoforge run` | Start the service (`--host` / `--port` / `--reload` / `--log-level` / `--daemon`) |
| `protoforge demo` | Demo mode (auto-creates sample devices and scenarios; `--daemon` / `-d` runs in the background) |
| `protoforge stop` | Stop the background service (Linux / macOS only) |
| `protoforge init` | Initialize the data directory and default config (creates the `data/` directory and copies `.env` from `.env.example`) |
| `protoforge migrate` | Run database migrations (`--revision head`) |
| `protoforge test run` | Execute test plans (CI/CD integration; pass `--plan` to select a plan, `--format junit/json/html` for the report) |
| `protoforge desktop` | Desktop mode: starts the service + opens the UI automatically + stays resident in the tray (`--port` / `--no-tray`) |
| `protoforge install-service` | Install as a Windows service (NSSM, auto-start on boot, requires admin) |
| `protoforge uninstall-service` | Stop and uninstall the Windows service (requires admin) |
| `protoforge doctor` | Environment self-check: port conflicts / privileged ports / dependency completeness / database writability / container topology, checked item by item (`--json` for attaching to issues) |
| `protoforge version` | Show the version number |
| `protoforge mcp` | MCP Server: let AI assistants connect directly to the simulator (stdio / streamable-http, v1.13.0) |

***

## 📊 Performance Benchmarks

| Scenario | Estimated value | Notes |
| --- | --- | --- |
| Modbus TCP concurrent connections | \~200 connections | Limited by file descriptors and memory |
| MQTT concurrent clients | \~500 connections | aMQTT performance is limited; use Mosquitto in production |
| OPC-UA concurrent sessions | \~50 sessions | asyncua has fairly high resource consumption |
| GB28181 RTP streams | \~10 streams | Limited by CPU and bandwidth |
| Memory usage (idle) | \~150MB | Base overhead of Python + FastAPI |
| Memory usage (100 devices) | \~500MB | Including protocol stacks and simulated data |
| CPU usage (idle) | <5% | Waiting for connections |
| CPU usage (100 active devices) | 30-60% | Depends on data update frequency |

> ⚠️ The values above are estimates; actual performance depends on hardware, protocol type, and data update frequency. Run benchmarks in your target environment.

***

## 📡 API Documentation

Once the backend is running, open the following URLs for the interactive API documentation (served directly on the backend port):

- **Swagger UI**: <http://localhost:8000/docs>
- **ReDoc**: <http://localhost:8000/redoc>

> This is the backend API documentation, not the frontend page. For the web UI, visit `http://localhost:8000` (same port as the backend).

***

## 📦 Python SDK

ProtoForge ships both synchronous and asynchronous Python SDK clients, covering all API features.

**Installation**:

```bash
pip install protoforge-sim
```

> ⚠️ **About the PyPI package name (since v1.12.0)**: the `protoforge` name on PyPI is taken by an unrelated project (a single release uploaded in 2026-02, unmaintained since). This project's PyPI distribution is named **`protoforge-sim`** — after installation the command line is still `protoforge` (`protoforge run` / `protoforge doctor`, etc., all commands unchanged), and Docker images and installing from source are unaffected. See [docs/pypi-setup.md](../../docs/pypi-setup.md) for the configuration that enables PyPI publishing.

**Quick start**:

```python
from protoforge.sdk import ProtoForgeClient

# Create a client
with ProtoForgeClient("http://localhost:8000") as client:
    # Log in
    client.login("admin", "admin")

    # List all protocols
    protocols = client.list_protocols()

    # Start the Modbus TCP protocol
    client.start_protocol("modbus_tcp")

    # Quickly create a device from a template
    device = client.quick_create("modbus-plc-controller", "Test PLC")

    # Read a device's data points
    points = client.read_points(device["id"])
    print(points)

    # Run the one-click test
    report = client.quick_test()
    print(report)
```

**Asynchronous client**:

```python
from protoforge.sdk import AsyncProtoForgeClient

async with AsyncProtoForgeClient("http://localhost:8000") as client:
    await client.login("admin", "admin")
    devices = await client.list_devices()
    print(devices)
```

**SDK methods at a glance** (70+ methods):

| Category | Methods | Description |
| --- | --- | --- |
| Authentication | `login`, `refresh_token`, `change_password` | JWT authentication token management |
| Protocols | `list_protocols`, `start_protocol`, `stop_protocol`, `get_protocol_config` | Protocol start/stop and configuration |
| Devices | `create_device`, `quick_create`, `read_points`, `write_point`, `update_device`, `delete_device` | Device CRUD + point read/write |
| Batch | `batch_create_devices`, `batch_start_devices`, `batch_stop_devices`, `batch_delete_devices` | Batch operations |
| Templates | `list_templates`, `search_templates`, `instantiate_template`, `create_template` | Template search and instantiation |
| Scenarios | `create_scenario`, `start_scenario`, `stop_scenario`, `export_scenario`, `import_scenario` | Scenario orchestration |
| Testing | `quick_test`, `create_test_case`, `run_tests`, `get_test_report` | Simulation testing |
| Forwarding | `add_forward_target`, `start_forward`, `stop_forward`, `get_forward_stats` | Data forwarding |
| Recording | `start_recording`, `stop_recording`, `replay_recording`, `export_recording` | Protocol record & replay |
| Integrations | `import_edgelite`, `import_pygbsentry`, `list_webhooks`, `add_webhook` | Third-party integrations |
| System | `get_settings`, `update_settings`, `setup_demo`, `get_setup_status` | System administration |

**Java SDK** (`sdk/java/ProtoForgeClient.java`):

```java
import io.github.suoten.protoforge.ProtoForgeClient;

public class Example {
    public static void main(String[] args) throws Exception {
        ProtoForgeClient client = new ProtoForgeClient("http://localhost:8000");
        client.login("admin", "admin");
        var devices = client.listDevices();
        System.out.println(devices);
    }
}
```

**Go SDK** (`sdk/go/protoforge/client.go`):

```go
package main

import (
    "fmt"
    "protoforge"
)

func main() {
    client := protoforge.NewClient("http://localhost:8000")
    client.Login("admin", "admin")
    devices, _ := client.ListDevices()
    fmt.Println(devices)
}
```

**C# SDK** (`sdk/csharp/ProtoForgeClient.cs`):

```csharp
using ProtoForge;

var client = new ProtoForgeClient("http://localhost:8000");
await client.LoginAsync("admin", "admin");
var devices = await client.ListDevicesAsync();
Console.WriteLine(devices);
```

***

## 📊 Monitoring Endpoints

| Endpoint | Format | Description |
| --- | --- | --- |
| `GET /health` | JSON | Health check (database status, active device count, protocol status) |
| `GET /metrics` | Prometheus | Standard metrics format (uptime, device count, forwarding/recording counters) |
| `GET /api/v1/forward/stats` | JSON | Data forwarding statistics |
| `GET /api/v1/recorder/stats` | JSON | Recording statistics |

***

## 🔒 Security Notes

ProtoForge has multiple layers of security built in:

- **Password security**: passwords are stored with bcrypt, automatically salted, resistant to rainbow-table attacks
- **JWT authentication**: access tokens are valid for 30 minutes, with refresh tokens for renewal
- **Login protection**: 5 consecutive failed logins lock the account for 5 minutes, preventing brute-force attacks
- **API rate limiting**: 100 requests/minute for normal endpoints, 10 requests/minute for authentication endpoints
- **Key management**: the JWT secret can be configured via environment variable; if unset, a random secret is generated

Before deploying to production, be sure to read [SECURITY.md](../../SECURITY.md) and complete the security hardening steps.

#### RBAC Role Permissions

| Role | Permissions | Accessible endpoints |
| --- | --- | --- |
| `admin` | System administrator with full permissions | All endpoints + user management + system settings |
| `operator` | Operations staff, can manage devices and protocols | Create/update/delete for devices/protocols/scenarios/forwarding/recordings |
| `user` | Regular user, can run tests | Read operations + create/update/delete for test cases/suites |
| `viewer` | Read-only user, can view data only | All GET endpoints |

#### Protocol Security Notes

| Protocol | Authentication | Encryption | Notes |
| --- | --- | --- | --- |
| HTTP | ✅ JWT + RBAC | ✅ HTTPS | API endpoints are fully protected by authentication |
| Modbus TCP | ❌ None | ❌ None | The protocol itself has no authentication; network isolation recommended |
| OPC-UA | ⚠️ Configurable | ⚠️ Configurable | Supports Sign/SignAndEncrypt modes; disabled by default in templates |
| MQTT | ⚠️ Configurable | ⚠️ Configurable | Supports username/password authentication; disabled by default in templates |
| GB28181 | ⚠️ Digest | ⚠️ SRTP configurable | SIP supports Digest authentication; SRTP encryption can be enabled for RTP streams |
| S7/MC/FINS/AB | ❌ None | ❌ None | Industrial protocols usually enforce access control on the PLC side |
| BACnet | ❌ None | ❌ None | BACnet/IP has no built-in authentication |

> ⚠️ Protocol security limitations under simulation match those of real devices. In production, protect the protocol ports with firewalls, VPNs, or network isolation.

#### Protocol Security Enhancements

| Protocol | Security feature | How to configure |
| --- | --- | --- |
| OPC-UA | ✅ Automatic certificate generation (RSA-2048, valid for 10 years) | Generated automatically when `security_mode=Sign`; you can also specify `certificate_path`/`private_key_path` |
| MQTT | ✅ TLS encrypted channel | Set `tls_enabled=true` + `tls_cert_path`/`tls_key_path` |
| GB28181 | ✅ SRTP encrypted transport | Set `srtp_enabled=true` |
| Record & replay | ✅ Encrypted storage of captured frames | Enable via `recorder.set_encryption_key("your-key")` |

***

## 💾 Database Backup & Restore

```bash
# Export a full backup (devices/scenarios/templates/tests/users/recordings/audit logs)
curl -H "Authorization: Bearer $TOKEN" \
  http://localhost:8000/api/v1/backup -o backup.json

# Restore a backup
curl -X POST -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" \
  -d @backup.json \
  http://localhost:8000/api/v1/backup/restore
```

> The backup file is standard JSON, so it can be version-controlled, diffed, and migrated across environments.

***

## 🔌 gRPC Remote Management

Set the `PROTOFORGE_GRPC_PORT` environment variable to enable the gRPC service:

```bash
PROTOFORGE_GRPC_PORT=50051 protoforge run
```

**15 RPC methods**:

| Method | Description |
| --- | --- |
| `GetHealth` | Health check |
| `ListDevices` / `GetDevice` / `CreateDevice` / `DeleteDevice` | Device management |
| `StartDevice` / `StopDevice` | Device start/stop |
| `ReadPoints` / `WritePoint` | Point read/write |
| `ListScenarios` / `StartScenario` / `StopScenario` | Scenario management |
| `GetSettings` / `UpdateSettings` | System settings |

**Generate client code**:

```bash
# Python
python -m grpc_tools.protoc -I. --python_out=. --grpc_python_out=. protoforge/grpc/protoforge.proto

# Go
protoc --go_out=. --go-grpc_out=. protoforge/grpc/protoforge.proto

# Java
protoc --java_out=. --grpc-java_out=. protoforge/grpc/protoforge.proto

# C#
protoc --csharp_out=. --grpc-csharp_out=. protoforge/grpc/protoforge.proto
```
