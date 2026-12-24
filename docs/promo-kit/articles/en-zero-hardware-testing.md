# Stop Buying PLCs for Testing: 39 Industrial Protocols on One Laptop

*(English draft — publish to Dev.to / Medium / Reddit r/PLC & r/SCADA. Per the 09-plan: scenario-first, no link exchange language.)*

**Scenario**: your client's SCADA reads garbage floats from a power meter, your gateway loses connection under flaky networks, and your regression "test bench" is a cardboard box of devices on a shelf — one per vendor, one per protocol.

You don't need that box. Here's what one laptop with [ProtoForge](https://github.com/suoten/ProtoForge) (open source, MIT) replaces:

## The problem with physical test benches

- **Integration testing needs 3 vendor devices and a week** — one Modbus meter, one Siemens PLC, one OPC-UA server, all configured by hand.
- **Simulators that are too well-behaved** — your test environment always returns clean values, then production hits the first timeout and everything breaks.
- **Field issues can't be reproduced** — the client says "yesterday 3pm the data was wrong"; you have no recording, so you guess.
- **CI can't run on a shelf** — automated regression needs devices that answer in 30 seconds, not ones you carry to the office.

## What ProtoForge does

- **39 protocol cores** on one platform: Modbus TCP/RTU, Siemens S7 (rack/slot routing), OPC UA, IEC 104, DNP3, BACnet, MQTT, GB/T 28181, FANUC, EtherNet/IP...
- **138+ device templates** — power meters, flow meters, PLCs, cameras; one-click create, values generated with realistic physics (sine waves, drift, jitter).
- **9 fault injections** — sensor stuck/drift/noise, intermittent disconnects, latency, packet loss. Test whether your SCADA actually survives the field.
- **Record & replay** — capture the traffic, replay it later, verify the fix offline.
- **CI-native** — CLI test engine (13 assertion types, HTML reports) and Docker. A regression suite runs in a pipeline, not on a bench.
- **AI-driven** — ships with an MCP server, so Claude/Cursor can create devices, read values and triage faults by themselves.

## 5-minute hands-on (Modbus TCP)

```bash
docker run -d --name protoforge -p 8000:8000 -p 5020:5020 \
  -e PROTOFORGE_ADMIN_PASSWORD=admin -v protoforge-data:/app/data \
  suoten/protoforge:latest
```

Open `http://localhost:8000` → Template Market → "Electromagnetic Flow Meter" → one-click create.
Point your Modbus Poll / pymodbus at `127.0.0.1:5020`, slave 1 — values are already moving.

## When you still need hardware

ProtoForge simulates the **device side**. Acceptance testing against real firmware, and anything that needs real electrical signals, still belongs to a physical bench. But for the 80% of daily work that is "make my software talk to a device and survive weirdness" — integration, regression, demos, training labs — the box on the shelf can stay closed.

Repo: https://github.com/suoten/ProtoForge (MIT). Docs & beginner guides included.
