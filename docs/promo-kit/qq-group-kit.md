# QQ 群增长包（群号 866599071，入群答案 ProtoForge）

> 目标：152 → 300（约 4 周）→ 500（2-3 个月）。增长引擎 = 内容产量 × 明确的入群理由，不做裂变套路。

## 1. 群基础信息

- 群名：`ProtoForge 工业协议仿真交流群`（群号留在群名里，方便转发搜索）
- 群介绍（搜索可见，≤200 字）：

```text
MIT 开源工业协议仿真器 ProtoForge 官方交流群。Modbus/S7/OPC-UA/IEC 104/DNP3/BACnet 等 39 种协议零硬件仿真，138+ 设备模板，联调排障、教学实训、CI 测试交流，新人 5 分钟跑通第一个 demo。项目：github.com/suoten/ProtoForge（Gitee 同步）。入群答案：ProtoForge
```

## 2. 群公告

```text
【3 分钟跑通】docker run -d --name protoforge -p 8000:8000 suoten/protoforge → 打开 localhost:8000（admin/admin），Modbus 客户端连 localhost:5020 立刻有数据。
【群文件】01_新人必读：快速上手 + T1-T4 教程 + 39 协议端口速查表
【提问姿势】说清：协议 + 客户端版本 + 现象 + 关键报文截图；报文解析用在线 Frame Doctor：protoforge.jjtt.net/pro
【每周答疑】周五 20:30 集中答疑（平时 @群主 也行）
【顺手 star】用得顺手，GitHub/Gitee 点个 star 是对作者最大的支持 ⭐
```

## 3. 入群欢迎语（机器人版，无机器人则管理员手动发）

```text
欢迎！三件事：
1️⃣ 群文件《01_新人必读》5 分钟跑通第一个 demo
2️⃣ 提问请带：协议 + 客户端 + 现象 + 报文截图
3️⃣ 用得顺手帮点个 star：github.com/suoten/ProtoForge
S7/V 区、字节序、 CLOSE_WAIT 这类怪问题直接问，群里踩过的坑多。
```

## 4. 群文件目录（先用仓库现成文档上架）

```text
01_新人必读/
  README_zh-CN（导出 PDF）
  T1 Modbus TCP 快速上手 / T2 故障注入与异常码 / T3 RTU over TCP / T4 IEC 104
  （docs/tutorials/ 已有，直接打包）
02_资料速查/
  《39 协议端口速查表》（✅ 已生成：docs/promo-kit/assets/39-protocols-port-cheatsheet.md，上架前导出 PDF/图片即可）
  点表 CSV 模板包（examples/ 打包）
03_视频与文章/
  60 秒演示视频、3 篇实战文章 PDF
04_问题回放/
  群内精选排障记录（每月整理 1 篇）
```

钩子逻辑：**群文件里独有的东西，内容里就反复提**——"进群领《39 协议端口速查表》"。速查表制作完成后同步进 README_zh-CN 的社群段落。

## 5. 每周节奏（活跃 ≠ 灌水）

- 周五 20:30 固定答疑 30 分钟，纪要放群文件 04；
- 每周一发一条"本周更新"：release / 新文章 / 群文件新增；
- 新人提问 30 分钟内必须有人响应（前期靠作者本人，中期培养 2-3 个热心群友）；
- 每月把 1 个群内排障案例整理成文章发掘金/CSDN（群 → 内容 → 新群员的循环）；
- 每周记录：群人数、周新增、新人来源（欢迎语顺带问一句"从哪看到群号的"）。

## 6. 标准钩子段（各内容平台文末直接粘贴）

**一句话版**（知乎回答、评论区）：

> 工具是 MIT 开源的：github.com/suoten/ProtoForge（Gitee 同步）。用得顺手点个 star；踩坑交流加 QQ 群 866599071（答案 ProtoForge），群文件有上手教程和协议速查表。

**标准版**（文章、公众号）：

> ---
> ProtoForge 是 MIT 开源的工业协议仿真器（39 种协议 / 138+ 模板 / 故障注入 / CI 测试引擎），Docker 一行启动，在线体验：protoforge.jjtt.net。
> 觉得有用的话，GitHub / Gitee 点个 star，是对独立开发者最大的支持 ⭐
> 联调踩坑交流：QQ 群 866599071（入群答案 ProtoForge），群文件有《新人必读》和《39 协议端口速查表》。

**文章版**：标准版开头加一行：

> 另：ProtoForge 内置 MCP Server，可以让 Claude/Cursor 用自然语言直接建设备、读点位、注入故障——AI 驱动的虚拟工业实验室。

**B 站/视频简介模板**（与 video-script.md 的双语简介配合使用，加群钩子行）：

```text
ProtoForge：一台笔记本 = 39 种工业协议设备（MIT 开源）
✔ GitHub: https://github.com/suoten/ProtoForge （求 star ⭐）
✔ 在线体验: https://protoforge.jjtt.net
✔ Docker 一行启动；群文件有《新人必读》
💬 交流群 QQ 866599071（答案 ProtoForge）
```

置顶评论：

> 视频里的虚拟实验室是开源的（MIT）：github.com/suoten/ProtoForge，Docker 一行就能跑。加群 866599071 领《39 协议端口速查表》。下期想看哪个协议实战，评论区说。

## 7. 里程碑

- 250 人：钩子段全面上线 + 2 篇文章发布后自然达到；
- 500 人：需要 1 个出圈内容（MCP 角度视频或热门知乎回答）+ 收录渠道（HelloGitHub / GitHubDaily）带量；
- 每周数据回填到 `launch-calendar.md` 末尾的复盘表。
