FROM python:3.10-slim-bookworm

ENV DEBIAN_FRONTEND=noninteractive
ENV DISPLAY=:1
# 设置 VNC 密码环境变量
ENV VNC_PASS=qwe123

# 1. 安装核心组件 (Xvfb + x11vnc + fluxbox) 及多架构原生 Chromium (兼容 amd64 / arm64)
RUN apt-get update && apt-get install -y --no-install-recommends \
    xvfb x11vnc fluxbox \
    wget ca-certificates curl \
    fonts-liberation chromium libatomic1 && \
    apt-get clean && rm -rf /var/lib/apt/lists/*

WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -i https://pypi.tuna.tsinghua.edu.cn/simple \
        --trusted-host pypi.tuna.tsinghua.edu.cn \
         -r requirements.txt
COPY . .

# 2. 编写启动脚本：强制清理锁文件 -> 启动 Xvfb -> 设置密码 -> 启动 x11vnc
RUN echo '#!/bin/bash\n\
# 核心修复：强制清理 X11 残留锁文件\n\
rm -rf /tmp/.X1-lock /tmp/.X11-unix/X1\n\
\n\
# 1. 启动虚拟显示器\n\
Xvfb :1 -screen 0 1280x720x24 -ac +extension GLX +render -noreset &\n\
sleep 2\n\
\n\
# 2. 启动窗口管理器\n\
fluxbox &\n\
sleep 1\n\
\n\
# 3. 启动 x11vnc (5901 端口，带密码)\n\
# -passwd 指定密码，-rfbport 指定端口，-forever 保持运行\n\
x11vnc -display :1 -passwd "${VNC_PASS}" -forever -shared -rfbport 5901 &\n\
\n\
# 4. 启动 Python API\n\
python app.py\n\
' > /app/entrypoint.sh && chmod +x /app/entrypoint.sh

# 暴露 API 端口和 VNC 端口
EXPOSE 5000 5901
CMD ["/app/entrypoint.sh"]
