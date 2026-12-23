# 精选列表（awesome / 精选仓库）PR 文案包

> 更新：2026-12-21。文中渠道与入口均已核实（PR 页面原文 / GitHub API 实时查询）。

## 0. 状态总览

| 列表 | 状态 | 下一步 |
|---|---|---|
| punkpeye/awesome-mcp-servers | ✅ PR #23567 条目已带 score 徽章（2026-12-23 实测分支），仅待人工合并；描述已更正 39 | 每周跟催 |
| awesome-industrial/awesome-industrial-automation | ✅ suggestion issue [#30](https://github.com/awesome-industrial/awesome-industrial-automation/issues/30) 已提交（2026-12-18，bot 自动转 PR） | 等转 PR/合并；§2.1 文案备用 |
| ITI/ICS-Security-Tools、Awesome-ICSSecurity | ✅ PR #123 / PR #1 已提交（2026-12-18） | 等人工 review |
| mifunc/awesome-modbus | 未提交（可选补投） | §2.2 |
| leaberg69/awesome-industrial-modbus | 未提交（可选补投） | §2.3 |
| vinta/awesome-python | 暂不建议（通用大列表门槛高，等 star 500+ 再试） | — |

## 1. awesome-mcp-servers PR #23567 —— ✅ 合规，仅待人工合并（2026-12-23 实测）

实测 PR 分支 `add-protoforge-industrial` 的 README（第 3147 行）：条目已完整带上维护者要求的 score 徽章格式（该 PR 第二枚 commit，2026-12-18），PR 已打上 `has-glama` 标签：

```markdown
- [suoten/ProtoForge](https://github.com/suoten/ProtoForge) [![suoten/ProtoForge MCP server](https://glama.ai/mcp/servers/suoten/ProtoForge/badges/score.svg)](https://glama.ai/mcp/servers/suoten/ProtoForge) 🐍 🏠 🪟 🐧 🍎 - MCP server (24 tools) that lets Claude/Cursor spin up 39 kinds of simulated industrial devices ...
```

2026-12-23 顺手提交 `4db486b`：条目描述 34→39 kinds、PR 描述同步更正、留评论说明。剩余动作只有**每周跟催人工合并**（礼貌询问队列进度，勿频繁）。

> 历史备注：此前"维护者要求补徽章、尚未补"为误判——徽章在维护者留言后当天的第二个 commit 里就已加上。

## 2. 工业自动化类列表（已核实存在，小而准）

通用规则：

- 条目按仓库现有格式插入对应分区（多数按字母序）；
- 一行一条：`- [ProtoForge](链接) - 描述`，描述首字母大写、句尾不加句号、不带营销词；
- 提交前先读每个仓库 README/CONTRIBUTING 的条目格式要求，有模板就照模板。

### 2.1 awesome-industrial/awesome-industrial-automation

- 仓库：https://github.com/awesome-industrial/awesome-industrial-automation
- 定位：开源工业自动化资源列表（SCADA / PLC / IIoT / Industry 4.0），组织维护、近期持续更新
- 分区：投到 Simulation / Testing / Protocol 工具类（以仓库实际分区命名为准）

条目文案（英文）：

```markdown
- [ProtoForge](https://github.com/suoten/ProtoForge) - MIT-licensed simulator for 39 industrial protocols (Modbus, S7, OPC-UA, IEC 104, DNP3, BACnet, FANUC) with 138+ device templates, 9 fault injections, record & replay and an MCP server for AI-driven testing
```

PR 描述模板：

```markdown
Add ProtoForge to <section>

Zero-hardware simulator for 39 industrial protocols; MIT license;
Docker / pip / Windows portable; MCP server listed in the official
MCP Registry (io.github.suoten/protoforge).
```

### 2.2 mifunc/awesome-modbus

- 仓库：https://github.com/mifunc/awesome-modbus（中文列表）
- 条目文案（中文）：

```markdown
- [ProtoForge](https://github.com/suoten/ProtoForge) - MIT 开源工业协议仿真器，Modbus TCP/RTU 主从站一体，138+ 设备模板、9 种故障注入，主站模式可采集真实设备并做多协议转换
```

### 2.3 leaberg69/awesome-industrial-modbus

- 仓库：https://github.com/leaberg69/awesome-industrial-modbus
- 条目文案（英文）：

```markdown
- [ProtoForge](https://github.com/suoten/ProtoForge) - Open-source (MIT) simulator with Modbus TCP/RTU master and slave, 138+ device templates, 9 fault injections, record & replay, CI test engine
```

## 3. 提交节奏

- §1 已完成（条目合规），只剩每周跟催合并；
- §2 三个 PR 各约 15 分钟，分 3 天提交，便于逐个跟进 review；
- 每个列表被合并 / 被拒后，把结果回写 `directory-descriptions.md` 的状态清单。
