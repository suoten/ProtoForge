# ProtoForge

<p align="center">
  <img src="docs/logo.png" alt="ProtoForge" width="180">
</p>

<p align="center">
  <strong>IoT 协议仿真与测试平台</strong> — 模拟、测试与验证物联网设备协议，无需真实硬件。<br>
  Modbus / S7 / OPC UA / MQTT / HTTP / 自定义 TCP-JSON，内置 AI 辅助与 MCP 集成。
</p>

<p align="center">
  <a href="https://github.com/suoten/ProtoForge/actions"><img src="https://img.shields.io/badge/build-passing-brightgreen" alt="Build"></a>
  <img src="https://img.shields.io/badge/version-1.25.1-blue" alt="Version">
  <img src="https://img.shields.io/badge/license-Apache--2.0-green" alt="License">
  <img src="https://img.shields.io/badge/python-3.10%2B-blue" alt="Python">
</p>

---

## 30 秒启动（Docker）

```bash
docker run -d --name protoforge -p 102:1102 -p 1883:1883 -p 8000:8000 suoten/protoforge:latest
```

打开 `http://127.0.0.1:8000`，默认账号 `admin` / `admin123`（首次登录后请立即修改密码）。

> 容器内 S7 服务监听非特权端口 **1102**（宿主机 102 端口映射），无需 `--privileged`。

## 本地安装

```bash
git clone https://github.com/suoten/ProtoForge.git
cd ProtoForge
pip install -e .
python app.py            # 默认监听 http://127.0.0.1:8000
```

Windows 用户可直接运行 `install.bat` 或 `quickstart.bat` 一键安装启动。

| 安装方式 | 适用场景 | 说明 |
|---------|---------|------|
| Docker | 生产 / 快速体验 | `docker run` 或 `docker-compose.yml` |
| pip install -e . | 二次开发 | 需 Python 3.10+，前端已预构建（web/dist 已随仓库分发） |
| Windows 一键脚本 | 桌面便携使用 | `install.bat` / `quickstart.bat` |
| 桌面便携包 | 无环境依赖 | 从 [Releases](https://github.com/suoten/ProtoForge/releases) 下载 `ProtoForge-v*-win64-portable.zip`，附 `.sha256` 校验文件 |

## 默认安全基线

- 服务默认仅监听 **127.0.0.1**（`PROTOFORGE_HOST=127.0.0.0.1` 时请改为 `0.0.0.0`）；
- 新用户注册默认**关闭**（`PROTOFORGE_ALLOW_REGISTRATION=true` 开启）；
- API 按令牌桶限流；JWT 密钥首次启动自动生成并持久化（`0600` 权限）；
- 修改 admin 密码会令旧会话全部失效（token_version 机制）；
- 审计日志只增不删，前向转发 / Webhook / 自更新默认禁私网、强制 HTTPS 与 SHA-256 校验。

## 核心特性

- **多协议仿真**：Modbus TCP、Siemens S7、OPC UA、MQTT、HTTP、自定义 TCP-JSON，可同时启动多实例；
- **设备与点位建模**：从协议报文或 CSV 提取点位，一键生成设备模型；
- **AI 辅助**：报文解析、日志分析、设备建模（内置并发限流与超时保护）；
- **MCP 集成**：作为 MCP Server 接入 Claude / WorkBuddy 等 AI 客户端，详见 [MCP_QUICKSTART.md](MCP_QUICKSTART.md)；
- **测试与合规**：测试计划 / 测试运行 / 合规报告，结果可导出；
- **数据集成**：InfluxDB / HTTP 前向转发（默认禁用私网目标）、Webhook 告警；
- **可观测性**：内置审计日志、健康检查接口、Grafana 看板（[grafana/](grafana/)）。

## 文档导航

| 文档 | 内容 |
|------|------|
| [README_zh-CN-full.md](README_zh-CN-full.md) | 完整版中文文档（含全部截图与详细说明） |
| [DEPLOYMENT.md](DEPLOYMENT.md) | 部署指南（Docker / K8s / 反向代理） |
| [INTEGRATION.md](INTEGRATION.md) | 数据集成（InfluxDB / Webhook / 转发） |
| [MCP_QUICKSTART.md](MCP_QUICKSTART.md) | MCP 接入速查 |
| [SERVICES.md](SERVICES.md) | 服务与端口说明 |
| [SECURITY.md](SECURITY.md) | 安全策略与漏洞报告流程 |
| [CONTRIBUTING.md](CONTRIBUTING.md) | 参与贡献 |
| [docs/](docs/) | 全部文档与图片资源 |

## CLI 速查

```bash
protoforge --help          # 命令行总览
protoforge serve           # 启动 API 服务
python app.py              # 等价入口
docker compose up -d       # Docker Compose 启动
pytest --cov=protoforge    # 运行测试
```

## 企业服务与专业支持

企业部署、定制协议开发、SLA 支持等商业合作，请参阅完整版文档：[README_zh-CN-full.md § 企业服务](README_zh-CN-full.md)。

## 赞助 / Sponsor

详见完整版文档：[README_zh-CN-full.md](README_zh-CN-full.md)。

## License

[Apache-2.0](LICENSE)
