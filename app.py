import asyncio
import hmac
import html
import subprocess
import random
import os
import uuid
import time
import shutil
import re
import sys
import logging
from quart import Quart, request, jsonify
from playwright.async_api import async_playwright

# === 日志配置 ===
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s [%(levelname)s] %(message)s',
    datefmt='%H:%M:%S'
)
logger = logging.getLogger("TurnstileSolver")

app = Quart(__name__)

# 存储任务状态
tasks = {}

SOLVER_API_KEY = os.getenv("SOLVER_API_KEY", "").strip()
DEFAULT_SOLVER_TIMEOUT = 60
solver_semaphore = None
SUPPORTED_TASK_TYPES = {
    "turnstiletaskproxyless",
    "turnstiletask",
    "antiturnstiletaskproxyless",
}


def read_positive_int_env(name, default, max_value=None):
    raw = os.getenv(name)
    if raw is None or not raw.strip():
        return default
    try:
        value = int(raw)
    except ValueError:
        logger.warning("环境变量 %s=%r 不是有效整数，使用默认值 %s", name, raw, default)
        return default
    if value < 1 or (max_value is not None and value > max_value):
        logger.warning("环境变量 %s=%r 超出范围，使用默认值 %s", name, raw, default)
        return default
    return value


MAX_CONCURRENT_SOLVERS = read_positive_int_env("MAX_CONCURRENT_SOLVERS", 1)
SERVER_PORT = read_positive_int_env("SERVER_PORT", 5000, max_value=65535)


def build_turnstile_html(sitekey, action=""):
    escaped_sitekey = html.escape(str(sitekey), quote=True)
    action_attr = ""
    if action:
        escaped_action = html.escape(str(action), quote=True)
        action_attr = f' data-action="{escaped_action}"'
    return f"""
                <!DOCTYPE html><html><head><meta charset="UTF-8">
                <script src="https://challenges.cloudflare.com/turnstile/v0/api.js" async defer></script>
                <style>body{{margin:0;display:flex;justify-content:center;align-items:center;height:100vh;background:#fafafa;}}</style>
                </head><body><div class="cf-turnstile" data-sitekey="{escaped_sitekey}"{action_attr}></div></body></html>
                """


def api_error(error_code, error_description, status_code=200):
    return jsonify({
        "errorId": 1,
        "errorCode": error_code,
        "errorDescription": error_description,
        "status": "failed",
    }), status_code


def extract_api_key(payload=None):
    header_key = (request.headers.get("X-API-Key") or "").strip()
    if header_key:
        return header_key
    auth_header = (request.headers.get("Authorization") or "").strip()
    if auth_header.lower().startswith("bearer "):
        return auth_header[7:].strip()
    if isinstance(payload, dict):
        client_key = str(payload.get("clientKey") or "").strip()
        if client_key:
            return client_key
    return str(request.args.get("key") or "").strip()


def check_api_key(payload=None):
    if not SOLVER_API_KEY:
        return None
    provided = extract_api_key(payload)
    if provided and hmac.compare_digest(provided.encode("utf-8"), SOLVER_API_KEY.encode("utf-8")):
        return None
    return api_error("ERROR_INVALID_API_KEY", "Invalid API key", 401)


def resolve_task_timeout(timeout=None):
    return max(10, min(int(timeout or DEFAULT_SOLVER_TIMEOUT), 120))


async def run_solver_task(task_id, target_url, sitekey, action="", timeout=None):
    global solver_semaphore
    if solver_semaphore is None:
        solver_semaphore = asyncio.Semaphore(MAX_CONCURRENT_SOLVERS)

    remaining = tasks[task_id]["start_time"] + resolve_task_timeout(timeout) - time.time()
    if remaining <= 0:
        tasks[task_id]["status"] = "timeout"
        return

    try:
        await asyncio.wait_for(solver_semaphore.acquire(), timeout=remaining)
    except asyncio.TimeoutError:
        tasks[task_id]["status"] = "timeout"
        return

    try:
        await solver_instance.solve_logic(
            task_id,
            target_url,
            sitekey,
            action=action,
            timeout=timeout,
        )
    finally:
        solver_semaphore.release()


def start_solver_task(target_url, sitekey, action="", timeout=None):
    task_id = uuid.uuid4().hex[:16]
    tasks[task_id] = {
        "status": "processing",
        "start_time": time.time(),
        "url": target_url,
        "sitekey": sitekey,
        "action": action,
    }
    asyncio.create_task(run_solver_task(
        task_id,
        target_url,
        sitekey,
        action=action,
        timeout=timeout,
    ))
    return task_id


def task_result_payload(task_id, task):
    status = task.get("status")
    if status == "success":
        return {
            "errorId": 0,
            "errorCode": "",
            "errorDescription": "",
            "status": "ready",
            "taskId": task_id,
            "solution": {
                "token": task.get("token", ""),
            },
        }
    if status == "processing":
        return {
            "errorId": 0,
            "errorCode": "",
            "errorDescription": "",
            "status": "processing",
            "taskId": task_id,
        }
    if status == "timeout":
        return {
            "errorId": 1,
            "errorCode": "ERROR_CAPTCHA_UNSOLVABLE",
            "errorDescription": "Turnstile verification timed out",
            "status": "failed",
            "taskId": task_id,
        }
    return {
        "errorId": 1,
        "errorCode": "ERROR_CAPTCHA_UNSOLVABLE",
        "errorDescription": str(task.get("error") or "Turnstile verification failed"),
        "status": "failed",
        "taskId": task_id,
    }


class TurnstileSolver:
    def __init__(self):
        self.base_dir = os.path.join(os.getcwd(), "profiles")
        if os.path.exists(self.base_dir):
            shutil.rmtree(self.base_dir, ignore_errors=True)
        os.makedirs(self.base_dir, exist_ok=True)

    def get_chrome_path(self):
        if sys.platform == "win32":
            paths = [
                os.path.expandvars(r"%ProgramFiles%\Google\Chrome\Application\chrome.exe"),
                os.path.expandvars(r"%LocalAppData%\Google\Chrome\Application\chrome.exe")
            ]
        elif sys.platform == "linux":
            paths = ["/usr/bin/google-chrome", "/usr/bin/google-chrome-stable", "/usr/bin/chromium"]
        else:
            paths = ["/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"]
            
        for path in paths:
            if os.path.exists(path): return path
        return shutil.which("google-chrome")

    async def solve_logic(self, task_id, target_url, sitekey, action="", timeout=None):
        deadline = tasks[task_id]["start_time"] + resolve_task_timeout(timeout)
        if time.time() >= deadline:
            tasks[task_id]["status"] = "timeout"
            return

        executable_path = self.get_chrome_path()
        port = random.randint(10000, 20000)
        profile_path = os.path.join(self.base_dir, f"task_{task_id}")
        os.makedirs(profile_path, exist_ok=True)

        # 启动 Chrome 进程
        # 注意：在 Docker 环境中，DISPLAY=:1 由 entrypoint.sh 定义
        chrome_cmd = [
            executable_path,
            f"--remote-debugging-port={port}",
            f"--user-data-dir={profile_path}",
            "--disable-blink-features=AutomationControlled",
            "--window-size=1280,720",
            "--no-first-run",
            "--no-default-browser-check",
            "--no-sandbox",
            "--disable-setuid-sandbox",
            "--disable-dev-shm-usage",
            "--mute-audio"
        ]
        
        # 强制不使用 headless，依靠 Xvfb 运行
        proc = subprocess.Popen(chrome_cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        
        async with async_playwright() as p:
            browser = None
            try:
                # 尝试连接 CDP (增加重试逻辑确保稳定性)
                for _ in range(5):
                    try:
                        await asyncio.sleep(2)
                        browser = await p.chromium.connect_over_cdp(f"http://127.0.0.1:{port}")
                        break
                    except: continue
                
                if not browser: raise Exception("无法连接到 Chrome CDP 端口")

                page = await browser.contexts[0].new_page()
                await page.add_init_script("Object.defineProperty(navigator, 'webdriver', {get: () => undefined});")

                # 构造验证页面
                html_content = build_turnstile_html(sitekey, action)
                
                domain = target_url.replace("http://", "").replace("https://", "").split('/')[0]
                await page.route(re.compile(rf".*{re.escape(domain)}.*"), lambda route: route.fulfill(status=200, content_type="text/html", body=html_content))
                
                logger.info(f"[{task_id}] 正在域名 {domain} 下加载验证码（action={action or '-'}）...")
                await page.goto(target_url, wait_until="commit")
                await page.bring_to_front()

                # 探测与模拟点击
                while time.time() < deadline:
                    if page.is_closed(): break
                    
                    token = await page.input_value("[name=cf-turnstile-response]")
                    if token and len(token) > 30:
                        tasks[task_id].update({
                            "status": "success",
                            "token": token,
                            "elapsed_time": round(time.time() - tasks[task_id]["start_time"], 2)
                        })
                        logger.info(f"[{task_id}] 验证成功！耗时: {tasks[task_id]['elapsed_time']}s")
                        return

                    # 尝试物理点击复选框
                    try:
                        box = await page.locator(".cf-turnstile").bounding_box()
                        if box:
                            await page.mouse.click(box['x'] + 35, box['y'] + 32)
                    except: pass
                    
                    remaining = deadline - time.time()
                    if remaining <= 0: break
                    await asyncio.sleep(min(4, remaining))
                
                if tasks[task_id]["status"] == "processing":
                    tasks[task_id]["status"] = "timeout"
            except Exception as e:
                logger.error(f"[{task_id}] 错误: {e}")
                tasks[task_id].update({"status": "error", "error": str(e)})
            finally:
                if browser: await browser.close()
                proc.terminate()
                await asyncio.sleep(1)
                shutil.rmtree(profile_path, ignore_errors=True)

solver_instance = TurnstileSolver()

@app.route('/turnstile')
async def start_task():
    auth_error = check_api_key()
    if auth_error:
        return auth_error

    url, sitekey = request.args.get('url'), request.args.get('sitekey')
    if not url or not sitekey:
        return jsonify({"error": "Missing params"}), 400

    action = (request.args.get('action') or '').strip()
    task_id = start_solver_task(url, sitekey, action=action)
    return jsonify({"task_id": task_id})

@app.route('/result')
async def get_result():
    auth_error = check_api_key()
    if auth_error:
        return auth_error

    tid = request.args.get('id')
    task = tasks.get(tid)
    if not task: return jsonify({"error": "Not found"}), 404
    return jsonify(task)


@app.route('/createTask', methods=['POST'])
async def create_task():
    payload = await request.get_json(silent=True)
    if not isinstance(payload, dict):
        return api_error("ERROR_INVALID_REQUEST", "Request body must be a JSON object", 400)

    auth_error = check_api_key(payload)
    if auth_error:
        return auth_error

    task = payload.get("task")
    if not isinstance(task, dict):
        return api_error("ERROR_INVALID_REQUEST", "Missing task object", 400)

    task_type = str(task.get("type") or "").strip()
    if task_type and task_type.lower() not in SUPPORTED_TASK_TYPES:
        return api_error("ERROR_TASK_NOT_SUPPORTED", f"Unsupported task type: {task_type}", 400)

    target_url = str(task.get("websiteURL") or task.get("url") or "").strip()
    sitekey = str(task.get("websiteKey") or task.get("sitekey") or "").strip()
    action = str(task.get("action") or "").strip()
    if not target_url or not sitekey:
        return api_error("ERROR_INVALID_REQUEST", "websiteURL and websiteKey are required", 400)
    if not re.match(r"^https?://", target_url, re.IGNORECASE):
        return api_error("ERROR_INVALID_REQUEST", "websiteURL must start with http:// or https://", 400)

    timeout = task.get("timeout")
    if timeout is not None:
        try:
            timeout = max(10, min(int(timeout), 120))
        except (TypeError, ValueError):
            return api_error("ERROR_INVALID_REQUEST", "timeout must be an integer", 400)

    task_id = start_solver_task(target_url, sitekey, action=action, timeout=timeout)
    return jsonify({
        "errorId": 0,
        "errorCode": "",
        "errorDescription": "",
        "status": "processing",
        "taskId": task_id,
    })


@app.route('/getTaskResult', methods=['POST'])
async def get_task_result():
    payload = await request.get_json(silent=True)
    if not isinstance(payload, dict):
        return api_error("ERROR_INVALID_REQUEST", "Request body must be a JSON object", 400)

    auth_error = check_api_key(payload)
    if auth_error:
        return auth_error

    task_id = str(payload.get("taskId") or payload.get("task_id") or "").strip()
    if not task_id:
        return api_error("ERROR_INVALID_REQUEST", "taskId is required", 400)

    task = tasks.get(task_id)
    if not task:
        return api_error("ERROR_TASK_NOT_FOUND", "Task not found", 200)

    return jsonify(task_result_payload(task_id, task))


if __name__ == "__main__":
    logger.info("启动服务: 0.0.0.0:%s, 最大并发: %s", SERVER_PORT, MAX_CONCURRENT_SOLVERS)
    app.run(host="0.0.0.0", port=SERVER_PORT)
