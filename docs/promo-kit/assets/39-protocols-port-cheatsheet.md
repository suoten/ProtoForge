# ProtoForge 39 协议端口速查表

> 适用：ProtoForge 当前版本（Windows / Linux / macOS / ARM）。
> 所有端口均可在「协议服务」页或配置中修改；本表"默认端口"与 README_zh-CN《协议默认端口》表一致。
> 提示：连接前先跑 `protoforge doctor` 自检端口占用与防火墙；`protoforge doctor --json` 输出可直接附在 issue 里。

## A. 管理与通用端口

| 服务 | 默认端口 | 说明 |
|---|---|---|
| Web 管理界面 | 8000 | 浏览器打开 `http://localhost:8000`（Docker/pip 安装） |
| 源码桌面模式 | 18080 | `python -m protoforge desktop`，被占用自动顺延 |
| HTTP 协议服务（RESTful 仿真） | 8080 | HTTP 协议核心 |

## B. 协议默认端口（文档化，创建协议服务即可用）

| 协议 | 需要额外安装？ | 默认端口 | 说明 |
|---|---|---|---|
| Modbus TCP | 不需要 | 5020 | 工业标准通信协议 |
| Modbus RTU | 不需要 | 串口（COM1//dev/ttyUSB0） | 串口通信协议 |
| HTTP | 不需要 | 8080 | RESTful API 仿真 |
| GB28181 | 不需要 | 5060 | 视频监控国标协议（SIP） |
| Mitsubishi MC | 不需要 | 5000 | 三菱 PLC SLMP 协议 |
| Omron FINS | 不需要 | 9600 | 欧姆龙 PLC FINS 协议 |
| Rockwell AB | 不需要 | 44818 | 罗克韦尔 EtherNet/IP |
| OPC-DA | 不需要 | 51340 | OPC 经典数据访问 |
| FANUC FOCAS | 不需要 | 8193 | FANUC CNC 数据采集 |
| MTConnect | 不需要 | 7878 | 机床数据互联标准 |
| Mettler-Toledo | 不需要 | 1701 | 称重仪表协议 |
| PROFINET IO | 不需要 | 34964 | PI 组织实时工业以太网协议 |
| EtherCAT | 不需要 | 34980 | 倍福实时工业以太网协议 |
| OPC-UA | `[opcua]` | 4840 | 统一架构协议（Server） |
| OPC-UA Client | `[opcua]` | 4840 | OPC-UA 客户端采集 |
| MQTT（含 Sparkplug B） | `[mqtt]` | 1883 | 物联网消息协议（仿真 Broker） |
| BACnet | `[bacnet]` | 47808 | 楼宇自动化协议 |
| Siemens S7 / S7Comm-Plus | `[s7]` | 102 | 西门子 PLC 协议 |
| IEC 60870-5-104 | 不需要 | 2404 | 电力远动协议（SCADA） |
| IEC 61850 | 不需要 | 102 | 变电站自动化标准（MMS） |
| CoAP | 不需要 | 5683 | 受限 IoT 应用协议（UDP） |
| DDS | 不需要 | 7400 | 数据分发服务（发布/订阅） |
| 松下 MEWTOCOL | 不需要 | 2049 | 松下 FP 系列 PLC 协议 |

## C. 其余协议（启动协议服务时在界面/配置指定端口）

以下协议在软件中**没有固定默认端口**，启动时自行指定；"行业常用值"仅供参考，连接时以你在 ProtoForge 里实际配置的端口为准：

| 协议 | 行业常用参考值* |
|---|---|
| DNP3 | 20000/TCP |
| Beckhoff ADS | 48898/TCP |
| Atlas Copco Open Protocol | 4590/TCP |
| DL/T 645（2007/1997） | 串口为主，可经串口服务器转 TCP |
| DL/T 698.45 / Q/GDW 376.1 / SL 651-2014 / CJ/T 188 | 随项目配置指定 |
| 自定义 TCP / UDP | 启动时任意指定 |

\* 行业常用值非本软件固定绑定，务必以你实际启动的端口为准。

## D. 多设备共用一个端口

- **Modbus**：同一端口挂多台从站，用 `slave_id` 区分（像一条 RS-485 总线）；
- **S7 / OPC-UA / MQTT 等**：每种协议均支持同端口多虚拟设备，按设备名/节点空间区分。

## E. 连不上？先查这四条

1. 防火墙放行对应端口（跨机联调第一大坑：5020 / 102 / 44818）；
2. 协议服务监听 `0.0.0.0`（只听 127.0.0.1 时外部连不上）；
3. 先用本机客户端连 `127.0.0.1:端口` 排除网络因素；
4. `protoforge doctor` 一键自检端口冲突 / 特权端口 / 依赖完整性。

---

ProtoForge —— 一台电脑 = 39 种工业协议设备（MIT 开源，永久免费）
- GitHub：https://github.com/suoten/ProtoForge （觉得有用点个 star ⭐）
- Gitee：https://gitee.com/suoten/ProtoForge
- 在线体验：https://protoforge.jjtt.net （免安装）
- 联调踩坑交流：QQ 群 866599071（入群答案 ProtoForge）
