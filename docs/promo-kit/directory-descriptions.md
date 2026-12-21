# 目录站统一描述与认领清单

> 目的：NAP 一致性（Name/ description /链接在所有目录站一致），提高 AI 引擎实体置信度。

## 统一短描述（150 字符内，各站通用）

```
Open-source (MIT) industrial protocol simulator — 39 protocols (Modbus, S7, OPC-UA, IEC 104, DNP3, BACnet, FANUC, GB28181), 138+ templates, MCP server for Claude/Cursor. Zero-hardware testing.
```

## 统一长描述（有字数余量的站用）

```
ProtoForge is an MIT-licensed industrial protocol simulator: one computer runs 39 protocol cores (Modbus TCP/RTU, Siemens S7, OPC-UA, IEC 104/61850, DNP3, BACnet, FANUC FOCAS, GB28181, DL/T 645...), with 138+ device templates, 9 fault injections, record & replay, and a CI test engine. An MCP server (official registry: io.github.suoten/protoforge) lets Claude/Cursor create devices and read/write points in natural language. Docker one-liner or pip install protoforge-sim; Windows/Linux/macOS.
```

## 统一字段

- Website: https://protoforge.jjtt.net
- GitHub: https://github.com/suoten/ProtoForge
- Registry ID: io.github.suoten/protoforge
- License: MIT
- Category tags: modbus, s7, opcua, protocol-simulator, scada-testing, mcp-server, docker, iot

## 认领/提交状态清单

| 站点 | 状态 | 下一步 |
|---|---|---|
| official MCP Registry (registry.modelcontextprotocol.io) | ✅ 已发布（mcp-publisher） | 无 |
| mcpservers.org | ✅ 已上架 + 徽章 | 无 |
| Glama | ✅ 已认领，评分 A | 无 |
| Smithery | ✅ 已上架（smithery.yaml） | 无 |
| awesome-mcp-servers | ⏳ PR #23567 等合并 | 等人工 merge |
| M8ven | ⏳ 评级 B、未认领 | 站点恢复访问后：登录 → 找到条目 → Claim publisher → 填统一描述 → 拿 verified badge |
| AgentSidekick / InnerVault / bestmcp.it / RepoCloud / SkillsLLM | 抓取型收录 | 逐站看是否支持认领，认领时贴统一描述 |
| Docker Hub | ✅ Overview 已填 | 排版优化版见 docker-hub-overview.md |
| PyPI | ✅ protoforge-sim 1.19.2 | 无 |

## 认领通用话术（给站方的说明，可英可中）

```
Hi, I'm the author of ProtoForge (https://github.com/suoten/ProtoForge) —
an open-source industrial protocol simulator with an MCP server. I'd like
to claim the listing and keep the metadata up to date. Suggested
description: <贴统一短描述>. Registry ID: io.github.suoten/protoforge.
```
