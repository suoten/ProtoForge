# ProtoForge 对接 WVP 国标平台 — 零硬件联调指南

> 场景：手头没有摄像头、没有 NVR，但甲方项目用的就是 WVP-GB28181-pro（或任何国标平台），
> 要提前把「设备注册 → 通道目录 → 实时点播 → 录像查询 → 录像回放」全链路跑通，验收心里有底。
> 本指南的每一步都在真实 wvp-GB28181-pro v2.7.4 + ZLMediaKit 容器栈上回归过
> （`scripts/wvp-regression/`，对应 [Issue#41](https://github.com/suoten/ProtoForge/issues/41)）。

## 一、拓扑与角色

```
┌──────────────────────────┐          SIP REGISTER/INVITE           ┌─────────────────────┐
│  ProtoForge（设备侧）      │ ──────────────────────────────────────▶ │  wvp-GB28181-pro     │
│                          │    （SIP 127.0.0.1:5060 → 8116）        │  （国标平台，容器）    │
│  gb28181 协议服务          │ ◀────────────────────────────────────── │                     │
│  （SIP UA + NVR 模拟）     │            目录/点播/录像信令            │  ─────┐ hook         │
│                          │                                        │       ▼             │
│  RTP 发流 ────────────────┼──────────────────────────────────────▶ │  ZLMediaKit 收流     │
│  （SDP 指定的地址端口）     │        RTP（SDP c=127.0.0.1:10003）     │  （单端口，ssrc 区分） │
└──────────────────────────┘                                        └─────────────────────┘
```

角色分工一句话：**ProtoForge 扮演摄像头/NVR（信令 + 推流），wvp 是平台，ZLM 负责收流出画面。**

## 二、准备（一次性，约 10 分钟）

### 2.1 启动 wvp + ZLMediaKit 容器栈

仓库自带一套开箱即用的回归栈（wvp release jar + ZLM + MySQL + Redis，端口已映射好）：

```bash
cd scripts/wvp-regression
# 首次需从 wvp 官方 release zip 解出 wvp-pro.jar + static/ 放入 ./wvp/（README 有详细步骤）
docker compose up -d
```

启动后：

- wvp 页面：http://127.0.0.1:18978 （默认 admin/admin123，首次启动约 30-60 秒）
- wvp SIP 信令端口：`8116`（TCP/UDP 都开了）
- ZLM RTP 单端口收流：`10003`

> 不想用容器？任何能跑 wvp 的环境都行，只要把下面配置里的 IP/端口对应改掉。

### 2.2 启动 ProtoForge

```bash
# 源码运行
python -X utf8 -m protoforge        # 浏览器打开 http://localhost:8000，admin/admin
```

## 三、五步跑通全链路

### 步骤 1：启动 ProtoForge 的 GB28181 协议服务

Web 界面 →「协议服务」→ GB28181 → 启动（`0.0.0.0:5060`）。

### 步骤 2：创建 NVR 设备（向 wvp 发起注册）

Web 界面 →「设备管理」→ 新建设备 → 模板市场搜「NVR」（模板 `gb28181_nvr`，16 通道），
高级配置按 wvp 侧的信息填：

| 配置项 | 值（对接本指南容器栈） | 说明 |
|---|---|---|
| `device_id` | `34020000001180000001` | 设备国标编码，20 位数字 |
| `sip_server_id` | `34020000002000000001` | wvp 的 SIP 服务器 ID（wvp 配置 sip.id） |
| `sip_server_addr` / `sip_server_port` | `127.0.0.1` / `8116` | wvp 信令地址 |
| `username` | 同 `device_id` | 注册鉴权用户名 |
| `password` | `wvp_sip_password` | 与 wvp 配置 sip.password 一致 |
| `realm` | `3402000000` | 与 wvp 的 SIP 域一致 |
| `channel_count` | `16` | 目录查询返回 16 个通道 |
| `record_hours` | `24` | RecordInfo 查询返回最近 24 小时录像段 |
| `keepalive_interval` | `60` | 心跳间隔秒数（默认 60；平台超时未收到会判离线） |

创建成功后设备会**主动向 wvp 发 REGISTER**（带 3600 秒过期自动续注册），
wvp 的 401 挑战会自动带摘要认证应答——不需要任何手动介入。

### 步骤 3：确认设备在 wvp 上线

wvp 页面 →「国标设备」→ 应看到 `34020000001180000001` 在线，通道列表 **16 个**。
（wvp 的目录查询是异步的，慢的话点一下「刷新通道」。）

### 步骤 4：实时点播（INVITE + RTP 出画面）

在 wvp 页面点任意通道「播放」：
wvp 下发 INVITE（SDP `c=127.0.0.1:10003`）→ ProtoForge 按 SDP 向 ZLM 发 RTP → 浏览器出画面。
让画面「动起来」更真实：设备点位里 `storage_used`、`alarm_count` 是随机发生器，
配合点表 `gen_interval` 可以调节数据刷新节奏。

### 步骤 5：录像查询与录像回放（B4）

- **录像查询**：wvp 通道「录像查询」→ ProtoForge 收到 RecordInfo 查询，
  在你选的时间范围内返回一段模拟录像（`record_hours` 决定可查范围），wvp 列表出录像段。
- **录像回放**：点录像段「回放」→ wvp 下发 Playback INVITE → ProtoForge 回放推流；
  播放过程中的 MANSRTSP 播控（PAUSE/RESUME/SCALE 倍速/SEEK 拖动）均按国标应答。

到这里，验收标准里的「注册 / 目录 / 点播 / 录像」四件事全部有真实对端确认。

## 四、不想手点？一条命令跑回归

`scripts/wvp-regression/regression_runner.py` 自动执行全部 8 步并输出 PASS/FAIL：

```bash
# 容器栈就绪 + ProtoForge 已启动后
WVP_PASSWORD=admin123 python scripts/wvp-regression/regression_runner.py
```

可用于：新版本升级前后对比、CI 夜间回归、给甲方演示前的自检。

## 五、常见坑（每一个都真实踩过）

| 症状 | 原因与处理 |
|---|---|
| 设备始终不在线 | ① `password`/`realm` 与 wvp 配置不一致（401 后不再重试的表现）；② 设备国标编码不是 `3402000000` 前缀域码，被 wvp 拒收。在 ProtoForge 调试日志按 `sip_register` 过滤看应答 |
| 注册成功但通道数为 0 | wvp 目录查询是异步的，等几秒或手动「刷新通道」；确认 `channel_count` ≥ 1 |
| 点播超时无画面 | SDP 里 `c=` 的地址 ProtoForge 必须可达：容器栈用 `127.0.0.1`；跨机部署填宿主机真实 IP。宿主机防火墙放行 UDP 10003 |
| wvp 回信令收不到 | wvp 按 REGISTER 的 UDP 源地址回信令——ProtoForge 的 SIP 监听和发送共用同一 socket（5060），不要用 NAT 后的另一个端口注册 |
| 首次 wvp 打不开 | 首次启动 30-60 秒，`docker logs polaris-wvp` 看 Spring 启动日志 |
| 需要真流媒体对外分发 | ZLM 会把 RTP 转成 RTSP/HTTP-FLV/HLS，浏览器直接看；这套栈就是为此准备的 |

## 六、延伸

- 想模拟的是**单摄像头**而不是 NVR？把模板换成摄像头类（`channel_count: 1`）即可，流程完全一致。
- 现场真机联调遇到怪问题？ProtoForge 调试日志支持按信令类型过滤（`sip_invite` / `sip_recordinfo` / `mansrtsp_ok`），
  逐帧看到「wvp 发了什么、ProtoForge 回了什么」。
- GB28181 接入诊断另有专用工具 [GBDoctor](https://github.com/suoten/GBDoctor)（现场接入问题一测即知）。
