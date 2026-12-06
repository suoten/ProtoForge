# ProtoForge 部署指南

本文档提供 ProtoForge 在不同环境下的详细部署步骤。

## 目录

- [系统要求](#系统要求)
- [单机部署](#单机部署)
- [Docker 部署](#docker-部署)
- [生产环境部署](#生产环境部署)
- [数据库迁移](#数据库迁移)
- [故障排查](#故障排查)

## 系统要求

### 最低配置

- CPU: 2 核
- 内存: 4 GB
- 磁盘: 10 GB 可用空间
- Python: 3.10 或更高版本

### 推荐配置

- CPU: 4 核
- 内存: 8 GB+
- 磁盘: 50 GB+ SSD
- PostgreSQL 14+

## 单机部署

### 1. 安装 Python 依赖

```bash
# 克隆仓库
git clone https://github.com/suoten/ProtoForge.git
cd ProtoForge

# 创建虚拟环境（推荐）
python -m venv venv
source venv/bin/activate  # Linux/macOS
# .\venv\Scripts\activate  # Windows

# 安装核心依赖
pip install -e ".[all]"

# 如需 PostgreSQL 支持
pip install -e ".[postgres]"
```

### 2. 构建前端（⚠️ 必须执行）

```bash
cd web

# 需要 Node.js 18+
npm install
npm run build

cd ..
```

> **注意**：仓库已包含预构建的 `web/dist/` 目录，但如果你修改了前端代码或从源码部署，必须重新构建。如果 `web/dist/` 不存在，后端启动后浏览器访问将显示空白页。

### 3. 配置环境变量

```bash
# 复制示例配置文件
cp .env.example .env

# 编辑 .env 文件，至少修改以下项目
# - PROTOFORGE_JWT_SECRET（生产环境必须设置）
# - PROTOFORGE_DB_PATH（如需使用 PostgreSQL）
```

### 4. 初始化数据库

如果使用 SQLite（默认），系统会在首次启动时自动创建数据库。

如果使用 PostgreSQL：

```bash
# 1. 创建数据库和用户
sudo -u postgres psql -c "CREATE DATABASE protoforge;"
sudo -u postgres psql -c "CREATE USER protoforge WITH PASSWORD 'your_password';"
sudo -u postgres psql -c "GRANT ALL PRIVILEGES ON DATABASE protoforge TO protoforge;"

# 2. 运行数据库迁移
alembic upgrade head
```

### 5. 启动服务

```bash
# 生产模式启动（无演示数据）
protoforge run

# 或使用 Python 直接启动
python -m protoforge.main
```

服务启动后，访问 http://localhost:8000 即可。

## Docker 部署

### 🚀 快速上手（新手推荐）

直接使用 Docker Hub 上的预构建镜像，无需克隆代码，无需编译：

```bash
# IMPORTANT: 除了 Web 界面的 8000 端口，还必须把需要的协议端口一并映射，
# 否则外部客户端（PLC 工具 / HMI / SCADA）无法连接仿真设备：
#   Modbus TCP 502 | Siemens S7 102 | OPC-UA 4840 | FINS 9600 | MC 5007 | AB 44818 ...
# 各协议默认端口见 docs/USER_GUIDE.md 及「协议服务」页详情。下面示例映射常用几个：
docker run -d --name protoforge \
  -p 8000:8000 \
  -p 502:502 -p 102:102 -p 4840:4840 -p 44818:44818 \
  --cap-add NET_BIND_SERVICE \
  -v protoforge-data:/app/data \
  suoten/protoforge:latest
```

> ⚠️ 常见问题：只映射 8000 时 Web 界面一切正常，但 PLC 工具连接协议端口会**超时**；
> 且连接指南里显示的 `172.17.x.x` 是容器内网 IP，宿主机/外部机器**不可直达**，
> 客户端请填宿主机 IP（同机填 `127.0.0.1`）+ 映射后的端口。

> ⚠️ 特权端口提示（v1.4.1）：S7 默认端口 102 属于 Linux 特权端口（<1024），容器默认以非 root 用户运行，
> **不加以 `--cap-add NET_BIND_SERVICE` 参数时无法绑定**，启动 S7 会报错（界面提示 503）。
> 两种解决方式任选其一：① 启动容器时加 `--cap-add NET_BIND_SERVICE`（上方示例已包含）；
> ② 在协议服务「高级配置」中把 S7 端口改为 1024 以上（如 1102），客户端同步使用新端口连接。

打开浏览器访问 http://localhost:8000 登录。管理员账号为 `admin`，密码说明：

- 未设置 `PROTOFORGE_ADMIN_PASSWORD` 时，首次启动会**自动生成随机密码**，打印在启动横幅中，用 `docker logs protoforge` 查看；
- 也可以在启动时直接指定密码：`docker run -d --name protoforge -p 8000:8000 -p 502:502 -p 102:102 --cap-add NET_BIND_SERVICE -e PROTOFORGE_ADMIN_PASSWORD=你的密码 -v protoforge-data:/app/data suoten/protoforge:latest`（使用 S7 102 特权端口时 `--cap-add NET_BIND_SERVICE` 必须加，其他端口可省略）。

停止服务：`docker stop protoforge && docker rm protoforge`

> 也可以用 docker compose 方式（方便管理更多参数）：下载仓库中的 [docker-compose.simple.yml](../docker-compose.simple.yml)，然后运行 `docker compose -f docker-compose.simple.yml up -d`。该文件**已默认映射全部常用协议端口**（Modbus/S7/OPC-UA/MQTT/BACnet 等），一般无需修改即可直接从外部连接仿真协议；GB28181 RTP 媒体流范围等特殊端口按需取消注释。

### 生产环境 Docker Compose（PostgreSQL）

使用 PostgreSQL 数据库 + 从源码构建，适合有经验的用户：

```bash
git clone https://github.com/suoten/ProtoForge.git
cd ProtoForge

# 启动服务（含 PostgreSQL + 自动运行测试）
docker compose up -d

# 查看日志
docker compose logs -f

# 停止服务
docker compose down
```

> ⚠️ 此方式需要约 **2GB+ 内存**。低配机器建议用上面的快速上手方式。

### 自定义构建

```bash
# 构建镜像
docker build -t protoforge:latest .

# 运行容器
docker run -d \
  --name protoforge \
  -p 8000:8000 \
  -v $(pwd)/data:/app/data \
  -e PROTOFORGE_JWT_SECRET=$(openssl rand -base64 32) \
  protoforge:latest
```

## 桌面版 / 便携包（Windows，v1.6.0 新增）

面向"现场机器没 Docker、不想装 Python"的形态。产物为 onedir 目录（双击
`ProtoForge.exe` 秒级启动）加便携 zip：

```bash
# 构建前端（首次）
cd web && npm install && npm run build && cd ..
# 构建 + 打便携包（需 pip install pyinstaller pystray pillow）
python scripts/build_desktop.py
# 产物：dist/ProtoForge/ 与 dist/ProtoForge-v<版本>-win64-portable.zip
```

- 数据目录 = exe 旁的 `data\`，日志 = `logs\`，`.env` 也在 exe 旁——**整个文件夹拷走即完成迁移**；
- 重复双击不会起第二个实例：直接打开已运行实例的界面；
- `ProtoForge.exe doctor` 自检、`ProtoForge.exe install-service` 安装系统服务；
- 可选托盘：随包内置（pystray + Pillow），无托盘环境自动降级为浏览器模式。

## 生产环境部署

### 使用 Nginx 反向代理（推荐）

这是生产环境的标准部署方式：
- **Nginx** 直接托管前端静态文件（高效）
- **Nginx** 将 API 和 WebSocket 请求代理到后端
- 通过**域名**访问，可配置 HTTPS

**部署示例：**
- 域名：`http://your-domain.com`
- 后端端口：`8200`（在 `.env` 中配置）
- 前端路径：`/path/to/ProtoForge/web/dist`

```nginx
server {
    listen 80;
    server_name your-domain.com;

    # 前端静态文件 — Nginx 直接返回（高效）
    location / {
        root /path/to/ProtoForge/web/dist;
        try_files $uri $uri/ /index.html;
        expires 1d;
    }

    # API 请求 — 代理到 Python 后端
    location /api/ {
        proxy_pass http://127.0.0.1:8200;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
        proxy_connect_timeout 60s;
        proxy_send_timeout 60s;
        proxy_read_timeout 60s;
    }

    # WebSocket — 代理到 Python 后端（需升级协议）
    location /api/v1/ws/ {
        proxy_pass http://127.0.0.1:8200;
        proxy_http_version 1.1;
        proxy_set_header Upgrade $http_upgrade;
        proxy_set_header Connection "upgrade";
        proxy_read_timeout 86400s;
    }
}
```

> 将 `your-domain.com` 换成你的域名，`8200` 换成 `.env` 中配置的端口，`/path/to/ProtoForge` 换成实际路径。

**配置 HTTPS（可选）：**

```nginx
server {
    listen 80;
    server_name your-domain.com;
    return 301 https://$server_name$request_uri;
}

server {
    listen 443 ssl http2;
    server_name your-domain.com;

    ssl_certificate /path/to/cert.pem;
    ssl_certificate_key /path/to/key.pem;
    ssl_protocols TLSv1.2 TLSv1.3;

    # ... 同上
}
```

### 使用 systemd 管理（Linux）

创建 `/etc/systemd/system/protoforge.service`：

```ini
[Unit]
Description=ProtoForge IoT Protocol Simulator
After=network.target

[Service]
Type=simple
User=protoforge
Group=protoforge
WorkingDirectory=/opt/ProtoForge
Environment=PYTHONPATH=/opt/ProtoForge
EnvironmentFile=/opt/ProtoForge/.env
ExecStart=/opt/ProtoForge/venv/bin/python -m protoforge.main
Restart=on-failure
RestartSec=5

[Install]
WantedBy=multi-user.target
```

启用并启动服务：

```bash
sudo systemctl daemon-reload
sudo systemctl enable protoforge
sudo systemctl start protoforge
sudo systemctl status protoforge
```

### 使用 Supervisor（可选）

创建 `/etc/supervisor/conf.d/protoforge.conf`：

```ini
[program:protoforge]
directory=/opt/ProtoForge
command=/opt/ProtoForge/venv/bin/python -m protoforge.main
autostart=true
autorestart=true
user=protoforge
environment=PYTHONPATH="/opt/ProtoForge"
stderr_logfile=/var/log/protoforge.err.log
stdout_logfile=/var/log/protoforge.out.log
```

### Windows 服务化（NSSM，v1.5.0 新增）

v1.3.3 的 VBS"开机自启"是脆弱的补丁方案（隐藏窗口脚本，无崩溃恢复、无日志轮转）。
v1.5.0 起推荐用 NSSM 把 ProtoForge 安装为真正的 Windows 服务：开机自启、崩溃自动拉起、
日志轮转、随系统用户管理。

1. 下载 [NSSM](https://nssm.cc/download)，把 `win64/nssm.exe` 复制到项目 `tools/` 目录（或加入 PATH）；
2. 以管理员身份运行终端，进入项目根目录：

```bat
scripts\install_service.bat 18080
```

脚本会注册名为 `ProtoForge` 的服务（默认端口 18080）并立即启动。管理命令：

```bat
sc query ProtoForge                    :: 查看状态
scripts\uninstall_service.bat          :: 停止并卸载服务
logs\service-out.log                   :: 查看输出日志（自动轮转）
```

> ⚠️ 安装后请立即修改管理员密码：编辑服务环境变量
> `nssm edit ProtoForge` → Environment → `PROTOFORGE_ADMIN_PASSWORD`，然后重启服务。

## 数据库迁移

ProtoForge 使用 Alembic 管理数据库迁移。

### 首次迁移

```bash
# 自动生成迁移脚本（基于模型变更）
alembic revision --autogenerate -m "add new feature"

# 应用迁移
alembic upgrade head
```

### 常用命令

```bash
# 查看当前版本
alembic current

# 查看历史版本
alembic history

# 回滚到上一个版本
alembic downgrade -1

# 回滚到指定版本
alembic downgrade <revision_id>

# 升级到最新版本
alembic upgrade head
```

### 从 SQLite 迁移到 PostgreSQL

```bash
# 1. 导出 SQLite 数据
sqlite3 data/protoforge.db .dump > protoforge_backup.sql

# 2. 配置 PostgreSQL 连接
# 编辑 .env: PROTOFORGE_DB_PATH=postgresql://...

# 3. 创建表结构
alembic upgrade head

# 4. 导入数据（需要手动调整 SQL 语法差异）
# 建议使用 pgloader 或自定义脚本迁移
```

## 故障排查

### 一键自检（v1.5.0 新增：`protoforge doctor`）

遇到"连不上/起不来"类问题时，先跑自检命令——它覆盖了端口冲突、特权端口、
数据目录不可写、依赖缺失、容器网络拓扑、免认证模式等历史高频问题的诊断：

```bash
protoforge doctor        # 人类可读
protoforge doctor --json # 机器可读（报 issue 时附上此输出）
```

存在 error 级问题时命令退出码为 1，每条问题附修复建议。

### 页面空白（前端无法显示）

**现象**：浏览器能打开，但页面空白或显示 404。

**原因**：`web/dist/` 目录不存在，后端没有前端静态文件可提供服务。

**解决**：

```bash
cd web
npm install
npm run build
cd ..
# 然后重启后端
```

### 服务无法启动

```bash
# 检查端口占用
lsof -i :8000

# 检查日志
tail -f logs/protoforge.log

# 验证配置
python -c "from protoforge.config import get_settings; print(get_settings().model_dump())"
```

### 数据库连接失败

- SQLite：检查 `data/` 目录是否有写入权限
- PostgreSQL：检查连接字符串、网络连通性、防火墙规则

### 协议端口冲突

```bash
# 查看端口占用
netstat -tlnp | grep 5020

# 修改 .env 中的端口配置后重启服务
```

### 性能问题

- 检查日志级别是否为 `debug`，生产环境建议设置为 `warning`
- 使用 PostgreSQL 替代 SQLite
- 增加连接池大小（PostgreSQL 模式下自动配置）
- 考虑使用多 worker 部署（配置 Gunicorn）

```bash
# 使用 Gunicorn 多 worker 部署
gunicorn protoforge.main:app -w 4 -k uvicorn.workers.UvicornWorker --bind 0.0.0.0:8000
```

## 相关文档

- [README.md](README.md) — 项目概述
- [SECURITY.md](SECURITY.md) — 安全加固指南
- [CONTRIBUTING.md](CONTRIBUTING.md) — 开发贡献指南

## 部署遇到困难？

按上述文档排查仍未解决的（内网/离线环境、NAS/边缘设备、多实例、反代与 HTTPS 等），ProtoForge 作者提供**付费部署支持**：远程协助 + 环境调优 + 验收测试，交付以"服务跑起来、界面能登录、协议能访问"为准。

- 联系方式：QQ 群 866599071（联系群主）｜ suoten@163.com
- 全部服务清单见应用内「服务与支持」页（`/services`，无需登录）或[在线服务页](https://protoforge-sim-spui.zai.site/#services)
- 说明：开源版永久免费（MIT），部署支持仅是可选的付费人工服务
