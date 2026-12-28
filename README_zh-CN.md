<div align="center">

<!-- PROJECT LOGO -->
<br />
<h1>🖥️ ProtoForge</h1>
<p><b>一台电脑 = 39 种工业设备</b></p>
<p><sub>ProtoForge — 开源（MIT）零硬件工业协议仿真器：39 种协议（Modbus TCP/RTU、OPC UA、西门子 S7、IEC 104、DNP3、BACnet、MQTT），140+ 设备模板，MCP server。无需真实 PLC 即可测试 SCADA / HMI / 网关 / CI —— zero-hardware industrial protocol simulator for testing SCADA, HMI, gateways and CI without physical PLCs.</sub></p>
<p>零成本模拟 PLC、传感器、摄像头，测试你的上位机和物联网网关</p>

[![Python](https://img.shields.io/static/v1?label=Python&message=3.10%2B&color=blue&logo=python&logoColor=white)](https://python.org)
[![FastAPI](https://img.shields.io/static/v1?label=FastAPI&message=0.115%2B&color=green&logo=fastapi&logoColor=white)](https://fastapi.tiangolo.com)
[![Vue](https://img.shields.io/static/v1?label=Vue&message=3.x&color=brightgreen&logo=vuedotjs&logoColor=white)](https://vuejs.org)
[![License](https://img.shields.io/static/v1?label=License&message=MIT&color=yellow&logo=opensourceinitiative&logoColor=white)](LICENSE)
[![Docker](https://img.shields.io/static/v1?label=Docker&message=%E6%9E%81%E9%80%9F%E9%83%A8%E7%BD%B2&color=blue&logo=docker&logoColor=white)](https://hub.docker.com/r/suoten/protoforge)
[![Listed on mcpservers.org](https://mcpservers.org/badge.svg)](https://mcpservers.org/servers/suoten/protoforge)
[![ProtoForge MCP on mcprush](https://mcprush.com/badge/protoforge-mcp/score.svg)](https://mcprush.com/to/protoforge-mcp?ref=badge)
[![Listed on Serverdex](https://serverdex.io/brand/badge.svg)](https://serverdex.io/server/io-github-suoten-protoforge)

<p align="center"><img src="docs/images/protoforge_mcp_demo.gif" alt="AI 通过 MCP 驱动虚拟工业设备：创建 Modbus 电表 → 读取实时值 → 定位字序故障" width="860"></p>
<p align="center"><sub>让 Claude 用一句话拉起虚拟电表 → 真实 Modbus TCP 读实时值 → 60 秒定位字序故障。全程无硬件。</sub></p>

[🚀 在线体验](https://protoforge.jjtt.net) · [🚀 新手保姆级教程](docs/新手保姆级教程.md) · [📖 完整上手教程](docs/tutorials/ProtoForge完整上手教程.md) · [📖 5分钟上手](#-5分钟上手) · [💬 QQ交流群 866599071](https://qm.qq.com/cgi-bin/qm/qr?k=8jGiq7UgneoOCuc5SV-FOFsb49mlmEhK&jump_from=webapi&authKey=efY0P+0PSa3KjkWLsg4Kt1M7+pQZPv7iBiwRkn6e5u8MbzK8cklSKSwvY3WGrnFa) · [English（GitHub 默认）](https://github.com/suoten/ProtoForge)

```bash
docker run -d --name protoforge \
  -p 8000:8000 \
  -p 5020:5020 -p 4840:4840 -p 102:102 -p 1883:1883 \
  -e PROTOFORGE_ADMIN_PASSWORD=admin \
  -v protoforge-data:/app/data \
  suoten/protoforge:latest
```

> 浏览器打开 **http://localhost:8000**，用 `admin` / `admin` 登录 —— 设备已在运行，Modbus 客户端现在就能连 `localhost:5020`。

> 💼 开源版（MIT）**永久免费、已开源能力永不加锁**。付费版本与专业服务见[文末说明](#-企业服务--专业支持)。

**39 种协议** · **140+ 设备模板** · **9 种故障注入** · **协议录制回放** · **自动化测试引擎** · **测试数据闭环** · **性能基准** · ✅ Windows / Linux / macOS
> ⚠️ **唯一官方仓库**：ProtoForge 的唯一官方仓库是 [suoten/ProtoForge](https://github.com/suoten/ProtoForge)（Gitee 同步：[gitee.com/suoten/ProtoForge](https://gitee.com/suoten/ProtoForge)）。GitHub 上其他同名或改名的仓库均为第三方搬运的旧版本快照，**不提供更新、新协议与支持**，最新版本以本仓库为准。发现疑似搬运仓库欢迎举报。

![仪表盘](docs/images/1.png)

</div>

---

## 🔥 为什么选 ProtoForge？

### 💢 开发者的真实痛点

| # | 你遇到的痛点 | 有多痛 | ProtoForge 怎么解决 |
|---|------------|--------|-------------------|
| 1 | **协议报文对不上，不知道哪里错了** | 客户说读不到数据，你抓包看 hex 对了半天，3天找不到原因 | WebSocket 实时调试日志，按协议/方向/关键词筛选，点击查看报文详情，秒级定位问题 |
| 2 | **模拟器太乖，上线就出事** | 测试环境永远返回正确值，上线后真实 PLC 断连/超时/返回异常码，全炸 | 内置9种故障注入：传感器卡死/漂移/噪声/失效、间歇断连/延迟/丢包、设备故障/执行器卡死，上线前测全异常场景 |
| 3 | **测试全靠手点，回归一下午** | 每次改完代码：手动建设备→启动→读数据→验证，一个回归搞一下午 | 自动化测试引擎：13种断言、变量提取、测试套件、HTML报告+趋势分析，SDK一行代码跑全部测试 |
| 4 | **客户现场出问题，没法复现** | 客户说昨天下午3点数据不对，没有录制，没法回放，只能猜 | 协议录制回放：录制通信报文→按需回放→验证修复，Gzip压缩存储 |
| 5 | **新人不懂协议，教1周才干活** | 地址偏移、功能码、字节序全搞混，手把手教还是出错 | 每个协议内置4语言代码示例(Python/C#/Java/Go)，140+个模板即用型配置，照着抄就能干 |
| 6 | **多协议联调，环境搭1周** | 同时测 Modbus+S7+MQTT，找3台不同厂商设备，配3套参数 | 39种协议一台电脑全搞定，Docker 30秒启动，一键生成100台虚拟设备 |
| 7 | **协议安全不敢测** | OPC-UA证书/TLS加密/GB28181 SRTP，生产不敢动，测试又没有 | 证书自动生成、TLS加密、SRTP全支持，安全场景随便测 |

### 💰 硬件成本对比

| 场景 | 传统方式 | ProtoForge |
|------|---------|------------|
| 测 Modbus | 买 PLC（￥3000+） | 1 条命令启动虚拟设备 |
| GB28181 联调 | 买摄像头（￥500+） | 自动注册、自动推流 |
| 测 39 种协议 | 买各种厂商设备（￥50000+） | 一台电脑全部模拟 |
| 压力测试 | 部署几十台物理设备 | 一键生成 100 台虚拟设备 |
| 给客户演示 | 带一堆硬件出差 | 笔记本上完整演示 |
| 工科实训教学 | 建协议实训台：PLC/网关/传感器几十万起步，每期设备维护 | 一间机房 + Docker，每台电脑就是一个 39 协议虚拟实训台，9 种故障注入覆盖异常教学场景 |

### ⚖️ 横向对比

| | ProtoForge | 实体 PLC / 设备机架 | 常见商业协议模拟器 |
|---|---|---|---|
| **授权 / 成本** | MIT，永久免费 | 硬件采购 + 维护 | 按席位 / 按协议付费 |
| **协议数量** | 39 种协议核心，一个平台 | 每台设备一套厂商协议栈 | 单品通常 1–5 种协议 |
| **CI 集成** | 原生：CLI 测试引擎 + Docker | 人工台架操作 | 少见 / 受限 |
| **故障注入** | 内置 9 种模式（超时/漂移/断连...） | 需要物理接线制造故障 | 因产品而异 |
| **录制回放** | 内置 | 需额外工具（Wireshark 等） | 因产品而异 |
| **AI / 自动化** | MCP server——Claude/Cursor 直接驱动整个仿真实验室 | 无 | 无 |
| **适用场景** | CI 回归、联调演示、实训机房、客户端容错测试 | 真机验收测试 | 单协议调试 |

---

## ⚡ 30 秒启动（Docker 推荐）

```bash
docker run -d --name protoforge \
  -p 8000:8000 \
  -p 5020:5020 -p 4840:4840 -p 102:102 -p 1883:1883 \
  -e PROTOFORGE_ADMIN_PASSWORD=admin \
  -v protoforge-data:/app/data \
  suoten/protoforge:latest
```

浏览器打开 **http://localhost:8000**，用 `admin` / `admin` 登录。

> 💡 第一次使用？这就是最简单的方式，不需要安装 Python、Node.js、Git。
>
> 📚 **新手上手手册（中文，每篇 10 分钟）**：[① 装完怎么用：10 分钟读到第一个实时数据](docs/guides/01-protoforge-first-10-minutes.md) · [② 改值/联动/故障注入/备份升级](docs/guides/02-protoforge-devices-rules-guide.md) · [③ 连不上/读数乱排查速查表](docs/guides/03-protoforge-connection-troubleshooting.md) · [④ 工控术语大白话词典](docs/guides/04-protoforge-beginner-glossary.md)
>
> 📖 **[完整上手教程](docs/tutorials/ProtoForge完整上手教程.md)**（一篇覆盖全流程）：安装启动、界面地图、10 分钟跑通第一台 Modbus TCP 设备、设备与测点、场景与联动规则、仿真测试/测试计划/合规检测、日志排错、模板与 SCL 导入、联调集成/转发/录制/Webhook、系统设置/审计/备份、CLI/MCP/AI、升级与 FAQ、39 种协议默认端口表——所有数量、端口、按钮名按当前版本实测校正
>
> 🏫 **带学生？** 免费开源的[样板实训包](docs/training-kit/实训包-课程大纲与实验手册.md)：8 实验 + 机房一键部署 + 考核评分表，一间机房就是 39 协议虚拟实训台；商业交付版（含教师培训）见[文末服务表](#-企业服务--专业支持)。
>
> 🔌 **为什么要映射这些端口？** `-p 5020:5020` 等是把客户端要连的**协议端口**暴露到宿主机：`5020` Modbus TCP（行业标准 502 需管理员权限，ProtoForge 默认用 5020 免 root）、`4840` OPC UA、`102` 西门子 S7、`1883` MQTT。只映射 `8000` = 网页能开，但外部软件连不上任何协议端口。按需映射，完整默认端口表见 [排查速查表](docs/guides/03-protoforge-connection-troubleshooting.md)。
>
> 📦 **NAS 部署**（飞牛 OS / 群晖等带 Docker 的 NAS）：不用上传代码，直接用镜像——图形界面 / 一条命令 / compose 三种方式见 [docs/飞牛OS部署指南.md](docs/飞牛OS部署指南.md)
>
> 🌐 **http://localhost:8000 就是 Web 界面**，不是只有 API。ProtoForge 的后端（FastAPI）会自动托管前端页面，不需要单独的 Nginx 或前端服务器。API 文档在 `/docs`，前端页面直接访问根路径 `/`。
>
> 🔐 **密码说明**（优先级从高到低）：
> - `.env` 里的 `PROTOFORGE_ADMIN_PASSWORD=xxx`：设置了它就是登录密码，**并且启动时会自动同步写入 `data\.admin_password` 文件**（v1.17.1 起——打开密码文件看到的永远是与实际生效一致的密码）
> - 未设置时：使用程序旁的 `data\.admin_password` 文件里的密码（首次启动随机生成，**重启不变**，v1.11.1 起沿用）；docker 在容器 `/app/data/.admin_password`（`docker exec protoforge cat /app/data/.admin_password` 查看）
> - 生产环境请务必修改为强密码
>
> 🔧 **登录不上（Invalid username or password）排查**：
> 1. 打开 `data\.admin_password` 复制密码登录（复制时注意别带末尾换行/空格；该文件内容即当前生效密码）；
> 2. 还不行就把密码固定下来重启：`.env` 加 `PROTOFORGE_ADMIN_PASSWORD=新密码`（docker 加 `-e`）——重启后用新密码登录，文件也会同步更新；
> 3. 多次输错触发账户锁定时，等 5 分钟或重启服务自动解锁；
> 4. 老版本（≤v1.11.0）升级后密码"变了"属于已知缺陷（每次重启重新随机），升级后按上述方式设定固定密码即可一劳永逸。
>
> 🛠️ **部署反复失败？** 我们提供付费部署支持：远程协助部署（Docker / Windows 便携包 / 企业内网 / NAS / 多实例）+ 环境调优 + 验收测试。开源版本身永久免费，服务只解决"你的环境跑不起来"这个问题——详询 QQ 群 866599071 或 suoten@163.com，也可登录后在左侧「服务与支持」页查看全部服务。

---

## 🎬 功能预览

**10 秒上手**：选模板 → 设备秒级 Online → 实时寄存器值跳动 → 客户端接入地址 → 实时报文解码追踪

![ProtoForge 10 秒上手演示](docs/images/demo.gif)

### 📊 仪表盘 — 全局状态一目了然

设备总数、运行中协议、仿真场景、设备模板数量实时统计，快速操作入口一键触达。

![仪表盘](docs/images/1.png)

<details>
<summary><b>📖 🎬 功能预览 — 其余 11 张实机截图（点击展开）</b></summary>

### 🔧 设备管理 — 所有仿真设备集中管控

支持按协议筛选、批量启停、快速创建。每台设备显示协议类型、在线状态、测点数量，支持测点读写、链路追踪、编辑配置。

![设备管理](docs/images/2.png)

### 🌐 协议服务 — 35 种从站/设备仿真 + 4 种主站模式

Modbus TCP/RTU、OPC-UA、MQTT（含 Sparkplug B）、HTTP、GB28181、BACnet、Siemens S7/S7Comm-Plus、Mitsubishi MC、Omron FINS、Rockwell AB、Beckhoff ADS、Atlas Copco Open Protocol、SL 651-2014、DL/T 698.45、Q/GDW 376.1、OPC-DA、FANUC FOCAS、MTConnect、Mettler-Toledo、PROFINET IO、EtherCAT、IEC 60870-5-104、IEC 61850、CoAP、DDS、DNP3、DL/T 645（2007/1997）、CJ/T 188、松下 MEWTOCOL、自定义 TCP/UDP 等，全部支持独立配置端口和高级参数。

![协议服务](docs/images/3.png)

### 🔗 主站模式（Modbus/S7/IEC 104/DNP3）— 不只有仿真，还能连真实设备

除了模拟从站，ProtoForge 现在可以**主动拨出**连接现场真实设备——Modbus Master（TCP/RTU-over-TCP/串口）、S7 Master（DB/M/I/Q 全地址）、IEC 104 Master（总召遥测遥信 + 遥控遥调）、DNP3 Master（Class 0/事件轮询 + G10/G41 遥控）。远端数据进入本地点位存储：

- **协议转换免费获得** — SCADA 走 Modbus 采、上位机走 S7 读、调度走 104 遥信，同一个真实设备的数据随取随用
- **测试引擎直接断言** — "读真实从站 → 断言响应值 → 记录报告"自动回归，无需新增任何测试步骤类型
- **工程排障可靠** — 断线指数退避重连、点位质量标记（good/bad）、轮询统计与最后错误可查

另配套**报文字段级解析器**：粘贴一帧报文 hex，按协议逐字段展开（Wireshark 式），CRC/CS/BCC 自动校验，9 种协议覆盖——联调排障、驱动开发、教学演示一步到位。

### 🏭 仿真场景 — 组合多设备定义联动规则

创建场景、批量管理设备集合，支持导入导出，快速复现工厂环境。

![仿真场景](docs/images/4.png)

### 🎨 场景编排器 — 可视化拖拽设备拓扑

自由拖拽布局设备节点，直观展示设备间关系，支持保存布局、添加设备、一键启停整个场景。

![场景编排器](docs/images/5.png)

### 📦 模板市场 — 140+ 设备模板开箱即用

PLC、传感器、数控机床、IoT 设备、摄像头、楼宇设备、电力保护装置、IED、环境传感器等分类筛选，选择模板一键创建仿真设备。

![模板市场](docs/images/6.png)

### 🧪 仿真测试 — 自动生成测试用例

系统根据当前设备和场景自动生成测试任务，一键验证测点读写、场景启停、规则触发等功能。

![仿真测试](docs/images/7.png)

### 📋 测试计划 — 版本化测试用例管理

创建测试计划，定义测试套件和故障场景，一键执行并生成 JUnit XML / JSON / HTML 报告。支持克隆、版本管理、执行历史追踪，CI/CD 集成一行命令搞定。

### 🛡️ 合规检测 — 协议标准合规性验证

内置 Modbus TCP、S7、OPC-UA、IEC 104、MQTT 五大协议合规检测器，一键检测通信报文是否符合协议标准，生成合规评分和违规详情报告。

### 🐛 调试日志 — 实时协议报文追踪

WebSocket 零延迟推送，按协议/方向筛选，关键词搜索，支持暂停、导出 JSON，快速定位开发问题。

![调试日志](docs/images/8.png)

### 🔗 联调集成 — EdgeLite 网关无缝对接

对接 EdgeLite 网关，完成设备注册→连接→采集→验证→监控的完整联调链路，5 步可视化流程一目了然。

![联调集成](docs/images/9.png)

### ⚙️ 系统设置 — 可视化配置无需改代码

服务器端口、数据库路径、日志级别、CORS 源、InfluxDB 转发、协议端口等全部可在前端直接修改。

![系统设置](docs/images/10.png)

### 🛡️ 审计日志 — 全操作留痕

用户操作、资源变更全程记录，支持按用户名、操作类型、资源类型筛选审计。

![审计日志](docs/images/11.png)

### 💾 备份恢复 — 一键导出导入全库数据

将设备、场景、模板和审计日志导出为 JSON 备份文件，跨环境迁移、版本控制、灾难恢复轻松搞定。

![备份恢复](docs/images/12.png)

---


</details>

## ✨ 核心特性

- **39 种工业协议** — 35 种从站/设备仿真（Modbus TCP/RTU、OPC-UA Server/Client、MQTT、MQTT Sparkplug B、HTTP、GB28181、BACnet、Siemens S7/S7Comm-Plus、Mitsubishi MC、Omron FINS、Rockwell AB、Beckhoff ADS、Atlas Copco Open Protocol、SL 651-2014 水文遥测、DL/T 698.45 面向对象电表、Q/GDW 376.1 用电信息采集、OPC-DA、FANUC FOCAS、MTConnect、Mettler-Toledo、PROFINET IO、EtherCAT、IEC 60870-5-104、IEC 61850、CoAP、DDS、DNP3、DLT/T 645（2007/1997）、CJ/T 188、松下 MEWTOCOL、自定义 TCP/UDP）+ 4 种主站模式（Modbus Master、S7 Master、IEC 104 Master、DNP3 Master）
- **协议黄金用例门禁** — 服务端协议字节级黄金帧回归 + 4 种主站协议回环集成（真实 socket 收发、CI 强制门禁），协议实现对照标准原文逐字节验证，杜绝"模拟器不像真设备"
- **测试数据闭环（v1.10.0）** — 环境即代码（YAML manifest 进 Git，`protoforge env apply/diff/export`）、数据基线容差对比（回归结论直接出报告）、Allure2/归档 PDF 报告、测试计划 cron 定时执行 + 钉钉/企业微信/邮件/Webhook 通知、两次执行对比定位回归
- **性能基准与大规模（v1.11.0）** — 1000 设备/10 万测点实测 tick 1.1ms；Modbus 线级读 P99 0.54ms、2458 读/秒；`protoforge benchmark` 一条命令复现官方数字，回退 >10% CI 门禁；性能白皮书随版本发布
- **点表导入（v1.7.0）** — 客户点表 Excel/CSV 粘贴或上传，自动识别西门子/三菱/欧姆龙/Modbus/DL-T645 等 15 类厂商地址风格，冲突与类型疑点预览确认后一键建设备
- **IEC 61850 SCL/ICD 导入** — 上传真实装置 `.icd/.cid/.scd` 文件（多 IED 可选），按 `DataTypeTemplates` 递归展开 DO/SDO/DA/BDA 生成 ProtoForge 模板：模板页「导入 SCL/ICD」向导（解析预览、跳过原因、点表摘要、导入后一键实例化），或 `protoforge scl import` CLI / `POST /api/v1/templates/import-scl`，支持枚举 value_map，生成模板可直接实例化并接入内置 MMS 从站
- **告警行为学（v1.8.0）** — 告警风暴（突发/持续）、抖动 chattering、SOE 毫秒时标事件序列三大行为模型；配套官方演示场景（锅炉房/产线/泵站，`examples/scenarios/` 一键导入）；传感器漂移支持按天粒度——测告警系统的数据不再是"假"的
- **桌面版（v1.6.0）** — `protoforge desktop` 或双击便携包 exe：自动起服务 + 自动打开界面 + 可选系统托盘 + 新版本气泡提示；数据随 exe 目录走，解压即用
- **`protoforge doctor` 一键自检** — 端口冲突、特权端口、依赖完整、数据库可写、容器网络拓扑逐项体检，部署类问题发 issue 前先自诊（支持 `--json`）
- **全链路仿真** — 不只是模拟数据，完整模拟协议交互过程（如 GB28181：SIP注册→目录查询→INVITE→RTP视频推流→BYE）
- **140+ 设备模板** — PLC、传感器、CNC、摄像头、HVAC、伺服驱动器、保护继电器、IED、环境传感器、微电网、智能电表、水/气/热表，选模板→起名字→一键创建
- **实时调试日志** — WebSocket 实时推送协议交互报文，按协议/方向/关键词筛选，点击查看详情，快速定位开发问题
- **可视化场景编排** — 可视化设备联动规则编辑器，支持阈值/值变化/定时/脚本四种规则类型
- **一键仿真测试** — 自动生成测试用例，智能诊断问题
- **数据转发** — InfluxDB / HTTP Webhook / 文件，一键对接
- **协议录制回放** — 记录通信报文，按需回放验证，支持加密存储
- **Prometheus 指标** — 内置监控端点，对接 Grafana
- **插件系统（v1.15.0）** — 第三方不改核心即可扩展：`data/plugins/<id>/plugin.json` 放置即用（自带协议/模板/端口），pip 分发走 entry_points；示例电力行业包（10kV 电表 + IEC 104 FTU）见 `examples/plugins/`，`GET /plugins` 查看已加载清单
- **JWT 认证 + RBAC** — 4 种角色（admin/operator/user/viewer），100% API 端点权限覆盖，bcrypt 安全密码存储
- **API 限流保护** — 内置速率限制，防止暴力破解和滥用
- **双数据库支持** — SQLite 开箱即用，PostgreSQL 生产级支持
- **EdgeLite 网关对接** — 设备配置中填写网关地址，自动注册到 EdgeLite
- **可视化系统设置** — 前端直接修改端口和配置，无需改代码
- **多语言 SDK** — Python（同步/异步 90+ 方法，覆盖全部 API）、Java / Go / C#（核心方法：设备/场景/协议管理）
- **gRPC 远程管理** — 15 个 RPC 方法，支持跨语言远程调用
- **MCP Server（v1.13.0）** — Claude/Cursor 等 AI 编程助手经 MCP 直接操作仿真器：搜模板→建设备→读写点位→跑断言→取连接指南，`protoforge mcp` 一条命令拉起
- **CSV 批量导入导出** — 设备配置一键导出 CSV，批量导入快速创建多台设备，跨环境迁移效率倍增
- **录制回放压缩** — Gzip 压缩存储，节省磁盘空间
- **数据库备份恢复** — 一键导出/导入全库数据 JSON
- **协议安全增强** — OPC-UA 证书自动生成、MQTT TLS 加密、GB28181 SRTP、录制报文加密
- **K8s 部署** — 完整 Kubernetes 部署方案（YAML 一键部署）
- **IoT 测试平台** — 测试计划管理（版本化/克隆/执行历史）、协议合规检测（5 协议合规规则+评分报告）、JUnit/JSON/HTML 报告导出、CI/CD 集成（`protoforge test run`）
- **故障切换** — 主备健康检查，自动晋升，回调通知
- **前端国际化** — 中英文双语，一键切换
- **Docker 多架构** — 支持 amd64/arm64（通过 docker buildx 构建），CI 自动推送 Docker Hub + PyPI

***

## 📥 更多安装方式

### 方式二：一键脚本部署

✅ Windows · ✅ Linux · ✅ macOS

如果没有 Docker，也不想手动敲命令，用一键脚本。

**第 1 步：下载项目代码**

打开 <https://github.com/suoten/ProtoForge>，点击页面上的绿色 **"Code"** 按钮 → 点击 **"Download ZIP"** → 把下载的 ZIP 文件解压到一个文件夹（比如桌面）。

> ⚠️ **目录很重要**：不要解压/安装到 `C:\Program Files` 等系统保护目录！
> 那里受系统权限保护，依赖安装与数据写入会出问题（典型报错 `No module named 'pydantic'`）。
> 请解压到**普通目录**（如 `D:\ProtoForge`、桌面、`C:\Users\你的用户名\Desktop` 均可）。

**第 2 步：运行安装脚本**

- **Windows**：进入解压出来的文件夹（通常叫 `ProtoForge-main`），双击 `install.bat`
- **Linux / macOS**：打开终端，进入解压出来的文件夹（通常叫 `ProtoForge-main`），运行：
  ```bash
  chmod +x install.sh
  ./install.sh
  ```

脚本会自动检测 Python 版本、创建虚拟环境、安装依赖、构建前端，然后自动启动服务。

**安装窗口会自动关闭**——服务在标题为 **"ProtoForge 服务运行中（请勿关闭）"** 的独立窗口里运行（日志实时滚动是正常现象，关闭那个窗口 = 停止服务）。稍候浏览器会自动打开 **http://localhost:8000**（即脚本窗口显示的地址），用 `admin` / 你设置的密码 登录。

> 🌐 **http://localhost:8000 就是 Web 界面**。后端自动托管前端，不需要 Nginx。

> 💡 如果脚本安装依赖时卡住不动，通常是网络问题。可以先设置国内镜像再重试：
>
> ```bash
> # pip 镜像（二选一，cmd 或 PowerShell 里运行）
> pip config set global.index-url https://mirrors.aliyun.com/pypi/simple/
>
> # npm 镜像
> npm config set registry https://registry.npmmirror.com
> ```

### 方式三：手动部署（开发者 / 高级用户）

✅ Windows · ✅ Linux · ✅ macOS

熟悉命令行的用户，或需要自定义配置。详细步骤见 [DEPLOYMENT.md](DEPLOYMENT.md)。

### 桌面版：双击就能用（v1.6.0 新增）

为"现场机器没 Docker、不想装 Python"的场景准备的一键形态：

**便携包（推荐）**：从 [GitHub Releases](https://github.com/suoten/ProtoForge/releases) 下载
`ProtoForge-v1.6.0-win64-portable.zip`（约 45MB）→ 解压 → 双击 `ProtoForge.exe` →
界面自动在浏览器打开。数据（设备/场景/模板）保存在 exe 旁的 `data\` 目录——
**整个文件夹拷到 U 盘或另一台机器，配置原样带走**。

> 📎 若 Release 尚未附带 zip 资产，可自行构建（下述开发者命令，需一次 Node.js + Python 环境）。

```text
ProtoForge.exe                     ← 双击：起服务 + 自动开界面（托盘常驻）
ProtoForge.exe doctor              ← 环境自检
ProtoForge.exe install-service     ← 安装为 Windows 服务（开机自启）
```

自行构建便携包（开发者）：

```bash
python scripts/build_desktop.py    # PyInstaller 构建 + 产出 dist/*.zip（≤300MB 验收）
```

**源码运行桌面模式**：`python -m protoforge desktop`（默认端口 18080，被占用自动顺延；
重复启动直接打开已运行实例的界面）。可选托盘：`pip install 'protoforge-sim[desktop]'`。

<details>
<summary><b>📖 ⚙️ Windows 开机自启动与数据保存（点击展开）</b></summary>

### 开机自启动与数据保存（Windows）

<details>
<summary><b>开机自动运行 ProtoForge — 点击展开</b></summary>

**日常启动**：双击项目文件夹里的 `quickstart.bat` 即可（自动检查环境 → 启动服务 → 提示访问地址）。窗口保持开着服务就在运行，关闭窗口或按 `Ctrl+C` 即停止。

**方式一（推荐，v1.5.0 起）：安装为 Windows 系统服务**——开机自启、崩溃自动拉起、日志自动轮转。两种入口等价：

```text
protoforge install-service        ← v1.6.0 起 CLI 直接安装（管理员终端）
scripts\install_service.bat       ← 仓库脚本方式
```

需要 [NSSM](https://nssm.cc/download)（放到 `tools\nssm.exe` 或 PATH）。卸载：
`protoforge uninstall-service` 或 `scripts\uninstall_service.bat`。
日志在 `logs\service-out.log`。详见 [DEPLOYMENT.md](DEPLOYMENT.md) 的「Windows 服务化」章节。

**方式二（轻量）：启动文件夹自启**——不需要管理员权限，适合个人电脑：

```text
scripts\install_autostart.bat   ← 双击，一键安装开机自启
```

- 安装后会在你的"启动"文件夹放入一个隐藏启动脚本，每次开机登录后自动运行 ProtoForge
- **卸载自启**：按 `Win + R`，输入 `shell:startup` 回车，在打开的文件夹里删除 `ProtoForge_AutoStart.vbs` 即可
- 自启运行日志在项目目录的 `data\autostart.log`，启动失败可以看这个文件排查

**数据不会丢**：所有配置（设备、测点、场景、模板、规则）都保存在项目目录的 `data\protoforge.db`（SQLite 数据库）中，与软件是否关闭、电脑是否重启无关。下次启动自动恢复所有设备和运行状态，不需要重新配置。

> ⚠️ 注意：升级版本时不要删除 `data` 文件夹；把它一起备份就能完整迁移所有配置。

</details>

<details>
<summary><b>Windows — 点击展开</b></summary>

```bash
git clone https://github.com/suoten/ProtoForge.git
cd ProtoForge
python -m venv venv
.\venv\Scripts\activate
pip install -e ".[all]"
cd web && npm install && npm run build && cd ..
protoforge demo
# 浏览器打开 http://localhost:8000，用 admin / admin 登录（demo 模式默认密码，旧数据也会自动同步）
# 可用环境变量 PROTOFORGE_ADMIN_PASSWORD 覆盖；正式模式（protoforge run）密码随机生成，见启动横幅
```

> ⚠️ 如果 `.\venv\Scripts\activate` 报错"在此系统上禁止运行脚本"，以管理员身份打开 PowerShell，运行：
>
> ```powershell
> Set-ExecutionPolicy -Scope CurrentUser RemoteSigned
> ```
>
> 然后重新执行 activate。

</details>

<details>
<summary><b>Linux / macOS — 点击展开</b></summary>

```bash
git clone https://github.com/suoten/ProtoForge.git
cd ProtoForge
python3 -m venv venv
source venv/bin/activate
pip install -e ".[all]"
cd web && npm install && npm run build && cd ..
protoforge demo
# 或后台运行：protoforge demo -d
# 停止后台服务：protoforge stop
# 浏览器打开 http://localhost:8000，用 admin / admin 登录（demo 模式默认密码，旧数据也会自动同步）
# 可用环境变量 PROTOFORGE_ADMIN_PASSWORD 覆盖；正式模式（protoforge run）密码随机生成，见启动横幅
```

</details>

<details>
<summary><b>生产环境（Nginx + 域名 + PostgreSQL）— 点击展开</b></summary>

详见 [DEPLOYMENT.md](DEPLOYMENT.md)。大致流程：

1. 安装系统依赖：`python3`、`nodejs`、`nginx`、`postgresql`
2. 克隆代码 + 构建前端 + 安装后端依赖
3. 配置 `.env` 数据库连接和端口
4. 配置 Nginx 反向代理
5. 用 `systemd` 或 `supervisor` 管理进程

</details>

***

#### 📋 前置条件速查

| 需要安装的          | 方式一（Docker） | 方式二（一键脚本） | 方式三（手动） |
| -------------- | :---------: | :-------: | :-----: |
| Docker Desktop |     ✅ 必须    |     ❌     |    ❌    |
| Python 3.10+   |      ❌      |    ✅ 必须   |   ✅ 必须  |
| Node.js 18+    |      ❌      |   ⚠️ 可选¹  |   ✅ 必须  |
| Git            |      ❌      |   ✅ 必须²   |   ✅ 必须  |

> ¹ 没装 Node.js 的话，脚本会自动使用仓库中已构建好的前端文件\
> ² 需要从 GitHub 下载项目代码（可以 git clone，也可以网页下载 ZIP）

**各软件下载地址**：

| 软件                 | 下载链接                                                          | 安装提示                                     |
| ------------------ | ------------------------------------------------------------- | ---------------------------------------- |
| **Docker Desktop** | [docker.com](https://www.docker.com/products/docker-desktop/) | Windows 需启用 WSL2，macOS 直接装               |
| **Python**         | [python.org](https://www.python.org/downloads/)               | Windows 安装时**务必勾选 "Add Python to PATH"** |
| **Node.js**        | [nodejs.org](https://nodejs.org/)                             | 下载 LTS 版本（左边绿色按钮）                        |
| **Git**            | [git-scm.com](https://git-scm.com/downloads)                  | 一路点 Next 就行                              |

***

#### 📦 可选：安装更多协议

`pip install -e .` 只安装核心协议（Modbus TCP/RTU、HTTP、GB28181、MC、FINS、AB、OPC-DA、FANUC、MTConnect、Toledo、PROFINET、EtherCAT、IEC 104、IEC 61850、CoAP、DDS、松下 MEWTOCOL 共 17 种，开箱即用）。以下 4 种协议需要额外依赖：

```bash
pip install -e ".[all]"        # 安装全部 39 种协议
pip install -e ".[opcua]"     # OPC-UA
pip install -e ".[mqtt]"      # MQTT
pip install -e ".[bacnet]"    # BACnet
pip install -e ".[s7]"        # Siemens S7
```

| 协议             | 需要额外安装？    | 默认端口  | 说明               |
| -------------- | ---------- | ----- | ---------------- |
| Modbus TCP     | 不需要        | 5020  | 工业标准通信协议         |
| HTTP           | 不需要        | 18080  | RESTful API 仿真   |
| Modbus RTU     | 不需要        | 串口    | 串口通信协议           |
| GB28181        | 不需要        | 5060  | 视频监控国标协议         |
| Mitsubishi MC  | 不需要        | 5000  | 三菱 PLC SLMP 协议   |
| Omron FINS     | 不需要        | 9600  | 欧姆龙 PLC FINS 协议  |
| Rockwell AB    | 不需要        | 44818 | 罗克韦尔 EtherNet/IP |
| OPC-DA         | 不需要        | 51340 | OPC 经典数据访问       |
| FANUC FOCAS    | 不需要        | 8193  | FANUC CNC 数据采集   |
| MTConnect      | 不需要        | 7878  | 机床数据互联标准         |
| Mettler-Toledo | 不需要        | 1701  | 称重仪表协议           |
| PROFINET IO    | 不需要        | 34964 | PI组织实时工业以太网协议    |
| EtherCAT       | 不需要        | 34980 | 倍福实时工业以太网协议      |
| OPC-UA         | `[opcua]`  | 4840  | 统一架构协议           |
| OPC-UA Client  | `[opcua]`  | 4840  | OPC-UA 客户端采集      |
| MQTT           | `[mqtt]`   | 1883  | 物联网消息协议          |
| BACnet         | `[bacnet]` | 47808 | 楼宇自动化协议          |
| Siemens S7     | `[s7]`     | 102   | 西门子 PLC 协议       |
| IEC 60870-5-104 | 不需要      | 2404  | 电力远动协议 (SCADA)    |
| IEC 61850       | 不需要        | 102   | 变电站自动化标准 (MMS)   |
| CoAP           | 不需要        | 5683  | 受限 IoT 应用协议 (UDP) |
| DDS            | 不需要        | 7400  | 数据分发服务 (发布/订阅)  |
| 松下 MEWTOCOL   | 不需要        | 2049  | 松下FP系列PLC协议      |

***


</details>

## 🧭 三大寻址哲学对照（选协议必读）

不同协议的"地址"概念完全不同，按你的主站/客户端会说哪种来选协议：

| 协议 | 寻址方式 | 地址写法示例 | "标签"支持 |
|------|---------|-------------|-----------|
| Modbus TCP/RTU | 寄存器区 + 偏移 | `HR100`（保持寄存器）、`C10`（线圈）、`40001` 记法 | ❌ 纯地址寻址 |
| Siemens S7 | DB 号 + 字节偏移 | `DB1.DBX0.0`、`DB1.DBW2`、`DB1.DBD4` | ❌ 符号表在博途离线解析，线上只有绝对地址 |
| Rockwell AB (EtherNet/IP) | **CIP 符号寻址（Tag）** | 测点 address = tag 名，如 `TEST_FLOAT` | ✅ 客户端直接按 tag 名读写 |
| OPC-UA | **节点 NodeID** | `MyNode01`、`ns=2;s=MyNode01`、`ns=3;i=100` | ✅ 节点即标签 |

> **AB 协议支持 CIP Tag 通讯**：设备测点的 address 即 CIP tag 名，数据类型对应 CIP 类型（BOOL/INT/DINT/REAL），Kepware、FactoryTalk、pylogix、汇川 HMI 的 EtherNet/IP 驱动等客户端均可按 tag 名直接读写。已实测验证的客户端：**Kepware (ControlLogix Ethernet)、pylogix、pycomm3、HSL、汇川 InoTouchPad (EtherNet/IP 驱动)、Modbus Poll**。

### OPC-UA 自定义节点指南

OPC-UA 设备的每个测点 = 一个自定义节点，**测点的 address 就是 NodeID**，支持四种格式：

| 地址写法 | 实际注册的 NodeID |
|---------|------|
| `ns=2;s=MyNode01` | **原样注册**为 `ns=2;s=MyNode01`（想按名字访问请用这种完整格式） |
| `ns=3;i=100` | **原样注册**为 `ns=3;i=100` |
| `MyNode01` | 注册为 `ns=<索引>;s=<设备ID>.MyNode01`（防多设备冲突自动加前缀，见下方说明） |
| `100` | 注册为 `ns=<索引>;s=<设备ID>.100`（同上） |

> ⚠️ **重要（Gitee issue #IK4U2U）**：不带 `ns=` 前缀的地址会被自动改写为 `ns=<索引>;s=<设备ID>.<点名>` 以避免多设备 NodeId 冲突——客户端请用**设备管理 →「解析地址」一键复制**的实际 NodeID 访问，或在点位地址里显式写 `ns=X;s=Y` 完整格式（这种会原样注册）。

- 命名空间 URI 可在设备高级配置里自定义（默认 `protoforge`），客户端按命名空间区分设备；
- 数据类型对应 OPC-UA 类型（FLOAT32→Float、BOOL→Boolean、INT16→Int16、字符串→String）；
- 证书：`certificate_path`/`private_key_path` 留空则启动时自动生成自签名证书（`~/.protoforge/opcua_certs`），客户端首次连接时信任即可；`security_policy` 选 `Basic256Sha256` + `security_mode` 选 `SignAndEncrypt` 可启用加密通信；
- 客户端验证：UaExpert（免费）连接，匿名登录即可浏览全部自定义节点。

***

## 🚀 5 分钟上手

> **前提**：已按上述任一方式完成部署，浏览器能打开 <http://localhost:8000。>
>
> 🌐 **不想安装？直接体验演示站点**：[https://protoforge.jjtt.net/](https://protoforge.jjtt.net/) 用户名：`admin`　密码：`Protoforge123`

1. **登录** — 默认账号 `admin`。密码取决于部署方式：
   - **quickstart.bat / docker-compose.simple.yml / `protoforge demo`**：密码为 `admin`
   - **`protoforge run`（正式模式）**：首次启动自动生成随机密码，看启动横幅 `Admin:` 那一行，或打开 `data/.admin_password` 文件查看
   - **Docker**：查看 `docker logs protoforge` 里的 `Admin:` 行（compose 指定了 `PROTOFORGE_ADMIN_PASSWORD` 的以设置为准）
   - **登录 401？** 见下方[常见问题排查](#-常见问题排查)中的「admin/admin 登录失败」条目
2. **启动协议** — 左侧菜单「协议服务」→ 点击「一键启动」
3. **创建设备** — 左侧菜单「模板市场」→ 选择一个模板 → 填写名称 → 一键创建
4. **查看数据** — 设备列表 → 点击「测点」→ 看到实时变化的仿真数据
5. **运行测试** — 左侧菜单「仿真测试」→ 点击「一键测试全部」

> ⚠️ **页面空白？** Docker 部署检查 `docker logs protoforge`。源码部署执行：`cd web && npm install && npm run build`，然后重启后端。

> 📖 **需要更详细的操作指引？** 请阅读完整的 [操作手册](docs/USER_GUIDE.md)，涵盖设备创建、协议连接、场景编排、故障注入、数据转发、调试排障等全流程。想用脚本 / CI **程序化驱动点位**（自动写值、Force 钉值、故障注入、状态机控制）？请看 [点位自动化控制指南](docs/点位自动化控制.md)。

***

<details>
<summary><b>📖 🔗 与第三方系统对接 & PLC 地址映射（精确到每个测点）（点击展开）</b></summary>

## 🔗 与第三方系统对接

### ProtoForge 是什么？—— 一句话搞懂

> **ProtoForge 是一台「虚拟设备工厂」。它启动标准协议服务端（Modbus TCP Server、OPC-UA Server、S7 Server……），任何能连接这些协议的软件都能直接对接，不需要任何适配层或特殊 SDK。**

### 对接架构图

```
                    ┌─────────────────────────────────┐
                    │        ProtoForge（仿真端）         │
                    │                                   │
                    │  Modbus TCP Server  ←─ 端口 5020  │
                    │  OPC-UA Server      ←─ 端口 4840  │
                    │  S7 Server          ←─ 端口 102   │
                    │  MQTT Broker        ←─ 端口 1883  │
                    │  HTTP Server        ←─ 端口 18080 │
                    │  GB28181 SIP        ←─ 端口 5060  │
                    │  ...（35 种协议服务端 + 4 主站）      │
                    └──────────┬──────────────────────┘
                               │ 标准 TCP/UDP 协议通信
                               │（和真实设备一模一样）
          ┌──────────┬─────────┼─────────┬──────────┐
          ▼          ▼         ▼         ▼          ▼
     ┌─────────┐ ┌────────┐ ┌───────┐ ┌───────┐ ┌─────────┐
     │ EdgeLite│ │Kepware │ │Node-RED│ │Ignition│ │ 你的程序 │
     │  网关   │ │  网关  │ │       │ │ SCADA │ │(pymodbus│
     │         │ │        │ │       │ │       │ │  等)   │
     └─────────┘ └────────┘ └───────┘ └───────┘ └─────────┘
       自动注册      手动配置    手动配置   手动配置    直接连接
```

### 三种对接方式

| 方式 | 适合场景 | 怎么做 |
|------|---------|--------|
| **① 直接连接**（推荐） | 你有自己的采集程序或网关 | ProtoForge 启动协议服务后，你的程序作为客户端连接对应端口即可（如 pymodbus 连 5020） |
| **② EdgeLite 自动注册** | 你用 EdgeLite 做网关 | 设备配置中填 `edgelite_url`，ProtoForge 自动把设备配置推送到 EdgeLite，免手动配置 |
| **③ 标准网关手动配置** | 你用 Kepware/Node-RED/Ignition 等第三方网关 | 在网关中手动添加设备，地址填 ProtoForge 的 IP 和端口（如 `127.0.0.1:5020`） |

### 方式 ①：直接连接（最通用）

ProtoForge 启动协议服务后，任何协议客户端都能直接连接。**不需要在 ProtoForge 做任何额外配置。**

```python
# Python — 用 pymodbus 连接 ProtoForge 的 Modbus TCP 仿真设备
from pymodbus.client import ModbusTcpClient

client = ModbusTcpClient("127.0.0.1", port=5020)
client.connect()
result = client.read_holding_registers(address=100, count=2, device_id=1)
print(f"温度: {result.registers}")
```

```javascript
// Node.js — 用 mqtt 库连接 ProtoForge 的 MQTT 仿真设备
import mqtt from 'mqtt'
const client = mqtt.connect('mqtt://127.0.0.1:1883')
client.on('message', (topic, message) => {
  console.log(`${topic}: ${message.toString()}`)
})
client.subscribe('sensor/temperature')
```

> ⚠️ **MQTT 连接注意事项**
>
> - **角色先分清**：ProtoForge 的 MQTT 协议服务是一个**仿真 Broker（服务器）**，不是连接外部服务器的客户端。高级配置里的 `host/port` 是 **ProtoForge 自己监听的地址和端口**（`host` 填 `0.0.0.0` 监听全部网卡），**不是 EMQX 的地址**——填了外部服务器 IP 会导致绑定失败、服务起不来。
> - **想把设备数据上报到你自己的 EMQX/Mosquitto/阿里云 IoT？** 不需要动协议服务的 host/port——在**设备协议配置**中填写「自定义 MQTT 服务器」（`server_host` / `server_port`，可选认证用户名密码），设备将以 MQTT 客户端身份连接并上报数据。
> - 内置 MQTT Broker 仅支持 **MQTT 3.1.1** 协议，**不支持 MQTT 5.0**。MQTTX 等客户端连接时，请在连接设置中手动将 **Protocol Version** 选为 `3.1.1`（默认 5.0 会连接失败，这是最常踩的坑）。
> - 开启认证后客户端必须携带用户名密码；`auth_users` 支持多账号，格式为 JSON：`{"user1":"pass1"}`，留空则使用单账号配置。
> - **其他协议的角色**：Modbus / S7 / OPC-UA / IEC104 等协议中，仿真设备同样是"被访问的服务端"（由你的主站/网关连接设备），不存在"设备外连上报"的语义；若需把这些设备的数据推送到你自己的 HTTP 服务器，请使用平台的数据转发功能。GB28181 仿真设备则会主动向你配置的 SIP 平台注册。

### 📍 PLC 地址映射 — 精确到每个测点

ProtoForge 的每个测点都绑定了**具体的 PLC 协议地址**，你的上位机/网关按这个地址去读，和读真实 PLC 一模一样。

#### 各协议地址格式

| 协议 | 地址格式 | 示例 | 说明 |
| ---- | ------- | ---- | ---- |
| **Modbus TCP/RTU** | 寄存器偏移量（数字） | `address: "0"` | 寄存器 40001（holding register），`"2"` = 40003。**布尔量（bool）点位自动落线圈区（0xxxxx）**：主站用功能码 01 读线圈、05 写线圈，读保持寄存器（FC03）看不到布尔量点位 |
| **Siemens S7** | DB块.类型+偏移 | `address: "DB1.DBD2"` | DB块1，D=双字，偏移2字节；`DBX` = 位，`DBW` = 字 |
| **Omron FINS** | 区域+地址 | `address: "DM100"` | DM区域地址100；`CIO0` = CIO区域地址0 |
| **Mitsubishi MC** | 设备号+地址 | `address: "D100"` | D寄存器100；`M0` = 中间继电器0 |
| **OPC-UA** | 节点ID | `address: "ns=2;s=Temperature"` | 命名空间2，节点名 Temperature |
| **IEC 60870-5-104** | ASDU地址 | `address: "1"` | IOA（信息对象地址）= 1 |

#### 完整示例：智能水表模板（Modbus TCP）

设备模板中的测点定义：

```json
{
  "name": "total_flow",
  "address": "0",           // ← Modbus 寄存器 40001
  "data_type": "float32",
  "unit": "m³",
  "generator_type": "increment",
  "min_value": 0,
  "max_value": 999999
}
```

你的采集程序这样读：

```python
from pymodbus.client import ModbusTcpClient

client = ModbusTcpClient("127.0.0.1", port=5020)
client.connect()

# 读 total_flow（address=0 → 寄存器 40001，float32 占 2 个寄存器）
result = client.read_holding_registers(address=0, count=2, slave_id=1)
# 解析 float32
value = struct.unpack('>f', struct.pack('>HH', *result.registers))[0]
print(f"累计流量: {value} m³")

# 读 instant_flow（address=2 → 寄存器 40003）
result = client.read_holding_registers(address=2, count=2, slave_id=1)
# 同样解析 float32
```

#### 完整示例：西门子 S7-1200 模板

```json
{
  "name": "temperature",
  "address": "DB1.DBD2",     // ← DB块1，双字，偏移2
  "data_type": "real",
  "unit": "°C"
}
```

用 snap7 读取：

```python
import snap7

client = snap7.client.Client()
client.connect("127.0.0.1", 0, 1)  # rack=0, slot=1

# 读 DB1.DBD2（Real/Float，4字节）
data = client.db_read(1, 2, 4)       # db_number=1, start=2, size=4
temperature = snap7.util.get_real(data, 0)
print(f"温度: {temperature} °C")
```

#### 完整示例：欧姆龙 FINS 模板

```json
{
  "name": "motor_speed",
  "address": "DM100",       // ← DM区域地址100
  "data_type": "int16"
}
```

> 💡 **在 Web 界面查看地址**：设备管理 → 点击「数据测点」→ 可以看到每个测点的名称、当前值、时间、质量。点击「编辑」设备可以查看和修改每个测点的协议地址、数据类型、生成器参数。
>
> 💡 **自定义地址**：创建设备时可以自由指定每个测点的 PLC 地址，完全匹配你真实设备的地址表。

#### Modbus 寄存器类型与功能码映射

ProtoForge 支持完整的 Modbus 四种寄存器区域，通过地址格式自动识别：

| 寄存器区域 | 地址格式示例 | Modbus 地址范围 | 功能码 | 说明 |
| --------- | ----------- | -------------- | ------ | ---- |
| **线圈 (Coil)** | `0`, `00001`, `0x0`, `C0` | 00001–09999 | FC01 读 / FC05 写单 / FC0F 写多 | 位操作，可读可写 |
| **离散输入 (Discrete Input)** | `10001`, `1x0`, `DI0` | 10001–19999 | FC02 读 | 位操作，只读 |
| **输入寄存器 (Input Register)** | `30001`, `3x0`, `IR0`, `I0` | 30001–39999 | FC04 读 | 字操作，只读 |
| **保持寄存器 (Holding Register)** | `0`, `40001`, `4x0`, `HR0`, `H0` | 40001–49999 | FC03 读 / FC06 写单 / FC10 写多 | 字操作，可读可写 |

> 💡 **纯数字地址的自动判断规则**：`bool` 类型 → 线圈 (Coil)；其他类型 → 保持寄存器 (Holding Register)。如果你想使用输入寄存器或离散输入，请使用 `30001`、`10001` 等 5 位 PLC 地址格式，或 `IR0`、`DI0` 等前缀格式。

#### 数据类型与寄存器占用

不同数据类型占用的寄存器数量和字节序：

| 数据类型 | 字节数 | 占用寄存器数 | 字节序 | 适用协议 |
| -------- | ----- | ----------- | ------ | ------- |
| `bool` | 1 bit | 1 (位) | — | Modbus (Coil/DI)、S7 (DBX)、FINS (CIO bit) |
| `int16` | 2 | 1 | 大端序 (Big-Endian) | Modbus、S7 (DBW)、FINS、MC |
| `uint16` | 2 | 1 | 大端序 | Modbus、S7、MC |
| `int32` | 4 | 2 | 大端序 | Modbus、S7 (DBD)、MC |
| `uint32` | 4 | 2 | 大端序 | Modbus、S7、MC |
| `float32` | 4 | 2 | 大端序 (IEEE 754) | Modbus、S7 (DBD Real)、FINS、MC |
| `float64` | 8 | 4 | 大端序 (IEEE 754) | Modbus、S7 |
| `string` | 可变 | 可变 (每寄存器 2 字节) | 大端序 (UTF-8) | Modbus、S7 |
| `real` | 4 | 2 | 大端序 | S7 专用（等同 float32） |

> ⚠️ **字节序说明**：ProtoForge 所有协议统一使用**大端序 (Big-Endian)**，这是工业设备最常用的字节序。如果你的上位机使用小端序，需要在采集端做字节翻转。
>
> 例如：`float32` 值 `1.0` 在 ProtoForge 中存储为 `0x3F800000`，拆分为两个寄存器 → `HR[n]=0x3F80, HR[n+1]=0x0000`。用 pymodbus 读取后：`struct.unpack('>f', struct.pack('>HH', 0x3F80, 0x0000))` → `1.0`。

#### 📋 从真实地址表创建设备教程

假设你有一份设备说明书上的 Modbus 地址表：

| 参数名 | Modbus 地址 | 数据类型 | 单位 | 读写 |
| ------ | ----------- | -------- | ---- | ---- |
| A相电压 | 40001 | float32 | V | RO |
| B相电压 | 40003 | float32 | V | RO |
| 有功功率 | 40005 | float32 | kW | RO |
| 功率因数 | 40007 | float32 | - | RO |
| 开关状态 | 00001 | bool | - | RW |

**第 1 步：转换为 ProtoForge 地址格式**

| 参数名 | 说明书地址 | ProtoForge address | data_type |
| ------ | --------- | ------------------ | --------- |
| A相电压 | 40001 | `0` (40001-40001=0) | float32 |
| B相电压 | 40003 | `2` (40003-40001=0) | float32 |
| 有功功率 | 40005 | `4` | float32 |
| 功率因数 | 40007 | `6` | float32 |
| 开关状态 | 00001 | `00001` 或 `0` | bool |

> 💡 **5 位 PLC 地址自动转换**：你也可以直接填 `40001`、`30001`、`10001`、`00001`，ProtoForge 会自动减去基地址（40001→偏移 0，30001→偏移 0）。

**第 2 步：在 Web 界面创建设备**

1. 进入「设备管理」→ 点击「创建设备」
2. 选择协议 `modbus_tcp`，填写设备名称
3. 在测点配置中，逐条添加上表中的参数
4. 设置 `slave_id`（如 `1`）
5. 保存并启动设备

**第 3 步：用你的采集程序验证**

```python
from pymodbus.client import ModbusTcpClient
import struct

client = ModbusTcpClient("127.0.0.1", port=5020)
client.connect()

# 读 A相电压 (address=0, float32, 占2个寄存器)
result = client.read_holding_registers(address=0, count=2, slave_id=1)
voltage_a = struct.unpack('>f', struct.pack('>HH', *result.registers))[0]

# 读 B相电压 (address=2)
result = client.read_holding_registers(address=2, count=2, slave_id=1)
voltage_b = struct.unpack('>f', struct.pack('>HH', *result.registers))[0]

# 读开关状态 (address=00001 → coil 0)
result = client.read_coils(address=0, count=1, slave_id=1)
switch_status = result.bits[0]

print(f"A相电压: {voltage_a}V, B相电压: {voltage_b}V, 开关: {'ON' if switch_status else 'OFF'}")
```

**就是这么简单——ProtoForge 的地址和真实设备完全一致，你的采集代码不需要改一行。**

#### Modbus RTU 串口配置

Modbus RTU 模板支持完整的串口参数配置：

```json
{
  "protocol": "modbus_rtu",
  "protocol_config": {
    "slave_id": 2,
    "serial_port": "COM3",
    "baudrate": 9600,
    "databits": 8,
    "parity": "even",
    "stopbits": 1
  }
}
```

| 参数 | 说明 | 可选值 | 默认值 |
| ---- | ---- | ------ | ------ |
| `serial_port` | 串口设备路径 | Windows: `COM3`; Linux: `/dev/ttyUSB0` | — |
| `baudrate` | 波特率 | `1200, 2400, 4800, 9600, 19200, 38400, 57600, 115200` | `9600` |
| `databits` | 数据位 | `7, 8` | `8` |
| `parity` | 校验位 | `none, even, odd` | `even` |
| `stopbits` | 停止位 | `1, 1.5, 2` | `1` |

> 💡 **无串口硬件也能用**：ProtoForge 的 Modbus RTU 模式在没有物理串口时也可以启动（使用虚拟串口或 TCP-over-RTU 桥接）。在 Linux 上可以用 `socat` 创建虚拟串口：`socat -d -d PTY,raw,echo=0 PTY,raw,echo=0`。

#### 多设备共存仿真

ProtoForge 支持在**同一协议端口**下同时仿真多台设备，就像一条 RS-485 总线上挂多个从站：

**Modbus 多 Slave 共存**：

```
设备A: slave_id=1, 协议=modbus_tcp, 端口=5020
设备B: slave_id=2, 协议=modbus_tcp, 端口=5020  ← 同端口不同 slave_id
设备C: slave_id=3, 协议=modbus_tcp, 端口=5020
```

采集程序通过 `slave_id` 区分不同设备：

```python
# 读设备A的数据
result = client.read_holding_registers(address=0, count=2, slave_id=1)
# 读设备B的数据
result = client.read_holding_registers(address=0, count=2, slave_id=2)
```

> 💡 每个 Modbus 设备在创建时可以指定不同的 `slave_id`，它们共享同一协议端口但拥有独立的数据空间。

**S7/OPC-UA/MQTT 等协议多设备**：每种协议都支持在同端口下创建多台虚拟设备，通过设备名/节点空间区分。

#### 写入行为说明

当你的采集程序向 ProtoForge 写入数据时，行为与真实 PLC 完全一致：

| 操作 | ProtoForge 响应 | 后续读取行为 |
| ---- | --------------- | ----------- |
| **写单个线圈 (FC05)** | 返回正常响应（回显地址+值） | 读该地址返回写入的值 |
| **写多个线圈 (FC0F)** | 返回正常响应（回显起始地址+数量） | 读该地址范围返回写入的值 |
| **写单个寄存器 (FC06)** | 返回正常响应（回显地址+值） | 读该地址返回写入的值 |
| **写多个寄存器 (FC10)** | 返回正常响应（回显起始地址+数量） | 读该地址范围返回写入的值 |
| **读写多个寄存器 (FC17)** | 返回读部分的值 | 写入部分同时生效 |
| **掩码写寄存器 (FC16)** | 返回正常响应 | 按掩码 AND/OR 逻辑更新寄存器 |

> ⚠️ **写入与生成器的关系**：如果测点配置了 `generator_type`（如 `random`、`sine`），生成器会在每次更新周期覆盖写入的值。要保留写入值，请将 `generator_type` 设为 `fixed`。

#### 数据更新频率与生成器

每个测点可以配置数据生成器来模拟真实设备的变化行为：

| 生成器类型 | 说明 | 关键参数 | 适用场景 |
| ---------- | ---- | -------- | ------- |
| `fixed` | 固定值 | `fixed_value` | 状态量、开关 |
| `random` | 随机值 | `min_value`, `max_value` | 传感器噪声模拟 |
| `sine` | 正弦波 | `min_value`, `max_value`, `period` | 周期性变化量 |
| `increment` | 递增值 | `min_value`, `max_value`, `step` | 流量计、计数器 |
| `ramp` | 线性变化 | `start_value`, `end_value`, `duration` | 渐变过程模拟 |

```json
{
  "name": "temperature",
  "address": "0",
  "data_type": "float32",
  "generator_type": "sine",
  "min_value": 20.0,
  "max_value": 80.0,
  "period": 60,
  "update_frequency": 1.0
}
```

| 参数 | 说明 | 默认值 |
| ---- | ---- | ------ |
| `update_frequency` | 数据更新频率（秒/次） | `1.0`（1秒更新一次） |
| `period` | 正弦周期（秒） | `60` |
| `step` | 递增步长 | `1.0` |
| `duration` | 渐变持续时间（秒） | `10` |

> 💡 `update_frequency` 决定了数据多久变化一次。设为 `0.5` 表示每 0.5 秒更新一次（2Hz），设为 `5` 表示每 5 秒更新一次。这与真实设备的采样周期类似。

### 方式 ②：EdgeLite 自动注册（便捷）

如果你用 [EdgeLite](https://github.com/suoten/EdgeLiteGateway) 做网关，ProtoForge 可以自动把设备配置推送过去，免去手动在 EdgeLite 中添加设备的步骤。详见下方 [EdgeLite 网关对接](#-edgelite-网关对接) 章节。

### 方式 ③：标准网关手动配置（Kepware / Node-RED / Ignition 等）

以 Kepware 为例：

1. ProtoForge 中启动 Modbus TCP 协议服务（默认端口 5020）
2. ProtoForge 中创建一台 Modbus 设备（记住 slave_id 和测点地址）
3. Kepware 中新建一个 Modbus TCP 驱动，IP 填 ProtoForge 所在机器 IP，端口填 5020
4. Kepware 中新建设备，slave_id 与 ProtoForge 中一致
5. Kepware 中添加点位，地址与 ProtoForge 中一致

> ⚠️ **Float / 32 位点位注意词序**：ProtoForge 默认 big-endian（ABCD），KEPServerEX 等部分客户端默认按 CDAB 解 Float——表现为值错乱（如 22.9583 被读成 -2.9E-013）但地址、质量、时间戳都正常。在设备协议配置（protocol_config）加 `"word_order": "little"`（或单点级配置）即可对齐，真实案例见 [docs/COMPATIBILITY.md](docs/COMPATIBILITY.md)。

**就是这么简单——ProtoForge 对你的网关来说，和一台真实 PLC 没有任何区别。**

> 💡 **核心理解**：ProtoForge 不是网关，不采集数据，不转发数据。它是「被采集的对象」——一台虚拟设备。你的网关/SCADA/采集程序去连它，就像连真实设备一样。

***


</details>

<details>
<summary><b>📖 🔗 EdgeLite 网关对接 & 联合一键部署（点击展开）</b></summary>

## 🔗 EdgeLite 网关对接

ProtoForge 支持将模拟设备自动注册到 [EdgeLite](https://github.com/suoten/EdgeLiteGateway) 物联网网关，和 GB28181 填「上级SIP服务器地址」一样的体验：

```
GB28181：设备 protocol_config 填 sip_server_addr → 自动注册到国标平台
EdgeLite：设备 protocol_config 填 edgelite_url → 自动注册到 EdgeLite 网关
```

**使用方式**：创建设备时，在协议配置中填写 EdgeLite 网关地址即可：

| 字段                  | 说明            | 示例                          |
| ------------------- | ------------- | --------------------------- |
| `edgelite_url`      | EdgeLite 网关地址 | `http://192.168.1.200:8100` |
| `edgelite_username` | 用户名           | `admin`                     |
| `edgelite_password` | 密码            | `admin123`                  |

> 不填就不推送，不影响 ProtoForge 正常使用。详见 [INTEGRATION.md](INTEGRATION.md)。

### 🔌 EdgeLite 联合一键部署（推荐）

不想手动配置两套系统？ProtoForge 提供 `docker-compose.joint.yml`，**一条命令同时启动 ProtoForge + EdgeLite + MQTT + InfluxDB**，开箱即用联调。

#### 第 1 步：准备配置文件

```bash
# 复制环境变量模板
cp .env.joint.example .env.joint

# 用编辑器打开 .env.joint，把所有 change_me_* 改成你自己的密码
# 重点修改这几项：
#   PROTOFORGE_ADMIN_PASSWORD=你的强密码
#   PROTOFORGE_JWT_SECRET=至少32位随机字符串
#   EDGELITE_ADMIN_PASSWORD=你的强密码
#   SECRET_KEY=至少32位随机字符串
```

> 💡 JWT 密钥可以用这个命令生成：`python -c "import secrets; print(secrets.token_urlsafe(32))"`

#### 第 2 步：一键启动

```bash
docker compose -f docker-compose.joint.yml --env-file .env.joint up -d
```

等待 30 秒让所有服务就绪，然后：

- **ProtoForge 界面**：http://localhost:8000 （用 `.env.joint` 里的 `PROTOFORGE_ADMIN_PASSWORD` 登录）
- **EdgeLite 界面**：http://localhost:8081 （用 `.env.joint` 里的 `EDGELITE_ADMIN_PASSWORD` 登录）

#### 第 3 步：验证联调

1. 打开 ProtoForge（http://localhost:8000），创建一台 Modbus 设备，在协议配置中填写：
   ```
   edgelite_url: http://edgelite:8100
   edgelite_username: admin
   edgelite_password: （你在 .env.joint 里设的 EDGELITE_ADMIN_PASSWORD）
   ```
2. 启动设备的 Modbus 协议，ProtoForge 会自动把设备推送到 EdgeLite
3. 打开 EdgeLite（http://localhost:8081），在设备列表中能看到刚推送的设备，数据实时采集

> 🔍 也可以调用 ProtoForge 的 API 一键验证全链路：
> ```bash
> curl -X POST http://localhost:8000/api/v1/edgelite/verify-pipeline \
>   -H "Authorization: Bearer <你的token>" \
>   -H "Content-Type: application/json" \
>   -d '{"device_id": "你的设备ID", "auto_fix": true}'
> ```
> 返回 `{"ok": true}` 说明认证→注册→连接→采集四步全通。

#### 📋 端口映射表

联合部署后，以下端口被占用（如需修改请在 `.env.joint` 中调整）：

| 服务 | 端口 | 说明 |
|------|------|------|
| ProtoForge Web/API | 8000 | 主界面 + REST API |
| ProtoForge Modbus TCP | 5020 | Modbus 仿真设备 |
| ProtoForge OPC-UA | 4840 | OPC-UA 仿真设备 |
| ProtoForge MQTT | 1883 | MQTT 仿真设备 |
| ProtoForge HTTP | 18080 | HTTP Webhook 仿真 |
| EdgeLite Web/API | 8081 | EdgeLite 管理界面（避让 ProtoForge 18080） |
| EdgeLite MQTT | 1884 | EdgeLite MQTT 服务（避让 ProtoForge 1883） |
| InfluxDB | 8086 | 时序数据库 |

#### 🛠 故障排查 FAQ

**Q: 启动报错 / 连不上协议端口，先做什么？**
A: 先跑自检命令 `protoforge doctor`（或 `python -m protoforge doctor`）——它会逐项检查端口占用、特权端口、依赖完整性、数据目录可写、容器网络拓扑，并给出修复建议。报 issue 时附上 `protoforge doctor --json` 的输出能大幅加快定位。

**Q: 启动时报端口占用？**
A: 检查本机是否已有其他服务占用上述端口。Windows 用 `netstat -ano | findstr :8000`，Linux 用 `lsof -i:8000`。可在 `.env.joint` 中修改端口映射。

**Q: EdgeLite 设备列表里看不到推送的设备？**
A: ① 确认设备协议配置里的 `edgelite_url` 填的是 `http://edgelite:8100`（容器内网名），不是 `localhost`；② 在 ProtoForge 调用 `verify-pipeline` API 看具体哪一步失败；③ 查看 EdgeLite 日志 `docker compose -f docker-compose.joint.yml logs edgelite`。

**Q: 联调 API 返回 401？**
A: EdgeLite 密码不匹配。确认设备配置里的 `edgelite_password` 与 `.env.joint` 中的 `EDGELITE_ADMIN_PASSWORD` 一致。首次登录 EdgeLite 可能要求改密码，改完后同步更新 ProtoForge 设备配置。

**Q: 停止联合部署？**
A: `docker compose -f docker-compose.joint.yml down`（加 `-v` 会同时删除数据卷，谨慎使用）。

***


</details>

## 🔗 全链路仿真

ProtoForge 不只是模拟数据值，而是**完整模拟协议交互过程**，让你在开发时就能发现通信链路中的问题。

#### GB28181 视频监控全链路

```
1. SIP REGISTER ──→ 上级平台（自动注册，支持 Digest 认证）
2. ←── MESSAGE Catalog（自动响应设备目录查询）
3. ←── INVITE（收到实时视频请求）
4. ──→ 200 OK + SDP（媒体协商应答）
5. ←── ACK
6. ══════════════► RTP/PS 视频流（25fps，352×288 CIF）
7. ←── BYE（停止视频，自动停止推流）
```

#### 其他协议全链路

| 协议         | 仿真链路                      | 使用方式                |
| ---------- | ------------------------- | ------------------- |
| Modbus TCP | 客户端连接→读寄存器→写寄存器→断开        | 你的程序作为 Modbus 客户端连接 |
| MQTT       | Broker启动→客户端订阅→数据发布→客户端收到 | 你的程序作为 MQTT 客户端连接   |
| OPC-UA     | 客户端连接→浏览节点→读写值→断开         | 你的程序作为 OPC-UA 客户端连接 |
| S7         | 客户端连接→读DB块→写DB块→断开        | 你的程序作为 S7 客户端连接     |
| HTTP       | GET/POST请求→JSON响应         | 直接请求 API            |

***

## 🐛 开发调试

ProtoForge 内置**实时协议调试日志**，帮你快速定位开发中的通信问题：

1. 打开左侧菜单「调试日志」
2. 实时查看所有协议的收发消息（WebSocket 推送，零延迟）
3. 按协议筛选（只看 GB28181 / Modbus / MQTT...）
4. 按方向筛选（← 收 / → 发 / 系统）
5. 关键词搜索（搜索 "error"、"register"、"invite"...）
6. 点击任意日志 → 查看完整 detail 信息
7. 暂停日志流 → 仔细分析某条消息
8. 导出为 JSON → 离线分析或分享

***

<details>
<summary><b>📖 ⚙️ 配置说明 / Webhook / 仿真测试框架 / 场景规则引擎（点击展开）</b></summary>

## ⚙️ 配置说明

所有配置项均可在 `.env` 文件中修改，也可登录后台在「系统设置」页面直接修改。

```bash
# .env 文件示例
PROTOFORGE_HOST=0.0.0.0          # Web 服务监听地址
PROTOFORGE_PORT=8000             # Web 服务端口
PROTOFORGE_DB_PATH=data/protoforge.db  # 数据库路径（SQLite 或 PostgreSQL）
PROTOFORGE_JWT_SECRET=           # JWT 密钥（留空自动生成，生产环境建议设置）
PROTOFORGE_ADMIN_PASSWORD=admin  # 管理员密码（不设置则自动生成随机密码，生产环境务必设置强密码！）
PROTOFORGE_DEMO_MODE=false       # 演示模式
PROTOFORGE_LOG_LEVEL=info        # 日志级别
PROTOFORGE_GRPC_PORT=0           # gRPC 端口（0=禁用，设为 50051 启用）

# 协议端口（修改后需重启对应协议生效）
PROTOFORGE_MODBUS_TCP_PORT=5020
PROTOFORGE_OPCUA_PORT=4840
PROTOFORGE_MQTT_PORT=1883
PROTOFORGE_HTTP_PORT=18080
PROTOFORGE_GB28181_PORT=5060
```

#### 端口说明

| 端口    | 服务             | 说明                                  |
| ----- | -------------- | ----------------------------------- |
| 8000  | Web API + 前端   | 主服务端口，浏览器访问此端口                      |
| 5020  | Modbus TCP     | 工业标准通信协议                            |
| 4840  | OPC-UA         | 统一架构协议（需 `[opcua]`）                 |
| 1883  | MQTT           | 物联网消息协议（需 `[mqtt]`）                 |
| 18080 | HTTP           | RESTful API 仿真                      |
| 5060  | GB28181        | 视频监控国标协议（TCP + UDP）                 |
| 47808 | BACnet         | 楼宇自动化协议（UDP，需 `[bacnet]`）           |
| 102   | Siemens S7     | 西门子 PLC 协议（需 `[s7]`）                |
| 5000  | Mitsubishi MC  | 三菱 PLC SLMP 协议                      |
| 9600  | Omron FINS     | 欧姆龙 PLC FINS 协议                     |
| 44818 | Rockwell AB    | 罗克韦尔 EtherNet/IP                    |
| 51340 | OPC-DA         | OPC 经典数据访问                          |
| 8193  | FANUC FOCAS    | FANUC CNC 数据采集                      |
| 7878  | MTConnect      | 机床数据互联标准                            |
| 1701  | Mettler-Toledo | 称重仪表协议                              |
| 34964 | PROFINET IO    | PI组织实时工业以太网协议                       |
| 34980 | EtherCAT       | 倍福实时工业以太网协议                         |
| 2404  | IEC 60870-5-104 | 电力远动协议（SCADA）                      |
| 102   | IEC 61850       | 变电站自动化标准（MMS）                      |
| 5683  | CoAP           | 受限 IoT 应用协议（UDP）                    |
| 7400  | DDS            | 数据分发服务（发布/订阅）                      |
| 50051 | gRPC           | 远程管理接口（默认禁用，设 `GRPC_PORT=50051` 启用） |

#### 数据库配置

**SQLite（默认，适合开发和单机部署）：**

```bash
PROTOFORGE_DB_PATH=data/protoforge.db
```

**PostgreSQL（生产环境推荐）：**

```bash
# 安装 PostgreSQL 支持
pip install -e ".[postgres]"

# 配置连接字符串
PROTOFORGE_DB_PATH=postgresql://user:password@localhost:5432/protoforge
```

***

## 🔔 Webhook 通知和告警规则

ProtoForge 内置 Webhook 通知和告警反应规则系统，支持事件驱动的自动化。

**Webhook 通知系统**：

```bash
# 创建 Webhook
POST /api/v1/webhooks
{
  "name": "告警通知",
  "url": "https://your-server.com/webhook",
  "events": ["rule_triggered", "device_error"],
  "secret": "your-hmac-secret"   # 可选，启用 HMAC-SHA256 签名
}

# 验证签名（接收端）
# 请求头 X-ProtoForge-Signature = HMAC-SHA256(secret, body)
```

| 特性      | 说明                                |
| ------- | --------------------------------- |
| 事件订阅    | 按事件类型过滤，支持通配符 `*`                 |
| HMAC 签名 | `X-ProtoForge-Signature` 头，防止伪造   |
| 异步队列    | 5000 条消息缓冲，批量发送                   |
| 测试端点    | `POST /webhooks/{id}/test` 发送测试消息 |

**告警反应规则**：

```bash
# 创建告警规则
POST /api/v1/integration/alarm-rules
{
  "source_device_id": "device-001",
  "severity": "critical",
  "action": "stop_device"       # stop_device / inject_fault / adjust_generator
}
```

| 动作                 | 说明          |
| ------------------ | ----------- |
| `stop_device`      | 自动停止触发告警的设备 |
| `inject_fault`     | 向设备注入故障     |
| `adjust_generator` | 调整数据生成器参数   |

***

## 🧪 仿真测试框架

ProtoForge 内置完整的仿真测试框架，支持 14 种断言类型和 HTML 报告。

**断言类型**：

| 类型               | 说明        | 示例                                            |
| ---------------- | --------- | --------------------------------------------- |
| `equals`         | 等于        | `{"expected": 100}`                           |
| `not_equals`     | 不等于       | `{"expected": 0}`                             |
| `contains`       | 包含        | `{"expected": "online"}`                      |
| `not_contains`   | 不包含       | `{"expected": "error"}`                       |
| `greater_than`   | 大于        | `{"expected": 0}`                             |
| `less_than`      | 小于        | `{"expected": 100}`                           |
| `regex_match`    | 正则匹配      | `{"expected": "^device-"}`                    |
| `json_path`      | JSON 路径提取 | `{"json_path": "$.status", "expected": "ok"}` |
| `not_null`       | 非空        | —                                             |
| `type_check`     | 类型检查      | `{"expected": "number"}`                      |
| `status_code`    | HTTP 状态码  | `{"expected": 200}`                           |
| `length_equals`  | 长度等于      | `{"expected": 10}`                            |
| `length_greater` | 长度大于      | `{"expected": 0}`                             |
| `length_less`    | 长度小于      | `{"expected": 100}`                           |

**变量提取和钩子**：

```json
{
  "steps": [
    {
      "name": "创建设备",
      "action": "create_device",
      "extract": {"device_id": "$.id"},
      "post_hook": "log('设备创建成功')"
    },
    {
      "name": "读取测点",
      "action": "read_points",
      "params": {"device_id": "${device_id}"}
    }
  ]
}
```

**测试报告**：

- `GET /tests/reports/{id}/html` — 完整 HTML 报告（含步骤详情、断言结果、耗时统计）
- `GET /tests/reports/trend` — 历史测试趋势数据
- `POST /tests/quick-test` — 一键自动生成并运行测试
- `GET /tests/suggestions` — 根据当前状态推荐测试

***

## 🎬 场景规则引擎

5 种规则类型 × 5 种动作，支持冷却机制、多设备协同链式联动和时间序列回放。

**规则类型**：

| 类型              | 说明                   | 配置示例                                                               |
| --------------- | -------------------- | ------------------------------------------------------------------ |
| `threshold`     | 阈值规则（支持 AND/OR 多条件）  | `{"conditions": [{"operator": ">", "value": 80}], "logic": "and"}` |
| `value_change`  | 值变化规则（支持 delta 阈值）   | `{"delta": 10}`                                                    |
| `timer`         | 定时规则                 | `{"interval": 60}`                                                 |
| `script`        | 脚本规则（安全沙箱）           | `{"expression": "value > 80 and value < 120"}`                     |
| `collaboration` | 多设备协同联动（链式动作 + 故障注入） | 见下方协同联动示例                                                          |

**规则动作**：

| 动作              | 说明                  |
| --------------- | ------------------- |
| `set`           | 设定目标测点值             |
| `toggle`        | 切换布尔值               |
| `increment`     | 递增                  |
| `decrement`     | 递减                  |
| `expression`    | 表达式动作：按源点位实时计算目标值（v1.21.0+） |
| `inject_fault`  | 注入故障（传感器噪声/漂移/卡死等）  |

**expression 表达式动作**（比例联动/跨点计算）：

- 表达式字符串触发时实时求值，写入目标点位。可用变量：
  - `value` — 源点位当前值
  - `current` — 目标点位当前值
  - `src('point_name')` — 源设备**任意点位**当前值（v1.21.3+，跨点公式）
- 求值复用 SafeEval 安全沙箱，失败或结果为 None 时跳过写入（不落脏值）
- **示例（水厂加药：泵频率×冲程×系数 → 流量计实时流量）**：

```json
{
  "rule_type": "collaboration",
  "source_device_id": "dosing-pump",
  "source_point": "pump_freq",
  "condition": {"operator": ">=", "value": 0},
  "actions": [
    {"target_device_id": "flow-meter", "target_point": "flow_rate",
     "action_type": "expression", "value": "value * src('pump_stroke') / 100 * 3.6"}
  ],
  "cooldown": 2
}
```

- 完整示例场景见 [examples/scenarios/demo-dosing.json](examples/scenarios/demo-dosing.json)（加药泵比例投加 + 停泵 + 低液位报警 + 药剂累计）

**协同联动示例**（温度超 80°C → 启动风扇 → 注入传感器噪声）：

```json
{
  "rule_type": "collaboration",
  "source_device_id": "temp-sensor",
  "source_point": "temperature",
  "condition": {"operator": ">", "value": 80},
  "actions": [
    {"target_device_id": "fan", "target_point": "speed", "action_type": "set", "value": 100},
    {"target_device_id": "temp-sensor", "target_point": "temperature", "action_type": "inject_fault", "value": {"fault_type": "sensor_noise", "parameters": {"noise_std": 2.0, "duration": 60}}}
  ],
  "cooldown": 5.0
}
```

**时间序列回放**：场景支持 `replay_config`，从历史数据（内联 JSON / CSV 文件）驱动仿真，支持加速回放（`speed`）和循环（`loop`）：

```json
{
  "replay_config": {
    "source": [{"ts": 0, "device_id": "sensor", "point": "temp", "value": 25.0}],
    "speed": 2.0,
    "loop": true
  }
}
```

**冷却机制**：协同规则在 Rule 级设置 `cooldown`（秒），防止规则频繁触发：

```json
{"cooldown": 30}
```

***


</details>

## 🛠 CLI 命令

| 命令                   | 说明                                                     |
| -------------------- | ------------------------------------------------------ |
| `protoforge run`     | 启动服务（`--host` / `--port` / `--reload` / `--log-level` / `--daemon`） |
| `protoforge demo`    | 演示模式（自动创建示例设备和场景，`--daemon` / `-d` 后台运行）                 |
| `protoforge stop`    | 停止后台运行的服务（仅 Linux / macOS）                              |
| `protoforge init`    | 初始化数据目录和默认配置（创建 `data/` 目录，从 `.env.example` 复制 `.env`） |
| `protoforge migrate` | 运行数据库迁移（`--revision head`）                             |
| `protoforge test run` | 执行测试计划（CI/CD 集成，支持 `--plan` 指定计划、`--format junit/json/html` 指定报告格式）                    |
| `protoforge desktop` | 桌面模式：起服务 + 自动打开界面 + 托盘常驻（`--port` / `--no-tray`）   |
| `protoforge install-service` | 安装为 Windows 服务（NSSM，开机自启，需管理员）                  |
| `protoforge uninstall-service` | 停止并卸载 Windows 服务（需管理员）                          |
| `protoforge doctor`  | 环境自检：端口冲突/特权端口/依赖完整/数据库可写/容器拓扑逐项体检（`--json` 供 issue 附带） |
| `protoforge version` | 查看版本号                                                  |
| `protoforge mcp`     | MCP Server：AI 助手直连仿真器（stdio / streamable-http，v1.13.0） |

***

<details>
<summary><b>📖 📊 性能基准 & 🔄 升级指南（点击展开）</b></summary>

## 📊 性能基准参考

| 场景               | 预估参考值    | 说明                         |
| ---------------- | -------- | -------------------------- |
| Modbus TCP 并发连接  | \~200 连接 | 受限于文件描述符和内存                |
| MQTT 并发客户端       | \~500 连接 | aMQTT 性能有限，生产建议用 Mosquitto |
| OPC-UA 并发会话      | \~50 连接  | asyncua 资源消耗较大             |
| GB28181 RTP 推流   | \~10 路   | 受 CPU 和带宽限制                |
| 内存占用（空载）         | \~150MB  | Python + FastAPI 基础开销      |
| 内存占用（100 设备）     | \~500MB  | 含协议栈和仿真数据                  |
| CPU 占用（空载）       | <5%      | 等待连接状态                     |
| CPU 占用（100 设备活跃） | 30-60%   | 取决于数据更新频率                  |

> ⚠️ 以上为估算值，实际性能取决于硬件配置、协议类型和数据更新频率。建议在目标环境进行基准测试。

***

## 🔄 升级指南

**升级步骤**：

```bash
# 1. 备份数据
curl -H "Authorization: Bearer $TOKEN" http://localhost:8000/api/v1/backup -o backup.json

# 2. 拉取最新代码
git pull origin main

# 3. 更新依赖
pip install -e ".[all]"

# 4. 运行数据库迁移
protoforge migrate

# 5. 重新构建前端（如有更新）
cd web && npm install && npm run build && cd ..

# 6. 重启服务
protoforge run
```

**回滚**：

```bash
# 回滚数据库到上一个版本
alembic downgrade -1

# 恢复数据备份
curl -X POST -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" \
  -d @backup.json \
  http://localhost:8000/api/v1/backup/restore
```

***


</details>

<details>
<summary><b>📖 🛠 前端开发 / 测试 / 项目结构（点击展开）</b></summary>

## 🖥 前端开发

```bash
cd web
npm install
npm run dev     # 开发服务器（热更新）
npm run build   # 生产构建 → web/dist/
```

***

## 🧪 测试

```bash
# 运行全部单元测试
python -m pytest tests/ -v

# 运行测试并生成覆盖率报告
python -m pytest tests/ -v --cov=protoforge --cov-report=html
```

***

## 📐 项目结构

```
ProtoForge/
├── protoforge/                # Python 后端包
│   ├── api/v1/               # REST API 端点
│   │   ├── common.py         # 统一响应格式和异常处理
│   │   ├── rate_limit.py     # API 限流中间件
│   │   ├── router.py         # API 路由
│   │   ├── test_plan_routes.py # 测试计划 API
│   │   └── compliance_routes.py # 合规检测 API
│   ├── core/                 # 核心引擎
│   │   ├── engine.py         # 仿真引擎（设备/场景调度）
│   │   ├── auth.py           # JWT 认证与 bcrypt 密码哈希
│   │   ├── audit.py          # 操作审计日志
│   │   ├── edgelite.py       # EdgeLite 网关对接
│   │   ├── device.py         # 设备实例
│   │   ├── scenario.py       # 场景规则引擎
│   │   ├── testing.py        # 测试框架（14种断言）
│   │   ├── forward.py        # 数据转发
│   │   ├── recorder.py       # 协议录制回放（含加密）
│   │   ├── failover.py       # 故障切换管理
│   │   ├── webhook.py        # Webhook 通知系统
│   │   └── metrics.py        # Prometheus 指标
│   ├── grpc/                 # gRPC 远程管理接口
│   │   ├── protoforge.proto  # Protobuf 定义
│   │   └── server.py         # gRPC 服务实现
│   ├── config.py             # 配置管理
│   ├── db/                   # 数据库层（SQLite + PostgreSQL）
│   ├── models/               # 数据模型
│   ├── protocols/            # 35 种从站/设备服务端 + master/ 主站实现
│   ├── testing/              # IoT 测试平台（计划/执行/合规检测）
│   ├── sdk/                  # Python SDK（同步/异步）
│   └── templates/            # 140+ 设备模板（JSON）
├── sdk/                       # 多语言 SDK
│   ├── java/                 # Java SDK
│   ├── go/                   # Go SDK
│   └── csharp/               # C# SDK
├── web/                       # Vue3 前端
│   ├── e2e/                  # Playwright E2E 浏试（31 项全通过）
│   └── src/
│       ├── views/            # 页面组件（含 TestPlans/Compliance）
│       ├── App.vue           # 主布局（含i18n）
│       ├── i18n.js           # 国际化框架（中英文）
│       ├── api.js            # API 调用
│       └── main.js           # 入口
├── k8s/                       # Kubernetes 部署
│   ├── deployment.yaml       # ProtoForge + PostgreSQL
│   ├── ingress.yaml          # Ingress（WebSocket支持）
│   └── secrets.yaml          # 密钥配置
├── tests/                     # 测试用例
├── migrations/                # Alembic 数据库迁移
├── grafana/                   # Grafana Dashboard 模板
├── Dockerfile
├── docker-compose.yml
└── pyproject.toml             # 项目配置和依赖
```

***


</details>

<details>
<summary><b>📖 📡 API 文档 / Python SDK / 监控 / 安全 / 备份 / gRPC / K8s / 故障切换（点击展开）</b></summary>

## 📡 API 文档

后端启动后，访问以下地址查看交互式 API 文档（直接访问后端端口）：

- **Swagger UI**: <http://localhost:8000/docs>
- **ReDoc**: <http://localhost:8000/redoc>

> 这是后端 API 文档，不是前端页面。前端页面请访问 `http://localhost:8000`（与后端同端口）。

***

## 📦 Python SDK

ProtoForge 提供同步和异步两种 Python SDK 客户端，覆盖全部 API 功能。

**安装**：

```bash
pip install protoforge-sim
```

> ⚠️ **PyPI 包名说明（v1.12.0 起）**：PyPI 上的 `protoforge` 名称已被一个无关项目占用（2026-02 上传单版本后无维护）。本项目的 PyPI 分发名为 **`protoforge-sim`**——安装后命令行仍是 `protoforge`（`protoforge run` / `protoforge doctor` 等全部命令不变），Docker 镜像与源码安装方式不受影响。PyPI 发布的启用配置见 [docs/pypi-setup.md](docs/pypi-setup.md)。

**快速上手**：

```python
from protoforge.sdk import ProtoForgeClient

# 创建客户端
with ProtoForgeClient("http://localhost:8000") as client:
    # 登录
    client.login("admin", "admin")

    # 列出所有协议
    protocols = client.list_protocols()

    # 启动 Modbus TCP 协议
    client.start_protocol("modbus_tcp")

    # 从模板快速创建设备
    device = client.quick_create("modbus-plc-controller", "测试PLC")

    # 读取设备测点
    points = client.read_points(device["id"])
    print(points)

    # 运行一键测试
    report = client.quick_test()
    print(report)
```

**异步客户端**：

```python
from protoforge.sdk import AsyncProtoForgeClient

async with AsyncProtoForgeClient("http://localhost:8000") as client:
    await client.login("admin", "admin")
    devices = await client.list_devices()
    print(devices)
```

**SDK 方法一览**（70+ 方法）：

| 类别 | 方法                                                                                              | 说明             |
| -- | ----------------------------------------------------------------------------------------------- | -------------- |
| 认证 | `login`, `refresh_token`, `change_password`                                                     | JWT 认证管理       |
| 协议 | `list_protocols`, `start_protocol`, `stop_protocol`, `get_protocol_config`                      | 协议启停和配置        |
| 设备 | `create_device`, `quick_create`, `read_points`, `write_point`, `update_device`, `delete_device` | 设备 CRUD + 测点读写 |
| 批量 | `batch_create_devices`, `batch_start_devices`, `batch_stop_devices`, `batch_delete_devices`     | 批量操作           |
| 模板 | `list_templates`, `search_templates`, `instantiate_template`, `create_template`                 | 模板搜索和实例化       |
| 场景 | `create_scenario`, `start_scenario`, `stop_scenario`, `export_scenario`, `import_scenario`      | 场景编排           |
| 测试 | `quick_test`, `create_test_case`, `run_tests`, `get_test_report`                                | 仿真测试           |
| 转发 | `add_forward_target`, `start_forward`, `stop_forward`, `get_forward_stats`                      | 数据转发           |
| 录制 | `start_recording`, `stop_recording`, `replay_recording`, `export_recording`                     | 协议录制回放         |
| 集成 | `import_edgelite`, `import_pygbsentry`, `list_webhooks`, `add_webhook`                          | 第三方集成          |
| 系统 | `get_settings`, `update_settings`, `setup_demo`, `get_setup_status`                             | 系统管理           |

**Java SDK**（`sdk/java/ProtoForgeClient.java`）：

```java
import io.github.suoten.protoforge.ProtoForgeClient;

public class Example {
    public static void main(String[] args) throws Exception {
        ProtoForgeClient client = new ProtoForgeClient("http://localhost:8000");
        client.login("admin", "admin");
        var devices = client.listDevices();
        System.out.println(devices);
    }
}
```

**Go SDK**（`sdk/go/protoforge/client.go`）：

```go
package main

import (
    "fmt"
    "protoforge"
)

func main() {
    client := protoforge.NewClient("http://localhost:8000")
    client.Login("admin", "admin")
    devices, _ := client.ListDevices()
    fmt.Println(devices)
}
```

**C# SDK**（`sdk/csharp/ProtoForgeClient.cs`）：

```csharp
using ProtoForge;

var client = new ProtoForgeClient("http://localhost:8000");
await client.LoginAsync("admin", "admin");
var devices = await client.ListDevicesAsync();
Console.WriteLine(devices);
```

***

## 📊 监控端点

| 端点                           | 格式         | 说明                         |
| ---------------------------- | ---------- | -------------------------- |
| `GET /health`                | JSON       | 健康检查（数据库状态、活跃设备数、协议状态）     |
| `GET /metrics`               | Prometheus | 标准指标格式（uptime、设备数、转发/录制计数） |
| `GET /api/v1/forward/stats`  | JSON       | 数据转发统计                     |
| `GET /api/v1/recorder/stats` | JSON       | 录制统计                       |

***

## 🔒 安全说明

ProtoForge 内置多层安全机制：

- **密码安全**：使用 bcrypt 算法存储密码，自动加盐，抵抗彩虹表攻击
- **JWT 认证**：访问令牌有效期 30 分钟，支持刷新令牌续期
- **登录保护**：连续 5 次登录失败自动锁定账户 5 分钟，防止暴力破解
- **API 限流**：普通接口 100 次/分钟，认证接口 10 次/分钟
- **密钥管理**：JWT 密钥支持环境变量配置，未配置时自动生成随机密钥

生产环境部署前，请务必阅读 [SECURITY.md](SECURITY.md) 完成安全加固。

#### RBAC 角色权限

| 角色         | 权限说明          | 可访问端点              |
| ---------- | ------------- | ------------------ |
| `admin`    | 系统管理员，拥有全部权限  | 所有端点 + 用户管理 + 系统设置 |
| `operator` | 运维人员，可管理设备和协议 | 设备/协议/场景/转发/录制的增删改 |
| `user`     | 普通用户，可运行测试    | 读操作 + 测试用例/套件的增删改  |
| `viewer`   | 只读用户，仅可查看数据   | 所有 GET 端点          |

#### 协议安全说明

| 协议            | 认证支持         | 加密支持        | 说明                                |
| ------------- | ------------ | ----------- | --------------------------------- |
| HTTP          | ✅ JWT + RBAC | ✅ HTTPS     | API 端点受完整认证保护                     |
| Modbus TCP    | ❌ 无          | ❌ 无         | 协议本身无认证机制，建议网络隔离                  |
| OPC-UA        | ⚠️ 可配置       | ⚠️ 可配置      | 支持 Sign/SignAndEncrypt 模式，模板默认未启用 |
| MQTT          | ⚠️ 可配置       | ⚠️ 可配置      | 支持用户名/密码认证，模板默认未启用                |
| GB28181       | ⚠️ Digest    | ⚠️ 可配置 SRTP | SIP 支持 Digest 认证，RTP 流可启用 SRTP 加密 |
| S7/MC/FINS/AB | ❌ 无          | ❌ 无         | 工业协议通常在 PLC 端做访问控制                |
| BACnet        | ❌ 无          | ❌ 无         | BACnet/IP 协议本身无内置认证               |

> ⚠️ 仿真环境下的协议安全限制与真实设备一致。生产部署时建议通过防火墙、VPN 或网络隔离保护协议端口。

#### 协议安全增强

| 协议      | 安全特性                      | 配置方式                                                                  |
| ------- | ------------------------- | --------------------------------------------------------------------- |
| OPC-UA  | ✅ 证书自动生成（RSA-2048，10年有效期） | `security_mode=Sign` 时自动生成，也可指定 `certificate_path`/`private_key_path` |
| MQTT    | ✅ TLS 加密通道                | 配置 `tls_enabled=true` + `tls_cert_path`/`tls_key_path`                |
| GB28181 | ✅ SRTP 加密传输               | 配置 `srtp_enabled=true`                                                |
| 录制回放    | ✅ 报文加密存储                  | 调用 `recorder.set_encryption_key("your-key")` 启用                       |

***

## 💾 数据库备份与恢复

```bash
# 导出全库备份（含设备/场景/模板/测试/用户/录制/审计日志）
curl -H "Authorization: Bearer $TOKEN" \
  http://localhost:8000/api/v1/backup -o backup.json

# 恢复备份
curl -X POST -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" \
  -d @backup.json \
  http://localhost:8000/api/v1/backup/restore
```

> 备份文件为标准 JSON 格式，可版本控制、差异对比、跨环境迁移。

***

## 🔌 gRPC 远程管理

设置 `PROTOFORGE_GRPC_PORT` 环境变量即可启用 gRPC 服务：

```bash
PROTOFORGE_GRPC_PORT=50051 protoforge run
```

**15 个 RPC 方法**：

| 方法                                                            | 说明   |
| ------------------------------------------------------------- | ---- |
| `GetHealth`                                                   | 健康检查 |
| `ListDevices` / `GetDevice` / `CreateDevice` / `DeleteDevice` | 设备管理 |
| `StartDevice` / `StopDevice`                                  | 设备启停 |
| `ReadPoints` / `WritePoint`                                   | 测点读写 |
| `ListScenarios` / `StartScenario` / `StopScenario`            | 场景管理 |
| `GetSettings` / `UpdateSettings`                              | 系统设置 |

**生成客户端代码**：

```bash
# Python
python -m grpc_tools.protoc -I. --python_out=. --grpc_python_out=. protoforge/grpc/protoforge.proto

# Go
protoc --go_out=. --go-grpc_out=. protoforge/grpc/protoforge.proto

# Java
protoc --java_out=. --grpc-java_out=. protoforge/grpc/protoforge.proto

# C#
protoc --csharp_out=. --grpc-csharp_out=. protoforge/grpc/protoforge.proto
```

***

## 🤖 MCP Server — AI 助手直接驱动仿真器（v1.13.0 新增）

[MCP（Model Context Protocol）](https://modelcontextprotocol.io) 是 AI 编程助手与工具之间的标准协议。ProtoForge 内置 MCP Server 后，**Claude Desktop、Cursor、Cline 等助手可以直接操作仿真器**：搜模板 → 建设备 → 读写点位 → 跑断言 → 取连接指南——AI 帮你写的采集/网关代码，当场在仿真器上闭环验证，不用再手工搭环境。

### 快速开始

```bash
pip install "protoforge-sim[mcp]"     # 安装 MCP 扩展（mcp SDK 钉 <2，跟随生态通用 API）
protoforge run                        # 仿真器跑起来
protoforge mcp                        # 启动 MCP Server（stdio，供桌面客户端使用）
```

**Claude Desktop / Cursor 配置**（Claude Desktop：`claude_desktop_config.json`；Cursor：MCP 设置 → Add Server）：

```json
{
  "mcpServers": {
    "protoforge": {
      "command": "protoforge",
      "args": ["mcp"],
      "env": {
        "PROTOFORGE_MCP_URL": "http://localhost:8000",
        "PROTOFORGE_MCP_USERNAME": "admin",
        "PROTOFORGE_MCP_PASSWORD": "admin"
      }
    }
  }
}
```

> 💡 生产环境请把用户名/密码换成真实凭据（token 过期会自动重登）。远程接入用 `protoforge mcp --transport streamable-http --host 0.0.0.0 --port 8808`，客户端连 `http://<ip>:8808/mcp`。

### 工具清单（27 个）

| 类别 | 工具 | 说明 |
| --- | --- | --- |
| 系统 | `server_info` | 验证连通性、版本、设备数（AI 第一步先调它） |
| 协议 | `list_protocols` `start_protocol` `stop_protocol` | 协议服务管理 |
| 模板 | `list_templates` `search_templates` | 140+ 个模板按协议/关键词检索 |
| SCL 导入 | `inspect_scl` `import_scl_template` `import_scl_device` | IEC 61850 `.icd/.cid/.scd` → 预览多 IED/点数/跳过原因 → 导入模板或一步式创建并启动设备 |
| 设备 | `create_device` `list_devices` `get_device` `start_device` `stop_device` `delete_device` | 模板一键建设备（默认自动启动） |
| 点位 | `read_points` `write_point` | 读写仿真点位（等同写真实 PLC 寄存器） |
| 场景 | `list_scenarios` `start_scenario` `stop_scenario` | 场景编排控制 |
| 调试 | `get_logs` | 协议报文日志按协议/关键词过滤 |
| 测试 | `quick_test` `get_test_report` | 跑内置断言套件、取报告 |
| 接入 | `connection_guide` | 告诉 AI 你的客户端该连哪个 host:port、地址怎么写 |
| AI | `ai_extract_points` `ai_create_device_from_text` `ai_analyze_logs` | LLM 解析说明书→点表 / 解析+建设备 / 调试日志→结构化诊断（结论带出处，本地 Ollama） |

> 💡 典型指令：*"找一个西门子 PLC 模板，建一台叫'测试PLC'的设备，然后告诉我我的 S7 客户端应该连什么地址"*——AI 自动完成 search_templates → create_device → connection_guide 全链路。另有 `protoforge://info` 资源与 verify_loop 引导 prompt。

### 设计说明

实现为 **SDK 薄包装**（MCP 工具 → REST API → 运行中的实例）：不内嵌引擎、不占协议端口、权限完全复用 RBAC 四角色。所有工具返回 JSON 字符串并带 `ok` 字段——失败打包成 `{"ok": false, "error": ...}` 让 AI 自行决策，不中断会话。

### 📄 AI 点表导入（本地 Ollama，v1.13.1 新增）

把客户给的产品说明书/通信协议文档/寄存器表原文直接喂给 LLM，解析成结构化设备配置——**识别 ≠ 落库**：先返回可复核的 JSON（歧义写入 notes），确认后再一键建设备。默认接**本地 Ollama**（数据不出机器），任何 OpenAI 兼容服务（vLLM / LM Studio / DeepSeek）改两个环境变量即可切换。

```bash
ollama pull qwen2.5:7b                                   # 准备本地模型
protoforge ai check                                      # 诊断 LLM 连通性 + 列出模型
protoforge ai extract-points 电表说明书.txt --protocol modbus_tcp -o 点表.json
protoforge ai create-device 电表说明书.txt --name 多功能电表 \
    --server http://localhost:8000 --token <JWT>         # 解析 + 创建 + 自动启动
```

| 环境变量 | 默认 | 说明 |
| --- | --- | --- |
| `PROTOFORGE_AI_BASE_URL` | `http://localhost:11434/v1` | OpenAI 兼容服务地址（Ollama 原生兼容） |
| `PROTOFORGE_AI_MODEL` | `qwen2.5:7b` | 模型名 |
| `PROTOFORGE_AI_API_KEY` | 空 | 本地模型留空 |
| `PROTOFORGE_AI_TIMEOUT` | `180` | 秒（本地模型首次推理较慢） |

MCP 对应工具：`ai_extract_points`（解析复核）、`ai_create_device_from_text`（解析+建设备一步到位）、`ai_analyze_logs`（调试日志→诊断）——对着 Claude 说"把这份说明书建成仿真设备"或"分析一下 modbus 日志为什么报通讯错误"即可。**Web 界面已内置入口（v1.14.0）**：点表导入向导的「🤖 AI 解析说明书」模式、调试日志页的「🩺 AI 诊断」按钮。

#### 🩺 AI 调试排障（v1.13.4 新增）

调试日志喂给 LLM，返回**每条结论都引用真实日志行作证据**的结构化诊断——没有出处的结论直接丢弃，禁止编造：

```bash
protoforge ai diagnose --device plc-1 --question "为什么 HMI 通讯中断"
protoforge ai diagnose --protocol modbus_tcp --count 500 -o 诊断报告.json
```

诊断内置协议语义（Modbus 异常码 0x01-0x0A、S7 拒绝、OPC-UA BadXxx、MQTT 认证失败等），输出 `summary + findings[]（issue/出处/根因/建议/置信度）`。REST 端点 `POST /ai/analyze-logs` 供 CI/工单系统集成。

***

## ☸️ Kubernetes 部署

**方式一：直接使用 K8s YAML**

```bash
# 1. 创建 Secret（修改密码！）
kubectl apply -f k8s/secrets.yaml

# 2. 部署应用 + PostgreSQL
kubectl apply -f k8s/deployment.yaml

# 3. 配置 Ingress（可选）
kubectl apply -f k8s/ingress.yaml
```

***

## 🔄 故障切换

配置主备模式实现自动故障切换：

```bash
# 主节点
PROTOFORGE_FAILOVER_ROLE=primary
PROTOFORGE_FAILOVER_PRIMARY=http://primary:8000
PROTOFORGE_FAILOVER_STANDBY=http://standby:8000
PROTOFORGE_FAILOVER_INTERVAL=10  # 健康检查间隔（秒）

# 备节点
PROTOFORGE_FAILOVER_ROLE=standby
PROTOFORGE_FAILOVER_PRIMARY=http://primary:8000
PROTOFORGE_FAILOVER_STANDBY=http://standby:8000
```

**工作原理**：

1. 备节点定期检查主节点 `/health` 端点
2. 连续 3 次检查失败后，备节点自动晋升为主节点
3. 晋升时触发回调通知（可注册自定义回调）
4. 原主节点恢复后，可手动降级为备节点

***


</details>

## 📊 竞品对比

### ProtoForge vs 同类工具

| 特性 | ProtoForge | Modbus Slave/Poll | Kepware | Node-RED Mock | 真实 PLC |
| ---- | ---------- | ----------------- | ------- | ------------- | -------- |
| **协议数量** | 39 种 | 仅 Modbus | 150+ (需付费驱动) | 仅 MQTT/HTTP | 单一品牌 |
| **开源免费** | ✅ MIT | ❌ 付费 | ❌ 商业 | ✅ 但需自建 | ❌ |
| **多协议同时仿真** | ✅ 39 种同时 | ❌ | ✅ (需购买驱动) | ❌ | ❌ |
| **Web 管理界面** | ✅ 开箱即用 | ❌ 桌面软件 | ✅ | ❌ | 品牌专用 |
| **设备模板库** | ✅ 140+ 模板 | ❌ 手动配置 | ✅ | ❌ | — |
| **批量设备生成** | ✅ 一键 100 台 | ❌ | ✅ (付费) | ❌ | ❌ |
| **数据生成器** | ✅ 5 种 (随机/正弦/递增/渐变/固定) | ❌ 手动改值 | ❌ | ✅ 简单 | ✅ 真实数据 |
| **异常码模拟** | ✅ 设备状态映射异常码 | ❌ | ❌ | ❌ | ✅ |
| **写入支持** | ✅ 完整读写 | ✅ | ✅ | ❌ | ✅ |
| **Docker 部署** | ✅ 30 秒启动 | ❌ | ❌ | ✅ | ❌ |
| **ARM/树莓派** | ✅ 支持 | ❌ | ❌ | ✅ | — |
| **中文支持** | ✅ 双语 | ❌ | ❌ | ❌ | — |
| **成本** | **免费** | $69+ | $1,500+/驱动 | 免费 | $500+ |

> 💡 **ProtoForge 的独特价值**：一台电脑同时仿真 39 种协议设备，零硬件成本。不是替代真实 PLC，而是让你在**没有硬件**时也能开发、测试、联调。

### 协议一致性说明

ProtoForge 严格遵循工业协议标准，确保你的采集程序对接真实设备时无缝切换：

| 协议 | 遵循标准 | 异常码/错误处理 |
| ---- | -------- | -------------- |
| **Modbus TCP/RTU** | Modbus Application Protocol v1.1b3 | 完整异常码：0x01 非法功能、0x02 非法地址、0x03 非法数据值、0x04 从站故障、0x05 确认、0x06 从站忙、0x0A 网关不可达 |
| **Siemens S7** | S7 Communication (ISO-on-TCP, RFC1006) | SZL 请求响应、错误帧完整支持 |
| **Omron FINS** | FINS/TCP (CV-mode 命令) | EndCode 错误码完整返回 |
| **Mitsubishi MC** | SLMP 3E/4E 帧格式 | 子头 0x5000，大端序读写 |
| **OPC-UA** | OPC 1.05 Part 6: Mappings | NodeId/QualifiedName/DataValue 完整 |
| **IEC 60870-5-104** | IEC 60870-5-104 (TI/CI/CD 等 ASDU) | APDU/APCI 帧、IOA 地址完整 |
| **MQTT** | MQTT 3.1.1（5.0 排期中） | QoS 0/1/2、Retain、Last Will |
| **BACnet** | BACnet/IP (ASHRAE 135) | ReadProperty/WriteProperty 服务 |

> 💡 **设备状态→异常码映射**：ProtoForge 仿真设备的运行状态（stop/error/starting/stopping/maintenance/program）会自动映射为对应协议的异常码，就像真实设备在故障时会返回错误一样。例如 Modbus 设备处于 `error` 状态时返回异常码 `0x04` (Slave Device Failure)。

### 互操作实测矩阵（第三方客户端实机验证）

> 不止「支持协议」，还逐项实测过「独立第三方客户端 ↔ ProtoForge 服务器」，**只标真实测过的组合**。
> 一条命令复跑：`python -X utf8 scripts/interop_check.py`（全部端口 OS 自动分配）。
> 实测结果见 **[docs/interop-matrix.md](docs/interop-matrix.md)**：pymodbus 3.12 × Modbus TCP（3/3 ✅）· asyncua 2.2 × OPC UA（3/3 ✅）· amqtt × MQTT（2/2 ✅）· python-snap7 × S7（连接 ✅，块读取兼容修复中）

***

<details>
<summary><b>📖 🍓 ARM / 树莓派部署（点击展开）</b></summary>

## 🍓 ARM / 树莓派部署

ProtoForge 支持 ARM64 架构，可以在树莓派、工业网关等低功耗设备上运行：

### Docker 部署（推荐）

```bash
# 树莓派 / ARM64 设备
docker run -d --name protoforge \
  -p 8000:8000 \
  -e PROTOFORGE_ADMIN_PASSWORD=admin \
  -v protoforge-data:/app/data \
  suoten/protoforge:latest
```

> Docker 镜像自动识别 CPU 架构（amd64 / arm64），无需指定平台。

### Python 源码部署

```bash
# 安装 Python 3.10+
sudo apt install python3.10 python3.10-venv

# 克隆并安装
git clone https://github.com/suoten/ProtoForge.git
cd ProtoForge
python3.10 -m venv .venv
source .venv/bin/activate
pip install -e .

# 启动
protoforge run --host 0.0.0.0 --port 8000
```

### 资源消耗参考

| 配置项 | 最低要求 | 推荐 | 测试基准 |
| ------ | -------- | ---- | -------- |
| **CPU** | ARM Cortex-A53 (1.2GHz) | ARM Cortex-A72 (1.5GHz+) | 树莓派 4B (4GB) |
| **内存** | 256MB (10 台设备) | 512MB (50 台设备) | 1GB (100+ 台设备) |
| **磁盘** | 100MB (应用) | 1GB (含数据) | — |
| **并发设备** | 10 台 | 50 台 | 100+ 台 |
| **协议端口** | 5 个同时 | 10 个同时 | 全部 39 种 |

> 💡 **树莓派实测**：在树莓派 4B (4GB) 上运行 50 台设备（Modbus + S7 + MQTT 同时），CPU 占用约 15%，内存约 180MB，完全流畅。

> ⚠️ **ARM 限制**：部分协议驱动（如 OPC-DA、FANUC FOCAS）依赖 Windows 原生 DLL，在 ARM 上不可用。核心协议（Modbus、S7、OPC-UA、MQTT、FINS、MC、IEC 104、BACnet、CoAP、DDS）均完整支持 ARM64。

***


</details>

## 📋 开源版 vs 企业版功能对比

| 功能 | 开源版 (MIT) | 企业版 |
| ---- | ----------- | ------ |
| **协议数量** | 39 种全支持（35 从站/设备仿真 + 4 主站） | 39 种 + 定制协议 |
| **设备模板** | 140+ 模板 | 140+ + 行业定制模板 |
| **同时仿真设备数** | 无限制 | 无限制 |
| **Web 管理界面** | ✅ 完整功能 | ✅ + 品牌定制 |
| **API 接口** | ✅ 完整 REST API | ✅ + gRPC 批量接口 |
| **Python SDK** | ✅ 同步+异步 | ✅ + Java/Go SDK |
| **Docker 部署** | ✅ | ✅ + Helm/K8s Operator（🚧 Operator 规划中） |
| **ARM 支持** | ✅ | ✅ |
| **CSV 导入导出** | ✅ | ✅ |
| **测试计划** | ✅ | ✅ + CI/CD 插件 |
| **合规检查** | ✅ | ✅ + 行业标准包（🚧 规划中） |
| **SSO / LDAP** | ❌ | 🚧 规划中 |
| **多租户** | ❌ | 🚧 规划中 |
| **审计日志** | ✅ 基础版（全操作留痕） | ✅ + 保留策略与合规导出（🚧 规划中） |
| **SLA 支持** | ❌ | ✅ 7×24 |
| **专业服务** | 社区支持 | 专属技术经理 |

> 💡 **开源版永久免费**：ProtoForge 开源版包含全部核心功能，没有任何功能限制、设备数量限制或协议限制。企业版提供组织级管理能力和专业服务支持。
>
> 🚧 **交付状态说明**：标注"🚧 规划中"的企业版能力尚未发布，已列入 Roadmap（随企业版模块首发交付）。本对比表仅承诺**已发布**功能；企业版报价与合作以签署时的实际功能清单为准。

***

<details>
<summary><b>📖 ❓ 常见问题排查（30+ 条）（点击展开）</b></summary>

## ❓ 常见问题排查

> 📚 **文档索引**：完整 FAQ（部署迁移/端口冲突/数据读写 23 问）见 [docs/FAQ.md](docs/FAQ.md) ·
> 实测兼容性列表（每行都有真实联调来源）见 [docs/COMPATIBILITY.md](docs/COMPATIBILITY.md) ·
> 协议对接实战文章：[汇川 HMI 对接 EtherNet/IP 全记录](docs/articles/inovance-eip-integration-notes.md) ·
> [RTU over TCP：两种帧两个端口](docs/articles/rtu-over-tcp-two-framers.md) ·
> [组态软件死值检测与仿真](docs/articles/scada-dead-value-detection.md)

#### 数据与持久化

**Q: 新建的设备在服务重启后消失了？**

A: 设备持久化本身正常（实测重启进程设备保留），先按部署形态对号入座：

| 部署形态 | 数据位置 | 丢数据的常见原因 |
|---------|---------|----------------|
| 源码 / quickstart.bat | 项目目录 `data\protoforge.db` | 同时跑了另一个实例（数据互不相通） |
| 便携包 exe | **exe 旁边的 `data\` 文件夹** | ① 双击压缩包内预览直接运行（数据写进临时目录）；② 重新解压新版便携包时换了目录——**升级时把旧包的 `data` 文件夹拷到新包同位置**即可完整迁移 |
| Docker | 容器内 `/app/data` | `docker run` 没加数据卷，**重建容器**就没了——用官方 `docker-compose.simple.yml`（自带 `protoforge-data` 卷）或加 `-v protoforge-data:/app/data` |

备份方法：无论哪种形态，备份对应的 `protoforge.db` 单文件即可。另注意：不要同时跑两个实例（如源码模式 8000 + 便携包 18080），两个实例数据完全独立。

#### 网络连通

**Q: 虚拟机/虚拟网卡网段（如 192.168.222.X）上的仿真怎么都连不上，实物一改 IP 就通？**

A: 这是虚拟网络链路问题，三步定位（在客户端所在机器执行）：

1. `ping 仿真器IP` —— 不通 = 纯网络问题：检查虚拟网卡同网段/掩码、VM 网络模式（**host-only 或桥接**，NAT 模式下外部主动连不进来）；
2. `Test-NetConnection 仿真器IP -Port 协议端口` —— ping 通但端口不通 = **防火墙拦截**（虚拟网卡网段常被 Windows 归为"公用网络"，入站默认全禁）：给 ProtoForge 的 python 放行入站；
3. 都通还掉线 → AB 协议高级配置开 `raw_frames` 看报文，并确认版本 ≥ v1.6.16（此前 AB 服务端 30 秒空闲踢线，HMI 仿真轮询停顿会被断开，已修复为 300 秒且可配置）。

**绝招**：HMI 仿真和 ProtoForge 在同一台电脑时，主站地址直接填 `127.0.0.1`——回环不经过任何网卡和防火墙，最稳。

**Q: 便携包 exe 的界面只有 127.0.0.1:18080，局域网其他设备能访问吗？**

A: 可以。v1.6.19 起，在 **exe 旁边的 `.env` 文件**里加一行 `PROTOFORGE_HOST=0.0.0.0`，重启即可让局域网设备通过 `http://你的IP:18080` 访问（也可用命令 `ProtoForge.exe desktop --host 0.0.0.0`）。注意同时确认防火墙放行 18080 端口。

#### 通讯诊断

**Q: HMI/组态软件报"通讯错误"，但在仿真器里改一下数据就恢复正常了？**

A: 这不是通讯断了——链路一直是通的（不然改数据不会"恢复"），是组态软件的**死值检测**机制：数值长时间不变会保守地报异常。两个解法：① 把该测点的生成器从"固定值"改成"随机"，范围设小（如 min=值-0.5、max=值+0.5）让值轻微波动，也更接近真实传感器行为；② 在 HMI 侧关闭死值/数值不变报警选项。**区分要点**：真通讯错误时从站回异常码或超时（客户端报 Illegal Data Address 等），而死值报警时链路完全正常——排查方向完全不同。

**Q: Modbus RTU 从站支持 RTU over TCP 吗？**

A: 支持，三种模式按客户端"说哪种话"选择（v1.16.2 起）：

| 客户端形态 | 从站模式 | 地址 |
| --- | --- | --- |
| Modbus TCP/MBAP 客户端（Kepware/组态软件 TCP 驱动） | `tcp_bridge` | TCP 端口默认 5021 |
| **RTU 帧直走 TCP**（pymodbus `framer=RTU` over TCP、串口服务器透传 NPort/USR-TCP232 等） | `rtu_over_tcp`（v1.16.2 新增） | TCP 端口默认 5022 |
| 真串口/虚拟串口（com0com 等） | `serial` | COM 口 |

模式在设备高级配置的 Link Mode 下拉中选择。

**Q: Modbus 常见异常码速查？**

A: 应答帧功能码 = 请求功能码 + 0x80，后跟 1 字节异常码：**02 非法数据地址**（地址超出从站点表范围，九成是地址记法搞混——HMI 的 40001 = 保持寄存器地址 0）、**01 非法功能**（从站不支持该功能码）、**03 非法数据值**（写入值超范围/数量/类型长度错）、**04 从站故障**（真实设备内部错误）、**05/06 已接收/忙**、**0A/0B 网关不可达/目标无响应**。排查顺序：02 查地址区记法 → 01 查功能码 → 03 查数值，最后才查线。

#### 后端相关

**Q:** **`pip install -e .`** **报** **`externally-managed-environment`？**

A: 你没有激活虚拟环境。请先在项目目录执行：

```bash
python -m venv venv
# Windows: .\venv\Scripts\activate
# macOS/Linux: source venv/bin/activate
pip install -e .
```

**Q:** **`protoforge run`** **报** **`No module named 'protoforge'`？**

A: 依赖还没装，先执行 `pip install -e .`。

**Q: `admin/admin` 登录失败（401）？**

A: 密码取决于部署方式，不是所有情况都是 `admin`：

| 部署方式 | 密码 |
|---------|------|
| quickstart.bat / docker-compose.simple.yml / `protoforge demo` | `admin`（启动时自动同步到旧数据） |
| `protoforge run`（正式模式） | **随机生成**：看启动横幅 `Admin:` 行，或打开 `data/.admin_password` 文件 |
| Docker + `-e PROTOFORGE_ADMIN_PASSWORD=xxx` | 你设置的值 |
| Docker 未设置 + 旧数据卷 | 首次启动时的随机密码，`docker logs protoforge` 找 `Admin:` 行 |

强制重置密码：设置环境变量 `PROTOFORGE_ADMIN_PASSWORD=你的新密码` 和 `PROTOFORGE_RESET_ADMIN_PASSWORD=1`，然后重启服务即可用新密码登录。

**Q: 启动后打开** **`http://localhost:8000`** **看到 Swagger 文档？**

A: 你可能访问了 `http://localhost:8000/docs`。直接访问 `http://localhost:8000`（不带 `/docs`）就是前端 Web 界面。前端和后端都在 8000 端口上，由 FastAPI 统一托管，不需要 Nginx。

**Q: 某些协议（OPC-UA / MQTT / BACnet / S7）启动失败？**

A: 这些协议需要额外安装依赖，只用 `pip install -e .` 是不够的。请执行：

```bash
pip install -e ".[all]"    # 安装全部协议
# 或按需安装：
pip install -e ".[opcua]"  # OPC-UA
pip install -e ".[mqtt]"   # MQTT
pip install -e ".[s7]"     # Siemens S7
pip install -e ".[bacnet]" # BACnet
```

**Q: 端口被占用（`port already in use`）？**

A: 编辑项目根目录的 `.env` 文件，修改对应端口的配置。也可以运行：

```bash
# Windows 查看端口占用
netstat -ano | findstr :8000
# macOS / Linux
lsof -i :8000
```

#### 前端相关

**Q:** **`npm install`** **报错或很慢？**

A: 检查 Node.js 版本是否 ≥ 18：

```bash
node --version
```

如果版本太低，去 [nodejs.org](https://nodejs.org/) 下载 LTS 版。

如果网络慢，可设置国内镜像：

```bash
npm config set registry https://registry.npmmirror.com
```

**Q: 前端页面空白？**

A: 按你的部署方式排查：

**源码 / Nginx 部署：**

- 最常见原因：`web/dist/` 目录不存在。执行 `cd web && npm install && npm run build` 构建前端。
- Nginx 部署：检查 `nginx -t` 配置是否正确，`root` 路径是否指向了正确的 `web/dist/`。
- 确认访问的是 `http://localhost:8000`（前端和后端都在此端口，由 FastAPI 统一托管）。

**Docker 部署：**

- 检查容器日志：`docker logs protoforge`，看是否有 "前端静态文件目录不存在" 的警告。如果有，说明 Docker 镜像构建时前端编译失败了。
- 确认访问的是 `http://localhost:8000`（不带 `/docs`）。

**通用排查：**

- 打开浏览器开发者工具（F12）→ Console / Network，看是否有红色报错或 404 请求。
- 检查后端是否正常：访问 `/api/v1/health` 看是否返回 JSON。

**Q: Linux 上部署失败？**

A: 按以下步骤逐项排查：

1. **检查 Python 版本** — `python3 --version`，需要 ≥ 3.10。如果版本太低，用 `apt install python3.12` 或 `dnf install python3.12`。
2. **检查 Node.js 版本** — `node --version`，需要 ≥ 18。如果 apt 装的版本太旧，用 NodeSource 安装：
   ```bash
   curl -fsSL https://deb.nodesource.com/setup_20.x | sudo bash -
   sudo apt install -y nodejs
   ```
3. **检查虚拟环境** — 是否激活了 venv？（终端前面应该有 `(venv)` 前缀）
4. **检查端口** — `lsof -i :8000`（或你设置的端口），确认没有被其他进程占用。
5. **检查 .env 配置** — `cat .env`，确认 `PROTOFORGE_PORT` 等配置正确。
6. **查看后端日志** — 如果用的 `nohup`，查看 `protoforge.log`；如果用的 `systemd`，查看 `journalctl -u protoforge`。
7. **从源码安装时** — 确保用了 `pip install -e "."`（带引号和点号），不是 `pip install -e .`（Unix shell 下点号会被解释成当前目录，两者效果相同但格式要正确）。

**如果是串口相关错误（Modbus RTU）：** Linux 上没有 `COM1`，默认使用 `/dev/ttyUSB0`。如果你没有物理串口，在设备的协议配置中设置 `port=0` 即可自动切换到 TCP 桥接模式。

#### Docker 相关

**Q:** **容器启动后频繁重启？**

A: 通常是内存不够。试试用简易部署模式（纯 SQLite，内存更低）：

```bash
docker compose -f docker-compose.simple.yml up -d
```

或者直接用预构建镜像：

```bash
docker run -d --name protoforge -p 8000:8000 -v protoforge-data:/app/data suoten/protoforge:latest
```

**Q:** **`docker compose`** **命令报错？**

A: 检查你的 Docker 版本。新版 Docker 用 `docker compose`（无连字符），旧版用 `docker-compose`。试试哪个能用：

```bash
docker compose version   # 或 docker-compose --version
```

**Q: Docker 构建时** **`npm run build`** **失败？**

A: 建议用 Docker Hub 上的预构建镜像 `suoten/protoforge:latest`，跳过编译步骤：

```bash
docker run -d --name protoforge -p 8000:8000 suoten/protoforge:latest
```

如果你必须从源码构建，最新 Dockerfile 已使用 NodeSource 安装 Node.js 20.x（LTS），确保版本可靠。

#### 其他

**Q: `pip install protoforge` 装出来的东西和文档完全不一样、啥功能都没有？**

A: 你装到的是 **PyPI 上的同名假包**（一个无关的"AI 硬件原型 CLI"项目，0.1.0 后无维护）——这不是本项目（真实案例见 [issue #37](https://github.com/suoten/ProtoForge/issues/37)）。本项目的 PyPI 分发名是 **`protoforge-sim`**：

```bash
pip uninstall -y protoforge
pip install --force-reinstall protoforge-sim
protoforge doctor        # 会自动检测假包污染并给出修复命令
```

详见上方「📦 PyPI 包名说明」与 [docs/pypi-setup.md](docs/pypi-setup.md)。

**Q: 忘记管理员密码怎么办？**

A: 删除 `data/protoforge.db` 文件（SQLite 模式）然后重启，系统会重新创建 admin 账号并生成新的随机密码（显示在终端日志中）。你也可以设置 `PROTOFORGE_ADMIN_PASSWORD` 环境变量来指定新密码。

> ⚠️ 这会清空所有数据！如果数据重要，请先备份 `data/` 目录。

**Q: 怎么备份数据？**

A: 登录后进入「系统设置」页面，点击「导出备份」按钮即可下载 JSON 文件。也可以直接用命令：

```bash
curl -H "Authorization: Bearer YOUR_TOKEN" http://localhost:8000/api/v1/backup -o backup.json
```

Token 可以在浏览器开发者工具（F12）→ Application → Local Storage → token 中找到。

***


</details>

## 🛣 Roadmap

> 完整路线图公开：[docs/ROADMAP.md](docs/ROADMAP.md)，Issues 打 👍 投票；企业需求可走付费加急通道优先排期。

**本迭代刚落地**

- ✅ DL/T 698.45 面向对象电表/终端仿真——68 L C A HCS APDU FCS 16 链路层按 4 组真实抓帧校准（HCS/FCS 全中），GET/SET/ACTION + 黄金帧回归 12 例
- ✅ Q/GDW 376.1 用电信息采集终端拨出仿真——登录/心跳/参数设置/控制确认/F129 抄表，8 帧真实抓帧逐字节校准，E2E 回归 31 例
- ✅ DL/T 645-1997 模式——spec_version 切换 1997/2007 帧集（C=01H 读、2 字节数据标识 9010/B611 等），三帧公开真实抓帧逐字节校准
- ✅ S7 块上传/下载 + python-snap7 3.8 兼容修复（奇数字节读 transport 0x09）
- ✅ Atlas Copco Open Protocol (MIDS) 拧紧控制器仿真——TCP 4545 帧级服务器
- ✅ MQTT Sparkplug B——birth/death 与 metric aliasing，兼容主流 Broker
- ✅ SL 651-2014 水文遥测——RTU 拨出仿真 + 黄金帧回归
- ✅ Beckhoff ADS 从站：AMS/ADS over TCP 48898 + pyads 全流程兼容（DeviceInfo/ReadState/Read/Write/ReadWrite + 符号句柄 0xF003/0xF005/0xF006）——倍福 TwinCAT 联调零硬件
- ✅ GB28181 录像查询与回放/下载（RecordInfo + MANSRTSP 播控），附真实 wvp + ZLMediaKit 容器化回归
- ✅ 互操作实测矩阵（第三方客户端实机验证，一条命令复跑）
- ✅ Modbus DTU 反向连接 + 注册/心跳包（4G DTU 免公网 IP 直连透传云）
- ✅ 点表线性缩放（raw×k+b 网关语义）+ 位枚举 Value Map（按标签写入/读值附标签）
- ✅ IEC 104 M_IT_TB_1 累积量带 CP56Time2a 时标（电表/流量场景，可回退 TI 15）
- ✅ IEC 61850 SCL/ICD 导入——按 `DataTypeTemplates` 递归展开真实装置点表，Web 模板页导入向导 / CLI / API 三端闭环，预览确认后一键生成模板并实例化为设备，对接内置 MMS 从站

**排队中（按需求热度排期）**

- 🔜 EtherNet/IP 隐式 I/O（Assembly 周期数据生产）——等真实主站抓帧

**协议心愿单（哪个先做看你的 👍）**：去 [Issues](https://github.com/suoten/ProtoForge/issues) 留下你的场景，附脱敏报文/点表优先排期。

## 🔗 相关项目

| 项目                                                           | 说明                                              | 仓库地址                                                                                                    |
| ------------------------------------------------------------ | ----------------------------------------------- | ------------------------------------------------------------------------------------------------------- |
| [ProtoForge](https://github.com/suoten/ProtoForge) | 本项目 —— 一台电脑模拟 39 种工业设备的多协议仿真平台 | [Gitee](https://gitee.com/suoten/ProtoForge) · [GitHub](https://github.com/suoten/ProtoForge) |
| [EdgeLiteGateway](https://github.com/suoten/EdgeLiteGateway) | 轻量级边缘计算物联网网关，22 种工业协议开箱即用 | [Gitee](https://gitee.com/suoten/EdgeLiteGateway) · [GitHub](https://github.com/suoten/EdgeLiteGateway) |
| [EdgeLiteGateway-Go](https://github.com/suoten/EdgeLiteGateway-Go) | EdgeLite 工业网关 Go 版本，高性能重构实现 | [Gitee](https://gitee.com/suoten/EdgeLiteGateway-Go) · [GitHub](https://github.com/suoten/EdgeLiteGateway-Go) |
| [GBDoctor](https://github.com/suoten/GBDoctor) | GB28181 视频监控接入诊断工具，现场接入问题一测即知 | [Gitee](https://gitee.com/suoten/GBDoctor) · [GitHub](https://github.com/suoten/GBDoctor) |
| [PyGBSentry](https://github.com/suoten/PyGBSentry) | GB28181 视频监控国标接入平台 | [Gitee](https://gitee.com/suoten/PyGBSentry) · [GitHub](https://github.com/suoten/PyGBSentry) |
| [EdgeAgent Hub](https://github.com/suoten/EdgeAgent-Hub) | 工业边缘 AI 平台：ONNX 推理 + LLM + RAG + 多智能体编排 + 全协议接入 + 断网自治 + A/B 分区 OTA | [Gitee](https://gitee.com/suoten/edgeagent-hub) · [GitHub](https://github.com/suoten/EdgeAgent-Hub) |
| [IoT-ZTNA](https://github.com/suoten/IoT-ZTNA) | IoT 零信任网络访问网关：Rust + eBPF/XDP 线速过滤 + AI 行为检测 | [Gitee](https://gitee.com/suoten/IoT-ZTNA) · [GitHub](https://github.com/suoten/IoT-ZTNA) |

***

## 💬 社区交流

- 💬 **[你在用 ProtoForge 做什么？](https://github.com/suoten/ProtoForge/discussions/44)** —— Fork 过仓库的用户特别想听你的故事：什么场景、卡在哪、改了什么
[![QQ群](https://img.shields.io/badge/QQ%E7%BE%A4-866599071-eb1923?logo=tencentqq&logoColor=white)](https://qm.qq.com/cgi-bin/qm/qr?k=8jGiq7UgneoOCuc5SV-FOFsb49mlmEhK&jump_from=webapi&authKey=efY0P+0PSa3KjkWLsg4Kt1M7+pQZPv7iBiwRkn6e5u8MbzK8cklSKSwvY3WGrnFa) **进群答案：ProtoForge**

> 💡 上方加群链接在部分设备/环境打不开时，直接在 QQ 里**手动搜索群号 866599071** 申请加入即可（同样的进群答案）。

***

## 💼 付费版本（Desktop Pro / Team Pro / 救火 / Team CI）

> 开源版（MIT）永久免费、已开源能力永不加锁（双向承诺），官方付费产品均由作者本人交付。卡在现场联调？先用官网内置的**工控报文免费诊断**贴几帧报错 Hex，秒出字段解析和疑似死因，定位不了再下单救火：

| 产品 | 价格 | 适合谁 / 交付内容 | 购买 / 联系 |
|------|------|------------------|------------|
| 🧩 **Desktop Pro 桌面省心版** | **¥499/年**（早鸟价，海外 $99/年自助购买） | 工控工程师与集成商：图形化报文诊断台（字段级解析 + 死因规则库：0/1 基偏移、float32 字节序对照）、Modbus TCP 实时抓包代理（中间人透明转发 + 逐帧解码 + 耗时标注 + 一键联调报告）、厂商实机联调预设（KEPServerEX AB CIP / 汇川 H5U / ThingsBoard Telemetry）、数据固定用户目录（升级不丢设备配置）、Pro VIP 群 + 邮件优先支持（目标 48h） | 国内：[爱发电 · Desktop Pro](https://ifdian.net/a/protoforge) ｜ 海外：[Gumroad · $99/年](https://suotenai.gumroad.com/l/protoforge-desktop-pro) |
| 👥 **Team Pro 团队协作版** | **¥3,980/年**（海外 $590/年） | 3~20 人自动化集成商与工业软件团队：5 席位共享实例、行业插件包任选 1 套、售前工艺演示剧本（泵站/空压机站房/光储微电网，真实物理规律数据流）、24h 技术优先响应——给项目组买的共享调试环境，可开票签合同 | [suoten@163.com](mailto:suoten@163.com)（标题注明 "Team Pro"） |
| 🔥 **48h 商业救火 / 加急协议通道** | **¥1,500–5,000/次**（海外 $500–1,500，可开票签合同） | 项目催验收：先用免费诊断初判死因，定位不了上传完整抓包，作者本人 48 小时内定位通讯故障（汇川隐式连接 / SL651 / Kepware 报错等）、冷门/私有协议加急定制，解决为止 | [suoten@163.com](mailto:suoten@163.com)（标题注明"加急"） |
| 🏢 **Team CI / Enterprise 团队授权** | **$4,800/年**（国内 ¥28,000–35,000/年） | 测试/研发团队：把 39 协议模拟器嵌入每日 CI 流水线或团队共享点表实例——多实例并发、不限调用次数，含部署支持 | [suoten@163.com](mailto:suoten@163.com)（标题注明"Team CI"） |

企业年度支持（部署护航/专属答疑/优先修复：Starter $990 · Business $2,490 · 定制开发 $150/h 起）见 [服务详情与联系方式](https://protoforge-sim-spui.zai.site/#services)。⚠️ **除官方 Desktop Pro / Team Pro 外，任何以 ProtoForge 名义收取"软件授权费"的行为均与官方无关**，请勿上当并欢迎举报。

***

## 🏢 企业服务 & 专业支持

> ProtoForge 开源版永久免费。如果你的团队需要更深层次的支持，我们提供以下专业服务：

| 服务 | 说明 | 参考报价 | 适用场景 |
|------|------|------|--------|
| 🩺 **协议联调诊断包** | 单协议对接问题远程会诊：贴报文/现象描述，≤1 小时输出《问题定位+复现方案》 | ¥599/次 | 对接卡壳需要快速定位，满意后可升级完整联调服务 |
| 🔧 **协议/网关联调分包** | 虚拟设备并行联调（设备未到不卡工期）+ 网关多协议切包验证 + 故障注入容错验证 + 现场问题录制回放复现；面向集成商/设备厂商按单结算，只收技术费、不吃集成利润 | ¥3,000 起/单（网关多协议包 ¥8,000 起）· [服务说明](docs/services/协议联调分包服务说明.md) | 项目上线前联调、现场设备未到提前联调 |
| 🏭 **厂商协议保障** | 针对贵司设备的专项仿真回归：仿真通过 + 交付字节级回归用例，可加急 | ¥2–5 万/项目 | 设备/网关厂商研发与质检 |
| 🎨 **协议定制开发** | 定制非标协议、特殊报文格式、私有协议扩展 | ¥2–5 万/项目 | 标准协议不满足需求 |
| 🚀 **私有化部署** | ProtoForge + EdgeLite 私有化部署、集成、培训 | ¥3–8 万/套 | 企业内网环境 |
| 📦 **OEM / 硬件预装合作** | 面向工控盒子/网关/一体机厂家：出厂预装定制镜像（开机即用、自动运行）、品牌界面定制、行业演示设备模板、批量授权 | 按批量面议 | 硬件厂商打造差异化卖点，如"预装协议仿真器的便携信号源" |
| 📊 **企业版 License** | SSO/LDAP、多租户、审计日志、SLA 支持 | 面议 | 生产级使用 |
| 🎓 **技术培训** | 工业协议体系化培训 + ProtoForge 实操 | ¥5,000 起/天 | 团队技能提升 |
| 🏫 **样板实训包** | 8 实验课程手册（含联动模板/故障注入/自动化测试实验）+ 机房 docker-compose 一键部署 + 100 分制考核评分表 + 2 天现场（或 4 次远程）教师培训 + 一年课程更新授权 | ¥15,000 起/校 · [课程大纲](docs/training-kit/实训包-课程大纲与实验手册.md) | 院校/培训机构实训室——一间机房 = 每台电脑一个 39 协议虚拟实训台，硬件台架的成本零头 |
| ⚡ **付费加急** | 公共排期之外的优先修复/交付通道（含针对贵司场景的回归验证） | ¥1,000 起/项 | 交付卡住等不及公共排期 |

> 💬 联系方式：QQ群 **866599071**（[加群链接](https://qm.qq.com/cgi-bin/qm/qr?k=8jGiq7UgneoOCuc5SV-FOFsb49mlmEhK)，群主）或邮箱 `suoten@163.com`

**关于开源协议**：ProtoForge 开源版基于 MIT 协议发布，个人学习、企业内部使用、二次开发、甚至随硬件预装分发均为免费；上表付费服务针对的是定制开发、镜像/品牌定制、批量技术支持等增值内容。详询请通过上方联系方式沟通。

---

## ☕ 赞助作者

> ProtoForge 是一个开源项目，如果你觉得它对你有帮助，可以考虑请作者喝杯咖啡 ☕
> 你的支持是项目持续维护的动力！

<table align="center">
  <tr>
    <td align="center">
      <img src="docs/images/weixin.jpg" width="200" />
      <br /><b>微信赞赏</b>
    </td>
    <td align="center">
      <img src="docs/images/zfb.jpg" width="200" />
      <br /><b>支付宝赞赏</b>
    </td>
  </tr>
</table>

> 💝 感谢每一位支持者！如果在企业项目中使用了 ProtoForge，欢迎反馈使用场景，也欢迎在 [GitHub Issues](https://github.com/suoten/ProtoForge/issues) 留言。

