# A5 联调回归：ProtoForge NVR ↔ wvp + ZLMediaKit（issue #41）

> 目标：无摄像头环境下，验证 ProtoForge GB28181 模拟器（NVR 多通道 + 录像回放）与真实国标平台的端到端互通。
> 对应 [ProtoForge#41](https://github.com/suoten/ProtoForge/issues/41) 验收标准 1-4。

## 拓扑

```
[宿主机 Windows]
  ProtoForge (python -m protoforge)
    ├─ SIP 0.0.0.0:5060（设备侧收发信令）──REGISTER/Messaging──▶ wvp 容器 :8116
    └─ RTP 发送 ──▶ SDP_IP=127.0.0.1:10003 ──▶ ZLM 容器（单端口收流）
  docker: polaris-wvp (eclipse-temurin + wvp.jar, H2 无需 MySQL)  ←hook→  polaris-media (zlmediakit)
```

关键设计（为什么能通）：
- wvp 回信令给设备用的是 **REGISTER 的 UDP 源地址**（Docker Desktop 网关路由回宿主机 5060），所以 ProtoForge 的 SIP 监听和发送共用同一 socket 即可；
- RTP 方向：wvp 下发的 SDP `c=127.0.0.1`（`SDP_IP` 环境变量），ZLM 的 10003 端口已映射到宿主机，ProtoForge 直接发 127.0.0.1:10003；
- 单端口 RTP 模式（`RTP_ENABLE=false`，ssrc 区分每路流），避免映射 500 个端口。

## 准备（一次性）

1. 解压官方 release 到本目录的 `wvp/`（`wvp.jar`、`application-default.yml`、`jwk.json`）：
   ```bash
   cd scripts/wvp-regression
   python -c "import zipfile; zipfile.ZipFile('dist/wvp-v2.7.4-20260107.zip').extractall('dist/extracted')"
   # 然后把其中的 wvp.jar / application-default.yml / jwk.json / start.sh 拷到 ./wvp/
   # （具体层级以解压结果为准，见 dist/extracted）
   ```
2. 启动栈：`docker compose up -d`
3. 启动 ProtoForge：仓库根目录 `python -m protoforge`（默认 admin/admin，可用环境变量 `PROTOFORGE_ADMIN_PASSWORD` 覆盖）

## 跑回归

**方式一（Windows 本机：ProtoForge 跑宿主机）**
```bash
python scripts/wvp-regression/regression_runner.py
```

**方式二（Linux 服务器推荐：全容器化）**
```bash
cd scripts/wvp-regression
docker compose --profile with-sim up -d --build   # 本地构建含新 GB28181 代码的镜像
python regression_runner.py                        # 端口已映射到宿主机，runner 直接可用
```
全容器化模式下 ProtoForge 与 wvp/ZLM 共享网络命名空间：SIP 127.0.0.1:8116、RTP 127.0.0.1:10003，天然互通。

runner 自动执行 8 步并输出 PASS/FAIL：
0. 前置检查 → 1. ProtoForge 登录+启动 gb28181 server → 2. 创建 NVR-16（自动 REGISTER）
3. wvp 登录 → 4. 设备上线 → 5. **目录收到 16 通道** → 6. **通道1 点播**（INVITE+RTP→ZLM）
7. **录像查询 RecordInfo** → 8. **回放 Playback**（MANSRTSP 可控）

## 手动核对（截图用）

- wvp 页面 http://127.0.0.1:18978 （admin/admin123）→ 国标设备 → 通道列表（16 个）→ 播放
- ProtoForge Web http://127.0.0.1:8000 → 调试台：按 `sip_invite` / `sip_recordinfo` / `mansrtsp_ok` 过滤日志
- ZLM 拉流确认：`http://127.0.0.1:18978` 播放器出画面即端到端通

## 排障

| 症状 | 原因/处理 |
|---|---|
| wvp 首页打不开 | 首次启动 30-60s；`docker logs polaris-wvp` 看 Spring 启动日志 |
| 设备不在线 | ProtoForge 调试台看 REGISTER 是否发出；密码需 `wvp_sip_password`；域码需 `3402000000` 前缀 |
| 注册 401 后不再重试 | 检查设备 `password`/`realm` 配置与 wvp `SIP_PASSWORD` 一致 |
| 点播收流超时 | 确认 SDP 里 c= 是 127.0.0.1；宿主机防火墙放行 UDP 10003 |
| 通道数不是 16 | wvp 目录查询是异步的，runner 会重试；也可在 wvp 页面手动"刷新通道" |

## 清理

```bash
docker compose down -v
```
