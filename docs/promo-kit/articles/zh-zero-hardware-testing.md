# 别再为测试买 PLC 了：一台笔记本跑起 39 种工业协议

*(中文稿——发布到 CSDN / 知乎 / 掘金。按 09 计划：场景优先，客观实测，不提互换友链。)*

**场景还原**：客户的 SCADA 从电表里读出一串 `-2.9E-13` 的乱数；你的网关在现场一遇到弱网就掉线；所谓"测试台架"是货架上一纸箱设备——一个厂商一台、一种协议一台。

这台纸箱，其实可以不买。一台笔记本 + [ProtoForge](https://github.com/suoten/ProtoForge)（开源 MIT）能替代它的大部分工作。

## 物理测试台架的四个痛点

1. **多协议联调环境搭一周**：Modbus 电表 + 西门子 PLC + OPC UA 服务器，三台设备三套配置；
2. **模拟器太乖**：测试环境永远返回干净数据，上线遇到第一次超时就全炸；
3. **现场问题无法复现**：客户说"昨天下午 3 点数据不对"，没有录制只能靠猜；
4. **CI 跑不了**：自动化回归需要 30 秒就能应答的设备，而不是你拎去公司的纸箱。

## ProtoForge 是什么

- **39 种协议核心**一个平台：Modbus TCP/RTU、西门子 S7（机架/槽号路由）、OPC UA、IEC 104、DNP3、BACnet、MQTT、GB/T 28181、FANUC、EtherNet/IP……
- **138+ 设备模板**：电表、流量计、PLC、摄像头一键创建，数值按真实物理规律波动（正弦、漂移、抖动）；
- **9 种故障注入**：传感器卡死/漂移/噪声、间歇断连、延迟、丢包——上线前把异常场景测全；
- **录制回放**：录下通信报文，随时回放验证修复；
- **CI 原生**：CLI 测试引擎（13 种断言 + HTML 报告）+ Docker，回归测试跑在流水线里；
- **AI 驱动**：内置 MCP server，Claude/Cursor 可以自己建设备、读数值、注入故障。

## 5 分钟实测（Modbus TCP）

```bash
docker run -d --name protoforge -p 8000:8000 -p 5020:5020 \
  -e PROTOFORGE_ADMIN_PASSWORD=admin -v protoforge-data:/app/data \
  suoten/protoforge:latest
```

打开 `http://localhost:8000` → 模板市场 → 电磁流量计 → 一键创建。
Modbus Poll / pymodbus 连 `127.0.0.1:5020`，从站 1——数值已经在跳了。

字序踩坑？设备编辑里把 Register Word Order 从 `ABCD 大端` 切成 `CDAB 小端序（Kepware）`，和 Kepware 立刻对齐。

## 什么时候还是需要真机

ProtoForge 模拟的是**被采集端**。真机固件验收、需要真实电信号的场景仍然属于物理台架。但日常 80% 的"让我的软件跟设备对话并在异常中存活"——联调、回归、演示、实训——货架上的纸箱可以继续吃灰了。

仓库：https://github.com/suoten/ProtoForge（MIT，含中文新手手册）
