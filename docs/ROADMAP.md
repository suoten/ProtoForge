# ProtoForge 版本路线图

> 基线：v1.11.1（2026-11-01）。本路线图公开，欢迎在 Issues 中讨论与投票。
> 节奏：约 2~4 周一个 minor 版本；企业需求可走付费加急通道优先排期。

## 设计原则

1. **开源版永不做削弱**：不在开源版上增加时间锁、设备数限制、协议锁。企业版只做增量闭源模块 + 专业服务。
2. **需求驱动 60% + 战略驱动 40%**：issue 热度决定多数排期，但插件化、企业边界、平台化这三件战略事必须按路线推进。
3. **每个版本都要能单独变现或单独获客**：不做"只对内部有意义"的版本。

## 已完成主线回顾

| 版本 | 主题 |
| --- | --- |
| v1.0–v1.5 | 28 协议从站、测试引擎、故障注入、生产加固 |
| v1.6–v1.7 | Windows 桌面版/便携包、点表导入（15 类厂商地址风格） |
| v1.8 | 告警行为学（风暴/抖动/SOE）、官方演示场景 |
| v1.9 | 3 种主站模式（Modbus/S7/IEC104 Master）+ 报文字段级解析器 |
| v1.10 | 测试数据闭环：环境即代码、基线容差对比、定时执行+通知 |
| v1.11 | 性能基准（1000 设备 tick 1.1ms）+ CI 门禁 + 白皮书 |

## 路线

### v1.12 「信任与转化」（2026-11-09 ✅ 已发布）

- ✅ **PyPI 分发名启用 `protoforge-sim`**：`pip install protoforge-sim`，安装后命令行仍为 `protoforge`（`protoforge run/doctor/desktop` 等零变化）；CI 恢复 PyPI 真实发布（配置 `PYPI_API_TOKEN` 后生效，未配置自动降级为仅构建验证）。PyPI 上被占用的 `protoforge`（无关项目）已在 README/TRADEMARK 声明警示。
- ✅ README / README_EN 安装指令全面校正 + 数据一致性修复（模板统一 133、协议统一 31、开源版/企业版对比表与实际功能对齐、MQTT 版本表述校准）。
- ✅ 新增 [TRADEMARK.md](../TRADEMARK.md)：品牌归属、官方渠道清单、使用规范与仿冒举报渠道。
- ✅ 新增本路线图并公开。
- ⏳ 人工推进项：商标注册申请（第 9 类软件 / 第 42 类技术服务）、官网服务/案例落地页、QQ 群与 issue 案例库挖掘。
- 📌 是否进一步统一品牌（仓库/镜像/CLI 全量迁移到独立新词）挂起评估：先观察 PyPI 申诉（PEP 541）与社区反馈，不折腾存量用户。

### v1.13 「AI 入口」— 最低成本的新流量

- ✅ **ProtoForge MCP Server**（v1.13.0，2026-11-09 发布）：21 个工具 + 1 资源 + 1 引导 prompt，`protoforge mcp` 一条命令拉起；Claude Desktop / Cursor 开箱即配置，AI 可直接完成 搜模板 → 建设备 → 读写点位 → 跑断言 → 取连接指南 的验证闭环。实现为 SDK 薄包装，权限复用 RBAC。
- ✅ **AI 点表/说明书导入**（v1.13.1，2026-11-09）：LLM（默认本地 Ollama，OpenAI 兼容服务可切换）解析说明书原文 → 可复核点表（notes 标注歧义）→ 一键建设备；`protoforge ai` 三命令 + 2 个 MCP 工具 + 2 个 REST 端点 + SDK 方法。Web 界面集成排期 v1.14。
- ✅ **AI 调试排障**（v1.13.4，2026-11-14）：调试日志 → LLM 结构化诊断，**每条结论必须引用真实日志行作证据**（无出处结论丢弃）；`protoforge ai diagnose` + 1 个 MCP 工具 + REST 端点。
- ✅ **Web 界面 AI 入口**（v1.14.0，2026-11-14）：点表导入向导「AI 解析说明书」模式（结果灌入同一预览管线）+ 调试日志「AI 诊断」按钮——浏览器用户与 CLI/MCP 用户同等可用，v1.13 AI 闭环真正闭合。

### v1.15 「插件化」— 生态容器

- ✅ **插件系统**（v1.15.0，2026-11-14）：`data/plugins/` 目录 + entry_points 双来源，manifest 声明协议/模板/端口，注入既有注册管道零侵入；`GET /plugins` 透明展示；示例电力行业包（10kV 电表 + FTU，`examples/plugins/`）随源码分发。**容器开源、内容双轨**：基础包免费随开源版，定制行业内容作为独立交付物。
- ⏳ 模板市场 v1：社区提交模板 + 官方审核通道，贡献者署名（插件加载机制已就绪，剩余为审核流程与展示页）。

### v1.16 「协议纵深」

- ✅ **DNP3 从站**（v1.16.0，2026-11-14）：TCP 核心子集（Class 0 完整性读/Class 1/2/3 事件/时间同步/G10/G41 控制输出写），分块 CRC 链路层 + FIR/FIN 伪传输层纯函数化，13 例黄金用例门禁；内置 FTU-DNP3 模板。
- ✅ **DNP3 主站**（v1.16.1，2026-11-14）：主动拨出 Class 0 + 事件轮询采集、G10/G41 遥控；与从站构成自闭环联调；主站矩阵补全（Modbus/S7/IEC 104/DNP3）。
- ✅ **模板市场 v1**（v1.16.0 + v1.16.1，2026-11-14）：社区提交 → 管理员审核 → 批准模板复用插件机制持久加载；**Web 提交界面**（提交弹窗 + 待审清单）随 v1.16.1 上线。
- IEC 61850 GOOSE/SV（继保测试场景）。
- MQTT Broker 升级支持 5.0（当前仅 3.1.1，README 已知最常踩的坑）。
- HART / 更多家用仪表协议；主站矩阵补全（BACnet client、PROFINET controller）。

### v1.17 「更新闭环」（2026-11 ✅ 已发布）

- ✅ **便携包自更新闭环**（v1.17.0）：Web 一键升级 + 「跳过此版本」——桌面用户不再手动下载替换。
- ✅ 宣传落地页源码入库（protoforge-sim-spui.zai.site）。
- ✅ GitHub Release 自动同步 Gitee 发行版（便携包附件国内直连，自动腾位重试）。

### v1.18 「真实场景闭环」（2026-12 ✅ 已发布）

- ✅ **设备停止 → 协议层离线语义**（v1.18.0，Issue#39）：停一个设备 = 上位机看到真实离线，而不是读不到数。
- ✅ **CSV 导入导出全字段/增量合并**（v1.18.0，Issue#38）：点表批量维护不再丢配置。
- ✅ **FANUC FOCAS1/Ethernet 原生线缆协议**（v1.18.2）：官方 fwlib32 硬件网关兼容，机床联网仿真。
- ✅ 安装与运行分离、quickstart 端口预检（「跑半小时以为没装完」根治）；应用内「服务与支持」页 + 教程 T1-T4。

### v1.19 「零猜测对接 · 真实互通」（2026-12 ✅ 已发布，收官于 v1.19.1）

> 主题：把「能跑」变成「上手即通」——每一项都来自 GitHub/Gitee Issues 的真实用户反馈。

- ✅ **协议端口 port=0 动态分配**：OS 自动挑空闲端口（配置回填实际值），CI 并行测试不再抢端口。
- ✅ **tick_interval 亚秒级高频数据**：系统设置改「数据生成周期」（0.05~60 秒）保存即热更新，无需重启。
- ✅ **客户端访问地址一键复制**：设备详情直出 Modbus 0/1 基双记法（`4x0`/`40001` + 跨度）与 OPC-UA 实际 NodeId，上位机对接零猜测。
- ✅ **GB28181 录像查询与回放/下载**：RecordInfo + Playback/Download（s=Playback、s=Download + SDP t= 时间范围，MANSRTSP 播控与倍速），NVR 多通道模拟器补齐国标 B2/B3/B4 链路；`scripts/wvp-regression` 提供与真实 wvp + ZLMediaKit 的容器化端到端回归（Issue#41）。
- ✅ **互操作实测矩阵**：[docs/interop-matrix.md](interop-matrix.md) 用 pymodbus/asyncua/python-snap7/amqtt 独立第三方客户端逐项实测，可一条命令复跑。
- ✅ **Modbus DTU 反向注册包**（`mode=dtu_client`）：DTU 主动外呼透传云/主站平台 + 自定义注册/心跳包（hex/ascii）+ 断线自动重连——4G DTU 免公网 IP 直连仿真器。
- ✅ **点表线性缩放 + 位枚举 Value Map**：工程值 = raw×k+b 网关语义（模拟侧存工程值、寄存器走 wire raw，外部客户端按 k/b 还原），值映射按标签写入自动反解、读值附显示标签；CSV 导入导出与点位编辑界面同步支持。
- ✅ **IEC 104 M_IT_TB_1**：int32/uint32 累积量默认带 CP56Time2a 时标上送（TI 37，电表/流量场景；`it_with_timestamp=false` 回退 TI 15）；顺带修正 CP56Time2a 毫秒域丢失亚秒的问题。
- ✅ **Beckhoff ADS 从站**（v1.19.0）：AMS/ADS over TCP（48898）+ pyads 完整流程兼容——ReadDeviceInfo/ReadState/Read/Write/ReadWrite，符号名→句柄（0xF003）→按句柄读写（0xF005）→释放（0xF006）；bool/int16/int32/float/string 小端编码，只读符号写保护（1803）、未知符号（1810）；倍福 PLC/TwinCAT 联调零硬件。
- ✅ **S7 块上传/下载**（v1.19.0）：python-snap7 ≥3.8 全流程兼容——USERDATA Group3/Sub3 块信息查询（0x1D）、0x1E/0x1F 块上传（首片 36 字节紧凑块头，upload 剥离/full_upload 保留）、0x1A→0x1B 分片下载→0x1C 结束（块体写回 DB 数据区）；顺带修复奇数字节读（transport 0x09 octet string，消除 "trailing bytes" 报错）。
- ✅ **MQTT Sparkplug B**（v1.19.0）：EVID/别名指标、BIRTH/DEATH 序列语义，兼容主流 Broker 的 Sparkplug 订阅端。
- ✅ **Atlas Copco Open Protocol (MIDS)**（v1.19.0）：拧紧控制器仿真——comm/keepalive、last tightening 订阅推送（0060→0061→0062）、Pset/Job 列表与选择、VIN 下载、拧紧结果仿真（转矩×100 定点/角度整数度）；按官方 R2.8.0 规范 + node-open-protocol 参考实现，E2E 回归 12 例。
- ✅ **SL 651-2014 水文监测数据通信规约**（v1.19.0）：遥测站拨出 TCP——测试报链路维持、加报周期上报（BCD 要素编码）、查询实时数据、断线自动重连；CRC16/要素编码按规约实现并以三帧公开真实抓帧逐字节验证，E2E 回归 12 例。
- ✅ **DL/T 698.45 面向对象电表/终端**（v1.19.0）：68 L C A HCS APDU FCS 16 链路层按 4 组真实抓帧校准（HCS/FCS 8 个校验值全中）；GET Normal/List、SET/ACTION 写点位、+33H 扰码回显，黄金帧回归 12 例。
- ✅ **Q/GDW 376.1 用电信息采集**（v1.19.0）：终端/集中器拨出 TCP——登录 AFN=02 F1、心跳 F3、复位、参数设置 AFN=04 存储并可 AFN=0A 原样回读、控制 AFN=05 确认、F129 有功总/分费率电能抄表；8 帧公开真实抓帧逐字节校准（应答全字节命中），E2E 回归 31 例。
- ✅ **DL/T 645-1997 模式**（v1.19.0）：设备协议配置 `spec_version=1997` 切换 1997/2007 帧集——C=01H 读、2 字节数据标识（9010 电能、B611 电压、B621 电流、B630 功率、B650 功率因数、A010 最大需量）、应答 81H/错误应答 C1H；三帧公开真实抓帧逐字节校准，跨版本读互斥拒绝。
- ✅ **IEC 61850 SCL/ICD 导入**（v1.20.0）：解析 `.icd/.cid/.scd/.scl`，按 `DataTypeTemplates` 递归展开 DO/SDO/DA/BDA 为 `LD/LN.DO...DA` 点表，支持多 IED、枚举 value_map、跳过原因报告；`protoforge scl import` CLI + `POST /api/v1/templates/import-scl`，Web 模板页「导入 SCL/ICD」向导预览后一键生成模板并实例化为设备，直接对接内置 MMS 从站。
- 🗓 **协议征集（按 👍 热度排期）**：EtherNet/IP 隐式 I/O（等真实主站抓帧）。

### v1.20 「团队与企业边界」— 企业版模块首发（规划）

- 工作区/项目隔离、场景分享链接、团队角色扩展。
- **企业版闭源模块首发**（独立私有仓库 + License 授权，不继承 MIT）：SSO/LDAP、多租户、审计日志保留策略与导出合规、Helm Chart + K8s Operator、品牌界面定制。
- README 开源版/企业版对比表与实际交付物完全对齐。

### v2.0 「平台」（2027 Q2）

- **仿真农场**：一台控制端调度 N 台执行器，跨机器大规模仿真（千级设备分布式）。
- **云沙箱**：按 PR/按任务拉起 ephemeral 仿真环境的托管 API——CI 仿真即服务，SaaS 雏形。
- 企业版正式 GA + 公开定价；国际站（英文文档完善 + DNP3 + Stripe/GitHub Sponsors）。

## v2.x 展望（不定序）

- HIL 硬件在环：串口/USB 矩阵直连少量真设备做混合仿真
- 更多主站协议（OPC-DA client 增强、PROFINET controller）
- 数字孪生回放：生产数据 → 仿真场景一键生成
- 教育版：高校实验课程包 + 实验手册

## 反馈

- 功能投票：Issues 打 👍
- 企业需求加急：联系 QQ 群（群主）或 suoten@163.com
