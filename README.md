<div align="center">

# 🖥️ ProtoForge

**One laptop = 39 industrial devices. Zero hardware.**

An open-source (MIT) **zero-hardware** industrial protocol simulator — **39 protocols** (Modbus TCP/RTU, OPC UA, Siemens S7, IEC 104, DNP3, BACnet, MQTT) for testing **SCADA, HMI, gateways and CI** without physical PLCs — 140+ device templates, 9 fault injections, record & replay, and an MCP server so Claude/Cursor can drive the whole thing.

**Use cases**: Modbus simulator in Docker · PLC simulation without hardware · protocol testing in CI · OPC-UA / S7 / IEC 104 / DNP3 / BACnet device simulation · industrial protocol test tool · **vocational / university training labs** (a full PLC & protocol training rack for the cost of a Docker host).

[![Python](https://img.shields.io/static/v1?label=Python&message=3.10%2B&color=blue&logo=python&logoColor=white)](https://python.org)
[![FastAPI](https://img.shields.io/static/v1?label=FastAPI&message=0.115%2B&color=green&logo=fastapi&logoColor=white)](https://fastapi.tiangolo.com)
[![Vue](https://img.shields.io/static/v1?label=Vue&message=3.x&color=brightgreen&logo=vuedotjs&logoColor=white)](https://vuejs.org)
[![License](https://img.shields.io/static/v1?label=License&message=MIT&color=yellow&logo=opensourceinitiative&logoColor=white)](LICENSE)
[![Docker](https://img.shields.io/static/v1?label=Docker&message=quick%20start&color=blue&logo=docker&logoColor=white)](https://hub.docker.com/r/suoten/protoforge)
[![Listed on mcpservers.org](https://mcpservers.org/badge.svg)](https://mcpservers.org/servers/suoten/protoforge)
[![ProtoForge MCP on mcprush](https://mcprush.com/badge/protoforge-mcp/score.svg)](https://mcprush.com/to/protoforge-mcp?ref=badge)
[![Listed on Serverdex](https://serverdex.io/brand/badge.svg)](https://serverdex.io/server/io-github-suoten-protoforge)
[![Verified on M8ven Trust Index](https://m8ven.ai/badge/mcp/suoten-protoforge-t2aw6q?v=469b59fa1bf0e5520a80fb2a952205ac)](https://m8ven.ai/mcp/suoten-protoforge-t2aw6q?s=readme)

<p align="center"><img src="docs/images/protoforge_mcp_demo.gif" alt="AI drives a simulated industrial lab via MCP: create a Modbus power meter, read live values, triage a word-order fault" width="860"></p>
<p align="center"><sub>Ask Claude to spin up a virtual power meter → poll live values over real Modbus TCP → triage a word-order fault. No hardware needed. (<a href="MCP_QUICKSTART.md">MCP quickstart</a>)</sub></p>

## ⚡ 30-second start (Docker)

```bash
docker run -d --name protoforge \
  -p 8000:8000 \
  -p 5020:5020 -p 4840:4840 -p 102:102 -p 1883:1883 \
  -e PROTOFORGE_ADMIN_PASSWORD=admin \
  -v protoforge-data:/app/data \
  suoten/protoforge:latest
```

Open **http://localhost:8000**, log in with `admin` / `admin`. Devices are already running — point your Modbus client at `localhost:5020` right now.

> 🔌 **Why these ports?** `-p` maps the protocol ports your clients connect to: `5020` Modbus TCP (industry-default `502` needs admin privileges, so ProtoForge uses `5020` by default), `4840` OPC UA, `102` Siemens S7, `1883` MQTT. Only `8000` alone = web UI works, but external clients can't reach any protocol port. Map the ones you need — the full default-port table is in [docs/guides/03](docs/guides/03-protoforge-connection-troubleshooting.md).

Prefer pip: `pip install "protoforge-sim[mcp]"` → `protoforge demo` (same result, plus MCP tools for Claude/Cursor).

[🚀 Live demo](https://protoforge.jjtt.net) · [📖 完整中文文档](README_zh-CN.md) · [🤖 MCP Quickstart](MCP_QUICKSTART.md) · [💬 Community](#-community)

> 📚 **New to ProtoForge? Step-by-step beginner guides (中文, 10 min each)**:
> [① 装完怎么用：10 分钟读到第一个实时数据](docs/guides/01-protoforge-first-10-minutes.md) · [② 改值/联动/故障注入/备份升级](docs/guides/02-protoforge-devices-rules-guide.md) · [③ 连不上/读数乱排查速查表](docs/guides/03-protoforge-connection-troubleshooting.md) · [④ 工控术语大白话词典](docs/guides/04-protoforge-beginner-glossary.md)

**39 protocols** · **140+ device templates** · **9 fault injections** · **record & replay** · **CI test engine** · ✅ Windows / Linux / macOS / ARM

> ⚠️ **Official repository**: [github.com/suoten/ProtoForge](https://github.com/suoten/ProtoForge) (Gitee mirror: [gitee.com/suoten/ProtoForge](https://gitee.com/suoten/ProtoForge), Docker image [suoten/protoforge](https://hub.docker.com/r/suoten/protoforge)). Same-named or renamed repos elsewhere are third-party re-uploads that may lag months behind — always use the official repo.
>
> 💼 Open source (MIT) is **free forever — no feature gates**. Paid desktop editions & services are listed [at the end of this document](#-commercial-editions--services).

![dashboard](docs/images/1.png)

</div>

---

## Why ProtoForge?

| Pain | What you get |
|---|---|
| Client says "no data" and you stare at hex frames for days | Real-time frame-level debug log with per-protocol field decoding, direction filtering and keyword search |
| Your simulator is too well-behaved — production breaks on the first timeout | 9 fault injections: sensor stuck/drift/noise, intermittent disconnects, latency, packet loss, device failure |
| Manual regression takes an afternoon: build device → start → read → verify | Automated test engine: 13 assertion types, test suites, HTML reports, one-line CLI for CI |
| Field issues can't be reproduced later | Record real protocol traffic, replay it on demand, verify the fix offline |
| Multi-protocol integration needs 3 vendor devices and a week | All 39 protocols on one laptop, started in 30 seconds, 100 virtual devices at the click of a button |

## How it compares

| | ProtoForge | Physical PLC / device rack | Typical commercial simulators |
|---|---|---|---|
| **License / cost** | MIT, free forever | Hardware purchase + maintenance | Paid per seat / per protocol |
| **Protocols** | 39 cores on one platform | One vendor stack per device | Usually 1–5 protocols per product |
| **CI integration** | Native: CLI test engine + Docker | Manual bench work | Rare / limited |
| **Fault injection** | 9 built-in modes (timeout, drift, disconnect...) | Requires physical wiring and fault conditions | Varies by product |
| **Record & replay** | Built-in | Extra tooling (Wireshark etc.) | Varies by product |
| **AI / automation** | MCP server — Claude/Cursor drive the whole lab | No | No |
| **Best for** | CI regression, integration demos, training labs, client resilience tests | Acceptance testing against real firmware | Single-protocol debugging |

## What's inside

**39 protocol cores**, each with independent port/config:

- **Fieldbus & PLC**: Modbus TCP/RTU, Siemens S7 (S7Comm / S7Comm-Plus), Mitsubishi MC, Omron FINS, Rockwell AB, Beckhoff ADS, PROFINET IO, EtherCAT
- **CNC & machines**: FANUC FOCAS, MTConnect, Atlas Copco Open Protocol
- **Building & power**: BACnet, IEC 60870-5-104, IEC 61850, DNP3, DL/T 645 (2007/1997), DL/T 698.45, Q/GDW 376.1, SL 651-2014, CJ/T 188
- **IIoT & cloud**: OPC-UA, OPC-DA, MQTT (Sparkplug B), HTTP, CoAP, DDS, Mettler-Toledo, custom TCP/UDP

**Master modes** — not just simulation: Modbus Master (TCP/RTU-over-TCP/serial), S7 Master (DB/M/I/Q), IEC 104 Master (interrogation + commands), DNP3 Master (Class 0/events + G10/G41). Pull data from real field devices and get protocol conversion for free — same data served over Modbus, S7 and IEC 104 simultaneously.

**IEC 61850 SCL/ICD import** — expand a real `.icd/.cid/.scd` file (multi-IED selection, recursive LNodeType/DOType/DAType, SDO/BDA leaves, enum value maps, skip-reason report) into a ProtoForge device template via the Templates page **Import SCL/ICD** wizard (preview → import → instantiate in one flow), `protoforge scl import`, or `POST /api/v1/templates/import-scl`, ready for the built-in MMS server.

**Frame Doctor-style field parser** — paste a hex frame, see it decoded field-by-field (Wireshark style) with CRC/CS/BCC verification, across 9 protocols.

**140+ device templates** — PLCs, sensors, CNC machines, cameras, meters, IEDs, building controllers. One click to create, values generated with realistic physics.

**Scenario engine** — group devices, define linkage rules, drag-and-drop topology, one-click start/stop for a whole factory floor.

**Test plans & compliance** — versioned suites, JUnit XML/HTML reports, built-in compliance checkers for Modbus TCP / S7 / OPC-UA / IEC 104 / MQTT.

## MCP Server — your AI drives the lab

`protoforge mcp` exposes 27 tools over MCP (stdio or streamable-http) and is
listed in the official MCP Registry as `io.github.suoten/protoforge`.

```json
{
  "mcpServers": {
    "protoforge": {
      "command": "protoforge",
      "args": ["mcp", "--server", "http://localhost:8000"]
    }
  }
}
```

Then just ask: *"create a three-phase power meter and show me live values"*,
*"write 475.5 to voltage_a"*, *"flip the word order and tell me what my SCADA
would see"*. Full walkthrough in [MCP_QUICKSTART.md](MCP_QUICKSTART.md).

## Connect from a real client

```python
from pymodbus.client import ModbusTcpClient

client = ModbusTcpClient("localhost", port=5020)
client.connect()
rr = client.read_holding_registers(address=12, count=2, device_id=21)  # active_power, float32
```

Python / C# / Java / Go snippets for every protocol are in the
[full documentation (中文)](README_zh-CN.md). EdgeLite gateway integration,
Kepware / Node-RED / Ignition presets and CSV/point-table import are built in.

## Deployment options

| Option | Command / link |
|---|---|
| Docker (recommended) | one line above |
| pip | `pip install protoforge-sim` → `protoforge demo` |
| Windows portable | download from [Releases](https://github.com/suoten/ProtoForge/releases) |
| Kubernetes / Helm | [K8s guide (中文)](README_zh-CN.md#️-kubernetes-部署) |
| Raspberry Pi / ARM64 | [ARM guide (中文)](README_zh-CN.md#-arm--树莓派部署) |

Performance reference: single instance handles 500+ concurrent devices, Modbus read latency < 5 ms locally (see docs for the full benchmark table).

## Documentation

| Topic | Link |
|---|---|
| MCP server full guide (27 tools, AI datasheet import, AI triage) | [docs/en/mcp.md](docs/en/mcp.md) |
| Getting started (5 minutes, password internals) | [docs/en/getting-started.md](docs/en/getting-started.md) |
| Troubleshooting (persistence, VM networking, comms diagnosis, Modbus codes) | [docs/en/troubleshooting.md](docs/en/troubleshooting.md) |
| Connecting clients — per-protocol examples & PLC address mapping | [docs/en/connecting-clients.md](docs/en/connecting-clients.md) |
| Installation methods & ARM/Raspberry Pi | [docs/en/installation.md](docs/en/installation.md) |
| Testing engine & scenario rule engine | [docs/en/testing-and-scenarios.md](docs/en/testing-and-scenarios.md) |
| CLI, Python SDK, REST API, gRPC | [docs/en/cli-and-sdk.md](docs/en/cli-and-sdk.md) |
| Operations — config, webhooks, upgrade, K8s, failover, comparison | [docs/en/operations.md](docs/en/operations.md) |
| Development & integration — addressing, EdgeLite, security, project layout | [docs/en/development-and-integration.md](docs/en/development-and-integration.md) |
| MCP zero-to-register quickstart | [MCP_QUICKSTART.md](MCP_QUICKSTART.md) |
| Agent Skill for WorkBuddy / Claude / Cursor (SKILL.md) + MCP setup guide | [skills/README.md](skills/README.md) |
| Full user guide & deep dives (中文) | [README_zh-CN.md](README_zh-CN.md) · [docs/USER_GUIDE.md](docs/USER_GUIDE.md) |
| Complete hands-on tutorial (中文, full workflow incl. 39-protocol port table, numbers calibrated to current release) | [docs/tutorials/ProtoForge完整上手教程.md](docs/tutorials/ProtoForge完整上手教程.md) |
| 🌐 Default protocol ports — all 39 protocols (EN) | [docs/en/protocol-ports.md](docs/en/protocol-ports.md) |
| 🏫 Turn-key lab package — 8-lab course manual + grading sheet + one-command lab deployment (free, MIT) | [docs/training-kit](docs/training-kit/实训包-课程大纲与实验手册.md) |

## Commercial editions & services

Open source (MIT) is **free forever — no feature gates, no unlock limits**. Paid options, delivered personally by the author, buy time and convenience rather than features:

| Product | Price | What you get | Buy / contact |
|---|---|---|---|
| 🧩 **Desktop Pro** | **¥499/yr** (overseas $99/yr, self-serve) | graphical frame-diagnosis panel, Modbus TCP capture proxy (transparent MITM + per-frame decode + one-click commissioning report), vendor presets, Pro VIP group + priority email support | [Gumroad](https://suotenai.gumroad.com/l/protoforge-desktop-pro) · [爱发电](https://ifdian.net/a/protoforge) |
| 👥 **Team Pro** | **¥3,980/yr** (overseas $590/yr) | 5 shared seats, 1 industry plugin pack, pre-sales demo scenarios, 24 h priority response, invoiced | [suoten@163.com](mailto:suoten@163.com) |
| 🔥 **48 h rescue / expedited protocol** | **¥1,500–5,000/case** (overseas $500–1,500) | author-located comms faults or expedited custom protocol development, work continues until resolved | [suoten@163.com](mailto:suoten@163.com) |
| 🏢 **Team CI license** | **$4,800/yr** | embed the 39-protocol simulator in your CI pipeline, multi-instance concurrency, deployment support | [suoten@163.com](mailto:suoten@163.com) |
| 🔗 **Integration service** (integrators & device vendors) | **from ¥3,000/project** | virtual-device parallel commissioning, gateway multi-protocol cut-over verification, fault-injection tolerance validation, record & replay of field issues — service fee only, we never touch your integration margin | [service brief](docs/services/协议联调分包服务说明.md) · [suoten@163.com](mailto:suoten@163.com) |
| 🎓 **Turn-key Lab Package** (schools & training centers) | **from ¥15,000** | 8-lab course manual + one-command docker-compose lab deployment + grading sheet + 2-day teacher training + 1-year updates — one computer lab = a 39-protocol virtual training bench per PC | [course outline](docs/training-kit/实训包-课程大纲与实验手册.md) · [suoten@163.com](mailto:suoten@163.com) |

Enterprise annual support, private deployment, OEM pre-install and custom protocol development: [SERVICES.md](SERVICES.md) · free first triage at the [online Frame Doctor](https://protoforge.jjtt.net/pro/index.html).

> ⚠️ Except for the official Desktop Pro / Team Pro above, anyone charging "software license fees" in the name of ProtoForge is not affiliated with this project.

## Community

- 💬 **[How are you using ProtoForge?](https://github.com/suoten/ProtoForge/discussions/44)** — fork users, I especially want to hear your scenarios and pain points
- 📋 **[ADOPTERS.md](ADOPTERS.md)** — public uses & mentions; tell us yours
- QQ group **866599071** (join answer: `ProtoForge`) — mainly Chinese-speaking users
- Email `suoten@163.com`
- Issues & PRs: [github.com/suoten/ProtoForge/issues](https://github.com/suoten/ProtoForge/issues)

## License

MIT — free for personal learning, internal enterprise use, redistribution and OEM pre-install. See [LICENSE](LICENSE).
