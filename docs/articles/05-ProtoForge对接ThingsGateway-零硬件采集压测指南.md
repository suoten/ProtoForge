# ProtoForge 对接 ThingsGateway — 零硬件采集与压测指南

> 场景：项目要用 [ThingsGateway](https://gitcode.com/ThingsGateway/ThingsGateway)（.NET 跨平台边缘采集网关，
> 插件化支持 Modbus Rtu/Tcp、Siemens S7、DL/T 645-2007、OPC DA/UA 等采集插件）做数据采集，
> 但手头没有 PLC、电表、传感器——联调排期却等不起真机采购。
> 本指南教你用 ProtoForge 在一台笔记本上把「网关采集 → 变量映射 → 数据核对 → 高频压测」全流程跑通。

## 一、拓扑与角色

```
┌────────────────────────────┐          Modbus TCP (5020)          ┌──────────────────────┐
│  ProtoForge（虚拟设备工厂）   │ ◀─────────────────────────────────  │  ThingsGateway       │
│                            │          S7 (102)                   │  （采集网关，客户端）   │
│  Modbus TCP Server         │                                     │                      │
│  S7 Server                 │          OPC UA (4840)              │  ModbusMaster 插件    │
│  OPC-UA Server             │ ◀─────────────────────────────────  │  OpcUaMaster 插件    │
│  DL/T 645-2007             │                                     │  Dlt6452007 插件     │
│  （全部是标准协议服务端）      │        DL/T 645 (37120)             │  …                   │
└────────────────────────────┘                                     └──────────────────────┘
```

角色分工一句话：**ProtoForge 起标准协议服务端扮设备，ThingsGateway 作为客户端来采——
和采真实 PLC/电表唯一的区别，是不用出门。**

## 二、准备

```bash
# 1) 启动 ProtoForge
python -X utf8 -m protoforge          # http://localhost:8000，admin/admin

# 2) ThingsGateway 按其官方文档部署（Windows/Linux/Docker 均可，
#    挂载 /app/data 持久化），进入 Web 管理界面（默认账号 SuperAdmin/111111）
```

## 三、四步跑通 Modbus TCP 采集

### 步骤 1：ProtoForge 起协议服务、建设备

「协议服务」→ Modbus TCP → 启动（默认 `0.0.0.0:5020`）。
「设备管理」→ 新建设备 → 协议选 `modbus_tcp`，随便建几个点：

| 点位名 | 地址 | 类型 | 建议 |
|---|---|---|---|
| temperature | 0 | float32 | 占 2 个寄存器（4x0~4x1） |
| humidity | 2 | float32 | 与上面不重叠 |
| pump_status | 0x10 | bool | 线圈区 |

### 步骤 2：先抄地址，再配网关（零猜测）

打开设备详情的**「客户端访问地址」卡片 → 一键复制**：
每个点位的 `4x0` / `40001` 双记法（0 基/1 基）、寄存器跨度直接给出——
ThingsGateway 变量地址要填哪种记法，照抄就行，不用心算偏移。

### 步骤 3：ThingsGateway 配置采集

按 ThingsGateway 的「通道 → 设备 → 变量」层级配置：

1. **添加通道**：类型选 TCP 客户端，IP 填 ProtoForge 主机地址，端口 `5020`；
2. **添加设备**：驱动选 Modbus（TCP 模式），从站地址与 ProtoForge 设备一致；
3. **添加变量**：名称、地址（照步骤 2 复制的 1 基记法如 `40001`）、数据类型（float32 对应浮点）、
   倍率按需（ThingsGateway 侧有倍率换算，ProtoForge 出的是原始值，两边对齐即可）。

### 步骤 4：数据核对

- ThingsGateway「数据监控」应实时看到 temperature ≈ 设定点值（如 26.0）且随发生器波动；
- 在 ProtoForge 设备详情**手动写一个值**（如 pump_status 置 1），ThingsGateway 秒级采到——
  读写双向闭环确认；
- ProtoForge「调试日志」按 `modbus` 过滤，能逐帧看到 ThingsGateway 发来的读请求与应答报文。

OPC UA / S7 / DL/T 645 同理：ProtoForge 起对应协议服务 → 设备详情复制**实际 NodeId**（OPC UA，
形如 `ns=2;s=<设备ID>.<点名>`）或 DB 块地址（S7，如 `DB1.DBD0`）或表地址（DL/T 645）→
ThingsGateway 对应插件里照抄。

## 四、零硬件压测：把「能通」变成「扛得住」

### 4.1 批量造设备

不要一个个手点——「设备管理 → CSV 导入」批量灌入几十上百个设备 × 每设备几十个点位
（CSV 模板可在导出已有设备后修改，支持增量合并，不会覆盖已有配置）。

### 4.2 调高数据频率

「系统设置 → 数据生成周期（tick_interval）」改成 `0.1`（0.1 秒 = 每点每秒 10 个新值），
**保存即热更新、无需重启**——模拟高频传感器不再需要任何插件或脚本。
（范围 0.05~60 秒；单点还有独立的 `gen_interval` 可再细分。）

### 4.3 压测观测建议

| 观测面 | 看什么 |
|---|---|
| ProtoForge 侧 | 仪表盘 CPU/内存、调试日志吞吐；性能基准参考见《性能白皮书》（1000 设备 tick 1.1ms 量级） |
| ThingsGateway 侧 | 采集周期内变量刷新是否跟上、通道断线重连日志、TDengine/数据库写入延迟 |
| 协议层 | ProtoForge 调试日志确认无异常码风暴；故意停止部分设备，确认网关侧表现为协议层离线（而非读报错），符合真实设备语义 |

### 4.4 断线韧性测试（CI 可自动化）

- 停止/重启 ProtoForge 的 Modbus 协议服务 → 观察 ThingsGateway 重连与采集恢复；
- 停止单个设备 → 网关侧该设备离线、其余设备不受影响；
- 端口填 `0` 让 OS 自动分配（CI 并行跑多套 ProtoForge 实例互不抢端口）。

## 五、常见坑

| 症状 | 原因与处理 |
|---|---|
| ThingsGateway 连不上 5020 | ProtoForge 协议服务没启动，或通道 IP 填了 `127.0.0.1` 但网关跑在容器里（容器内 127.0.0.1 指容器自己；改用宿主机 IP 或 `host.docker.internal`） |
| float32 读出乱码 | 字节序：Modbus float32 占 2 个寄存器，两端字节序选项对齐（ProtoForge 调试日志可看原始寄存器值逐字节核对） |
| 变量地址错位 | 0 基/1 基记法混用——用「客户端访问地址」卡片的双记法输出对照，别手算 |
| OPC UA 浏览不到节点 | 用设备详情给的实际 NodeId 直接配（`ns=2;s=…`），不要按层级猜测浏览路径 |
| 采集太快 CPU 飙高 | tick_interval 别无限调小（0.05 已是亚秒极限档），点位的 gen_interval 与网关采集周期按需分层 |

## 六、延伸

- 「通道 → 设备 → 变量」配置一次，ThingsGateway 重启即恢复——配合 ProtoForge 的
  「备份恢复」（一键导出全库数据），整套零硬件联调环境可以打包给同事复现。
- 想把这套「仿真设备 + 网关」组合接进 CI？参考 `docs/ROADMAP.md` 的云沙箱方向与
  port=0 动态端口特性，容器里即可并行跑多实例。
