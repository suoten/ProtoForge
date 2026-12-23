# 实测兼容性列表（Compatibility Matrix）

> 每一行都来自真实用户的真实联调，不是 PPT 兼容性。
> **没有实测依据的一律标"待实测"，不做承诺。** 每修一个兼容性问题，此表新增一行。
> 所有兼容性修复进入黄金用例（Golden Test Gate）回归，随版本发布——修过的坑永不再犯。

图例：✅ 实测通过 · ⚠️ 待实测（原理可行但无真实客户端验证）· 🚧 规划中 · ❌ 不支持

## EtherNet/IP (CIP)

| 客户端 | 能力范围 | 状态 | 验证来源 |
|---|---|---|---|
| 汇川 InoTouchPad / 汇川 Demo（PCCC 0x4B/0x4C） | 按标签名读写、扫描、Class3 连接 | ✅ | v1.6.34–v1.6.39 真实联调（2026-10） |
| 汇川 InoProShop / 组态软件 EIP 驱动 | CIP 符号化标签读写 | ✅ | 同上 |
| 欧姆龙 NJ501（Sysmac Studio 全局变量） | CIP 符号化标签（与 AB 同套机制） | ✅ | 2026-10 真实联调 |
| Kepware（EIP 驱动） | 显式报文读写 | ✅ | 早期版本迭代验证 |
| 中文标签 | 标签名/标签值 UTF-8 读写 | ✅ | v1.6.34+ 实测 |
| EtherNet/IP 隐式 I/O（Assembly 实例，如 `20 04 24 78 2C 64…` 路径） | 周期性 I/O 数据生产 | 🚧 | 待主站真实报文，欢迎提 Issue 附帧日志 |

## Modbus TCP / RTU / RTU over TCP

| 客户端 | 能力范围 | 状态 | 验证来源 |
|---|---|---|---|
| MCGS 组态 | Modbus TCP 读写、轮询 | ✅ | 2026-10 真实联调（含死值检测规避） |
| pymodbus（`framer=RTU` over TCP） | RTU 帧+CRC 直走 TCP | ✅ | v1.16.2 发布验证 |
| 通用组态软件 TCP 驱动 / Modbus Poll 等 | MBAP 读写（FC01-06/15/16） | ✅ | README 常规场景 |
| 汇川 PLC/HMI（H5U/AM/MD 系列） | Modbus RTU/TCP 主从互连 | ✅ | 2026-10/11 真实联调 |
| KEPServerEX 6（Modbus TCP 驱动，Float 点位） | 400001 区 Float 读写（地址 1 基与 ProtoForge 40001 直接对应，无需换算） | ✅（Float 需 `word_order: "little"`） | 2026-12-23 用户真实联调：地址/质量/时间戳全部同步但 Float 值乱序（22.9583 → -2.94E-013，典型 ABCD/CDAB 词序交换特征），设备 protocol_config 加 `"word_order": "little"` 后对齐。累加器（total）等 2 寄存器点同样受词序影响 |

## S7 / OPC-UA / HTTP / FOCAS / MTConnect

| 客户端 | 能力范围 | 状态 | 验证来源 |
|---|---|---|---|
| snap7 / Kepware S7 驱动 | DB 号+偏移绝对地址读写 | ✅ | 标准客户端常规场景 |
| python-snap7 ≥ 3.8（get_block_info / db_get / upload / full_upload） | USERDATA Group3/Sub3 块信息查询 + 0x1D/0x1E/0x1F 块上传（首片 36 字节紧凑块头，upload 剥离 / full_upload 保留） | ✅ 帧级实现（v1.19.0） | 真实 python-snap7 3.8.0 纯 Python 客户端 E2E：db_get 返回整 DB、full_upload 块头判别式 [2]==1/[4]==5/[34:36]=MC7Size 逐字段断言 |
| python-snap7 ≥ 3.8（download） | 0x1A Request Download ACK → 服务器主动 0x1B 分片拉取（param `_0A<num>P`、数据段 `<len><0x00FB><frag>`、状态 1=还有/0=最后）→ 0x1C 结束；块体写入对应 DB 数据区（带 36 字节块头自动剥离） | ✅ 帧级实现（v1.19.0） | 同上 E2E：下载后 db_read/upload 读回一致、full_upload 完整块回传自动剥头、无块号参数从 data[6:8] 提取 |
| python-snap7 ≥ 3.8（奇数字节读） | 奇数字节 Read Var 响应改用 transport 0x09（octet string，按字节计长、无偶对齐填充）——v1.19.0 之前填充字节会导致 python-snap7 报 "Data item contains trailing bytes" | ✅ 修复（v1.19.0） | python-snap7 db_read 奇数长度 + 位读回归 |
| UaExpert | OPC-UA 匿名连接、浏览、订阅 | ✅ | 常规场景 |
| 自定义节点/多级命名空间 | `ns=2;s=…`、地址含 `/` 自动分层（v1.6.23+） | ✅ | 真实联调 |
| HslCommunication | HTTP REST GET/PUT（JSON body & URL 参数） | ✅ | v1.6.28 修复后验证 |
| EdgeLite Go 采集客户端 | FOCAS (Ethernet) 帧级协议 | ✅ | 自研驱动实测 |
| FANUC 官方 fwlib32 客户端（硬件网关） | FOCAS1/Ethernet 原生协议 | ✅ 帧级实现（v1.18.2，待真机验证） | 按公开逆向实现（pyfanuc/pyfocas）重写：A0A0A0A0 同步帧 + CR 握手 + 命令块协议，支持 prognum/actf/acts/position/statinfo/alarm/sysinfo/seqnum/日期时间。帧级测试 8 例全过；**请用硬件网关实测并回报** |
| 哈斯 NGC 采集端 | MTConnect (`/current` `/sample` `/probe`) | ⚠️ 待实测 | 已提供对接步骤，等真实客户端回报 |

## Beckhoff ADS/AMS

| 客户端 | 能力范围 | 状态 | 验证来源 |
|---|---|---|---|
| pyads（read_by_name / write_by_name / get_handle / release_handle） | ReadDeviceInfo/ReadState/Read/Write/ReadWrite 全流程，符号名→句柄→按句柄读写→释放 | ✅ 帧级实现（v1.19.0，待 pyads 实测回报） | AMS 34 字节头 + 0xF003/0xF005/0xF006 索引组，线级 mini AMS client 回归 9 例（bool/int16/32/float/string 编码、只读 1803、未知符号 1810）；**请用 pyads 连 `netid=127.0.0.1.1.1, port=851`（TCP 48898）实测并回报** |

## Atlas Copco Open Protocol

| 客户端 | 能力范围 | 状态 | 验证来源 |
|---|---|---|---|
| node-open-protocol（npm）/ MES 集成端 | comm start/stop、keepalive、last tightening 订阅（0060→0061 推送→0062 应答）、Pset/Job 列表与选择（0010/0018/0030/0038）、VIN 下载（0050）、读时间（0080）、拧紧结果仿真（转矩/角度/批次/NOK 率） | ✅ 帧级实现（v1.19.0，待 ToolsTalk/真实 MES 客户端回报） | 按官方 Open Protocol R2.8.0 规范 + node-open-protocol 参考实现：20 字节 ASCII 头+NUL 帧、MID 0002 定长 125 字节应答、MID 0061 23 字段 211 字节推送（转矩 ×100 定点、角度整数度）；线级 E2E 回归 12 例；**欢迎用真实客户端联调并回报** |

## SL 651-2014（水文监测数据通信规约）

| 客户端 | 能力范围 | 状态 | 验证来源 |
|---|---|---|---|
| 水文中心站平台（接收遥测站上报） | 遥测站 RTU 拨出 TCP：测试报 01H 链路维持、加报 32H 周期上报（BCD 要素编码：水位/雨量/电压/流速/流量等）、3AH 查询实时数据同功能码应答、断线自动重连 | ✅ 帧级实现（v1.19.0，待真实中心站回报） | 帧格式/CRC16（X16+X15+X2+1，初值 FFFF）/要素"高5位字节数+低3位小数位"编码按规约实现，并用三帧公开真实抓帧（水测家 RTU、数采物联网示例）逐字节验证；线级 E2E 回归 12 例；**欢迎用水文平台实测并回报** |

## DL/T 645（多功能电能表，2007/1997 双版本）

| 客户端 | 能力范围 | 状态 | 验证来源 |
|---|---|---|---|
| 2007 版抄表主站/采集器 | C=11H 读数据（4 字节数据标识）、+33H 扰码回显、广播校时、广播读地址（通配地址 0xAAAAAAAAAAAA）、写地址 | ✅ 帧级实现（待真实主站回报） | 线级黄金用例回归（含电压/电流/功率/功率因数/电能格式与符号位规则、坏 CS 静默）；**欢迎用真实主站联调并回报** |
| 1997 版抄表主站（老电表） | 设备协议配置 spec_version=1997 切换：C=01H 读数据、2 字节数据标识（9010 正向有功总电能、B611 电压、B621 电流、B630 功率、B650 功率因数、A010 最大需量）、应答 C=81H、错误应答 C=C1H+错误信息字、广播地址 999999999999H | ✅ 帧级实现（v1.19.0，待真实主站回报） | 三帧公开真实抓帧（请求/应答/错误应答）逐字节校准全命中；线级 E2E 回归 11 例（含负功率符号位、跨版本读拒绝、广播读地址）；**欢迎用真实主站联调并回报** |

## DL/T 698.45（面向对象电表/终端）

| 客户端 | 能力范围 | 状态 | 验证来源 |
|---|---|---|---|
| 面向对象主站/采集软件（抄表平台、用电采集系统调试工具） | 68 L C A HCS APDU FCS 16 链路层（HCS/FCS CRC16 按 4 组真实抓帧逐字节校准）、GET Normal/List（时钟/通信地址/电能量数组/三相电压/三相电流 + 点位 OAD）、SET/ACTION 写点位、+33H 扰码回显 | ✅ 帧级实现（v1.19.0，待真实主站回报） | 帧结构、L 规则、CRC 参数、APDU 服务与 DataChoice 标签全部按公开真实抓帧复现（8 个 HCS/FCS 校验值全中）；线级 E2E 回归 12 例；**欢迎用真实主站联调并回报** |

## Q/GDW 376.1（用电信息采集）

| 客户端 | 能力范围 | 状态 | 验证来源 |
|---|---|---|---|
| 用电信息采集主站/前置机（采集平台调试工具） | 终端/集中器拨出 TCP：登录 AFN=02 F1、心跳 F3、复位（AFN=01，PW+Tp 回执）、参数设置 AFN=04 存储并可 AFN=0A 原样回读、控制命令 AFN=05 确认、F129 有功总/分费率电能（点表覆盖）、其他 AFN 否认应答，断线自动重连重登录 | ✅ 帧级实现（v1.19.0，待真实主站回报） | 帧格式 68 L L 68 C A AFN SEQ … CS 16、L 协议标志位、CS 累加和、控制域/应答 RSEQ 规则按 8 帧公开真实抓帧逐字节校准（应答全字节命中）；线级 E2E 回归 31 例；**欢迎用真实主站联调并回报** |

## GB/T 28181（SIP）

| 客户端 | 能力范围 | 状态 | 验证来源 |
|---|---|---|---|
| 国标平台（WVP-pro 等，SIP over UDP） | 设备侧 REGISTER/Catalog/Keepalive/实时点播 INVITE → RTP 流 | ✅ 帧级实现 | 信令层 E2E 回归（注册、多通道目录、INVITE 应答）；**欢迎用真实平台联调并回报** |
| 历史媒体回放/下载（issue #41 B2/B3） | INVITE s=Playback / s=Download + SDP t= 时间范围（应答回带真实范围）；multipart/mixed 消息体携带 MANSRTSP 下载倍速；INFO PAUSE/RESUME/SCALE 控制与 RecordInfo 录像检索 | ✅ 帧级实现（v1.19.0，待真实平台回报） | 信令层 E2E：s=Download INVITE → 100 Trying → 200 OK（回带 s=Download + t= + Scale 记录到会话） |

## 明确不支持

| 场景 | 原因 |
|---|---|
| EtherCAT 实时总线主从（真实网段） | 平台定位为 TCP 帧级仿真，非实时总线栈 |
| CANlink（汇川） | 同上 |
| S7-1500 优化块符号访问（S7Comm-Plus + 博途） | 需博途离线符号表，第三方客户端通用路径是绝对地址 |

## 贡献你的验证结果

你的客户端不在表里？两条路：
1. 直接试：协议起服务 → 客户端连 → 通了/不通都欢迎在 [Issues](https://github.com/suoten/ProtoForge/issues) 回报（附客户端名称版本 + 现象）；
2. 连不上：开 `raw_frames` 导出帧日志发 Issue——**我们按真实报文实现兼容，这是惯例**。
