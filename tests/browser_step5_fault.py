"""已完成项目上的受控 API 故障演示；不会请求真实服务。"""
import json
import os
import sys
from browser_acceptance import ROOT, CHROME, URL, artifacts, start, sync_playwright, expect
from browser_step3 import select, tab
from browser_step5 import ready
sys.path.insert(0, str(ROOT))
import storage
import workflow as wf
import agent_service as service


if __name__ == "__main__":
    record = json.loads((artifacts / "step5-simulation.json").read_text(encoding="utf-8"))
    pid = record["project_id"]
    storage.DB_PATH = ROOT / record["database"]
    env = {k:v for k,v in os.environ.items() if "DEEPSEEK" not in k.upper()}
    env["ORAL_HISTORY_DB"] = str(storage.DB_PATH)
    before = wf.project_data(pid)
    failures = len(service.list_failures(pid))
    process = start(server_env=env, entrypoint="tests/fault_app.py")
    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(executable_path=str(CHROME) if CHROME else None, headless=True)
            page = browser.new_page(viewport={"width":1580,"height":1100})
            page.goto(URL)
            expect(page.get_by_role("heading", name="口述史探究与写作", exact=True)).to_be_visible()
            ready(page)
            select(page,"重新打开项目",record["name"]+" · "+pid[:8])
            page.get_by_test_id("stSidebar").get_by_text(service.DEEPSEEK,exact=True).click()
            ready(page)
            tab(page,"证据")
            for _ in range(2):
                page.get_by_role("button",name="运行 DeepSeek 智能体 / 重试",exact=True).click()
                ready(page)
                tab(page,"证据")
                expect(page.get_by_test_id("stAlertContentError").get_by_text("受控 API 故障：连接失败，可重试或切换模拟模式。",exact=True)).to_be_visible()
                assert wf.project_data(pid)==before
            assert len(service.list_failures(pid))==failures+2
            page.get_by_role("button",name="运行 DeepSeek 智能体 / 重试",exact=True).scroll_into_view_if_needed()
            page.screenshot(path=str(artifacts/"step5-controlled-failure.png"),full_page=True)
            page.get_by_test_id("stSidebar").get_by_text(service.SIMULATION,exact=True).click()
            ready(page)
            tab(page,"证据")
            page.get_by_role("button",name="运行模拟智能体",exact=True).click()
            ready(page)
            assert wf.project_data(pid)==before
            assert page.get_by_test_id("stAlertContentError").count()==0
            fresh_ids = []
            for _ in range(2):
                box = page.get_by_test_id("stExpander").filter(has=page.get_by_text("答辩演示（虚构匿名）",exact=True))
                if not box.get_by_role("button",name="开始一轮全新演示",exact=True).is_visible():
                    box.locator("summary").click()
                page.get_by_role("button",name="开始一轮全新演示",exact=True).click()
                ready(page)
                fresh = storage.list_projects()[0]
                fresh_ids.append(fresh["id"])
                clean = wf.project_data(fresh["id"])
                assert all(not clean[k] for k in ("sources","claims","drafts","tasks"))
                assert wf.project_data(pid)==before
            assert len(set(fresh_ids))==2
            page.get_by_role("heading",name=fresh["name"],exact=True).scroll_into_view_if_needed()
            page.screenshot(path=str(artifacts/"step5-demo-entry.png"),full_page=True)
            browser.close()
        (artifacts/"step5-fault.json").write_text(json.dumps({"passed":True,"real_api_call":False,"origin":"受控 API 请求失败，非真实响应","project_id":pid,"name":record["name"],"safe_failures":2,"existing_business_data_preserved":True,"retry_and_switch_verified":True,"repeat_demo_projects":fresh_ids},ensure_ascii=False,indent=2),encoding="utf-8")
        print("PASS: 受控 API 失败、重试、切换模拟、原材料证据稿件待办完整保留；非真实调用")
    finally:
        process.terminate()
        process.wait(timeout=15)
