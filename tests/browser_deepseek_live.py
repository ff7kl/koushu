"""可选真实联调：仅在安全配置密钥后运行；无密钥时不发送请求。"""
import json
import os
import sys
from uuid import uuid4
from browser_acceptance import ROOT, CHROME, URL, artifacts, start, sync_playwright, expect
from browser_step3 import select, settle, tab
sys.path.insert(0, str(ROOT))
from deepseek_client import load_config
import agent_service as service
import storage
import workflow as wf


if __name__ == "__main__":
    config = load_config()
    if not config.api_key:
        print("真实 DeepSeek 联调待验收：未配置密钥，没有发出 API 请求。")
        sys.exit(0)
    storage.initialize()
    service.initialize()
    resume = "--continue-revision" in sys.argv
    if resume:
        previous = json.loads((artifacts / "step4-live.json").read_text(encoding="utf-8"))
        pid, name = previous["project_id"], previous["name"]
        if not pid.startswith("live-deepseek-"):
            raise ValueError("只能续接虚构匿名真实联调项目。")
    else:
        pid = "live-deepseek-" + str(uuid4())
        name = "真实API联调（虚构匿名材料）" + pid[-6:]
        service.seed_demo(pid, name)
    first = wf.project_data(pid)["claims"][0]
    prior_failures = len(service.list_failures(pid))
    process = start(server_env=os.environ.copy())
    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(executable_path=str(CHROME) if CHROME else None, headless=True)
            page = browser.new_page(viewport={"width": 1580, "height": 1100})
            page.goto(URL)
            expect(page.get_by_role("heading", name="口述史探究与写作", exact=True)).to_be_visible()
            select(page, "重新打开项目", name + " · " + pid[:8])
            page.get_by_text("DeepSeek 模式", exact=True).click()
            page.wait_for_timeout(700)
            settle(page)

            def run(workspace):
                tab(page, workspace)
                page.get_by_role("button", name="运行 DeepSeek 智能体 / 重试", exact=True).click()
                page.wait_for_timeout(1000)
                expect(page.get_by_test_id("stStatusWidget")).not_to_be_visible(timeout=210000)
                expect(page.get_by_test_id("stAlertContentError")).to_have_count(0)
                tab(page, workspace)

            if not resume:
                run("采访")
                tab(page, "证据")
                select(page, "模拟核对的说法", first["statement"])
                run("证据")
                page.get_by_role("button", name="确认建议：需补证", exact=True).last.click()
                page.wait_for_timeout(700)
                settle(page)
                run("写作")
                page.get_by_role("button", name="确认建议：需改写", exact=True).last.click()
                page.wait_for_timeout(700)
                settle(page)
            tab(page, "写作")
            data = wf.project_data(pid)
            held = data["claims"][1]
            original = data["drafts"][0]
            if len(data["drafts"]) == 1:
                page.get_by_role("textbox", name="稿件内容", exact=True).fill("据校刊记载，2012年已举办校园读书节。开办年份仍待确认。")
                page.get_by_role("combobox", name="本版本引用的说法", exact=True).click()
                page.get_by_role("option", name=held["statement"] + " · " + held["id"], exact=True).click()
                page.keyboard.press("Escape")
                page.get_by_role("button", name="保存为独立新版本", exact=True).click()
                page.wait_for_timeout(700)
                settle(page)
                tab(page, "写作")
            revised = wf.project_data(pid)["drafts"][-1]
            if next(t for t in wf.project_data(pid)["tasks"] if t["kind"] == "需改写")["state"] == "待改写":
                select(page, "已保存的修订版本", f'{revised["version"]} · {revised["id"]}')
                page.get_by_role("textbox", name="修订说明", exact=True).fill("自行缩小表述范围，删除首次并注明开办年份待确认。")
                page.get_by_role("button", name="标记为待复核", exact=True).click()
                page.wait_for_timeout(700)
                settle(page)
            tab(page, "写作")
            select(page, "模拟检查的稿件版本", f'版本 {revised["version"]} · {revised["id"]}')
            run("写作")
            runs = service.list_runs(pid)
            assert {r["role"] for r in runs} == set(service.ROLE_FUNCTIONS)
            assert all(r["mode"] == service.DEEPSEEK for r in runs)
            assert {t["kind"] for t in wf.project_data(pid)["tasks"]} >= {"需补证", "需改写"}
            assert len(service.list_failures(pid)) == prior_failures
            evaluation = runs[-1]["output"]
            assert runs[-1]["role"] == "形成性评价员"
            assert next(f["result"] for f in evaluation["findings"] if "result" in f) == "可提交"
            assert evaluation["draft_id"] == revised["id"]
            assert wf.project_data(pid)["drafts"][0]["content"] == original["content"]
            assert next(t for t in wf.project_data(pid)["tasks"] if t["kind"] == "需改写")["state"] == "待复核"
            page.get_by_role("heading", name="DeepSeek 协作记录", exact=True).scroll_into_view_if_needed()
            page.screenshot(path=str(artifacts / "step4-live-handoffs.png"), full_page=True)
            browser.close()
        result = {"real_api_call": True, "passed": True, "model": config.model, "project_id": pid, "name": name,
                  "runs": [{k: r[k] for k in ("id", "role", "mode", "model", "validation_state", "parent_id")} for r in runs],
                  "source_ids": [s["id"] for s in wf.project_data(pid)["sources"]], "original_draft": original["id"],
                  "revised_draft": revised["id"], "revised_evaluation": evaluation, "manual_review_state": "待复核"}
        result["prior_intercepted_failures"] = prior_failures
        (artifacts / "step4-live.json").write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
        print("PASS: 真实 DeepSeek 五角色浏览器联调及人工确认补证/改写回退。")
    finally:
        process.terminate()
        process.wait(timeout=15)
