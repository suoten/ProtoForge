# 互操作实测矩阵（Interop Matrix）

> 结论只基于「独立第三方客户端 ↔ ProtoForge 服务器」的逐项实测，
> 未实测的客户端/协议组合一律不标 ✅。可随时用 `scripts/interop_check.py` 复跑。

- 最近实测：2026-12-17 07:09 UTC
- 实测环境：Windows 10 x64 · Python 3.11 · ProtoForge 全部端口 OS 自动分配

| 第三方客户端 | 版本 | 协议 | 操作 | 结果 | 明细 |
|---|---|---|---|---|---|
| pymodbus | 3.12.1 | Modbus TCP | 连接 | ✅ | 127.0.0.1:61607 |
| pymodbus | 3.12.1 | Modbus TCP | 读 HR0 (float32 温度=26.0) | ✅ | raw=[16848, 0] → 26.0 |
| pymodbus | 3.12.1 | Modbus TCP | 写 HR10=1234 回读 | ✅ | 回读=1234 |
| asyncua | 2.2.0 | OPC UA | 连接 | ✅ | opc.tcp://127.0.0.1:61618/protoforge |
| asyncua | 2.2.0 | OPC UA | 读 ns={ns};s=…temperature | ✅ | value=26.0 |
| asyncua | 2.2.0 | OPC UA | 写 27.5 回读 | ✅ | value=27.5 |
| python-snap7 | 3.8.0 | S7 (PLC sim) | 连接 | ✅ | rack=0 slot=1 tcp=61643 |
| python-snap7 | 3.x | S7 (PLC sim) | 读/写 | ❌ | S7ProtocolError: S7 protocol error (class=0x81, code=0x85): Unknown protocol error: 0x8185 |
| amqtt | 0.12.2 | MQTT | CONNECT (broker) | ✅ | mqtt://127.0.0.1:61647 |
| amqtt | 0.12.x | MQTT | PUB/SUB 环回 | ✅ | topic=protoforge/interop-mqtt/temperature bytes=15 |

## 已知兼容但未列入上表的组合

- Kepware / HslCommunication / IoTClient / WVP-Pro 等：待具备对应环境后逐项补测（此矩阵只放真实测过的 ✅）。
- DL/T 645-2007、IEC 104、BACnet、GB28181 等：见 `tests/test_wire_golden*.py` 的逐字节黄金用例（非第三方客户端，不计入本表）。
