# T3 · RTU over TCP：串口服务器透传场景怎么测，"能连上但读不对"的根因

> 发布位：掘金/CSDN/知乎专栏 ｜ 系列第 3 篇
> 配图清单：①设备高级配置 Link Mode 三选一 ②串口服务器透传拓扑示意图 ③pymodbus RTU-framer 连接输出 ④调试日志两种帧对比
> 【配图】标记处发布前需补截图

"RTU over TCP"是工控圈最容易翻车的词——它在圈子里有**两层完全不同的含义**，混用是"TCP 能连上、数据全不对"的头号根因。这篇讲清两种帧的差别，以及怎么在没有任何串口硬件的情况下把这两种场景都测了。

## 一、一个词，两种"话"

**话一：Modbus TCP（MBAP 帧）。** 客户端发标准 MBAP 帧——事务标识 + 协议标识 + 长度头，没有 CRC（头里有长度校验兜底）。Kepware 的"Modbus TCP 驱动"、绝大多数组态软件说的都是这种话。

**话二：RTU 帧直走 TCP。** 把串口线换成网线：完整的 RTU 帧（从站地址 + 功能码 + 数据 + **CRC16**）原封不动塞进 TCP 流，没有任何额外头。来源是 NPort、USR-TCP232 这类**串口服务器的透传模式**，或 pymodbus 客户端 `framer=RTU` 直连 TCP。

两种话在 TCP 层**都能握手成功**，但帧格式完全不兼容——说错话的症状精确地讲就是："TCP 三次握手成功，然后数据全部对不上"。下次遇到这个症状，第一反应就该是查帧格式和端口。

## 二、ProtoForge 的端口约定

设备高级配置里 **Link Mode 三选一**，按"你的客户端会说哪种话"来选：

| 你的客户端 | Link Mode | 默认端口 |
| --- | --- | --- |
| 组态软件/Kepware 的 Modbus TCP 驱动 | `tcp_bridge` | **5021** |
| 串口服务器透传 / pymodbus framer=RTU | `rtu_over_tcp` | **5022** |
| 真串口 / com0com 虚拟串口对 | `serial` | COM 口 |

三个要点：

1. `rtu_over_tcp` 的帧处理与真串口模式**完全一致**——CRC 校验、半帧错位重同步、广播不响应，串口该有的"脏"行为全保留，只是换了传输层。
2. 两种 TCP 模式分开设端口，服务端从端口就知道客户端说什么话，不靠猜。
3. 三种模式的数据区**完全同源**：HMI 从"Modbus RTU 串口"切到"TCP"，点表一个字不用改。

## 三、实操：模拟一个"串口服务器透传"现场

场景还原：现场 DTU 是串口接 Modbus 电表，串口服务器把 RTU 透传成 TCP，你远程采集。

**第 1 步**：按 T1 建一台 Modbus 设备（或直接用现成的）。
**第 2 步**：设备「编辑」→ Link Mode 选 `rtu_over_tcp` → 保存 → **停止再启动协议服务**（Link Mode 是启动参数，不重启不生效——90% 的"改了没反应"都是这）。
**第 3 步**：客户端用 RTU 帧直连 5022：

```python
from pymodbus.client import ModbusSerialClient  # framer=RTU
from pymodbus.transaction import ModbusRtuFramer

client = ModbusSerialClient(framer=ModbusRtuFramer, port="tcp://127.0.0.1:5022", timeout=3)
client.connect()
result = client.read_holding_registers(address=0, count=2, device_id=1)
print(f"读到: {result.registers}")
```

**第 4 步**：打开「调试日志」，你会看到带 CRC 的 RTU 帧进来（尾部两字节 CRC），和 MBAP 帧（开头事务 ID）长得完全不一样——两种帧一眼可辨。

## 四、排障清单（收藏这一段）

"RTU over TCP 连不上/读不对"按顺序查：

1. **客户端说哪种话？** 抓一帧报文：开头有事务 ID = MBAP，尾部有 CRC = RTU 帧。
2. **端口对不对？** 5021 只说 MBAP，5022 只说 RTU 帧。连错端口的症状就是"TCP 通、业务无响应"。
3. **改配置后重启协议服务了吗？**
4. **表单 Link Mode 和高级配置 mode 打架了吗？** v1.16.3 已修复保存歧义，老版本手动确认两处一致。
5. 还不通：调试日志开帧级日志，导出报文逐字节对——ProtoForge 还有**报文字段级解析器**，粘一帧 hex 自动展开成 Wireshark 式字段表，CRC 自动重算校验。

## 五、进阶钩子

串口模式还有 `serial`（真串口/com0com 虚拟串口对）——Windows 上用 com0com 建一对虚拟 COM 口，一端给 ProtoForge，一端给你的程序，整套串口逻辑零硬件测完。下一篇我们讲 **IEC 104**：电力行业的主粮协议。

**系列目录**：T1 Modbus TCP 入门 ｜ T2 异常码与故障注入 ｜ GitHub 搜索 **ProtoForge**（MIT 开源）｜ QQ 群 866599071。
