# ProtoForge 零基础完整入门手册

这份手册假设你**从来没用过 ProtoForge，甚至不熟工业协议**。只要顺着下面的步骤一步步点，10 分钟内就能让你的软件读到第一组真实跳动的模拟数据。

---

## 一、开始前，先花 30 秒搞懂它在链路里的位置

```text
[你的上位机 / SCADA / Kepware / Modbus Poll / 采集代码]
              ▲
              │  主动来读数据（Client / 主站）
              │
     [ ProtoForge 仿真平台 ]  ← 模拟真实电表 / 流量计 / PLC（Server / 从站）
              ▲
              │  你用浏览器配置和看实时值
        http://localhost:8000
```

**记住这一句话就够了**：ProtoForge 是**假装成真实硬件的“被采集端”**，它开好端口等着你的软件来连，**不会自己去采真实 PLC**。

---

## 二、选择 1 种方式启动（3 选 1，推荐 A 或 B）

### 方式 A：Docker 启动（最稳，不污染电脑环境）

> **新手最容易踩的大坑**：只写 `-p 8000:8000` 只能打开网页，外部软件是**连不上协议端口**的！请直接复制下面带端口映射的命令：

```bash
docker run -d --name protoforge \
  -p 8000:8000 \
  -p 5020:5020 \
  -p 4840:4840 \
  -p 102:102 \
  -p 1883:1883 \
  -e PROTOFORGE_ADMIN_PASSWORD=admin \
  -v protoforge-data:/app/data \
  suoten/protoforge:latest
```

*(如果你使用 `docker-compose.simple.yml` 部署，里面已经帮你写好了端口映射，直接 `docker compose up -d` 即可。)*

### 方式 B：Windows 便携包 / 一键启动（适合没装 Docker 的电脑）

1. 去官方 Gitee Releases（国内下载快）：`https://gitee.com/suoten/ProtoForge/releases` 下载最新便携 zip 包（如 `v1.22.3`）；
2. **解压到普通英文路径**，比如 `D:\ProtoForge`（**千万别放桌面、C 盘 Program Files 或带中文空格的路径**）；
3. 双击同目录里的 **`quickstart.bat`**（它会按顺序检查 Python → 虚拟环境 → 依赖 → 端口，报错是中文，详细日志在 `%TEMP%\protoforge_quickstart.log`）。

### 方式 C：Python `pip` 命令行启动（适合开发人员）

```bash
# 要求 Python 3.10+（Windows 安装时务必勾选 Add Python to PATH）
pip install "protoforge-sim[mcp]"
protoforge demo
```

### 怎么确认启动成功了？

打开浏览器访问：**`http://localhost:8000`**
- 默认账号：**`admin`**
- 默认密码：**`admin`**

能看到后台仪表盘菜单，就说明启动成功！

[建议插入截图 1：登录后的首页，红框标出左侧 8 个常用菜单]

---

## 三、30 秒看懂左侧菜单（新手只用先管标 ★ 的 3 个）

| 菜单名称 | 作用（用人话说） | 新手阶段要不要用 |
| :--- | :--- | :--- |
| **★ 协议服务** | 开关 Modbus / S7 / OPC UA / MQTT 等协议的监听端口 | **必点第 1 步** |
| **★ 模板市场** | 138+ 现成电表、流量计、温湿度、PLC 模板，一键建设备 | **必点第 2 步** |
| **★ 设备管理** | 看你建的设备、实时点位数值、地址、改字节序、看连接「指南」 | **必点第 3 步** |
| **场景** | 把多台设备连起来联动（如流量变 → 泵频率跟着变） | 跑通后进阶 |
| **监控** | 看系统资源、协议连接数、实时吞吐量 | 排查压力时看 |
| **日志** | WebSocket 实时报文追踪，看客户端到底发了什么过来 | **连不上必看** |
| **故障注入** | 人为制造断线、超时、卡死、漂移，测上位机容错 | 进阶测试 |
| **系统设置** | 改密码、数据转发（InfluxDB / Webhook）、版本升级 | 按需配置 |

---

## 四、手把手 4 步：建出第一台设备并看到数据

### 第 1 步：启动「协议服务」（漏掉这一步 100% 连不上）
1. 点击左侧 **「协议服务」**；
2. 点击 **「启动全部」**（或只启动你要用的协议，比如 `Modbus TCP`）；
3. 确认状态变为**运行中**，**把页面上显示的监听端口号记在纸上**（例如 Modbus TCP 是 `502` 或 `5020`，OPC UA 是 `4840`，Siemens S7 是 `102`）。

### 第 2 步：去「模板市场」一键创建设备
1. 点击左侧 **「模板市场」**；
2. 新手第一次练手，搜索并选择 **Modbus TCP 流量计**（或电表/温湿度传感器）；
3. 填个好记的名字（如 `demo-meter-1`），点击**创建**。

### 第 3 步：去「设备管理」确认数值与连接参数
1. 点击左侧 **「设备管理」**；
2. 找到 `demo-meter-1`，点击 **「点位」**，确认列表里已经有实时数值；
3. 顺手点一下 **「指南」**（如果有）：里面直接给你列好了该设备的连接参数和示例代码；
4. 记下这 4 个数：
   - **IP**：本机工具连填 `127.0.0.1`（另一台电脑连填运行 ProtoForge 电脑的局域网 IP）
   - **端口**：第 1 步看到的端口（`502` 或 `5020`）
   - **从站号（Slave ID）**：设备详情里显示的站号（常见默认 `1`）
   - **点位地址与类型**：例如 `40001` · `float32`（或 `int16`）

---

## 五、用你的客户端读到第一个数（4 种常用工具任选）

### 工具 1：Modbus Poll（最常用调试工具）
1. 打开 Modbus Poll → `Connection → Connect`；
2. Connection 选 **`Modbus TCP/IP`**，IP 填 `127.0.0.1`，Server Port 填实际端口（`502` 或 `5020`），点 OK；
3. 点 `Setup → Read/Write Definition`：
   - **Slave ID**：填记下的从站号；
   - **Function**：保持寄存器选 **`03 Read Holding Registers`**；
   - **Address**：填 **0 起始偏移**（ProtoForge 显示 `40001` → 填 **`0`**；显示 `40010` → 填 **`9`**）；
   - **Quantity**：先填 `10`；
4. 点 OK，看到表格正常刷新且无红字报错，**全链路就通了！**

### 工具 2：KEPServerEX（Kepware）
1. 新建 Channel，驱动选 `Modbus TCP/IP Ethernet`；
2. 新建 Device，IP 填 `127.0.0.1`，端口填实际端口，ID 格式通常 `<127.0.0.1>.1`（`1` 为从站号）；
3. 新建 Tag，地址填 `400001`（按 6 位格式）或 `40001`，数据类型与点位一致（如 `Float`）；
4. **超级关键**：如果发现 Kepware 读 `Float` 变成 `-2.93555E-013` 这种乱数，回到 ProtoForge **「设备管理」→ 编辑设备 → 把 `Register Word Order (32-bit)` 从 `big` 改成 `little` → 保存并重启该设备服务**！

### 工具 3：UaExpert（OPC UA 客户端）
1. 打开 UaExpert → 点击 `+` 添加服务器（Custom Discovery）；
2. 地址填入：`opc.tcp://127.0.0.1:4840`；
3. 选择匿名连接（Anonymous）→ 点 Connect；
4. 在左侧树状节点里找到你的设备，把点位拖到右侧 Data Access View，就能看到实时数值变化。

### 工具 4：Python 5 行快速自测（适合程序员）
```python
from pymodbus.client import ModbusTcpClient

client = ModbusTcpClient("127.0.0.1", port=5020)  # 若本机监听 502 请改为 502
print("Connected:", client.connect())
res = client.read_holding_registers(address=0, count=4, device_id=1)  # 旧版 pymodbus 参数名为 slave=1
print("Registers:", res.registers if not res.isError() else res)
client.close()
```

---

## 六、读到第一个数之后看哪篇？

- **想改点位、让数字动起来、做两个设备联动、测断线报警** → 第 2 篇《日常操作大全》
- **中途卡住、报错、连不上、读全 0** → 第 3 篇《报错与连不上排查大全》
- **看不懂寄存器、偏移、字节序、槽号这些词** → 第 4 篇《小白术语速查词典》

---

### 官方地址
- 国内 Gitee 镜像（免代理）：`https://gitee.com/suoten/ProtoForge`
- GitHub 主仓库：`https://github.com/suoten/ProtoForge`
- 在线文档：`https://protoforge.jjtt.net`
- 开源协议：MIT（个人学习与内部基础测试免费）；企业项目如需私有协议定制 / 正式合同与发票：`business@jjtt.net` *(发布前替换为真实邮箱)*。