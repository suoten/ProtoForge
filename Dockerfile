FROM python:3.12-slim AS builder

WORKDIR /app

# DEP-01: 镜像源改为可选 build ARG（默认官方源）。
# 国内构建加速: docker build --build-arg APT_MIRROR=mirrors.aliyun.com --build-arg NPM_REGISTRY=https://registry.npmmirror.com .
ARG APT_MIRROR=""
ARG NODE_SOURCE="https://deb.nodesource.com/setup_20.x"

RUN if [ -n "$APT_MIRROR" ]; then \
      sed -i "s|deb.debian.org|${APT_MIRROR}|g" /etc/apt/sources.list.d/debian.sources 2>/dev/null || true && \
      sed -i "s|deb.debian.org|${APT_MIRROR}|g" /etc/apt/sources.list 2>/dev/null || true; \
    fi

RUN apt-get update && apt-get install -y --no-install-recommends \
    gcc libffi-dev curl ca-certificates gnupg && \
    curl -fsSL "${NODE_SOURCE}" | bash - && \
    apt-get install -y nodejs && \
    rm -rf /var/lib/apt/lists/*

COPY pyproject.toml .
COPY README.md .
COPY protoforge/ protoforge/
# GitHub Actions runner 在海外，直接使用官方 PyPI 源（阿里云镜像可能同步滞后导致 aarch64 wheel 404）
# 如需国内构建加速，取消下面两行注释并注释掉官方源行
# RUN pip config set global.index-url https://mirrors.aliyun.com/pypi/simple/ && \
#     pip config set global.extra-index-url https://pypi.org/simple/
RUN pip install --no-cache-dir ".[opcua,mqtt,bacnet,s7,postgres,grpc]"

# FIXED: 优化 npm 依赖缓存 — 先复制 package.json 安装依赖，再复制源码构建
COPY web/package.json web/package-lock.json* web/
# DEP-01: npm 源改为可选 ARG；严格使用 npm ci 锁定 lockfile（不再静默降级为
# 非确定性的 npm install，保证同一 commit 构建产物可复现）
ARG NPM_REGISTRY=""
RUN cd web && if [ -n "$NPM_REGISTRY" ]; then npm config set registry "$NPM_REGISTRY"; fi && npm ci --no-audit --no-fund

COPY web/ web/
RUN cd web && npm run build && cd .. && mkdir -p static && cp -r web/dist/* static/

FROM python:3.12-slim

WORKDIR /app

ARG APT_MIRROR=""
RUN if [ -n "$APT_MIRROR" ]; then \
      sed -i "s|deb.debian.org|${APT_MIRROR}|g" /etc/apt/sources.list.d/debian.sources 2>/dev/null || true && \
      sed -i "s|deb.debian.org|${APT_MIRROR}|g" /etc/apt/sources.list 2>/dev/null || true; \
    fi

RUN apt-get update && apt-get install -y --no-install-recommends \
    curl libffi8 && \
    rm -rf /var/lib/apt/lists/*

COPY --from=builder /usr/local/lib/python3.12/site-packages /usr/local/lib/python3.12/site-packages
COPY --from=builder /usr/local/bin /usr/local/bin
COPY --from=builder /app/protoforge/ protoforge/
COPY --from=builder /app/static/ static/
COPY alembic.ini .
COPY migrations/ migrations/

RUN mkdir -p data && \
    useradd -m -u 1000 protoforge && \
    chown -R protoforge:protoforge /app

USER protoforge

# SEC-10/DEP-02: 容器内显式开放监听（覆盖后端默认的 127.0.0.1），
# 否则容器外无法访问管理界面与协议服务。
ENV PROTOFORGE_HOST=0.0.0.0
# DEP-02: 非 root 容器无权绑定特权端口 102（西门子 S7），无 NET_BIND_SERVICE
# 能力的 K8s/NAS 环境必报 PermissionError。容器内默认改用非特权端口 1102，
# 宿主机按需映射: -p 102:1102
ENV PROTOFORGE_S7_PORT=1102

EXPOSE 8000 5020 4840 1883 5060 5060/udp 47808/udp 1102 8080 5000 9600 44818 51340 8193 7878 1701 34964 34980
# GB28181 RTP 媒体流端口范围 (6000-6999/udp)，如需外部播放视频流请映射此范围
EXPOSE 6000-6999/udp

HEALTHCHECK --interval=30s --timeout=5s --retries=3 CMD curl -f http://localhost:8000/health || exit 1

# FIXED: 迁移失败时终止启动，避免静默忽略导致数据不一致
CMD ["sh", "-c", "alembic upgrade head && python -m protoforge.cli run"]
