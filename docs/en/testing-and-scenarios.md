> [← Back to README](../../README.md) · [完整中文文档 / Full Chinese docs](../../README_zh-CN.md)

# Testing & Scenarios

## 🎬 Feature Preview

**Get started in 10 seconds**: pick a template → devices go Online within seconds → register values updating in real time → client connection address → real-time packet decode trace

![ProtoForge 10-second quick start demo](../images/demo.gif)

### 📊 Dashboard — global status at a glance

Real-time statistics for total devices, running protocols, simulation scenarios, and device templates, with quick-action shortcuts one click away.

![Dashboard](../images/1.png)

<details>
<summary><b>📖 🎬 Feature Preview — the remaining 11 live screenshots (click to expand)</b></summary>

### 🔧 Device Management — all simulated devices under centralized control

Filter by protocol, batch start/stop, and quick creation. Each device shows its protocol type, online status, and point count; supports point read/write, link tracing, and editing configuration.

![Device Management](../images/2.png)

### 🌐 Protocol Services — 35 types of slave/device simulation + 4 master modes

Modbus TCP/RTU, OPC-UA, MQTT (incl. Sparkplug B), HTTP, GB28181, BACnet, Siemens S7/S7Comm-Plus, Mitsubishi MC, Omron FINS, Rockwell AB, Beckhoff ADS, Atlas Copco Open Protocol, SL 651-2014, DL/T 698.45, Q/GDW 376.1, OPC-DA, FANUC FOCAS, MTConnect, Mettler-Toledo, PROFINET IO, EtherCAT, IEC 60870-5-104, IEC 61850, CoAP, DDS, DNP3, DL/T 645 (2007/1997), CJ/T 188, Panasonic MEWTOCOL, custom TCP/UDP, and more — all with independently configurable ports and advanced parameters.

![Protocol Services](../images/3.png)

### 🔗 Master Modes (Modbus/S7/IEC 104/DNP3) — not just simulation; connect to real devices too

Besides emulating slaves, ProtoForge can now **dial out** to real field devices — Modbus Master (TCP/RTU-over-TCP/serial), S7 Master (full DB/M/I/Q addressing), IEC 104 Master (interrogation with telemetry and signals + remote control and setpoint), DNP3 Master (Class 0/event polling + G10/G41 control). Remote data lands in local point storage:

- **Protocol conversion for free** — SCADA polls via Modbus, the HMI reads via S7, dispatch monitors via IEC 104 signals: data from the same real device, ready whenever you need it
- **Test engine asserts directly** — "read the real slave → assert response values → record the report" automatic regression, with no new test step types needed
- **Reliable field troubleshooting** — exponential-backoff reconnection on disconnect, point quality flags (good/bad), poll statistics, and last error inspectable

Also bundled is a **packet field-level parser**: paste one frame of hex and expand it field by field per protocol (Wireshark-style), with automatic CRC/CS/BCC verification across 9 protocols — commissioning, driver development, and teaching demos in one step.

### 🏭 Simulation Scenarios — combine multiple devices and define linkage rules

Create scenarios, manage device sets in batches, import/export supported — quickly reproduce a factory environment.

![Simulation Scenarios](../images/4.png)

### 🎨 Scenario Orchestrator — visual drag-and-drop device topology

Freely drag device nodes to lay out the topology and intuitively show relationships between devices; save layouts, add devices, and start/stop the whole scenario with one click.

![Scenario Orchestrator](../images/5.png)

### 📦 Template Marketplace — 140+ device templates out of the box

Category filters for PLCs, sensors, CNC machine tools, IoT devices, cameras, building equipment, power protection devices, IEDs, environmental sensors, and more; pick a template to create a simulated device in one click.

![Template Marketplace](../images/6.png)

### 🧪 Simulation Testing — auto-generated test cases

The system automatically generates test tasks based on the current devices and scenarios, verifying point read/write, scenario start/stop, rule triggering, and more with one click.

![Simulation Testing](../images/7.png)

### 📋 Test Plans — versioned test case management

Create test plans, define test suites and fault scenarios, execute with one click, and generate JUnit XML / JSON / HTML reports. Supports cloning, version management, and execution history tracking; CI/CD integration in a single command.

### 🛡️ Compliance Testing — protocol-standard compliance verification

Built-in compliance checkers for five major protocols — Modbus TCP, S7, OPC-UA, IEC 104, MQTT — verify in one click whether communication packets conform to the protocol standard, producing compliance scores and violation detail reports.

### 🐛 Debug Logs — real-time protocol packet tracing

Zero-latency WebSocket push, filtering by protocol/direction, keyword search, plus pause and JSON export — quickly locate development issues.

![Debug Logs](../images/8.png)

### 🔗 Commissioning Integration — seamless EdgeLite gateway onboarding

Connects to the EdgeLite gateway to complete the full commissioning chain of device registration → connection → collection → verification → monitoring, all in a clear 5-step visual workflow.

![Commissioning Integration](../images/9.png)

### ⚙️ System Settings — visual configuration, no code changes needed

Server port, database path, log level, CORS origins, InfluxDB forwarding, protocol ports — everything is editable directly from the frontend.

![System Settings](../images/10.png)

### 🛡️ Audit Logs — a full trail of every operation

User operations and resource changes are recorded end to end; filter audits by username, operation type, and resource type.

![Audit Logs](../images/11.png)

### 💾 Backup & Restore — one-click full-database export/import

Export devices, scenarios, templates, and audit logs to a JSON backup file — cross-environment migration, version control, and disaster recovery made easy.

![Backup & Restore](../images/12.png)

---

</details>

## ✨ Core Features

- **39 industrial protocols** — 35 slave/device simulations (Modbus TCP/RTU, OPC-UA Server/Client, MQTT, MQTT Sparkplug B, HTTP, GB28181, BACnet, Siemens S7/S7Comm-Plus, Mitsubishi MC, Omron FINS, Rockwell AB, Beckhoff ADS, Atlas Copco Open Protocol, SL 651-2014 hydrological telemetry, DL/T 698.45 object-oriented electric meters, Q/GDW 376.1 power consumption data acquisition, OPC-DA, FANUC FOCAS, MTConnect, Mettler-Toledo, PROFINET IO, EtherCAT, IEC 60870-5-104, IEC 61850, CoAP, DDS, DNP3, DL/T 645 (2007/1997), CJ/T 188, Panasonic MEWTOCOL, custom TCP/UDP) + 4 master modes (Modbus Master, S7 Master, IEC 104 Master, DNP3 Master)
- **Protocol golden-case gating** — server-side byte-level golden-frame regression for protocols + loopback integration for the 4 master protocols (real socket send/receive, enforced CI gate); protocol implementations are verified byte by byte against the original standards, eliminating "simulators that don't behave like real devices"
- **Test data closed loop (v1.10.0)** — environment as code (YAML manifests in Git, `protoforge env apply/diff/export`), data-baseline tolerance comparison (regression verdicts go straight into reports), Allure2/archived PDF reports, test-plan cron scheduling + DingTalk/WeCom/Email/Webhook notifications, and two-run comparison to locate regressions
- **Performance benchmarks & large scale (v1.11.0)** — measured 1.1 ms per tick with 1000 devices / 100k points; Modbus line-level reads at P99 0.54 ms, 2458 reads/sec; `protoforge benchmark` reproduces the official numbers in one command, with a CI gate on regressions >10%; the performance white paper ships with the release
- **Point-table import (v1.7.0)** — paste or upload customer point tables in Excel/CSV; automatically recognizes 15 vendor address styles including Siemens/Mitsubishi/Omron/Modbus/DL-T645, previews conflicts and suspicious types, then creates devices with one click after confirmation
- **Alarm behavior patterns (v1.8.0)** — three behavior models: alarm storms (burst/sustained), chattering, and SOE millisecond-timestamp event sequences; bundled official demo scenarios (boiler room / production line / pump station, one-click import from `examples/scenarios/`); sensor drift supported at day granularity — the data you test alarm systems against is no longer "fake"
- **Desktop edition (v1.6.0)** — `protoforge desktop` or double-click the portable exe: auto-starts the service + auto-opens the UI + optional system tray + new-version bubble notification; data lives alongside the exe directory — unzip and run
- **`protoforge doctor` one-click self-check** — checks port conflicts, privileged ports, dependency integrity, database writability, and container network topology item by item; self-diagnose before filing deployment issues (supports `--json`)
- **Full-chain simulation** — not just simulated data: the complete protocol interaction process is simulated (e.g., GB28181: SIP register → catalog query → INVITE → RTP video push → BYE)
- **140+ device templates** — PLCs, sensors, CNC, cameras, HVAC, servo drives, protection relays, IEDs, environmental sensors, microgrids, smart meters, water/gas/heat meters: pick a template → name it → create in one click
- **Real-time debug logs** — protocol interaction packets pushed in real time over WebSocket, filterable by protocol/direction/keyword, click for details, quickly locate development issues
- **Visual scenario orchestration** — visual device-linkage rule editor supporting four rule types: threshold / value change / timer / script
- **One-click simulation testing** — auto-generated test cases with intelligent problem diagnosis
- **Data forwarding** — InfluxDB / HTTP Webhook / file, one-click integration
- **Protocol recording & replay** — record communication packets and replay them on demand for verification, with encrypted storage supported
- **Prometheus metrics** — built-in monitoring endpoint, integrates with Grafana
- **Plugin system (v1.15.0)** — third parties can extend without touching the core: drop in `data/plugins/<id>/plugin.json` (bundling protocols/templates/ports) and it works; pip distribution via entry_points; see `examples/plugins/` for a sample power-industry package (10kV meters + IEC 104 FTU), and `GET /plugins` lists loaded plugins
- **JWT authentication + RBAC** — 4 roles (admin/operator/user/viewer), 100% API endpoint permission coverage, bcrypt secure password storage
- **API rate limiting** — built-in rate limiting to prevent brute force and abuse
- **Dual database support** — SQLite out of the box, production-grade PostgreSQL support
- **EdgeLite gateway integration** — fill in the gateway address in the device configuration to auto-register with EdgeLite
- **Visual system settings** — edit ports and configuration directly from the frontend, no code changes needed
- **Multi-language SDKs** — Python (sync/async, 90+ methods covering all APIs), Java / Go / C# (core methods: device/scenario/protocol management)
- **gRPC remote management** — 15 RPC methods with cross-language remote calls supported
- **MCP Server (v1.13.0)** — AI coding assistants such as Claude/Cursor operate the simulator directly over MCP: search templates → create devices → read/write points → run test assertions → get connection guides; launch it with one command: `protoforge mcp`
- **CSV bulk import/export** — export device configurations to CSV in one click, bulk-import to create many devices quickly — cross-environment migration efficiency doubled
- **Recording & replay compression** — Gzip-compressed storage saves disk space
- **Database backup & restore** — one-click full-database export/import as JSON
- **Protocol security hardening** — OPC-UA automatic certificate generation, MQTT TLS encryption, GB28181 SRTP, encrypted recording storage
- **K8s deployment** — complete Kubernetes deployment solution (one-click YAML deployment)
- **IoT testing platform** — test plan management (versioning/cloning/execution history), protocol compliance testing (compliance rules for 5 protocols + scored reports), JUnit/JSON/HTML report export, CI/CD integration (`protoforge test run`)
- **Failover** — primary/standby health checks, automatic promotion, callback notifications
- **Frontend internationalization** — Chinese/English bilingual, one-click switching
- **Docker multi-arch** — amd64/arm64 supported (built via docker buildx); CI auto-pushes to Docker Hub + PyPI

***

## 🧪 Simulation Testing Framework

ProtoForge ships with a complete simulation testing framework supporting 14 assertion types and HTML reports.

**Assertion types**:

| Type | Description | Example |
| ---------------- | --------- | --------------------------------------------- |
| `equals` | Equal to | `{"expected": 100}` |
| `not_equals` | Not equal to | `{"expected": 0}` |
| `contains` | Contains | `{"expected": "online"}` |
| `not_contains` | Does not contain | `{"expected": "error"}` |
| `greater_than` | Greater than | `{"expected": 0}` |
| `less_than` | Less than | `{"expected": 100}` |
| `regex_match` | Regex match | `{"expected": "^device-"}` |
| `json_path` | JSON path extraction | `{"json_path": "$.status", "expected": "ok"}` |
| `not_null` | Not null | — |
| `type_check` | Type check | `{"expected": "number"}` |
| `status_code` | HTTP status code | `{"expected": 200}` |
| `length_equals` | Length equals | `{"expected": 10}` |
| `length_greater` | Length greater than | `{"expected": 0}` |
| `length_less` | Length less than | `{"expected": 100}` |

**Variable extraction and hooks**:

```json
{
  "steps": [
    {
      "name": "Create device",
      "action": "create_device",
      "extract": {"device_id": "$.id"},
      "post_hook": "log('Device created successfully')"
    },
    {
      "name": "Read points",
      "action": "read_points",
      "params": {"device_id": "${device_id}"}
    }
  ]
}
```

**Test reports**:

- `GET /tests/reports/{id}/html` — full HTML report (step details, assertion results, timing statistics)
- `GET /tests/reports/trend` — historical test trend data
- `POST /tests/quick-test` — one-click auto-generate and run tests
- `GET /tests/suggestions` — recommended tests based on the current state

***

## 🎬 Scenario Rule Engine

5 rule types × 5 actions, with cooldown, multi-device chained linkage, and time-series replay.

**Rule types**:

| Type | Description | Config example |
| --------------- | -------------------- | ------------------------------------------------------------------ |
| `threshold` | Threshold rule (AND/OR multi-condition supported) | `{"conditions": [{"operator": ">", "value": 80}], "logic": "and"}` |
| `value_change` | Value-change rule (delta threshold supported) | `{"delta": 10}` |
| `timer` | Timer rule | `{"interval": 60}` |
| `script` | Script rule (sandboxed) | `{"expression": "value > 80 and value < 120"}` |
| `collaboration` | Multi-device collaborative linkage (chained actions + fault injection) | see the collaboration example below |

**Rule actions**:

| Action | Description |
| --------------- | ------------------- |
| `set` | Set the target point value |
| `toggle` | Toggle a boolean value |
| `increment` | Increment |
| `decrement` | Decrement |
| `inject_fault` | Fault injection (sensor noise/drift/stuck, etc.) |

**Collaboration example** (temperature above 80°C → start the fan → inject sensor noise):

```json
{
  "rule_type": "collaboration",
  "source_device_id": "temp-sensor",
  "source_point": "temperature",
  "condition": {"operator": ">", "value": 80},
  "actions": [
    {"target_device_id": "fan", "target_point": "speed", "action_type": "set", "value": 100},
    {"target_device_id": "temp-sensor", "target_point": "temperature", "action_type": "inject_fault", "value": {"fault_type": "sensor_noise", "parameters": {"noise_std": 2.0, "duration": 60}}}
  ],
  "cooldown": 5.0
}
```

**Time-series replay**: scenarios support `replay_config`, driving the simulation from historical data (inline JSON / CSV files), with accelerated replay (`speed`) and looping (`loop`):

```json
{
  "replay_config": {
    "source": [{"ts": 0, "device_id": "sensor", "point": "temp", "value": 25.0}],
    "speed": 2.0,
    "loop": true
  }
}
```

**Cooldown**: collaboration rules set `cooldown` (seconds) at rule level to prevent rules from triggering too frequently:

```json
{"cooldown": 30}
```

***
