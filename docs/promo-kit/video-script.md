# 60 秒视频脚本（B 站 / YouTube 通用）

> 录制方式：与 demo GIF 相同的程序化驱动流程（脚本可复用 scripts 逻辑），逐段录屏 + 剪辑。
> 分辨率 1920×1080，导出后 B 站/YouTube 双传。YouTube 描述区带 Registry/PyPI/GitHub 链接。

| 时间 | 画面 | 旁白（英文版，YouTube） | 旁白（中文版，B 站） |
|---|---|---|---|
| 0:00–0:05 | 黑屏 logo → docker run 命令行敲入回车 | "One container. Thirty-nine industrial protocols. Zero hardware." | "一个容器，39 种工业协议，不需要任何硬件。" |
| 0:05–0:12 | 启动日志滚动（协议逐个 running）→ Web UI 登录 | "ProtoForge boots every protocol core — Modbus, Siemens S7, OPC-UA, IEC 104, DNP3, BACnet — in seconds." | "ProtoForge 一键拉起全部协议核：Modbus、S7、OPC-UA、IEC 104、DNP3、BACnet，几秒就绪。" |
| 0:12–0:22 | Claude Code 窗口：输入 "create a three-phase power meter and show me live values" → 工具调用 → 设备 Online | "Then I ask Claude to build a power meter. Through the MCP server it picks a template, creates the device — and it's live on real Modbus TCP." | "然后让 Claude 建一台电表。通过 MCP 协议，它自动选模板、建设备——真实的 Modbus TCP 端口已经就绪。" |
| 0:22–0:30 | Device Points 面板实时值跳动（150V / 100A）→ pymodbus 终端读同一寄存器 | "Those aren't fake numbers — a real Modbus client reads the same registers. Fifty volts of fluctuation, exactly like a running motor." | "这些不是假数——真实的 Modbus 客户端读同一组寄存器，波动和真实电机一样。" |
| 0:30–0:42 | 故障注入：注入字序错误 → 读到垃圾值 → Frame Doctor 面板定位 | "Now the fun part. Flip the word order, and your SCADA sees garbage. The frame debugger decodes every field and points at the root cause — in seconds, not days." | "来点刺激的。翻转字序，SCADA 立刻读到乱码。报文诊断台逐字段解析，几秒钟定位根因——而不是几天。" |
| 0:42–0:52 | CI 场景：`protoforge` CLI 跑测试套件 → JUnit 报告 | "And it runs headless in CI — protocol test suites with JUnit output, so regressions fail the build, not the customer's site." | "它还能无头跑在 CI 里——协议测试套件输出 JUnit 报告，回归问题挡在构建阶段，而不是客户现场。" |
| 0:52–1:00 | 收尾卡：logo + install 命令 + 链接 | "MIT licensed. Docker, pip, or the official MCP registry. Links below." | "MIT 开源。Docker、pip、官方 MCP Registry，链接在简介。" |

## YouTube 描述模板

```
ProtoForge — open-source (MIT) industrial protocol simulator.
39 protocols · 138+ templates · 9 fault injections · MCP server.

GitHub: https://github.com/suoten/ProtoForge
MCP Quickstart: https://github.com/suoten/ProtoForge/blob/master/MCP_QUICKSTART.md
Official MCP Registry: io.github.suoten/protoforge
pip install "protoforge-sim[mcp]"

Chapters:
0:00 One container, 39 protocols
0:12 AI creates a power meter (MCP)
0:30 Fault injection + frame diagnosis
0:42 CI test engine
```

## B 站简介模板

```
开源工业协议仿真器 ProtoForge：39 种协议、138+ 设备模板、9 种故障注入，MIT 协议商用免费。
AI（Claude/Cursor）通过 MCP 直接创建设备、读写寄存器。
GitHub：https://github.com/suoten/ProtoForge
在线体验：https://protoforge.jjtt.net
进群：866599071（答案 ProtoForge）
#工控 #物联网 #Modbus #开源 #AI
```
