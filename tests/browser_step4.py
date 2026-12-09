"""无密钥的真实页面验收：模拟运行、DeepSeek 缺配置失败、重试与模式切换。"""
import json
import sys
from uuid import uuid4
from browser_acceptance import ROOT, CHROME, URL, artifacts, start, sync_playwright, expect
from browser_step3 import select, settle, tab
sys.path.insert(0, str(ROOT))
import storage
import workflow as wf
import agent_service as service
from deepseek_client import load_config


if __name__ == "__main__":
    if load_config(environ={}).api_key:
        sys.exit("该无密钥测试不读取已有密钥。请改用 browser_deepseek_live.py 进行真实联调。")
    storage.initialize()
    service.initialize()
    pid = "browser-step4-" + str(uuid4())
    name = "第4步无密钥验收（虚构匿名）" + pid[-6:]
    service.seed_demo(pid, name)
    before = wf.project_data(pid)
    process = start()
    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(executable_path=str(CHROME) if CHROME else None, headless=True)
            page = browser.new_page(viewport={"width": 1580, "height": 1100})
            page.goto(URL)
            expect(page.get_by_role("heading", name="口述史探究与写作", exact=True)).to_be_visible()
            select(page, "重新打开项目", name + " · " + pid[:8])
            page.get_by_role("button", name="运行模拟智能体", exact=True).click()
            page.wait_for_timeout(1000)
            settle(page)
            tab(page, "采访")
            assert len(service.list_runs(pid)) == 3
            assert all(r["mode"] == service.SIMULATION for r in service.list_runs(pid))
            page.get_by_test_id("stSidebar").get_by_text("DeepSeek 模式", exact=True).click()
            page.wait_for_timeout(700)
            settle(page)
            tab(page, "采访")
            page.get_by_role("button", name="运行 DeepSeek 智能体 / 重试", exact=True).click()
            page.wait_for_timeout(700)
            settle(page)
            tab(page, "采访")
            expect(page.get_by_test_id("stAlertContentError").get_by_text("未配置服务端 DeepSeek 密钥。请配置后重试，或切换模拟模式。", exact=True)).to_be_visible()
            assert service.list_failures(pid)[-1]["code"] == "missing_key"
            assert wf.project_data(pid) == before
            page.get_by_role("button", name="运行 DeepSeek 智能体 / 重试", exact=True).click()
            page.wait_for_timeout(700)
            settle(page)
            assert len(service.list_failures(pid)) == 2
            assert len(service.list_runs(pid)) == 3
            page.screenshot(path=str(artifacts / "step4-missing-key.png"), full_page=True)
            page.get_by_test_id("stSidebar").get_by_text("模拟模式", exact=True).click()
            page.wait_for_timeout(700)
            settle(page)
            tab(page, "采访")
            page.get_by_role("button", name="运行模拟智能体", exact=True).click()
            page.wait_for_timeout(700)
            settle(page)
            assert len(service.list_runs(pid)) == 6
            assert not page.get_by_test_id("stException").count()
            browser.close()
        (artifacts / "step4-browser.json").write_text(json.dumps({"passed": True, "real_api_call": False,
            "name": name, "project_id": pid, "no_key_simulation_runs": 6, "safe_missing_key_failures": 2,
            "business_data_preserved": wf.project_data(pid) == before}, ensure_ascii=False, indent=2), encoding="utf-8")
        print("PASS: 无密钥模拟运行、DeepSeek 配置失败与重试、切回模拟、原数据保留；非真实 API 联调")
    finally:
        process.terminate()
        process.wait(timeout=15)
