# 🛡️ Cloudflare Turnstile Solver (Xvfb + VNC 有头版)

这是一个专为绕过 Cloudflare Turnstile 验证码设计的 API 服务。针对 Cloudflare 对无头浏览器（Headless）的高强度检测，本项目通过 Docker 内置 Xvfb 虚拟桌面、轻量窗口管理器 fluxbox 和 x11vnc 运行有头 Chromium，实现了“有头浏览器”在云端的运行。



## ✨ 核心亮点
- **拒绝无头(Headless)**：在 Linux 服务器上模拟有头图形环境；实际通过率仍取决于 GPU/桌面环境与出口质量。
- **原生 VNC 监控**：通过 5901 端口（可通过 `VNC_PORT` 修改）使用 VNC Viewer 等软件远程查看验证码求解过程。
- **轻量运行**：仅保留 Xvfb、fluxbox、x11vnc 与 Debian Chromium，不安装完整桌面环境。
- **域名劫持技术**：在目标站点域名环境下加载验证插件，确保 Sitekey 匹配。
- **并发槽位管理**：默认最多同时运行 1 个浏览器任务，可通过 `MAX_CONCURRENT_SOLVERS` 环境变量调整；超出自动排队，任务超时仍从创建时间起算。
- **零配置部署**：提供 Docker 一键镜像构建，免去 Linux 底层依赖安装烦恼。

---

## 🛠️ 安装与部署

### 方法一：使用 Docker 部署（推荐）

1. **克隆代码到本地**。
2. **构建镜像**（默认使用清华 APT/PyPI 镜像源）：
   ```bash
   docker build -t turnstile-solver .
   ```
   如需改用官方源，可覆盖构建参数：
   ```bash
   docker build \
     --build-arg APT_MIRROR= \
     --build-arg PIP_INDEX_URL=https://pypi.org/simple \
     -t turnstile-solver .
   ```
3. **启动容器**：

```bash
docker run -d \
  -p 5005:5000 \
  -p 5901:5901 \
  -e VNC_PASS=qwe123 \
  -e VNC_PORT=5901 \
  -e SOLVER_API_KEY=your_api_key \
  -e MAX_CONCURRENT_SOLVERS=1 \
  -e SERVER_PORT=5000 \
  --shm-size=2gb \
  --restart always \
  --name solver-pro \
  turnstile-solver
```
注意：--shm-size=2gb 是必须的，否则 Chrome 容易崩溃。

`SOLVER_API_KEY` 为可选配置；不设置时接口不鉴权。设置后，调用接口需通过 `X-API-Key` 请求头、`Authorization: Bearer <key>`、JSON 中的 `clientKey`，或 GET 请求的 `key` 参数提供相同密钥。

`MAX_CONCURRENT_SOLVERS` 为最大并发浏览器任务数，默认 `1`；`SERVER_PORT` 为容器内服务监听端口，默认 `5000`；`VNC_PORT` 为 VNC 监听端口，默认 `5901`。如修改 `SERVER_PORT` 或 `VNC_PORT`，请同步调整 `-p` 映射，例如 `-e SERVER_PORT=8080 -p 5005:8080 -e VNC_PORT=5902 -p 5902:5902`。

如使用仓库内的 `compose.yaml`，执行 `docker compose up -d --build` 即可按当前 Dockerfile 构建并启动；也可用环境变量覆盖默认值，例如 `MAX_CONCURRENT_SOLVERS=2 SERVER_PORT=8080 VNC_PORT=5902 docker compose up -d --build`。

### GitHub Actions 发布 Docker Hub 镜像

1. 在 GitHub 仓库的 `Settings → Secrets and variables → Actions` 中添加 Repository secret：`DOCKERHUB_USERNAME` 和 `DOCKERHUB_TOKEN`（建议使用 Docker Hub Read & Write Token）。
2. 打开 GitHub 仓库的 `Actions` 页面，选择 `Build and Push Docker Hub Image`，点击 `Run workflow`。
3. Workflow 会使用官方 APT/PyPI 源，构建并推送 `linux/amd64`、`linux/arm64` 多架构镜像，标签为 `<DOCKERHUB_USERNAME>/turnstile-solver:beta` 和 `<DOCKERHUB_USERNAME>/turnstile-solver:<commit short id>`，并使用 `<DOCKERHUB_USERNAME>/turnstile-solver:buildcache` 保存构建缓存。

------------


### 方法二：本地开发部署 (Windows)
1. 安装依赖：pip install quart playwright
2. 运行脚本：python app.py
3. 确保你的电脑安装了 Chrome，脚本会自动调用。Linux需要安装桌面环境。

- 补充：Linux 服务器 (Ubuntu/Debian) 安装 Chrome 运行环境及依赖：

```
wget [https://dl.google.com/linux/direct/google-chrome-stable_current_amd64.deb](https://dl.google.com/linux/direct/google-chrome-stable_current_amd64.deb)
sudo apt install -y ./google-chrome-stable_current_amd64.deb
#安装底层依赖
sudo apt install -y libnss3 libatk1.0-0 libatk-bridge2.0-0 libxcomposite1 libxdamage1 libxrandr2 libgbm1 libpango-1.0-0 libcairo2 libasound2
```

- 补充：Linux 服务器 (Ubuntu/Debian)  安装图形环境
```
#安装图形底层
sudo apt install -y xvfb x11vnc fluxbox chromium

#启动环境 (建议写入启动脚本)
rm -rf /tmp/.X1-lock /tmp/.X11-unix/X1
Xvfb :1 -screen 0 1280x720x24 -ac +extension GLX +extension RANDR +render -noreset &
export DISPLAY=:1
fluxbox &
x11vnc -display :1 -passwd your_password -forever -shared -rfbport "${VNC_PORT:-5901}" -q &
```
------------

## 🖥️ 远程桌面监控 (VNC)

容器默认在 `5901` 端口启动 x11vnc，可通过环境变量 `VNC_PORT` 修改监听端口，并使用 RealVNC Viewer、TightVNC 或系统自带屏幕共享连接：

- 连接地址：`服务器IP:5901`
- 默认密码：`qwe123`，可通过环境变量 `VNC_PASS` 修改
- 监听端口：默认 `5901`，可通过 `VNC_PORT` 修改，并同步调整 Docker 端口映射
- 生产环境建议仅通过 SSH 隧道或防火墙白名单访问 VNC 端口，并务必修改默认密码

------------

##  📡 API 使用说明
#### 1.  提交验证任务
**接口：GET /turnstile 参数：**
- url: 目标网站地址
- sitekey: Turnstile 站点密钥
- action: 可选，Turnstile action，会写入验证组件的 `data-action`

**示例：**

```
curl "http://127.0.0.1:5005/turnstile?url=https://example.com&sitekey=3x00000000000000000000FF&action=login"
```
**响应：**
```
{"task_id": "a1b2c3d4"}
```
#### 2. 查询验证结果
**接口：GET /result 参数：**

- id: 任务 ID

**示例：**

```
curl "http://127.0.0.1:5005/result?id=a1b2c3d4"
```
**响应：**

JSON
```
{
  "status": "success",
  "token": "0.asdfghjkl...",
  "elapsed_time": 15.4
}
```

#### 3. Capsolver / 2Captcha 风格兼容接口

同时提供 Capsolver / 2Captcha 风格的异步接口。

**POST `/createTask`**

请求：

```json
{
  "clientKey": "your_api_key",
  "task": {
    "type": "TurnstileTaskProxyless",
    "websiteURL": "https://example.com/login",
    "websiteKey": "3x00000000000000000000FF",
    "action": "login",
    "timeout": 60
  }
}
```

响应：

```json
{
  "errorId": 0,
  "errorCode": "",
  "errorDescription": "",
  "status": "processing",
  "taskId": "a1b2c3d4e5f60708"
}
```

**POST `/getTaskResult`**

请求：

```json
{
  "clientKey": "your_api_key",
  "taskId": "a1b2c3d4e5f60708"
}
```

处理中：

```json
{
  "errorId": 0,
  "errorCode": "",
  "errorDescription": "",
  "status": "processing",
  "taskId": "a1b2c3d4e5f60708"
}
```

完成：

```json
{
  "errorId": 0,
  "errorCode": "",
  "errorDescription": "",
  "status": "ready",
  "taskId": "a1b2c3d4e5f60708",
  "solution": {
    "token": "0.asdfghjkl..."
  }
}
```

失败：

```json
{
  "errorId": 1,
  "errorCode": "ERROR_CAPTCHA_UNSOLVABLE",
  "errorDescription": "Turnstile verification timed out",
  "status": "failed",
  "taskId": "a1b2c3d4e5f60708"
}
```

说明：

- `task.type` 支持 `TurnstileTaskProxyless`、`TurnstileTask`、`AntiTurnstileTaskProxyLess`，未填写时可省略。
- `task.action` 为可选字段，会传递给 Turnstile 组件（如 `login`）。
- `task.timeout` 为任务整体超时（从创建任务起算），单位秒，范围 `10-120`，默认 `60`。
- 服务默认最多同时运行 1 个浏览器任务，可通过 `MAX_CONCURRENT_SOLVERS` 调整；超出任务会等待并发槽位，任务超时仍从创建任务时起算。
- `websiteURL` 支持别名 `url`，`websiteKey` 支持别名 `sitekey`，`taskId` 支持别名 `task_id`。
- 常见错误码：`ERROR_INVALID_API_KEY`（401）、`ERROR_INVALID_REQUEST`（400）、`ERROR_TASK_NOT_SUPPORTED`（400）、`ERROR_TASK_NOT_FOUND`（HTTP 200，`errorId=1`）、`ERROR_CAPTCHA_UNSOLVABLE`。

------------


## 🩺 服务诊断与网络配置

### 1. 诊断服务是否搭建成功及可访问

在部署宿主机上执行以下命令检查服务监听与可达性：

```bash
# 本机回环测试
curl -i --connect-timeout 5 http://127.0.0.1:5005/result

# 宿主机局域网 IP 测试
curl -i --connect-timeout 5 http://<宿主机IP>:5005/result
```

- **正常现象**：立即返回 HTTP `404`（未设置 `SOLVER_API_KEY`）或 HTTP `401`（已设置 `SOLVER_API_KEY`），表示服务已正常运行且端口可达。
- **异常现象**：返回 `Connection refused` 说明容器未运行或端口未映射；返回 `timed out` 说明被防火墙拦截或目标 IP 不可达。

### 2. 判断其他 Docker 容器是否能访问本服务

在调用方容器内部测试连通性：

- **容器内有 `curl` 时**：
  ```bash
  docker exec -it <调用方容器名> sh -c 'curl -v --connect-timeout 5 http://host.docker.internal:5005/result'
  ```
- **容器内无 `curl`（如精简 Python 镜像）时**：
  ```bash
  docker exec -it <调用方容器名> python3 -c "
    import urllib.error
    import urllib.request
    try:
        with urllib.request.urlopen('http://host.docker.internal:5005/result', timeout=5) as r:
            print(r.status, r.reason)
    except urllib.error.HTTPError as e:
        print(e.code, e.reason, e.headers.get('server'))
    "
  ```

> **跨容器互通提示**：如果宿主机访问正常，但另一个 Docker 容器内报 `timed out`，通常是由于两个独立 Compose 项目位于不同 Docker 网桥，跨桥访问宿主机映射端口时被 Docker 的 `DOCKER-ISOLATION` 规则（或宿主机防火墙）拦截。
> 推荐创建共享外部网络（`docker network create solver-net`），让两个容器共同加入 `solver-net`，并通过容器名和内部端口 `http://<solver容器名>:5000` 直连（测试时将上述地址与端口替换为 `('<solver容器名>', 5000)`）。

### 3. 代理环境变量与 `NO_PROXY` 注意事项（默认关闭）

仓库内的 `compose.yaml` 默认不配置代理。如确有需要（例如服务器直连目标网络较慢），可以为 `turnstile-solver` 容器配置代理环境变量；配置后需先确认代理可正常访问 `challenges.cloudflare.com` 及其质询子域，并验证 Turnstile 可以正常产出 token。

配置代理（或宿主机 Docker 全局自动注入代理）时，**务必在 `NO_PROXY` 和 `no_proxy` 中显式包含字面量 `127.0.0.1`**：

```yaml
environment:
  - HTTP_PROXY=http://<代理IP>:<端口>
  - HTTPS_PROXY=http://<代理IP>:<端口>
  - http_proxy=http://<代理IP>:<端口>
  - https_proxy=http://<代理IP>:<端口>
  - NO_PROXY=127.0.0.1,localhost,127.0.0.0/8,10.0.0.0/8,172.16.0.0/12,192.168.0.0/16
  - no_proxy=127.0.0.1,localhost,127.0.0.0/8,10.0.0.0/8,172.16.0.0/12,192.168.0.0/16
```

- **原因**：Playwright 内置的 Node.js 驱动不支持 `NO_PROXY` 中的 CIDR 网段写法（`127.0.0.0/8`），只识别字面量 `127.0.0.1` 或 `localhost`。如果缺少 `127.0.0.1`，Playwright 连接容器本地浏览器 CDP 端口（`http://127.0.0.1:<port>` / `ws://127.0.0.1:<port>`）时会被误转发至代理服务器并返回 `502`，导致报错 `无法连接到 Chrome CDP 端口`。

------------


## 💡 提示与技巧
- **超时控制**：默认超时为 60 秒；`/createTask` 的 `task.timeout` 可在 10-120 秒间调整。

- **并发限制**：默认最多同时运行 1 个任务，可通过环境变量 `MAX_CONCURRENT_SOLVERS` 调整，超出后自动排队。

- **IP 权重**：验证码的成功率与你的服务器 IP 质量高度相关。建议使用可稳定访问 Cloudflare 质询域名的干净出口。

## ⚠️ 提醒
- **内存警告**：本工具运行真实的 Chromium 进程，建议 VPS 配置至少为 2核2G；并发数越大，内存占用越高，请根据内存容量调整 `MAX_CONCURRENT_SOLVERS`。

- **合规性**：本工具仅限用于合法的自动化测试及学术研究，请勿用于非法活动。












