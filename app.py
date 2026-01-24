import asyncio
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

    async def solve_logic(self, task_id, target_url, sitekey):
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
                html_content = f"""
                <!DOCTYPE html><html><head><meta charset="UTF-8">
                <script src="https://challenges.cloudflare.com/turnstile/v0/api.js" async defer></script>
                <style>body{{margin:0;display:flex;justify-content:center;align-items:center;height:100vh;background:#fafafa;}}</style>
                </head><body><div class="cf-turnstile" data-sitekey="{sitekey}"></div></body></html>
                """
                
                domain = target_url.replace("http://", "").replace("https://", "").split('/')[0]
                await page.route(re.compile(f".*{domain}.*"), lambda route: route.fulfill(status=200, content_type="text/html", body=html_content))
                
                logger.info(f"[{task_id}] 正在域名 {domain} 下加载验证码...")
                await page.goto(target_url, wait_until="commit")
                await page.bring_to_front()

                # 探测与模拟点击
                for i in range(20):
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
                    
                    await asyncio.sleep(4)
                
                tasks[task_id]["status"] = "timeout"
            except Exception as e:
                logger.error(f"[{task_id}] 错误: {e}")
                tasks[task_id]["status"] = "error"
            finally:
                if browser: await browser.close()
                proc.terminate()
                await asyncio.sleep(1)
                shutil.rmtree(profile_path, ignore_errors=True)

solver_instance = TurnstileSolver()

@app.route('/turnstile')
async def start_task():
    url, sitekey = request.args.get('url'), request.args.get('sitekey')
    if not url or not sitekey:
        return jsonify({"error": "Missing params"}), 400

    tid = str(uuid.uuid4())[:8]
    tasks[tid] = {"status": "processing", "start_time": time.time()}
    asyncio.create_task(solver_instance.solve_logic(tid, url, sitekey))
    return jsonify({"task_id": tid})

@app.route('/result')
async def get_result():
    tid = request.args.get('id')
    task = tasks.get(tid)
    if not task: return jsonify({"error": "Not found"}), 404
    return jsonify(task)

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000)
