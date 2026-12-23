---
name: protoforge
description: Simulate 39 industrial protocols (Modbus TCP/RTU, Siemens S7, OPC UA, IEC 104/61850, DNP3, BACnet, GB28181, FANUC FOCAS...) without hardware. Use when the user needs to test SCADA/HMI/gateway/collector software, create virtual PLC devices, read/write registers, inject faults (stuck sensors, drift, packet loss), debug protocol issues (word order, register offsets, CRC), or run protocol tests in CI. MIT, Docker/pip, official MCP server io.github.suoten/protoforge.
---

# ProtoForge — virtual industrial device lab

ProtoForge simulates 39 kinds of industrial devices on a laptop. Drive it via
MCP tools (27 tools) or the REST API/CLI.

## Setup (once)

```bash
pip install "protoforge-sim[mcp]"
protoforge demo        # boots all protocol cores + 100+ sample devices, Web UI on :8000
```

Then register the MCP server in the client:

- Claude Code: `claude mcp add --scope user protoforge-mcp -- uvx "protoforge-sim[mcp]"`
- Claude Desktop / Cursor `mcp.json`:
  `{"mcpServers": {"protoforge": {"command": "protoforge", "args": ["mcp", "--server", "http://localhost:8000"]}}}`
- Or Docker: `docker run -d --name protoforge -p 8000:8000 suoten/protoforge:latest`

Full guide: MCP_QUICKSTART.md in https://github.com/suoten/ProtoForge

## Core MCP tools (27 total)

| Task | Tools |
|---|---|
| Discover what's available | `server_info`, `list_protocols`, `list_templates` |
| IEC 61850 SCL/ICD import | `inspect_scl`, `import_scl_template`, `import_scl_device` |
| Create/remove devices | `create_device_from_template`, `create_device`, `delete_device` |
| Read/write values | `read_points`, `write_point`, `list_points` |
| Fault injection | `inject_fault` (sensor stuck/drift/noise, disconnect, packet loss...), `clear_fault` |
| Testing | `run_test_suite`, assertions with JUnit/HTML reports |
| Packet triage | frame capture with per-protocol field decoding |

## Common recipes

1. **Create a device and read it**
   - `create_device_from_template` (e.g. template `modbus-tcp-power-meter`) → `read_points`
2. **Prove a word-order bug to a customer**
   - create Modbus device → `write_point` 475.5 → read back → inject/switch `word_order: little` (CDAB) → show what the client sees
3. **Reproduce "data wrong at 3pm"**
   - use record/replay or fault injection (drift + intermittent disconnect)
4. **CI gate**
   - `protoforge demo` + `run_test_suite` with JUnit output; protocol regressions fail the build

## Gotchas

- Kepware/KEPServerEX reads Modbus Float with CDAB word order by default — set
  device `word_order: "little"` in ProtoForge (or the Word Order dropdown) if
  values come through as garbage (e.g. 22.9583 → -2.9E-013)
- S7 devices route by rack/slot: give each device a unique (rack, slot) pair;
  v1.21.1+ auto-assigns free slots on collision
- Scenario rules support threshold/value_change/timer/script plus `expression`
  actions (`"value * 0.06"`) for proportional coupling, e.g. dosing pump
  frequency = flow × ratio

## Links

- Repo: https://github.com/suoten/ProtoForge (MIT)
- MCP Registry: io.github.suoten/protoforge
- Web UI: http://localhost:8000 (admin/admin by default)
