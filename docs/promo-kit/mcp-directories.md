# 海外 MCP 生态目录：补交与认领包

> 更新：2026-12-21。已上架的站不重复劳动；本文件只管还没覆盖的渠道。
> 统一短/长描述的唯一事实源是 `directory-descriptions.md`，本文件不再复制，只写各站差异。

## 现状（继承 directory-descriptions.md）

- ✅ official MCP Registry（io.github.suoten/protoforge）
- ✅ mcpservers.org（已上架 + 徽章）
- ✅ Glama（已认领；评分徽章实测可用：https://glama.ai/mcp/servers/suoten/ProtoForge/badges/score.svg）
- ✅ Smithery（smithery.yaml）
- ⏳ awesome-mcp-servers PR #23567 等徽章 → 见 `lists-pr-kit.md` §1
- ⏳ M8ven 认领（原计划不变）

## 1. PulseMCP（⚠️ 2026-12-23 实测：官方暂停收录取 submissions）

/submit 页面公告：新增收录与既有 listing 变更**全部暂停**，重开时间未定；期间他们自动从 Official MCP Registry 抓取——ProtoForge 已在 Registry，重开后会被自动收录。**当前无需动作**，重开后按下方素材提交：

入口：https://www.pulsemcp.com → "Submit server/client"。表单要素（直接粘贴）：

- Server name: `ProtoForge`
- One-liner:
  ```text
  Open-source (MIT) industrial protocol simulator with an MCP server — 39 protocols (Modbus, S7, OPC-UA, IEC 104, DNP3, BACnet, FANUC), 138+ device templates, fault injection, record & replay. Let Claude/Cursor create devices and read/write live points in natural language.
  ```
- Repository: https://github.com/suoten/ProtoForge
- Website: https://protoforge.jjtt.net
- Categories / tags: `industrial`, `scada`, `iot`, `modbus`, `testing`, `devtools`
- Pricing: Open source (MIT), free

提交后把日期与状态回写 `directory-descriptions.md`。

## 2. mcp.so（⚠️ 与作战手册对齐：付费收录，默认放弃）

《ProtoForge 作战手册》第五部分 2026-12-18 核实：**mcp.so 为付费收录**——转化率未验证前不为流量入口付钱，默认放弃。仅当后续发现免费收录入口时再评估；届时认领话术复用 `directory-descriptions.md` 统一短描述。

## 3. Cline MCP Marketplace（待核实是否仍在运营）

- 线索：GitHub `cline/mcp-marketplace`（若运营中，提交方式通常是给该仓库提 PR 加 JSON 条目）；
- 提交前以该仓库 README 当前要求为准；条目素材：name=`protoforge`、description=统一短描述、repository 链接、categories。

## 4. MCP 资讯类渠道（软性、随版本）

- 每次发版含 MCP 相关功能时，向 MCP weekly / newsletter 类刊物投稿；
- 文案 = `directory-descriptions.md` 统一长描述 + 一句 what's new；
- 各刊物的 submit 入口逐个核实后再投，不群发。

## 5. 其他抓取型站点（AgentSidekick / InnerVault / bestmcp.it / RepoCloud / SkillsLLM）

维持 `directory-descriptions.md` 原计划：逐站确认是否已收录，能认领就贴统一描述拿 verified 标记。
