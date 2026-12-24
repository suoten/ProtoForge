# ProtoForge 装完怎么用？零基础 10 分钟上手指南

这份手册假设你**从没用过 ProtoForge，甚至不熟工业协议**。顺着步骤一步步点，10 分钟内就能让你的客户端（Modbus Poll / Kepware / UaExpert / 自己的代码）读到第一个实时数据。

> **先花 30 秒搞懂它在链路里的位置**：
>
> ```text
> [你的上位机 / SCADA / Kepware / Modbus Poll / 采集代码]   ← 主动来读（Client / 主站）
>               ▲
>      [ ProtoForge 仿真平台 ]   ← 假装成真实电表/流量计/PLC（Server / 从站）
>               ▲
>         http://localhost:8000  ← 你用浏览器配置和看实时值
> ```
>
> **记住一句话就够了**：ProtoForge 是**假装成真实硬件的"被采集端"**，它开好端口等你的软件来连，**不会自己去采真实 PLC**。

---

## 第 1 步：选择 1 种方式启动（3 选 1）

### 方式 A：Docker（最稳，不污染电脑环境）

> **新手最容易踩的大坑**：只写 `-p 8000:8000` 只能打开网页，外部软件**连不上协议端口**！直接复制下面带端口映射的命令：

```bash
docker run -d --name protoforge \
  -p 8000:8000 \
  -p 5020:5020 \
  -p 4840:4840 \
  -p 102:102 \
  -e PROTOFORGE_ADMIN_PASSWORD=admin \
  -v protoforge-data:/app/data \
  suoten/protoforge:latest
```

*(ProtoForge 的 Modbus TCP 默认监听 **5020**——行业标准端口 502 需要管理员权限，ProtoForge 默认 5020 免 root，协议本身无区别。OPC UA 默认 `4840`，Siemens S7 默认 `102`。)*

### 方式 B：Windows 便携包 / 一键启动（没装 Docker 的电脑）

1. 去 Gitee Releases（国内下载快）：`https://gitee.com/suoten/ProtoForge/releases` 下载最新便携 zip 包；
2. **解压到普通英文路径**，比如 `D:\ProtoForge`（**千万别放桌面、C 盘 Program Files 或中文空格路径**）；
3. 双击同目录 **`quickstart.bat`**（按顺序检查 Python → 虚拟环境 → 依赖 → 端口，报错是中文，详细日志在 `%TEMP%\protoforge_quickstart.log`）。

### 方式 C：Python pip（适合开发人员）

```bash
# 要求 Python 3.10+（Windows 安装时务必勾选 Add Python to PATH）
pip install "protoforge-sim[mcp]"
protoforge demo
```

### 怎么确认启动成功？

浏览器访问 **`http://localhost:8000`**，能看到仪表盘就说明成功。

- **账号密码**：`quickstart.bat`、`protoforge demo`、或上面带 `-e PROTOFORGE_ADMIN_PASSWORD=admin` 的 Docker → **`admin / admin`**；
- 其他方式（裸 `protoforge run` / 未设密码变量）→ 首次启动**随机生成密码**，写在 `data/.admin_password` 文件里（或看启动终端 banner）。

![登录后的首页：左侧为核心菜单](images/01-1-home.png)

---

## 第 2 步：30 秒看懂左侧菜单（新手先只管标 ★ 的 3 个）

| 菜单 | 作用（人话） | 新手要不要用 |
| :--- | :--- | :--- |
| **★ 协议服务** | 开关 Modbus / S7 / OPC UA / MQTT 等协议的监听端口 | **必点第 1 步** |
| **★ 模板市场** | 138+ 现成电表、流量计、温湿度、PLC 模板，一键建设备 | **必点第 2 步** |
| **★ 设备管理** | 看设备、实时点位数值、地址、改字节序、连接指南 | **必点第 3 步** |
| **场景编排 / 场景编辑器** | 多台设备联动（流量变 → 泵频率跟着变），画布拖线配规则 | 跑通后进阶 |
| **调试日志** | WebSocket 实时报文追踪，看客户端到底发了什么 | **连不上必看** |
| **仿真测试** | 一键自检设备/规则配置是否正常 | 配完先自检 |
| **测试计划 / 合规检测** | 自动化测试断言与报告（CI 集成） | 进阶 |
| **数据转发 / 录制回放** | 推送真实平台（InfluxDB/Webhook）、录制协议流量回放 | 进阶 |
| **备份恢复 / 系统设置** | 数据备份、改密码、升级 | 按需 |

---

## 第 3 步：先启动「协议服务」（新手 80% 漏掉这步）

**不启动协议服务，端口就没有监听，外部软件一定连不上！**

1. 点击左侧菜单 **「协议服务」**；
2. 点击页面右上角的 **「全部启动」**（或只启动你要测的协议，用卡片上的「一键启动」）；
3. 确认状态不再是「已停止」，记下卡片显示的 **端口号**（Modbus TCP 默认 `5020`，OPC UA 默认 `4840`，Siemens S7 默认 `102`）。

![协议服务：全部启动按钮与协议端口](images/01-2-protocols.png)

---

## 第 4 步：去「模板市场」一键创建第一台虚拟设备

新手**不要**一上来手动建点位、填寄存器地址，直接用现成模板：

1. 点击左侧菜单 **「模板市场」**（138+ 种电表、流量计、传感器、PLC 模板）；
2. 新手练手推荐选 **电磁流量计** 或 **多功能电表**（都是 Modbus TCP）；
3. 点卡片上的 **「一键创建设备」**，弹窗里只需要填设备名称（如 `测试流量计-1`），点 **「创建并启动」**。

![模板市场：一键创建设备弹窗](images/01-3-marketplace-create.png)

*(系统自动配好寄存器地址、数据类型、单位和波动规则，不用自己查手册。)*

---

## 第 5 步：在「设备管理」确认数据 + 记下连接参数

1. 点击左侧菜单 **「设备管理」**；
2. 找到刚建的 `测试流量计-1`（状态**在线**），点行末 **「数据测点」** 图标按钮；
3. 弹窗顶部的**连接卡片**直接给出了 **连接地址**（`127.0.0.1:5020`）和 **从站号**，可一键复制；表格里能看到**寄存器地址**（如 `0 (40001)`）、**数据类型**、**实时数值**（每秒跳动）；
4. 也可以点 **「连接指南」**，里面有按你客户端（Modbus Poll/Kepware/pymodbus/Node-RED）写好的示例代码。

![设备数据测点：地址、类型、实时值](images/01-4-device-points.png)

---

## 第 6 步：用你的客户端读到第一个数（4 种工具任选）

### 工具 1：Modbus Poll（最常用调试工具）

1. `Connection → Connect`，选 **`Modbus TCP/IP`**，IP 填 `127.0.0.1`，Port 填实际端口（默认 `5020`），OK；
2. `Setup → Read/Write Definition`：
   - **Slave ID**：填连接卡片上的从站号；
   - **Function**：`03 Read Holding Registers`；
   - **Address**：填 **0 起始偏移**——ProtoForge 显示 `0 (40001)` → 填 **`0`**；显示 `9 (40010)` → 填 **`9`**；
   - **Quantity**：先填 `10`；
3. 表格正常刷新且无红字报错，**全链路跑通！**

### 工具 2：KEPServerEX（Kepware）

1. 新建 Channel，驱动选 `Modbus TCP/IP Ethernet`；
2. 新建 Device，IP 填 `127.0.0.1`，端口填实际端口，ID 格式 `<127.0.0.1>.1`（`1` 为从站号）；
3. 新建 Tag，地址填 `400001`（6 位格式）或 `40001`，数据类型与点位一致（如 `Float`）；
4. **超级关键**：Float 读成 `-2.93555E-013` 乱数 → 回 ProtoForge **「设备管理」→ 编辑设备 → `Register Word Order (32-bit)` 选 `CDAB 小端序（Kepware）` → 保存重启设备**。

### 工具 3：UaExpert（OPC UA 客户端）

1. 点 `+` 添加服务器（Custom Discovery），地址 `opc.tcp://127.0.0.1:4840`；
2. 匿名连接（Anonymous）→ Connect；
3. 左侧树找到设备，把点位拖到 Data Access View 看实时值。

### 工具 4：Python 5 行自测（程序员）

```python
from pymodbus.client import ModbusTcpClient

client = ModbusTcpClient("127.0.0.1", port=5020)
print("Connected:", client.connect())
res = client.read_holding_registers(address=0, count=4, device_id=1)  # 旧版 pymodbus 参数名为 slave=1
print("Registers:", res.registers if not res.isError() else res)
client.close()
```

---

## 下一步看哪篇？

- **改点位、让数字动、联动、故障注入、备份升级** → 第 2 篇《日常操作大全》
- **卡住、报错、连不上、读全 0** → 第 3 篇《排查速查表》
- **看不懂寄存器、偏移、字节序、槽号** → 第 4 篇《小白术语速查词典》

---

### 仓库与反馈
- 开源仓库（MIT 免费）：`https://gitee.com/suoten/ProtoForge`（国内镜像） / `https://github.com/suoten/ProtoForge`（GitHub）
- 遇到文档没写清楚的地方欢迎提 Issue；企业项目如需私有协议定制、正式合同与发票：`suoten@163.com`
