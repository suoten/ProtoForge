# MCP Server — let Claude / Cursor drive the simulator

ProtoForge ships a built-in MCP server (`protoforge mcp`, 27 tools) so AI
assistants can run the full loop: **search templates → create devices →
read/write points → run assertions → diagnose logs**.

Officially listed in the MCP Registry as `io.github.suoten/protoforge`
(PyPI package `protoforge-sim[mcp]`).

## Setup

```bash
pip install "protoforge-sim[mcp]"   # MCP SDK pinned >=1.2,<2
protoforge run                      # the simulator
protoforge mcp                      # MCP server (stdio, for desktop clients)
```

**Claude Desktop / Cursor config** (Claude Desktop: `claude_desktop_config.json`;
Cursor: MCP settings → Add Server):

```json
{
  "mcpServers": {
    "protoforge": {
      "command": "protoforge",
      "args": ["mcp"],
      "env": {
        "PROTOFORGE_MCP_URL": "http://localhost:8000",
        "PROTOFORGE_MCP_USERNAME": "admin",
        "PROTOFORGE_MCP_PASSWORD": "admin"
      }
    }
  }
}
```

> 💡 Use real credentials in production (expired tokens are re-login'd
> automatically). For remote access run `protoforge mcp --transport
> streamable-http --host 0.0.0.0 --port 8808` and point clients at
> `http://<ip>:8808/mcp`.

## The 27 tools

| Category | Tools | What they do |
|---|---|---|
| System | `server_info` | connectivity, version, device count (call this first) |
| Protocols | `list_protocols` `start_protocol` `stop_protocol` | protocol service management |
| Templates | `list_templates` `search_templates` | search 138+ templates by protocol/keyword |
| SCL import | `inspect_scl` `import_scl_template` `import_scl_device` | IEC 61850 `.icd/.cid/.scd` → preview IEDs/point counts/skip reasons → import template or one-shot create + auto-start device |
| Devices | `create_device` `list_devices` `get_device` `start_device` `stop_device` `delete_device` | one-click device creation (auto-started) |
| Points | `read_points` `write_point` | read/write simulated points (same as writing a real PLC register) |
| Scenarios | `list_scenarios` `start_scenario` `stop_scenario` | scenario orchestration |
| Debug | `get_logs` | protocol frame logs filtered by protocol/keyword |
| Testing | `quick_test` `get_test_report` | run built-in assertion suites, fetch reports |
| Onboarding | `connection_guide` | tells the AI which host:port your client should connect to, and how to address points |
| AI | `ai_extract_points` `ai_create_device_from_text` `ai_analyze_logs` | LLM parses datasheets → point tables / parse + create / debug logs → structured diagnosis (local Ollama) |

> 💡 A typical prompt: *"Find a Siemens PLC template, create a device named
> 'Test PLC', then tell me where my S7 client should connect"* — the AI chains
> `search_templates → create_device → connection_guide` automatically.

## Design notes

Implemented as a **thin SDK wrapper** (MCP tool → REST API → running
instance): no embedded engine, no protocol ports occupied, permissions fully
reuse RBAC. Every tool returns a JSON string with an `ok` field — failures
come back as `{"ok": false, "error": ...}` so the AI can decide what to do
next instead of the session dying.

## AI datasheet import (local Ollama)

Feed a vendor datasheet / protocol doc / register table straight to an LLM
and get a structured device config — **recognition ≠ persistence**: it first
returns a reviewable JSON (ambiguities noted), then creates the device after
you confirm. Local Ollama by default (data never leaves your machine); any
OpenAI-compatible service (vLLM / LM Studio / DeepSeek) works by changing two
env vars.

```bash
ollama pull qwen2.5:7b                                   # prepare a local model
protoforge ai check                                      # LLM connectivity check
protoforge ai extract-points meter_manual.txt --protocol modbus_tcp -o points.json
protoforge ai create-device meter_manual.txt --name "Power Meter" \
    --server http://localhost:8000 --token <JWT>         # parse + create + auto-start
```

| Env var | Default | Notes |
|---|---|---|
| `PROTOFORGE_AI_BASE_URL` | `http://localhost:11434/v1` | OpenAI-compatible endpoint |
| `PROTOFORGE_AI_MODEL` | `qwen2.5:7b` | model name |
| `PROTOFORGE_AI_API_KEY` | empty | leave empty for local models |
| `PROTOFORGE_AI_TIMEOUT` | `180` | seconds (first local inference is slow) |

From Claude: *"turn this datasheet into a simulated device"* or *"analyze the
modbus log and tell me why comms failed"*. The web UI has built-in entry
points too (v1.14.0): the point-table import wizard's "🤖 AI parse" mode and
the "🩺 AI diagnose" button on the debug-log page.

### AI debug triage (v1.13.4+)

Debug logs go to the LLM and come back as a **structured diagnosis where
every conclusion cites real log lines** — unsourced conclusions are dropped,
no hallucination:

```bash
protoforge ai diagnose --device plc-1 --question "why did HMI comms drop"
protoforge ai diagnose --protocol modbus_tcp --count 500 -o report.json
```

Protocol semantics are built in (Modbus exception codes 0x01–0x0A, S7
rejections, OPC-UA BadXxx, MQTT auth failures...), output is
`summary + findings[]` (issue / evidence / root cause / suggestion /
confidence). REST endpoint `POST /ai/analyze-logs` for CI and ticketing
systems.
