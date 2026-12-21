# dev.to article draft — English comparison post

> 发布渠道：dev.to（账号可 GitHub OAuth 登录）→ New Post。tags: `modbus`, `industrial`, `testing`, `devops`, `iot`
> 发布时机：Show HN 帖子发出后 48 小时（避免同期分流 HN 流量）。

---

# Stop waiting for the PLC: run a 39-protocol industrial lab in Docker

*(cover image: `docs/promo-kit/social-preview.png` or the demo GIF)*

If you build SCADA systems, IoT gateways, or collectors, you know the
pattern: the code is ready, the customer's hardware isn't. So you wait. Or
you drive to a site to touch a real PLC. Or you buy a suitcase of converters
that only covers one protocol.

I kept hitting this wall, so I built
[ProtoForge](https://github.com/suoten/ProtoForge) — an MIT-licensed
protocol simulator that runs **39 industrial protocol cores** on one laptop:
Modbus TCP/RTU, Siemens S7, OPC-UA, IEC 104/61850, DNP3, BACnet, FANUC
FOCAS, GB28181, Mitsubishi MC, Omron FINS, Rockwell AB, and more.

## The 30-second version

```bash
docker run -d --name protoforge -p 8000:8000 -e PROTOFORGE_ADMIN_PASSWORD=admin -v protoforge-data:/app/data suoten/protoforge:latest
```

Open `http://localhost:8000`, log in with `admin/admin`, and devices are
already running — your Modbus client can read real registers from
`localhost:5020` right now. Values move like real sensors, not static
zeros.

## How it compares to what you're using

| | Modbus Slave / Poll | KEPServerEX | **ProtoForge** |
|---|---|---|---|
| Protocols | Modbus only | 100+ (commercial) | **39 open-source** |
| Price | ~$200+ per seat | licensed per runtime | **MIT, free — no feature gates** |
| Fault injection | none | limited | **9 types** (stuck sensors, drift, disconnects, packet loss...) |
| Record & replay | no | no | **yes** |
| CI/CD integration | no | awkward | **native CLI + test engine + JUnit reports** |
| AI (MCP) | no | no | **24 tools, official MCP Registry** |
| Docker | no | no | **yes, one line** |

Modbus Slave is fine if you only ever speak Modbus. KEPServerEX is excellent
if you have budget. ProtoForge is for the engineer who wants the *whole
stack* simulated — including the failures — without hardware and without
license servers.

## The part I'm most proud of: AI drives the lab

ProtoForge ships an MCP server (24 tools, listed in the official MCP
Registry as `io.github.suoten/protoforge`). Add it to Claude Desktop or
Cursor:

```json
{ "mcpServers": { "protoforge": { "command": "protoforge", "args": ["mcp", "--server", "http://localhost:8000"] } } }
```

Then just ask: *"create a three-phase power meter and show me live
values"*, *"write 475.5 to voltage_a"*, *"flip the word order and tell me
what my SCADA would see"*. The demo GIF on the repo shows exactly this
flow — captured live, no scripting.

## Built for CI, too

The same simulator runs headless in your pipeline: `protoforge demo` boots
everything, the CLI runs test suites with JUnit output, and there's a
byte-level golden-case CI gate so protocol regressions fail the build
instead of the customer site. Performance reference: 1000 simulated devices
tick in ~1.1 ms.

## Try it

- GitHub: https://github.com/suoten/ProtoForge (MIT — free forever, no feature gates)
- Docker: one line above
- pip: `pip install "protoforge-sim[mcp]"`
- Live demo (no install): https://protoforge.jjtt.net

Happy to answer protocol-specific questions in the comments — and if a
protocol you need is missing, open an issue; that's how the list grew to 39.

---

## 配图清单（发布时插入）

1. cover: `docs/promo-kit/social-preview.png`
2. demo GIF: `docs/images/protoforge_mcp_demo.gif`（第一屏后）
3. `docs/images/3.png`（协议服务页）
4. `docs/images/7.png`（仿真测试页）
