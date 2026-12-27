ARG APT_MIRROR=https://mirrors.tuna.tsinghua.edu.cn
ARG PIP_INDEX_URL=https://pypi.tuna.tsinghua.edu.cn/simple

FROM python:3.10-slim-bookworm

ARG APT_MIRROR
ARG PIP_INDEX_URL

ENV DEBIAN_FRONTEND=noninteractive
ENV DISPLAY=:1
ENV VNC_PASS=qwe123
ENV VNC_PORT=5901
ENV MAX_CONCURRENT_SOLVERS=1
ENV SERVER_PORT=5000
ENV TZ=Asia/Shanghai

# 1. 安装核心组件 (Xvfb + x11vnc + fluxbox + 原生 Chromium，兼容 amd64 / arm64)
RUN if [ -n "$APT_MIRROR" ]; then \
        sed -i \
            -e "s|http://deb.debian.org|${APT_MIRROR%/}|g" \
            -e "s|http://security.debian.org|${APT_MIRROR%/}|g" \
            /etc/apt/sources.list.d/debian.sources; \
    fi \
    && apt-get -o Acquire::Queue-Mode=access update \
    && apt-get -o Acquire::Queue-Mode=access install -y --no-install-recommends \
        xvfb x11vnc fluxbox \
        wget ca-certificates curl \
        fonts-liberation chromium libatomic1 \
    && apt-get clean \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir \
        -i "${PIP_INDEX_URL:-https://pypi.org/simple}" \
        -r requirements.txt
COPY . .

# 2. 编写启动脚本：强制清理锁文件 -> Xvfb -> fluxbox -> x11vnc -> Python API
RUN echo '#!/bin/bash\n\
# 核心修复：强制清理 X11 残留锁文件\n\
rm -rf /tmp/.X1-lock /tmp/.X11-unix/X1\n\
\n\
# 1. 启动虚拟显示器\n\
Xvfb :1 -screen 0 1280x720x24 -ac +extension GLX +extension RANDR +render -noreset &\n\
sleep 2\n\
\n\
# 2. 启动轻量窗口管理器\n\
fluxbox >/dev/null 2>&1 &\n\
sleep 1\n\
\n\
# 3. 启动 x11vnc (默认 5901 端口，带密码，可通过 VNC_PORT 修改)\n\
x11vnc -display :1 -passwd "${VNC_PASS:-qwe123}" -forever -shared -rfbport "${VNC_PORT:-5901}" -q &\n\
\n\
# 4. 启动 Python API\n\
exec python app.py\n\
' > /app/entrypoint.sh && chmod +x /app/entrypoint.sh

# 默认 API 端口与 VNC 端口
EXPOSE 5000 5901
CMD ["/app/entrypoint.sh"]
