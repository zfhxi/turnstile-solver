# 🛡️ Cloudflare Turnstile Solver (GUI + 原生 VNC 版)

这是一个专为绕过 Cloudflare Turnstile 验证码设计的 API 服务。针对 Cloudflare 对无头浏览器（Headless）的高强度检测，本项目通过 Docker 内置 Xvfb 虚拟桌面 和 x11vnc 服务，实现了“有头浏览器”在云端的稳定运行。



## ✨ 核心亮点
- **拒绝无头(Headless)**：在 Linux 服务器上模拟真实的图形桌面环境，完美通过 Cloudflare 指纹检测。
- **原生 VNC 监控**：支持通过 5901 端口 使用 VNC Viewer 等软件远程连接，实时监控破解过程，性能比 Web 版更流畅。
- **域名劫持技术**：在目标站点域名环境下加载验证插件，确保 Sitekey 匹配。
- **并发槽位管理**：支持多任务异步处理，每个任务拥有独立的浏览器环境。
- **零配置部署**：提供 Docker 一键镜像构建，免去 Linux 底层依赖安装烦恼。

---

## 🛠️ 安装与部署

### 方法一：使用 Docker 部署（推荐）

1. **克隆代码到本地**。
2. **构建镜像**：
   ```bash
   docker build -t turnstile-solver .
   ```
3. **启动容器**：

```bash
docker run -d \
  -p 5005:5000 \
  -p 5901:5901 \
  -e VNC_PASS=qwe123 \
  -e SOLVER_API_KEY=your_api_key \
  --shm-size=2gb \
  --restart always \
  --name solver-pro \
  turnstile-solver
```
注意：--shm-size=2gb 是必须的，否则 Chrome 容易崩溃。

`SOLVER_API_KEY` 为可选配置；不设置时接口不鉴权。设置后，调用接口需通过 `X-API-Key` 请求头、`Authorization: Bearer <key>`、JSON 中的 `clientKey`，或 GET 请求的 `key` 参数提供相同密钥。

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
sudo apt install -y xvfb x11vnc fluxbox

#启动环境 (建议写入启动脚本)
rm -rf /tmp/.X1-lock /tmp/.X11-unix/X1
Xvfb :1 -screen 0 1280x720x24 -ac +extension GLX +render -noreset &
export DISPLAY=:1
fluxbox &
x11vnc -display :1 -passwd your_password -forever -shared -rfbport 5901 &
```
------------

## 远程桌面监控 (VNC)
为了观察验证码破解过程或进行调试，你可以使用任何 VNC 客户端连接：

- VNC 软件：推荐使用 RealVNC Viewer, TightVNC 或 macOS 自带的屏幕共享。
- 连接地址：服务器IP:5901
- 验证密码：qwe123 (可通过 Docker 环境变量 VNC_PASS 自定义)


------------

##  📡 API 使用说明
#### 1.  提交验证任务
**接口：GET /turnstile 参数：**
- url: 目标网站地址
- sitekey: Turnstile 站点密钥
- action: 可选，Turnstile action，会写入验证组件的 `data-action`

**示例：**

```
curl "http://127.0.0.1:5000/turnstile?url=https://example.com&sitekey=3x00000000000000000000FF&action=login"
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
curl "http://127.0.0.1:5000/result?id=a1b2c3d4"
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
  docker exec -it <调用方容器名> sh -c 'curl -v --connect-timeout 5 http://<宿主机IP>:5005/result'
  ```
- **容器内无 `curl`（如精简 Python 镜像）时**：
  ```bash
  docker exec -it <调用方容器名> python3 -c "import socket; s=socket.create_connection(('<宿主机IP>', 5005), 5); print('TCP OK'); s.close()"
  ```

> **跨容器互通提示**：如果宿主机访问正常，但另一个 Docker 容器内报 `timed out`，通常是由于两个独立 Compose 项目位于不同 Docker 网桥，跨桥访问宿主机映射端口时被 Docker 的 `DOCKER-ISOLATION` 规则（或宿主机防火墙）拦截。
> 推荐创建共享外部网络（`docker network create solver-net`），让两个容器共同加入 `solver-net`，并通过容器名和内部端口 `http://<solver容器名>:5000` 直连（测试时将上述地址与端口替换为 `('<solver容器名>', 5000)`）。

### 3. 代理环境变量与 `NO_PROXY` 注意事项

如有需要（例如服务器直连目标网络较慢），可以为 `turnstile-solver` 容器配置代理环境变量来加快网络访问与求解速度。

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

- **IP 权重**：验证码的成功率与你的服务器 IP 质量高度相关。如果频繁报错，请考虑在 chrome_cmd 中挂载代理。

- **自定义密码**：在 Docker 启动命令中修改 -e VNC_PASS=yourpassword 即可保护你的 VNC 界面。

## ⚠️ 提醒
- **内存警告**：本工具运行真实的 Chrome 进程，内存占用较高。建议 VPS 配置至少为 2核2G。

- **合规性**：本工具仅限用于合法的自动化测试及学术研究，请勿用于非法活动。












