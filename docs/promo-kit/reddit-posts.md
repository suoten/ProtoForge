# Reddit / 社区破冰帖文案包

> 铁律：真实踩坑视角，不硬广；标题不出现"推荐/awesome"字样；先答技术问题再顺带提工具。
> 投放时机：Show HN 帖发布 24 小时后（避免 Reddit 侧认为互导）。

---

## r/PLC — 回复型破冰（找现有提问帖）

搜索这些查询找合适帖子：`simulate PLC without PLC` / `modbus testing` / `SCADA testing without hardware` / `opc ua simulator`。

回复模板（按帖子情况改前两句）：

> We hit exactly this problem — hardware lead times were killing our test
> schedule. I ended up building an open-source simulator
> ([ProtoForge](https://github.com/suoten/ProtoForge), MIT) that runs 39
> protocol cores on a laptop: Modbus TCP/RTU, S7, OPC-UA, IEC 104, DNP3,
> BACnet, plus the ugly stuff like FANUC FOCAS and GB28181.
>
> What made it useful for us beyond static values: 9 fault injections
> (stuck sensors, drift, intermittent disconnects, packet loss) so you can
> test how your HMI/SCADA behaves when things go wrong, not just when
> they're perfect. Values are generated with realistic physics, and there's
> a record/replay mode for reproducing field issues.
>
> Free (MIT), runs in Docker, no license servers. Happy to walk through
> your specific setup if you tell me what protocol and client you're using.

---

## r/selfhosted — 独立帖

**标题**：`Self-hosting a virtual industrial device lab (39 protocols, one Docker container)`

**正文**：

> I maintain an open-source project that might be interesting to the
> self-hosters here who also tinker with industrial/ IoT stuff:
> [ProtoForge](https://github.com/suoten/ProtoForge) — a protocol simulator
> that spins up 39 kinds of industrial devices (Modbus, S7, OPC-UA, MQTT,
> BACnet, cameras via GB28181, CNC via FANUC FOCAS...) in one container.
>
> Use cases I actually use it for:
>
> - Testing dashboards/gateways before hardware arrives
> - Reproducing "the customer says data was wrong at 3pm" via record/replay
> - CI: the CLI runs protocol test suites with JUnit output, so protocol
>   regressions fail the build
> - An MCP server so Claude can create devices and read points in natural
>   language — genuinely useful for generating test scenarios quickly
>
> ```bash
> docker run -d --name protoforge -p 8000:8000 -p 5020:5020 suoten/protoforge:latest
> ```
>
> Web UI on 8000, Modbus on 5020, MIT licensed. Repo:
> https://github.com/suoten/ProtoForge — feedback welcome, especially
> "why doesn't it support protocol X" (that's how it got to 39).

---

## V2EX / linux.do — 中文帖（Show HN 后一周）

**标题**：`从零写了个开源工业协议仿真器（39 种协议 / MIT），AI 能直接操作的那种`

**正文要点**：从 v1.16.x 踩坑史切入（S7-200 Smart V 区映射、Modbus RTU over TCP、僵尸连接）→ 现状 39 协议 + 138 模板 → MCP/AI 玩法演示 GIF → docker 一行 → 求反馈（欢迎提 issue，缺协议直接说）。
