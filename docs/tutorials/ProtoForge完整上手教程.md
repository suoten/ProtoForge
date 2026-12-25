# ProtoForge 完整上手指南：从安装到联调、测试与排错

> 适用版本：**ProtoForge v1.22.11**（当前仓库 HEAD `21f37d3`）  
> 本文所有菜单名、按钮名、端口、数量均按 v1.22.11 的 Web 界面与代码实测整理。  
> 适用读者：第一次接触 ProtoForge 的新用户、需要零硬件联调 SCADA / HMI / 网关 / 采集程序的工程师，以及准备把 ProtoForge 写进自动化测试流程的测试开发。  
> 配套记录：撰写过程中实测发现的产品体验问题见 [ProtoForge UX 问题清单](ProtoForge-UX问题清单.md)。

---

## 目录

1. [先认识 ProtoForge](#1-先认识-protoforge)
2. [安装与启动](#2-安装与启动)
3. [界面地图：每个菜单是干什么的](#3-界面地图每个菜单是干什么的)
4. [10 分钟跑通第一台 Modbus TCP 设备](#4-10-分钟跑通第一台-modbus-tcp-设备)
5. [设备管理：编辑测点、写值、快照、状态机与故障注入](#5-设备管理编辑测点写值快照状态机与故障注入)
6. [场景编排与场景编辑器：让设备联动起来](#6-场景编排与场景编辑器让设备联动起来)
7. [仿真测试、测试计划与合规检测](#7-仿真测试测试计划与合规检测)
8. [调试日志与排错](#8-调试日志与排错)
9. [模板、SCL 导入与设备批量管理](#9-模板scl-导入与设备批量管理)
10. [联调集成、数据转发、录制回放与 Webhook](#10-联调集成数据转发录制回放与-webhook)
11. [系统设置、用户、审计与备份恢复](#11-系统设置用户审计与备份恢复)
12. [CLI、MCP 与 AI 辅助](#12-climcp-与-ai-辅助)
13. [升级、数据目录与常见问题](#13-升级数据目录与常见问题)
14. [附录：39 种协议默认端口速查](#14-附录39-种协议默认端口速查)
15. [附录：常用 API 与资源](#15-附录常用-api-与资源)

---

## 1. 先认识 ProtoForge

### 1.1 它是什么

ProtoForge 是一个开源的工业物联网协议仿真与测试平台。它可以在电脑上模拟出电表、流量计、PLC、传感器、CNC、摄像头等设备，让你的上位机、SCADA、HMI、网关或采集代码像连接真实硬件一样连接它。

```text
你的上位机 / SCADA / HMI / 采集程序 / 网关
        │  主动来读 / 写（Client 或 Master）
        ▼
ProtoForge 仿真平台（模拟成真实设备，通常作为 Server / 从站）
        ▲
        │  浏览器配置、查看实时值、改点位、看日志
http://localhost:8000（默认管理界面）或桌面版 18080
```

记住一个关键点：

- **默认情况下，ProtoForge 是“被采集端”**：它开放端口等你的客户端来连，不会主动去读取真实 PLC。
- **主站模式是例外**：Modbus Master、S7 Master、IEC 104 Master、DNP3 Master 会主动拨出连接真实从站或远端设备。
- **浏览器里的 Web 界面就是管理后台**，由后端直接托管，不需要另外部署 Nginx 或前端服务。

### 1.2 当前版本能力速览

按 v1.22.11 实测：

| 项目 | 数量 / 说明 |
| --- | --- |
| 协议服务 | **39 个**（包含服务端协议、主站模式和客户端 / 被动模式） |
| 设备模板 | **140 个** |
| MCP 工具 | **27 个** |
| 故障注入类型 | **9 种** |
| 默认管理端口 | `8000`（`protoforge run` / `protoforge demo`）；`protoforge desktop` 默认 `18080` |
| 浏览器访问 | `http://localhost:8000`，API 文档 `/docs` |

> 注意：网上不少旧文章写“138 个模板”“HTTP REST 8080”“S7 和 IEC 61850 都用 102”。在 v1.22.11 中实际是 **140 个模板**、**HTTP RESTful 默认 18080**、**IEC 61850 默认 1020**，请以本文和当前界面为准。

### 1.3 适用场景

- 没有真实 PLC / 仪表时，先开发、调试上位机或采集程序。
- 模拟多台 Modbus、OPC UA、S7、IEC 104、DNP3、BACnet、MQTT 等设备。
- 做联动演示：流量变化自动调泵频率、液位低报警等。
- 做异常测试：断线、延迟、传感器漂移、执行器卡死等故障注入。
- 做接口自动化测试与合规预检。
- 通过 MCP 让 Claude Desktop、Cursor 等 AI 客户端操作仿真器。

---

## 2. 安装与启动

ProtoForge 支持 Docker、Windows 便携包 / 一键脚本、Python pip、桌面模式和 Windows 服务。新手优先选 Docker 或便携包。

### 2.1 方式 A：Docker（推荐，最省心）

```bash
docker run -d --name protoforge \
  -p 8000:8000 \
  -p 5020:5020 \
  -p 4840:4840 \
  -p 102:102 \
  -p 1883:1883 \
  -p 18080:18080 \
  -e PROTOFORGE_ADMIN_PASSWORD=admin \
  -v protoforge-data:/app/data \
  suoten/protoforge:latest
```

访问 `http://localhost:8000`，用 `admin / admin` 登录。

几个关键点：

- `-p 8000:8000` 只是让你能打开网页。**外部客户端要连接协议端口，必须把对应协议端口也映射出来**，例如 Modbus TCP 的 `5020`、OPC UA 的 `4840`、S7 的 `102`、MQTT 的 `1883`。
- 不知道会用到哪些协议时，可以先只映射 `8000` 和你要测试的协议端口，不必一次全映射。
- 必须挂载 `-v protoforge-data:/app/data`，否则容器重建后设备、场景、模板和审计日志都会丢。
- 想确认容器启动和端口情况：`docker logs protoforge`。

### 2.2 方式 B：Windows 便携包 / 一键启动

1. 到 Gitee Releases 下载便携 zip 包：`https://gitee.com/suoten/ProtoForge/releases`。
2. 解压到**短一些的纯英文路径**，例如 `D:\ProtoForge`。尽量避开桌面、`C:\Program Files` 和带中文或空格的路径。
3. 双击目录里的 `quickstart.bat`。脚本会依次检查 Python、虚拟环境、依赖和端口。
4. 浏览器打开 `http://localhost:8000`，默认账号 `admin`，密码 `admin`（`quickstart.bat` / `protoforge demo` 模式）。

### 2.3 方式 C：Python pip（开发者）

要求 Python 3.10+。

```bash
# 安装核心功能 + MCP 支持
pip install "protoforge-sim[mcp]"

# 演示模式：自动带示例设备，默认 admin/admin
protoforge demo

# 或正式模式：数据更干净，默认生成随机管理员密码
protoforge run
```

- `protoforge demo` 适合第一次体验，默认 `admin / admin`，并自带示例设备和场景。
- `protoforge run` 正式模式：如果没设置 `PROTOFORGE_ADMIN_PASSWORD`，首次启动会生成随机管理员密码，写在启动横幅 `Admin:` 行或 `data/.admin_password` 文件里。
- 需要固定密码时，在启动前设置环境变量，例如：

```bash
# Windows PowerShell
$env:PROTOFORGE_ADMIN_PASSWORD="admin"
protoforge run

# Linux / macOS
PROTOFORGE_ADMIN_PASSWORD=admin protoforge run
```

- 开发模式 / 需要全部协议依赖时可安装 `pip install -e ".[all]"`。核心安装已包含常用协议，OPC UA、MQTT、BACnet、S7 等依赖可按需安装 `.[opcua]`、`.[mqtt]`、`.[bacnet]`、`.[s7]`。

### 2.4 方式 D：桌面模式与 Windows 服务

```bash
# 桌面模式：启动服务 + 自动打开浏览器，默认端口 18080，被占用时自动顺延
protoforge desktop

# 安装为 Windows 服务（需要管理员权限，依赖 NSSM）
protoforge install-service --port 18080

# 卸载 Windows 服务
protoforge uninstall-service
```

桌面版默认监听 `127.0.0.1:18080`。如果要让局域网其他电脑访问，可在程序旁的 `.env` 设置 `PROTOFORGE_HOST=0.0.0.0`，或使用 `protoforge desktop --host 0.0.0.0`，同时放行防火墙端口。

### 2.5 初始化、自检与常用启动检查

```bash
# 初始化 data 目录和默认配置
protoforge init

# 环境自检：端口冲突、权限端口、依赖、数据库可写、容器环境提示
protoforge doctor

# 机器可读输出
protoforge doctor --json

# 数据库迁移
protoforge migrate

# 查看版本
protoforge version
```

启动后可以这样确认服务正常：

- 浏览器打开 `http://localhost:8000`（桌面版为 `http://localhost:18080`）。
- 访问 `http://localhost:8000/api/v1/health`，返回版本号、运行中协议数和协议总数。
- 访问 `http://localhost:8000/docs`，查看 Swagger API 文档。

### 2.6 第一次登录与密码找回

- `quickstart.bat`、Docker 命令中设置了 `PROTOFORGE_ADMIN_PASSWORD`、`protoforge demo`：按你设置的密码或 `admin` 登录。
- `protoforge run` 且未设置密码：查看启动终端里的 `Admin:` 行，或打开运行目录下的 `data/.admin_password`。
- Docker 未指定密码时：执行 `docker exec protoforge cat /app/data/.admin_password`。
- 复制密码时注意不要带上末尾换行或空格。
- 登录失败先确认自己连的是哪一个实例：源码 `8000`、桌面版 `18080`、便携包 `18080` 的数据目录互相独立，账号密码也可能不同。
- 忘记密码：在 `.env` 中设置 `PROTOFORGE_ADMIN_PASSWORD=新密码` 并重启；需要强制按环境变量重置时设置 `PROTOFORGE_RESET_ADMIN_PASSWORD=true`。

---

## 3. 界面地图：每个菜单是干什么的

登录后左侧菜单按分组排列如下（不同角色可见范围不同）：

| 分组 | 菜单 | 路由 | 作用 |
| --- | --- | --- | --- |
| 核心 | 仪表盘 | `/` | 总览模板数、协议数、设备与运行状态 |
| 核心 | 设备管理 | `/devices` | 创建设备、启停、查看实时测点、快速写值、编辑、查看详情/故障注入 |
| 核心 | 协议服务 | `/protocols` | 启动 / 停止各协议服务、看端口、改高级配置、诊断 |
| 仿真 | 场景编排 | `/scenarios` | 管理场景：创建、导入、启动、停止、快照、导出、删除 |
| 仿真 | 场景编辑器 | `/scenario-editor` | 画布式编排设备拓扑和联动规则 |
| 仿真 | 设备模板 | `/templates` | 浏览 / 搜索 / 新建 / 编辑 / 实例化设备模板，导入 SCL/ICD |
| 仿真 | 模板市场 | `/marketplace` | 按分类浏览模板，一键创建设备并启动 |
| 测试 | 仿真测试 | `/testing` | 快速测试、可视化/JSON 编辑测试用例、用例管理、测试套件、历史报告 |
| 测试 | 测试计划 | `/test-plans` | 版本化测试计划，关联测试套件，执行并查看历史 |
| 测试 | 合规检测 | `/compliance` | 选择协议（可选录制 ID）执行协议合规检测并查看报告 |
| 测试 | 调试日志 | `/logs` | 实时查看协议收发日志，筛选、导出、AI 诊断 |
| 集成 | 联调集成 | `/integration` | EdgeLite 联调、集成状态、告警联动、EdgeLite 导入、PyGBSentry 对接、SDK 示例 |
| 集成 | 数据转发 | `/forward` | 把仿真数据转发到 InfluxDB、HTTP、文件、数据库、CSV 等目标 |
| 集成 | 录制回放 | `/recorder` | 录制协议交互数据并回放 |
| 集成 | Webhook | `/webhook` | 配置事件触发的外部 Webhook |
| 系统 | 系统设置 | `/settings` | 通用设置、集成配置、协议端口、用户管理、演示数据、企业服务、关于 |
| 系统 | 审计日志 | `/audit` | 查看、搜索、清空、删除操作审计记录 |
| 系统 | 备份恢复 | `/backup` | 导出 / 恢复 JSON 备份 |
| 系统 | 服务与支持 | `/services` | 官方付费专业服务与联系方式（公开页） |

权限说明（由前端路由和 RBAC 控制）：

- `admin`：全部页面，包括系统设置、审计日志、备份恢复。
- `operator`：设备、协议、场景、测试、集成、转发、录制、Webhook 等，不能进系统设置 / 审计 / 备份。
- `user`：可做设备、协议、场景、测试等，通常不能进集成/转发等运维页。
- `viewer`：只读查看，不能进入测试、场景编辑器等操作页。

新手最开始只需要用 **协议服务 → 模板市场 → 设备管理** 这三个页面。

---

## 4. 10 分钟跑通第一台 Modbus TCP 设备

目标：让一台虚拟电表在 `5020` 端口跑起来，并用 Modbus Poll 或 Python 读到实时数据。

### 4.1 第 1 步：启动 Modbus TCP 协议服务

1. 打开左侧 **核心 → 协议服务**。
2. 找到 **Modbus TCP** 卡片，确认默认端口为 `5020`。
3. 点击卡片上的 **一键启动**。
4. 弹出确认框“确认启动协议”，点击 **启动**。
5. 等待进度弹窗依次完成：初始化协议引擎 → 分配网络端口 → 启动协议引擎 → 协议就绪。
6. 卡片状态变为运行中，说明 `5020` 端口已经在监听。

> 你也可以点页面顶部“全部启动”一次启动所有已停止协议，但当前版本会串行启动几十个协议，每个协议需要等待数秒，且进度弹窗没有取消按钮，新手不建议一上来点全部启动。只启动你马上要用的协议即可。

> 当前版本的小细节：单协议启动确认框里显示的是内部协议标识（如 `opcua`、`modbus_tcp`），不是卡片上的显示名，属于已知文案问题，不影响功能。

### 4.2 第 2 步：在模板市场一键创建设备

1. 打开左侧 **仿真 → 模板市场**。
2. 页面显示 **140 个设备模板**。在搜索框输入 `Modbus`。
3. 推荐选 **多功能电表 (Modbus)**（10 个测点），也可以选 **电磁流量计**、**温湿度传感器** 等。
4. 点击卡片上的 **一键创建设备**。
5. 在弹窗里填写设备名称，例如 `guide-meter`，点击 **创建并启动**。
6. 创建成功后会自动跳转到 **设备管理**，新设备状态会从启动中变为在线。

如果你在 **设备模板** 页面，操作类似：找到模板后点 **实例化**，填写设备名称创建。

### 4.3 第 3 步：在设备管理查看测点和连接参数

1. 打开左侧 **核心 → 设备管理**。
2. 找到刚创建的 `guide-meter`，状态应为 **在线**。
3. 点击该行操作列里的 **数据测点** 图标（眼睛样式图标，悬停提示“数据测点”）。
4. 打开测点抽屉后可以看到：
   - 顶部连接卡片：**连接地址**（例如 `127.0.0.1:5020`）、**从站号**（例如 `1`）、**复制连接信息**、**查看连接指南**。
   - 下方点位表：地址列如 `0 (40001)`，括号外是 0 起始偏移，括号内是常见的 1 起始 / 40001 表示法。
   - 实时数值会随生成器变化。
5. 记住两个连接参数：`127.0.0.1:5020` 和从站号 `1`。

![设备测点与连接卡片（旧版界面示意，按钮名称以当前 UI 为准）](../guides/images/01-4-device-points.png)

### 4.4 第 4 步：用客户端连接

#### 方式 1：Modbus Poll

1. `Connection → Connect`，选择 `Modbus TCP/IP`。
2. IP 填 `127.0.0.1`，Port 填 `5020`（如果你改过协议端口，填改后的端口）。
3. `Setup → Read/Write Definition`：
   - Slave ID 填连接卡片上的从站号 `1`。
   - Function 选 `03 Read Holding Registers`。
   - Address 填 **0 起始偏移**：看到 `0 (40001)` 就填 `0`，看到 `9 (40010)` 就填 `9`。
   - Quantity 先填 `10`。
4. 观察表格是否正常刷新、没有异常码。

#### 方式 2：Python（pymodbus）

```python
from pymodbus.client import ModbusTcpClient

client = ModbusTcpClient("127.0.0.1", port=5020)
print("Connected:", client.connect())

# pymodbus 3.x 使用 device_id；旧版本参数名可能是 slave
res = client.read_holding_registers(address=0, count=4, device_id=1)
print("Registers:", res.registers if not res.isError() else res)

client.close()
```

#### 方式 3：其他客户端

- **KEPServerEX**：新建 Channel，驱动选 `Modbus TCP/IP Ethernet`；Device 的 IP 填 `127.0.0.1`、端口填 `5020`、从站号填 `1`；Tag 地址填 `400001`（6 位）或 `40001`。
- **OPC UA（UaExpert）**：先启动 OPC-UA（默认端口 `4840`），用 `opc.tcp://127.0.0.1:4840/protoforge` 或界面“连接指南”给出的地址匿名连接。
- **MQTT 客户端**：启动 MQTT（默认 `1883`），按 MQTT 模板设备的主题发布/订阅。

### 4.5 数据不对怎么办

- 读到的数值一直是 0 或不动：检查测点生成器配置（见第 5 节），确认设备处于运行 / 在线状态。
- Float 读成类似 `-2.9e-13` 的乱数：回到 **设备管理 → 编辑设备**，把 **字节序（字序）** 从 `ABCD 大端` 切到 `CDAB 小端序（Kepware / 部分国产组态推荐）`，保存并重启设备。
- 客户端完全连不上：确认协议服务已启动、端口映射正确、防火墙放行，并查看 **调试日志** 是否收到请求。
- 发生 Modbus 异常码：核对从站号、功能码、地址偏移和数据类型。

---

## 5. 设备管理：编辑测点、写值、快照、状态机与故障注入

### 5.1 页面顶部工具栏

设备管理页顶部可以：

- 按协议筛选设备。
- 勾选设备后批量操作：**启动选中 / 停止选中 / 批量删除**，以及“更多”里的批量推送 / 验证等。
- **全部启动 / 全部停止**（图标按钮，悬停有提示）。
- **快速创建**、更多创建方式（高级创建、批量创建等）。
- **点表**：用 Excel / CSV 点表导入向导自动识别厂商地址风格。
- **CSV**：导出设备 CSV；旁边的导入图标用于导入 CSV。
- 如果设备使用的协议没有启动，页面顶部会出现黄色提示条，列出未启动的协议，并提供 **立即启动** 和 **前往启动** 按钮。

### 5.2 行内操作

每一行设备右侧提供这些操作图标：

- **数据测点**：打开测点抽屉，看连接地址、从站号、实时值、复制连接信息、查看连接指南、底部快速写入测点值。
- **快速写值**：不用打开详情，直接给某个测点写值。
- **启动 / 停止**：控制单个设备运行状态；停止会断开客户端连接。
- **编辑**：修改设备名称、协议配置、测点配置（生成器、最小值/最大值、周期、数据类型、地址、字节序等）。
- **删除**：删除设备。
- **更多**：设备详情、连接指南、链路验证、克隆、批量克隆。

### 5.3 让数据动起来：生成器配置

在设备编辑里，每个测点都有生成器设置：

- **固定值（fixed）**：数值不变，适合静态参数。
- **正弦（sine）**：按范围平滑波动，适合模拟流量、温度、压力等缓慢变化的量。
- **随机（random）**：在范围内随机波动，适合模拟仪表抖动。
- 还可以按条件、定时、手动等方式生成，或使用 **Force**（强制固定值）把测点钉在某个值，用于调试边界和告警；调试完后点 **释放**。

另外还有：

- **值快照**：记录当前全部测点值，之后可一键恢复对比。
- **复位测点**：把测点恢复默认。

### 5.4 快速写值

1. 在设备行点击 **快速写值**（闪电 / 铅笔样式图标），或先打开“数据测点”抽屉在底部“快速写入测点值”面板操作。
2. 输入要写入的值，点击 **写入**。
3. 到你的上位机或采集程序中确认下一次轮询是否读到新值。

适合验证平台告警、联动逻辑、接口写值等场景。

### 5.5 设备详情：状态机与故障注入

点击设备行 **更多 → 设备详情**，打开详情弹窗，里面包含：

#### 状态机

可以查看设备当前状态，并手动发送事件切换状态。界面中可选的触发事件包括：

- 启动、启动完成、停止、停止完成
- 故障、维护、维护完成
- 复位、编程模式、退出编程、设备失效

适合模拟真实设备在启动、运行、故障、维护之间的状态流转。

#### 故障注入

详情弹窗里可以给设备注入故障、查看活跃 / 已停用故障、移除故障或清除所有故障。当前版本共有 **9 种故障类型**：

1. 执行器卡死（Actuator Stuck）
2. 通信延迟（Comm Delay）
3. 通信间歇（Comm Intermittent）
4. 通信中断（Comm Loss）
5. 设备故障（Device Failure）
6. 传感器漂移（Sensor Drift）
7. 传感器故障（Sensor Failure）
8. 传感器噪声（Sensor Noise）
9. 传感器卡死（Sensor Stuck）

注入时可以设置目标点位、持续时间、严重程度、触发模式、故障描述等。测完记得移除或清除故障，否则后续测试会一直受影响。

> 注：故障注入的完整参数还会通过 `protoforge` 的故障 API 暴露；Web 界面入口在设备详情的“故障注入”卡片中。

---

## 6. 场景编排与场景编辑器：让设备联动起来

场景用于把多个设备组合起来，并通过联动规则让一个设备的数值变化自动修改另一个设备或本设备的值。

### 6.1 场景编排页

打开 **仿真 → 场景编排**，页面顶部有：

- **全部启动 / 全部停止**
- **导入场景**
- **创建场景**
- **一键示例场景**

表格列包括：ID、名称、设备数、规则数、状态、操作（停止 / 启动、编辑、导出、场景快照、删除）。

#### 导入内置示例场景：水厂加药联动

1. 点击 **导入场景**。
2. 弹窗提示可粘贴场景 JSON，或直接点击内置示例按钮：**水厂加药联动（泵频率×冲程 → 流量计比例投加）**。
3. 示例会自动填入 JSON 文本框，内容为“示例 — 水厂智能加药”，包含 2 台设备、5 条规则。
4. 点击 **导入**。提示导入成功后，列表会出现该场景。
5. 点击场景行的 **启动**，系统会自动创建并启动场景中的设备：
   - **原水流量计**（`raw-water-meter`）：Modbus TCP，从站号 5，流量测点按正弦在 `200 ~ 800` 范围波动。
   - **加药泵**（`dosing-pump`）：Modbus TCP，从站号 6，包含启停、频率、冲程等测点。
6. 这两台设备会出现在 **设备管理** 列表里，同时场景状态变为运行中。

> 停止场景会停止场景里的设备，但不会自动删除已创建的设备。

#### 创建空白场景与场景快照

- **创建场景**：填写场景 ID、名称、描述即可创建。
- **导出**：导出场景 JSON。
- **场景快照**：查看该场景当前快照信息。

> 当前版本导入场景时，如果 JSON 缺少 `id` / `name` 或格式错误，提示里会夹带部分英文验证信息（如 `missing required fields (id, name)`），按提示补全即可；该文案问题已记录在 UX 问题清单中。

### 6.2 场景编辑器

打开左侧 **仿真 → 场景编辑器**，在顶部下拉选择场景。以“示例 — 水厂智能加药”为例，你会看到：

- 画布上的两个设备节点：**原水流量计**、**加药泵**，显示协议和测点数。
- 设备节点上的 **＋添加规则** 按钮。
- 设备之间的联动连线。
- 下方 **规则列表 (N)**：显示规则名称、联动路径、操作（编辑 / 删除）。
- 顶部按钮：**保存布局**、**添加设备**、**启动**、**停止**。

#### 编辑一条已有规则

点击规则列表里的 **编辑**，打开“配置联动规则”弹窗。实测包括：

- **规则名称**
- **规则类型**：定时触发、条件触发等
- **源测点**：从下拉框选择（例如 `chem_accum (40044)`）
- **条件**：比如 `大于 (>)`，可点 **＋加条件** 增加条件，并选择全部满足 / 任一满足
- **目标测点**
- **动作类型**：比如固定赋值、递增、表达式等
- **冷却（秒）**
- 底部 **删除 / 取消 / 确认**
- 列表里也支持 **删除** 规则，不再需要去画布上误点连线。

#### 自己新增规则

1. 在设备卡片上点 **＋添加规则**（同一设备内部联动），或在画布上从源设备连接桩拖线到目标设备（跨设备联动）。
2. 选择源测点、条件、目标测点和动作。
3. 表达式动作可以直接写公式，例如 `value * 0.06`，也可以引用其他测点或时间函数。
4. 保存规则后，点击场景编辑器顶部的 **启动** 让场景运行。

以水厂示例为例，5 条规则分别完成：

- 比例投加：泵频率 = 流量 × 0.06（表达式）
- 流量达标 → 启泵
- 流量过低 → 停泵并归零频率
- 药剂罐低液位 → 报警
- 药剂累计投加量：每 60 秒 +1.2kg

---

## 7. 仿真测试、测试计划与合规检测

### 7.1 仿真测试页

打开 **测试 → 仿真测试**。页面分为两块：

#### 快速测试

顶部“快速测试”卡片右侧有 **一键测试全部** 按钮，下方根据当前设备和场景自动生成测试建议，例如：

- 重要：测试设备 `guide-meter`，验证其读写测点 → 右侧 **立即测试**
- 重要：测试场景 `示例 — 水厂智能加药` → **立即测试**
- 可选：测试 N 个运行中的协议，验证连通性 → **立即测试**

点击测试后会弹出确认框（提示可能写入测试数据），确认后执行。结果卡片会显示：

- 通过率、耗时、总数 / 通过 / 失败 / 错误
- **HTML报告** 按钮
- 每个测试用例的折叠详情和状态标签

> **重要提醒（v1.22.11 实测）**：当前“一键测试全部”的报告里，协议测试用例会覆盖全部 39 个协议，而不仅仅是运行中的协议；未启动的协议也会以“检查 /health”的方式显示通过。因此报告里的绿色协议测试结果不能直接当作“协议端口已连通”的证明，端口是否在监听应以 **协议服务** 页状态和真实客户端连接为准。该问题已记录在 UX 问题清单中。

#### 可视化编辑 / JSON 编辑

页面下半部分提供测试用例编辑器：

- 标签页：**可视化编辑 / JSON编辑**
- 输入 **测试名称**（自动生成类似 `tc-xxxx` 的 ID）
- **+ 添加步骤**，为步骤配置操作和断言
- 底部按钮：**执行测试**、**保存为用例**、**导出JSON**
- 右侧还有：**用例管理 / 测试套件 / 历史报告**
  - 用例管理：加载、编辑、删除已保存的测试用例
  - 测试套件：把多个用例组合成套件
  - 历史报告：查看历史测试报告

### 7.2 测试计划

左侧 **测试 → 测试计划**，副标题为“版本化、可追溯的自动化测试计划管理”。

1. 首次进入显示空状态“暂无测试计划”，点击 **创建测试计划**。
2. 创建弹窗需要填写：
   - **计划名称**（如：Modbus 回归测试）
   - **版本号**（默认 `1.0.0`）
   - **描述**
   - **选择测试套件**
   - **状态**：草稿 / 激活 / 已归档
3. 创建后，计划卡片/列表行提供 **执行 / 执行历史 / 克隆 / 编辑 / 删除**。
4. 执行结果弹窗会显示状态、总数、通过、失败、耗时，并支持下载报告（如 JUnit 等，按界面提供为准）。

CLI 也可以运行测试计划（适合 CI）：

```bash
# 查看帮助
protoforge test run --help

# 执行指定测试计划并输出 JUnit 报告
protoforge test run --plan <PLAN_ID> --server http://127.0.0.1:8000 --token <JWT> --format junit -o report.xml
```

> 当前 CLI 参数是 `--plan`（不是旧文档里的 `--plan-id`）。

### 7.3 合规检测

左侧 **测试 → 合规检测**，副标题“检测协议通信是否符合规范标准”。

1. 在“执行检测”区域选择 **选择协议**。
2. 可选填写 **录制ID**（留空则检测最近通信报文）。
3. 点击 **开始检测**。
4. 在 **历史报告** 中查看报告列表和详情。

适合做 Modbus、IEC 104、DNP3 等协议的一致性预检；如果需要正式第三方检测或定制预测试服务，可看“服务与支持”页面的官方说明。

---

## 8. 调试日志与排错

### 8.1 调试日志页

左侧 **测试 → 调试日志** 实时显示协议通信全链路日志：

- 顶部状态：实时连接状态。
- 筛选器：**按协议筛选**、**按方向筛选**、**搜索日志内容...**
- 按钮：**暂停 / 清空 / 导出 / 🩺 AI 诊断**
- 日志行通常包含时间、设备 / 协议、消息类型、收发方向和摘要内容。

排错时先看这里：

| 现象 | 判断方向 |
| --- | --- |
| 日志里完全没有客户端请求 | 客户端 IP / 端口 / 防火墙 / 协议服务没启动 |
| 收到请求但返回异常码 | 从站号、功能码、地址偏移、数据类型或字节序 |
| 日志有数据但上位机不显示 | 上位机采集周期、死区过滤、地址映射 |
| 刚启动协议就报端口占用 | `protoforge doctor` 或协议高级配置改端口 |

### 8.2 协议服务的高级配置与诊断

在 **协议服务** 页面：

- 每张协议卡片有 **一键启动 / 高级配置 / 诊断 / 详情**。
- **高级配置**：可修改监听地址、端口、串口参数、协议专属参数等；留空使用默认值。
- **诊断**：执行连接诊断并显示检查项结果，还支持填写外部主机和端口做 Outbound 连通性测试。
- 启动/停止前会有确认提示；进度弹窗显示步骤。

### 8.3 常见问题速查

| 问题 | 原因与处理 |
| --- | --- |
| 网页能打开，但客户端连不上 | 协议服务没启动；Docker 没映射协议端口；防火墙；连错 IP / 端口 |
| 启动协议失败，提示端口被占用 | 换端口（高级配置或系统设置→协议端口）或停掉占用程序；先跑 `protoforge doctor` |
| 提示权限不足 / 需要 root | Linux/Docker 绑定 `<1024` 端口（如 S7 的 `102`）需要 root 或 `CAP_NET_BIND_SERVICE`；Docker 加 `--cap-add NET_BIND_SERVICE`，或改高端口并同步改客户端 |
| S7 和 S7Comm-Plus 能同时开吗 | 正常用各自默认端口可以：S7 `102`，S7Comm-Plus `10202`。不要手动把 S7Comm-Plus 改成 `102` |
| IEC 61850 用什么端口 | v1.22.10 起默认 `1020`，避开 S7 的 `102` |
| HTTP RESTful 端口是多少 | 默认 `18080`，不是旧文档里的 `8080`；`8080` 是 EdgeLite API 等常用保留，易冲突 |
| Modbus 为什么不是 502 | 默认 `5020`，避免 502 需要管理员 / root 权限；客户端填 `5020` 即可 |
| 读到的浮点数不对 | 切换字节序 `ABCD` / `CDAB`，并确认数据类型和寄存器占用 |
| 改了测点值后上位机没变化 | 检查生成器是否覆盖了写入值、是否有 Force / 快速写值冲突，以及上位机轮询周期和死区 |
| 场景启动后设备管理里多出设备 | 正常现象：启动场景会创建并启动场景内设备；停止场景只停设备不删除 |
| 批量启动很慢或想中途停止 | 当前批量启动串行等待每个协议，弹窗不可取消；建议按需单个启动 |
| 忘记管理员密码 | 看 `data/.admin_password` / 启动横幅 / Docker 日志，或设置 `PROTOFORGE_ADMIN_PASSWORD` 重启 |
| 局域网访问不了 | 设置 `PROTOFORGE_HOST=0.0.0.0`，放行防火墙，使用本机局域网 IP |

---

## 9. 模板、SCL 导入与设备批量管理

### 9.1 设备模板页与模板市场

- **设备模板（`/templates`）**：适合查找、筛选、实例化、创建、编辑、删除模板。顶部显示当前 **140 个模板**，可按协议、标签筛选和搜索；支持 **导入 SCL/ICD**、**创建模板**。每个模板卡片提供 **实例化 / 编辑 / 删除**。
- **模板市场（`/marketplace`）**：按分类（全部、PLC、传感器、数控机床、IoT设备、摄像头、楼宇）浏览，输入名称后点 **一键创建设备**，在弹窗里填写设备名称并点 **创建并启动**。

> 当前版本模板市场右上角“提交模板”入口的按钮和弹窗标题显示为原始键名 `marketplace.contribute` 等，这是未翻译的界面缺陷；不影响浏览和一键创建设备。已记录在 UX 问题清单。

### 9.2 设备批量管理与点表导入

在 **设备管理** 页：

- **点表**按钮：打开点表导入向导，支持 Excel / CSV，自动识别厂商地址风格。
- **CSV** 导出按钮 + 导入图标：批量导出 / 导入设备配置。
- 勾选多行后可 **启动选中 / 停止选中 / 批量删除**，以及批量推送 / 验证等更多操作。
- 设备行 **更多** 里还有 **克隆 / 批量克隆**。

### 9.3 通过 Web 导入 IEC 61850 SCL / ICD

1. 打开 **设备模板** 页，点击 **导入 SCL/ICD**。
2. 在“IEC 61850 SCL/ICD 导入”弹窗中选择 `.icd` / `.cid` / `.scd` / `.scl` 文件，或把 XML 粘贴到文本框。
3. 点击 **解析预览**。
4. 从 **选择 IED** 下拉框选择要导入的 IED，查看：
   - 厂商、型号
   - 生成点数、跳过节点数
   - 逻辑设备、逻辑节点数
   - 跳过原因
   - 点表预览
5. 点击弹窗底部 **导入为模板（N 点）**。
6. 导入成功后自动弹出实例化窗口，填写设备 ID / 名称创建 IEC 61850 设备并启动。

### 9.4 通过 CLI 导入 SCL

```bash
# 列出文件中的 IED 及点数 / 跳过数
protoforge scl import feeder.icd --list

# 导入全部 IED 为模板 JSON（默认输出到 scl-templates/ 或 stdout，视参数而定）
protoforge scl import feeder.icd -o scl-templates/

# 只导入指定 IED
protoforge scl import feeder.icd --ied PFA_1 -o pfa1.json

# 批量扫描目录并生成转换报告
protoforge scl import --batch-dir ./scl-files -o ./out-templates --report report.json
```

---

## 10. 联调集成、数据转发、录制回放与 Webhook

### 10.1 联调集成（EdgeLite 等）

左侧 **集成 → 联调集成** 包含 6 个标签页：

- **EdgeLite 联调**：填写 EdgeLite 地址、用户名、密码，测试连接；对设备执行推送注册、启动采集、读测点、验证链路等。
- **集成状态**
- **告警联动**
- **EdgeLite 导入**
- **PyGBSentry 对接**
- **SDK 示例**

推荐流程：

1. 先在 **系统设置 → 集成配置** 中配置 EdgeLite 地址、用户名和密码，点击测试连接。
2. 回到 **联调集成 → EdgeLite 联调**，测试连接。
3. 对目标设备依次执行 **推送注册 / 启动采集 / 读测点 / 验证链路**；页面会显示 ProtoForge 与 EdgeLite 的数据对比。
4. 如果设备没配置 EdgeLite 地址，页面会提示原因；系统设置里配置好网关地址后再试。

### 10.2 数据转发

左侧 **集成 → 数据转发**，用于把仿真数据推送到外部目标：

1. 点击 **添加目标**，在“添加转发目标”弹窗里选择目标类型（InfluxDB、HTTP、文件、数据库、CSV 等，按界面实际选项）。
2. 填写目标配置（主机地址、端口、URL、请求头 JSON、文件路径、文件格式等）。
3. 添加后点击 **启动转发**，确认启动。
4. 页面顶部显示统计：**已发送 / 已丢弃 / 错误数**，以及转发服务状态和速率。
5. 需要停止时点击停止并确认“确定停止”。

### 10.3 录制回放

左侧 **集成 → 录制回放**：

1. 点击 **开始录制**，填写录制名称、说明，可选协议、设备、时间范围等。
2. 录制过程中可查看统计：录制列表、总事件、数据量、平均事件数、已录制事件数。
3. 在录制列表中可 **停止录制**、查看详情、**回放**（回放前会提示可能影响设备状态）。
4. 历史录制保留在列表中，可再次回放。

### 10.4 Webhook

左侧 **集成 → Webhook**：

1. 点击 **添加 Webhook**，填写名称、URL、触发事件、HTTP 方法、请求头等。
2. 列表显示名称 / URL / 触发事件 / HTTP方法 / 状态 / 操作。
3. 支持 **编辑 / 测试 / 删除 / 刷新**。

---

## 11. 系统设置、用户、审计与备份恢复

### 11.1 系统设置

仅管理员可访问 **系统 → 系统设置**，包含页签：

- **通用设置**：服务端口、日志级别、数据生成周期、CORS 来源、演示模式等，修改后点击 **保存设置**。
- **集成配置**：InfluxDB、EdgeLite、ProtoForge 对外地址等。
- **协议端口**：各协议默认端口配置，保存后注意同步修改客户端连接端口。
- **用户管理**：添加用户、修改密码、修改角色、锁定 / 解锁用户、删除用户。
- **演示数据**：一键创建演示数据和场景（操作不可撤销，需确认）。
- **企业服务**：官方付费支持服务介绍及联系方式。
- **关于**：版本号、项目主页、检查更新、升级命令等。

角色说明：`admin` 管理员、`operator` 操作员、`user` 普通用户、`viewer` 只读。

### 11.2 审计日志

左侧 **系统 → 审计日志**：

- 顶部统计：总记录数、今日操作、活跃用户、最近操作。
- 表格列：时间、用户名、操作类型、资源类型、资源 ID、详情、操作。
- 按钮：**刷新 / 清空日志 / 搜索**，行内可删除。
- 登录、协议启停、场景导入 / 启动、创建设备等操作都会留下记录。

### 11.3 备份与恢复

左侧 **系统 → 备份恢复**：

- **创建备份 → 导出备份**：把当前设备、场景、模板和审计日志导出为 JSON 备份文件。
- **恢复备份 → 选择备份文件恢复**：从 JSON 文件恢复数据。注意：**恢复会覆盖现有数据**，操作前先导出当前备份。

此外，也可以直接备份数据库文件（Docker 的 `/app/data/protoforge.db` 或本地 `data/protoforge.db`），但建议优先使用界面导出，避免漏掉 WAL 文件。

---

## 12. CLI、MCP 与 AI 辅助

### 12.1 常用 CLI 命令

```text
protoforge run                  启动服务（--host / --port / --reload / --log-level / --daemon）
protoforge demo                演示模式（自动创建示例设备和场景，默认 admin/admin）
protoforge desktop             桌面模式：启动 + 自动打开浏览器 + 托盘（--port / --no-tray）
protoforge doctor              环境自检（--json 可机器读取）
protoforge init                初始化数据目录和默认配置
protoforge migrate             数据库迁移
protoforge stop                停止后台服务
protoforge version             查看版本
protoforge test run            执行测试计划（--plan / --server / --token / --format / -o）
protoforge scl import          IEC 61850 SCL/ICD 导入模板
protoforge mbmap               .mbmap.json 寄存器映射转换
protoforge benchmark           性能基准测试
protoforge audit               自动化审计检查
protoforge env / baseline      环境即代码 / 数据基线
protoforge mcp                 MCP Server
protoforge ai                  AI 辅助：check / extract-points / create-device / diagnose
protoforge install-service     安装 Windows 服务（管理员）
protoforge uninstall-service   卸载 Windows 服务（管理员）
```

### 12.2 MCP：让 AI 客户端操作仿真器

ProtoForge 内置 MCP Server，共 **27 个工具**，覆盖系统信息、协议管理、模板搜索、SCL 导入、设备与测点读写、场景、日志、测试、连接指南和 AI 能力。

安装与启动：

```bash
pip install "protoforge-sim[mcp]"
protoforge run        # 先启动仿真器（默认 http://localhost:8000）
protoforge mcp        # 启动 MCP stdio 服务
```

Claude Desktop / Cursor 配置示例：

```json
{
  "mcpServers": {
    "protoforge": {
      "command": "protoforge",
      "args": ["mcp", "--server", "http://localhost:8000"],
      "env": {
        "PROTOFORGE_MCP_USERNAME": "admin",
        "PROTOFORGE_MCP_PASSWORD": "admin"
      }
    }
  }
}
```

- 也支持直接用环境变量 `PROTOFORGE_MCP_URL` 指定服务地址。
- Windows 下如果命令不在 PATH，`command` 要写 `protoforge.exe` 的完整路径。
- 远程访问可用 HTTP 传输：

```bash
protoforge mcp --transport streamable-http --host 0.0.0.0 --port 8808
# 客户端连接 http://<服务器IP>:8808/mcp
```

- MCP 工具的 27 个工具分组：System（1）、Protocols（3）、Templates（2）、SCL import（3）、Devices（6）、Points（2）、Scenarios（3）、Debug（1）、Testing（2）、Onboarding（1）、AI（3）。
- 典型提示词：“找一个西门子 PLC 模板，创建设备 Test PLC，并告诉我 S7 客户端应该连接哪里”。AI 会自动串联 `search_templates → create_device → connection_guide`。

### 12.3 AI 辅助（本地 Ollama / OpenAI 兼容服务）

AI 功能默认使用本地 Ollama，也可以改环境变量接 OpenAI 兼容服务（vLLM / LM Studio / DeepSeek 等）。

```bash
# 检查 LLM 是否连接
protoforge ai check

# 从说明书 / 协议文档提取点位 JSON
protoforge ai extract-points datasheet.txt --protocol modbus_tcp -o points.json

# 从文本直接创建并启动设备
protoforge ai create-device datasheet.txt --protocol modbus_tcp --name my-meter

# 分析调试日志
protoforge ai diagnose --protocol modbus_tcp --count 200 --question "为什么 HMI 通讯超时"
```

Web 界面中，**调试日志** 页提供 **🩺 AI 诊断** 按钮，把日志交给后端分析并返回结构化诊断结果。

---

## 13. 升级、数据目录与常见问题

### 13.1 数据目录

默认运行目录下：

```text
data/
  protoforge.db        主数据库
  .admin_password      当前管理员密码（未通过环境变量固定时）
.env                   可选：环境变量配置，如 PROTOFORGE_ADMIN_PASSWORD / PROTOFORGE_HTTP_PORT 等
```

Docker 中数据在容器 `/app/data`，挂载卷后持久化。

### 13.2 升级方式

**Docker：**

```bash
docker pull suoten/protoforge:latest
docker stop protoforge && docker rm protoforge
# 重新执行原来的 docker run 命令，保持相同的 -v 和 -p
```

**Windows 便携包：**

1. 先备份旧目录的 `data/` 文件夹。
2. 解压新版到新目录运行；确认无误后再替换旧目录。

**pip：**

```bash
pip install -U "protoforge-sim[mcp]"
# 重启服务
```

升级前建议先在界面导出备份，升级后检查 `protoforge doctor` 和 `/api/v1/health`。

### 13.3 不能做什么 / 常见误区

- ProtoForge 不是“把所有真实 PLC 都连上来”的采集网关，默认只提供仿真从站；想主动采集真实设备请用主站模式或外部网关。
- 默认演示数据 / 演示模式会带示例设备和场景，正式使用前可关闭演示模式或清理不需要的数据。
- 不要同时在同一端口启动两个实例；源码模式 `8000` 和桌面版 `18080` 数据目录彼此独立。
- 重启协议服务会断开该协议下所有客户端连接，生产联调时注意时机。

### 13.4 更多参考资料

- 仓库主页：`https://github.com/suoten/ProtoForge`
- Gitee 镜像：`https://gitee.com/suoten/ProtoForge`
- 在线文档 / API：启动后访问 `http://localhost:8000/docs`
- 服务与支持页：左侧 **系统 → 服务与支持**（公开页 `/services`），QQ 群 `866599071`，邮箱 `suoten@163.com`
- 问题反馈：GitHub Issues 或 Gitee Issues

---

## 14. 附录：39 种协议默认端口速查

按 v1.22.11 `/api/v1/protocols` 与界面实测：

| 协议标识 | 显示名称 | 默认端口 / 说明 |
| --- | --- | --- |
| `modbus_tcp` | Modbus TCP | `5020` |
| `modbus_rtu` | Modbus RTU | Windows `COM1` / Linux `/dev/ttyUSB0` |
| `opcua` | OPC-UA | `4840` |
| `opcua_client` | OPC-UA 客户端 | `0`（客户端 / 拨出模式） |
| `s7` | Siemens S7 | `102`（Linux/Docker 特权端口） |
| `fins` | Omron FINS | `9600` |
| `mc` | Mitsubishi MC | `5000` |
| `mqtt` | MQTT | `1883` |
| `http` | HTTP RESTful | `18080` |
| `gb28181` | GB/T 28181 视频监控 | `5060` |
| `bacnet` | BACnet/IP | `47808` |
| `ab` | EtherNet/IP (CIP) | `44818` |
| `fanuc` | FANUC FOCAS2 | `8193` |
| `opcda` | OPC DA | `51340` |
| `toledo` | Mettler-Toledo | `1701` |
| `mtconnect` | MTConnect | `7878` |
| `ethercat` | EtherCAT | `34980` |
| `profinet` | PROFINET IO | `34964` |
| `iec104` | IEC 60870-5-104 | `2404` |
| `iec61850` | IEC 61850 | `1020` |
| `coap` | CoAP | `5683` |
| `dds` | DDS | `7400` |
| `dlt645` | DLT/T 645 电表 | `37120` |
| `cjt188` | CJ/T 188 仪表 | `37121` |
| `mewtocol` | Panasonic MEWTOCOL | `2049` |
| `custom_tcp` | 自定义TCP | `38000` |
| `custom_udp` | 自定义UDP | `38001` |
| `s7plus` | S7Comm-Plus | `10202` |
| `dnp3` | DNP3 | `20000` |
| `dnp3_master` | DNP3 Master | `0`（主站，默认目标端口 `20000`） |
| `ads` | Beckhoff ADS | `48898` |
| `sparkplug` | Sparkplug B | `0`（EoN 拨出型，无监听端口） |
| `atlas_open` | Atlas Copco Open Protocol | `4545` |
| `sl651` | SL 651-2014 Hydrology | `0`（被动 / 无默认监听） |
| `dlt698` | DL/T 698.45 | `8899` |
| `gdw1376` | Q/GDW 376.1 | `0`（被动 / 无默认监听） |
| `modbus_master` | Modbus Master (TCP/RTU) | `0`（主站，默认目标端口 `502`） |
| `s7_master` | S7 Master (Client) | `0`（主站，默认目标端口 `102`） |
| `iec104_master` | IEC 104 Master | `0`（主站，默认目标端口 `2404`） |

补充说明：

- 协议列表接口中的 `default_port` 是界面显示的默认值；`effective_port` 在协议未启动时可能因为底层 schema 默认值显示为旧值（如 `http` 显示 `8080`、`s7plus` 显示 `102`），但正常通过界面启动时实际使用的是 `18080` 和 `10202`。外部脚本若直接调用 API，建议启动前显式传入端口，或在启动后读取 `running_config.port` 确认。
- 不确定某个端口是否冲突时，先运行 `protoforge doctor`，或在协议卡片点 **诊断**。

---

## 15. 附录：常用 API 与资源

### 15.1 登录与健康检查

```bash
# 健康检查（无需登录）
curl http://127.0.0.1:8000/api/v1/health

# 登录获取 JWT
curl -X POST http://127.0.0.1:8000/api/v1/auth/login \
  -H "Content-Type: application/json" \
  -d '{"username":"admin","password":"admin"}'
```

返回的 `access_token` 放到后续请求头：`Authorization: Bearer <access_token>`。

### 15.2 常用接口

| 方法 | 路径 | 用途 |
| --- | --- | --- |
| GET | `/api/v1/health` | 版本、协议运行数、设备数等健康信息 |
| GET | `/api/v1/protocols` | 协议列表、状态、默认端口、运行配置 |
| POST | `/api/v1/protocols/{name}/start` | 启动单个协议（可带 JSON 配置；不带 body 使用默认配置） |
| POST | `/api/v1/protocols/{name}/stop` | 停止协议 |
| GET | `/api/v1/templates` | 模板列表（当前 140 个） |
| POST | `/api/v1/devices` | 创建设备 |
| GET | `/api/v1/devices` | 设备列表 |
| GET | `/api/v1/devices/{id}/points` | 设备测点与实时值 |
| POST | `/api/v1/devices/{id}/points/{point}/write` | 写入测点（以实际 API 文档为准） |
| GET | `/api/v1/scenarios` | 场景列表 |
| POST | `/api/v1/scenarios/{id}/start` | 启动场景 |
| POST | `/api/v1/tests/quick-test?scope=all` | 快速测试 |
| GET | `/api/v1/tests/suggestions` | 测试建议 |
| GET | `/docs` | Swagger UI |

> 具体写测点、Webhook、转发、录制等接口字段以 `http://localhost:8000/docs` 和 OpenAPI 定义为准；不同版本可能有扩展。

### 15.3 本文版本与校验说明

- 版本：`1.22.11`
- 实测环境：Windows + Python 源码运行 `python -m protoforge run --host 127.0.0.1 --port 8124`
- 实测页面：`/protocols`、`/marketplace`、`/templates`、`/devices`、`/scenarios`、`/scenario-editor`、`/testing`、`/test-plans`、`/compliance`、`/logs`、`/integration`、`/forward`、`/recorder`、`/webhook`、`/settings`、`/audit`、`/backup`、`/services`
- 实测数据：39 个协议、140 个模板、MCP 27 个工具、9 种故障类型
- 教程中未沿用旧教程的“138+ 模板”“HTTP REST 8080”“测试全部”等过期表述

如果你在阅读中发现界面与本文不一致，通常是版本更新导致；欢迎在 GitHub / Gitee 提 Issue 指出章节和界面文案。
