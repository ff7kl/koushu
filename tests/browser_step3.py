"""五角色模拟的真实页面验收；虚构夹具通过原工作流保存，不预置任何角色输出。"""
import json
import re
import sys
from uuid import uuid4
from browser_acceptance import ROOT, CHROME, URL, artifacts, start, sync_playwright, expect
from browser_step2 import db, select as old_select
sys.path.insert(0, str(ROOT))
import storage
import workflow as wf
import agent_service as service


def tab(page, name):
    expect(page.get_by_role("tab", name=name, exact=True)).to_have_count(1, timeout=30000)
    page.get_by_role("tab", name=name, exact=True).click()


def settle(page):
    expect(page.get_by_test_id("stStatusWidget")).not_to_be_visible(timeout=30000)
    expect(page.locator('[data-stale="true"]')).to_have_count(0, timeout=30000)


def select(page, label, option):
    settle(page)
    old_select(page, label, option)
    settle(page)


def click_saved(page, name):
    active = page.locator('[role="tab"][aria-selected="true"]').inner_text()
    if name.startswith("确认建议："):
        kind = name.split("：", 1)[1]
        run = next(r for r in reversed(service.list_runs(pid)) if any(s["kind"] == kind for s in r["output"]["suggestions"]))
        header = f'{run["role"]} → {"、".join(run["output"]["recipients"])} · {run["id"]}'
        box = page.get_by_test_id("stExpander").filter(has=page.get_by_text(header, exact=True))
        if not box.get_by_role("button", name=name, exact=True).is_visible():
            box.locator("summary").click()
    page.get_by_role("button", name=name, exact=True).last.click()
    page.wait_for_timeout(1000)
    settle(page)
    expect(page.get_by_text(re.compile(r"^已保存。"))).to_be_visible()
    tab(page, active)
    assert page.get_by_test_id("stException").count() == 0


if __name__ == "__main__":
    storage.initialize()
    service.initialize()
    pid = "browser-step3-" + str(uuid4())
    name = "第3步协作验收（虚构匿名）" + pid[-6:]
    service.seed_demo(pid, name)
    initial = wf.project_data(pid)
    first, held, vague = initial["claims"]
    original = initial["drafts"][0]
    process = start()
    pids = [process.pid]
    try:
        with sync_playwright() as p:
            def open_project():
                browser = p.chromium.launch(executable_path=str(CHROME) if CHROME else None, headless=True)
                page = browser.new_page(viewport={"width": 1580, "height": 1100})
                page.goto(URL)
                expect(page.get_by_role("heading", name="口述史探究与写作", exact=True)).to_be_visible()
                select(page, "重新打开项目", name + " · " + pid[:8])
                expect(page.get_by_role("heading", name=name, exact=True)).to_be_visible()
                return browser, page

            browser, page = open_project()
            click_saved(page, "运行模拟智能体")
            assert {r["role"] for r in service.list_runs(pid)} == {"访谈策划员", "访谈复核员"}
            # 复核员含糊回忆 → 策划员。确认后使用原补访接口；重复点击不重复创建。
            click_saved(page, "确认建议：需补访")
            click_saved(page, "确认建议：需补访")
            assert len(wf.project_data(pid)["tasks"]) == 1
            tab(page, "证据")
            select(page, "模拟核对的说法", first["statement"])
            click_saved(page, "运行模拟智能体")
            click_saved(page, "确认建议：需补证")
            click_saved(page, "确认建议：需补证")
            tasks = wf.project_data(pid)["tasks"]
            supplement = next(t for t in tasks if t["kind"] == "需补证")
            assert len(tasks) == 2
            # 采用限定已有记载的写作选择：相同“首次”句子进入改写，不生成第二条补证。
            tab(page, "写作")
            click_saved(page, "运行模拟智能体")
            click_saved(page, "确认建议：需改写")
            rewrite = next(t for t in wf.project_data(pid)["tasks"] if t["kind"] == "需改写")
            assert len(wf.project_data(pid)["tasks"]) == 3
            all_roles = {r["role"] for r in service.list_runs(pid)}
            assert len(all_roles) == 5
            page.get_by_role("heading", name="模拟协作记录", exact=True).scroll_into_view_if_needed()
            page.screenshot(path=str(artifacts / "step3-handoffs.png"), full_page=True)
            browser.close()
            process.terminate()
            process.wait(timeout=15)
            process = start()
            pids.append(process.pid)
            browser, page = open_project()
            tab(page, "证据")
            pending = page.get_by_test_id("stExpander").filter(has=page.get_by_text(f'需补证 · 待处理 · {supplement["id"]}', exact=True))
            pending.get_by_role("textbox", name="新材料匿名来源", exact=True).fill("筹备记录（虚构匿名）")
            pending.get_by_role("textbox", name="新材料原文", exact=True).fill("活动筹备记录：校园读书节首次举办于2012年。")
            pending.get_by_role("textbox", name="材料提交说明", exact=True).fill("重启后补充首次记录，仍须人工核查真实性。")
            pending.get_by_role("button", name="提交新材料", exact=True).click()
            page.wait_for_timeout(1000)
            settle(page)
            tab(page, "证据")
            material = next(t for t in wf.project_data(pid)["tasks"] if t["id"] == supplement["id"])
            assert material["state"] == "材料已提交", material
            new_sid = material["events"][-1]["source_id"]
            (artifacts / "step3-restart-page.txt").write_text(page.locator("body").inner_text(), encoding="utf-8")
            page.screenshot(path=str(artifacts / "step3-restart-page.png"), full_page=True)
            pending = page.get_by_test_id("stExpander").filter(has=page.get_by_text(f'需补证 · 材料已提交 · {supplement["id"]}', exact=True))
            pending.get_by_role("button", name="返回原说法核对", exact=True).click()
            page.wait_for_timeout(700)
            settle(page)
            tab(page, "证据")
            expect(page.get_by_role("textbox", name="待核对的说法", exact=True)).to_have_value(first["statement"])
            page.get_by_text("关联此来源", exact=True).nth(2).click()
            page.get_by_role("textbox", name="材料支持范围（能支持什么、不能支持什么）", exact=True).nth(2).fill("支持首次年份2012；与校刊的已举办记录对应。")
            click_saved(page, "保存说法与核对结果")
            pending.get_by_role("textbox", name="重新核对的处理结果", exact=True).fill("补证记录已关联回原说法。")
            pending.get_by_role("button", name="完成重新核对", exact=True).click()
            page.wait_for_timeout(1000)
            settle(page)
            tab(page, "证据")
            select(page, "模拟核对的说法", first["statement"])
            click_saved(page, "运行模拟智能体")
            latest = service.list_runs(pid)[-1]
            assert latest["output"]["findings"][0]["advice"] == "继续写作"
            click_saved(page, "确认保存核对结果")
            # 学生手动保存缩小表述范围的修订稿；旧稿引用不受首次说法更新影响。
            tab(page, "写作")
            page.get_by_role("textbox", name="稿件内容", exact=True).fill("校刊记载，2012年已举办校园读书节。开办年份仍待确认。")
            page.get_by_role("combobox", name="本版本引用的说法", exact=True).click()
            page.get_by_role("option", name=held["statement"] + " · " + held["id"], exact=True).click()
            page.keyboard.press("Escape")
            click_saved(page, "保存为独立新版本")
            revised = wf.project_data(pid)["drafts"][-1]
            select(page, "已保存的修订版本", f'2 · {revised["id"]}')
            page.get_by_role("textbox", name="修订说明", exact=True).fill("按证据范围自行删去首次，保留开办年份待确认。")
            click_saved(page, "标记为待复核")
            select(page, "模拟检查的稿件版本", f'版本 2 · {revised["id"]}')
            click_saved(page, "运行模拟智能体")
            evaluation = service.list_runs(pid)[-1]
            assert evaluation["role"] == "形成性评价员"
            assert evaluation["output"]["summary"].startswith("可提交")
            page.get_by_role("heading", name="模拟模式 · 写作协作", exact=True).scroll_into_view_if_needed()
            page.screenshot(path=str(artifacts / "step3-revised-evaluation.png"), full_page=True)
            assert not page.get_by_test_id("stException").count()
            # 重启后的角色交接记录和原稿依然可追溯。
            final = wf.project_data(pid)
            assert final["drafts"][0]["content"] == original["content"]
            rt = next(t for t in final["tasks"] if t["id"] == rewrite["id"])
            assert rt["state"] == "待复核" and rt["original_draft_id"] == original["id"]
            assert next(t for t in final["tasks"] if t["id"] == supplement["id"])["state"] == "已完成"
            browser.close()
            runs = service.list_runs(pid)
            result = {"passed": True, "project_id": pid, "name": name, "process_ids": pids, "roles": sorted(all_roles),
                      "supplement_task": supplement["id"], "rewrite_task": rewrite["id"], "new_source": new_sid,
                      "original_draft": original["id"], "revised_draft": revised["id"], "deepseek_environment_removed": True,
                      "handoffs": [{"role": r["role"], "parent_id": r["parent_id"], "output": r["output"]} for r in runs]}
            (artifacts / "step3-acceptance.json").write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
            print("PASS: 五角色交接、确认去重、补证重启续接、改写独立路径、学生修订与版本评价")
    finally:
        process.terminate()
        process.wait(timeout=15)
