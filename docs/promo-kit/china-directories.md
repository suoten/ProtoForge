# 国内收录与荐项目渠道提交包

> 更新：2026-12-21。标注"已核实"的入口来自官网帮助页或 PR/表单实测；标注"待核实"的提交前先看该渠道当前说明。
> 硬性要求：所有对外文案中 QQ 群号 866599071、GitHub/Gitee/在线体验链接必须与仓库一致。

## 1. OSCHINA 开源中国（官方帮助页流程已核实）

**✅ 软件收录已投递（2026-12-23，审核中；官方口径约 1 个工作日）**——通过前不出现在"我的软件"列表，站内消息通知结果；通过后连投第二步的三条 v1.21.x 发版资讯。

**第一步：投递软件收录（一次性）**

入口：OSCHINA 首页右上角个人信息 → 投递资讯 / 软件 → 软件；审核约 1 个工作日。
官方 Tip：不要从产品角度写，多写开发者关注的特性、架构、原理。

软件介绍（直接粘贴）：

```text
ProtoForge 是一个 MIT 开源的工业协议仿真平台，在一台电脑上虚拟出 39 种工业协议设备：Modbus TCP/RTU、西门子 S7、OPC-UA、IEC 104/61850、DNP3、BACnet、FANUC FOCAS、MQTT (Sparkplug B)、DL/T 645 等，内置 138+ 行业设备模板、9 种故障注入（传感器卡死/漂移/噪声、间歇断线、丢包等）、报文录制回放和 CI 自动化测试引擎。

架构上基于 Python + FastAPI + Vue 3，每个协议核心独立监听端口，单实例可 500+ 设备并发；支持 Docker 一行启动、pip 安装、Windows 免安装便携包、K8s/Helm 与 ARM（树莓派）。除从站仿真外内置 Modbus/S7/IEC 104/DNP3 主站模式，可采集真实现场设备并同源输出多协议。粘贴十六进制报文可逐字段解析（类似 Wireshark），带 CRC/CS/BCC 校验。

内置 MCP Server（官方 MCP Registry 收录，24 个工具），Claude/Cursor 等 AI 助手可用自然语言直接建设备、读写测点、注入故障。适合 SCADA/网关/采集软件在无硬件条件下开发、联调、回归测试与教学实训。
```

字段：官网 https://protoforge.jjtt.net · 源码 https://github.com/suoten/ProtoForge · 许可 MIT · 语言 Python/Vue · 平台 跨平台 · 标签：工控、物联网、仿真测试、开源

**第二步：每次发版投"软件更新资讯"（持续）**

关联软件填 ProtoForge，模板：

```text
标题：ProtoForge vX.Y.Z 发布，<一句话版本亮点>
正文：开头 2-3 句背景 → 本次更新内容（中文，1-3 条）→ 未来计划（如有）→ 下载地址（GitHub Releases / Gitee / pip / Docker）→ 软件介绍（上面那段压缩到 3 句）。注意"资讯要有头有尾"。
出处：https://github.com/suoten/ProtoForge/releases/tag/vX.Y.Z
```

**第三步**：`docs/articles` 实战文章改投 OSCHINA 博客，提交后勾"自荐"。

联动：Gitee 仓库发 release 可触发"Gitee 快讯"自动推到 OSCHINA（在 Gitee 仓库设置里开启）。

## 2. HelloGitHub（✅ 项目已被社区收录——2026-12-23 表单实测提示"该项目已存在"）

**不要重复投稿**，改走认领（Badge）流程：打开 https://hellogithub.com/en/badge?full_name=suoten/ProtoForge → 复制徽章代码 → 贴入 README 并提交 README 文件名 → 官方审核通过即认领成功（享受更多推荐权益）。徽章代码拿到后同步更新本文件与两个 README。

角度：HelloGitHub 偏"入门、有趣、快速上手"——主打"一条 Docker 命令，笔记本变 39 种工业协议设备的实验室"。

推荐语（直接粘贴）：

```text
项目名：ProtoForge
仓库：https://github.com/suoten/ProtoForge
一句话：一条 Docker 命令把笔记本变成 39 种工业协议设备的"虚拟实验室"，零硬件做 PLC/SCADA 联调、测试和教学。
简介：MIT 开源。Modbus、西门子 S7、OPC-UA、IEC 104、DNP3、BACnet 等协议仿真，内置 138+ 设备模板和 9 种故障注入，浏览器里点一点就能建出数据会跳动的虚拟产线；还能让 Claude 等 AI 助手通过 MCP 直接指挥实验室。30 秒上手：docker run 一行命令，打开 localhost:8000 就有现成设备可以连。中文文档齐全，交流群 866599071。
```

收录后：按官网 badge 页流程给 README 戴 HelloGitHub 徽章（贴代码 → 提交 README 文件名 → 审核），可反哺后续推荐权重。

## 3. 阮一峰《科技爱好者周刊》（issue 自荐；入口经多个第三方汇总一致，提交前看仓库最新 issue 模板）

入口：github.com/ruanyf/weekly → Issues（自荐项目类）。**✅ 已提交：issue [#15268](https://github.com/ruanyf/weekly/issues/15268)（2026-12-18），每周五筛选，等待收录。**

文案：

```text
项目：ProtoForge —— 零硬件的工业协议仿真器
仓库：https://github.com/suoten/ProtoForge
说明：工控开发的经典痛点是"上位机写完了，设备还在海上"。ProtoForge 在一台笔记本上仿真 39 种工业协议（Modbus/S7/OPC-UA/IEC 104/DNP3/BACnet/FANUC 等）的设备，138+ 模板一键铺产线，支持故障注入、报文录制回放和 CI 测试引擎，MIT 开源，Docker 一行启动。还可以通过 MCP 让 Claude/Cursor 用自然语言操作整个虚拟实验室。
```

## 4. GitHubDaily（issue 投稿；入口经第三方汇总一致，提交前看仓库当前说明）

入口：github.com/GitHubDaily → Issues（按现有投稿 issue 格式）。**✅ 已提交：issue [#1739](https://github.com/GitHubDaily/GitHubDaily/issues/1739)（2026-12-23），等待编辑筛选。**

文案：

```text
ProtoForge — 开源工业协议仿真器（39 协议 / 138+ 模板 / MCP AI 驱动）
GitHub: https://github.com/suoten/ProtoForge
一台笔记本仿真 Modbus、S7、OPC-UA、IEC 104、DNP3、BACnet 等 39 种工业协议设备，零硬件完成 SCADA/网关联调与 CI 测试；内置 MCP Server，Claude/Cursor 可直接用自然语言创建设备、读写点位、注入故障。MIT，Docker 一行启动。
```

## 5. Gitee GVP（申请条件为第三方整理，以 Gitee 官方申请页为准）

据第三方资料（2025-2026），GVP 硬性条件约 10 条：托管在 Gitee、OSI 认可许可证、贡献者 ≥5、Star ≥100、年更新 ≥10 次、完善文档、积极响应用户反馈、官网显著位置标注 Gitee 链接、报道中源码用 Gitee 地址；年审制。

当前差距与动作：

1. 先查 Gitee 镜像现状（star 数、贡献者数）：gitee.com/suoten/ProtoForge；
2. README_zh-CN 与中文文章里引导"顺手点个 Gitee star"；
3. 每个版本同步发 Gitee release（顺手开 Gitee 快讯联动 OSCHINA）；
4. promo-site 页脚加 Gitee 链接；
5. 达标后再从 Gitee 站内入口提交 GVP 申请。

## 6. 投放注意

- 各渠道文案不要互相复制（平台审核 + 搜索重复度），本文件已按渠道分别改写；
- OSCHINA 资讯/博客是持续动作，随版本节拍走；其余多为一次性；
- 所有渠道文末统一带：GitHub/Gitee 链接 + QQ 群 866599071（入群答案 ProtoForge）。
