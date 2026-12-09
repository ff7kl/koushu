"""本地人工验收辅助脚本：需要额外安装 playwright，并有 Chromium。"""
import json
import os
from pathlib import Path
import sqlite3
import subprocess
import sys
import time
from urllib.request import urlopen

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / ".browser-tools"))
from playwright.sync_api import sync_playwright, expect

URL = "http://127.0.0.1:8502"
CHROME = Path(os.environ.get("ORAL_HISTORY_CHROME", str(Path(os.environ.get("LOCALAPPDATA", "")) / "ms-playwright/chromium-1223/chrome-win64/chrome.exe")))
if not CHROME.is_file():
    CHROME = None  # 未指定本机浏览器时，使用 playwright install chromium 安装的默认版本。
artifacts = ROOT / "artifacts"
artifacts.mkdir(exist_ok=True)
env = {k: v for k, v in os.environ.items() if "DEEPSEEK" not in k.upper()}


def start(server_env=None, entrypoint="app.py", cwd=ROOT, python=None):
    process = subprocess.Popen([str(python or os.environ.get("ORAL_HISTORY_PYTHON") or ROOT / ".venv/Scripts/python.exe"), "-m", "streamlit", "run", entrypoint,
                                "--server.address", "127.0.0.1", "--server.port", "8502", "--server.headless", "true"],
                               cwd=cwd, env=env if server_env is None else server_env, stdout=subprocess.DEVNULL, stderr=subprocess.STDOUT)
    for _ in range(60):
        if process.poll() is not None:
            raise RuntimeError("Streamlit 启动失败")
        try:
            with urlopen(URL + "/_stcore/health", timeout=1) as response:
                if response.status == 200:
                    return process
        except OSError:
            time.sleep(0.5)
    process.terminate()
    raise RuntimeError("启动超时")


if __name__ == "__main__":
    process = start()
    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(executable_path=str(CHROME) if CHROME else None, headless=True)
            page = browser.new_page(viewport={"width": 1440, "height": 1000})
            page.goto(URL)
            expect(page.get_by_role("heading", name="老街书摊的回忆（虚构示例）")).to_be_visible()
            page.get_by_role("tab", name="证据", exact=True).click()
            expect(page.get_by_role("heading", name="说法与证据")).to_be_visible()
            page.screenshot(path=str(artifacts / "evidence.png"), full_page=True)
            page.get_by_role("tab", name="写作", exact=True).click()
            expect(page.get_by_text("问题可核实", exact=True)).to_be_visible()
            page.screenshot(path=str(artifacts / "writing.png"), full_page=True)
            page.get_by_role("tab", name="采访", exact=True).click()
            name = "重启验收项目（虚构匿名）"
            question = "虚构社区书摊的营业时间可以通过哪些来源核实？"
            page.get_by_role("textbox", name="项目名称", exact=True).fill(name)
            page.get_by_role("textbox", name="调查问题", exact=True).fill(question)
            page.get_by_role("button", name="创建并打开项目").click()
            expect(page.get_by_role("heading", name=name, exact=True)).to_be_visible()
            expect(page.get_by_text(question, exact=True).first).to_be_visible()
            with sqlite3.connect(ROOT / "data/projects.sqlite3") as conn:
                row = conn.execute("SELECT id, name, question FROM projects WHERE name=? ORDER BY rowid DESC", (name,)).fetchone()
            assert row and row[2] == question
            page.screenshot(path=str(artifacts / "created.png"), full_page=True)
            browser.close()
            old_pid = process.pid
            process.terminate()
            process.wait(timeout=15)
            process = start()
            assert old_pid != process.pid
            browser = p.chromium.launch(executable_path=str(CHROME) if CHROME else None, headless=True)
            page = browser.new_page(viewport={"width": 1440, "height": 1000})
            page.goto(URL)
            page.get_by_role("combobox", name="重新打开项目").click()
            page.get_by_role("option", name=f"{name} · {row[0][:8]}", exact=True).click()
            expect(page.get_by_role("heading", name=name, exact=True)).to_be_visible()
            expect(page.get_by_text(question, exact=True).first).to_be_visible()
            expect(page.get_by_text(f"项目编号：{row[0]}", exact=True)).to_be_visible()
            page.screenshot(path=str(artifacts / "reopened.png"), full_page=True)
            assert page.get_by_test_id("stException").count() == 0
            browser.close()
            (artifacts / "acceptance.json").write_text(json.dumps({"passed": True, "project_id": row[0],
                "name": name, "question": question, "old_pid": old_pid, "new_pid": process.pid,
                "deepseek_environment_removed": True}, ensure_ascii=False, indent=2), encoding="utf-8")
            print("PASS: 三个工作区、新建、SQLite 核对、完全重启后重新打开、无 DeepSeek 密钥")
    finally:
        process.terminate()
        process.wait(timeout=15)
