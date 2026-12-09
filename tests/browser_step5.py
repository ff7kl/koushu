"""第 5 步：从页面新建项目，完整流程、重启续接、人工复核。"""
import json
import os
import sys
import re
from pathlib import Path
from uuid import uuid4
from browser_acceptance import ROOT, CHROME, URL, artifacts, start, sync_playwright, expect
from browser_step3 import select, tab
sys.path.insert(0, str(ROOT))
import storage
import workflow as wf
import agent_service as service
from deepseek_client import load_config

LIVE = "--live" in sys.argv
APPDIR = ROOT if "--app-dir" not in sys.argv else Path(sys.argv[sys.argv.index("--app-dir") + 1]).resolve()
MODE = service.DEEPSEEK if LIVE else service.SIMULATION
TAG = "live" if LIVE else "simulation"
DB = ROOT / "data/acceptance-step5.sqlite3"
storage.DB_PATH = DB
SERVER_ENV = os.environ.copy()
SERVER_ENV["ORAL_HISTORY_DB"] = str(DB)
if not LIVE:
    SERVER_ENV = {k:v for k,v in SERVER_ENV.items() if "DEEPSEEK" not in k.upper()}


def ready(page):
    page.wait_for_timeout(600)
    expect(page.get_by_test_id("stStatusWidget")).not_to_be_visible(timeout=210000)
    expect(page.locator('[data-stale="true"]')).to_have_count(0, timeout=30000)
    assert page.get_by_test_id("stException").count() == 0


def click(page, label):
    active = page.locator('[role="tab"][aria-selected="true"]').inner_text()
    page.get_by_role("button", name=label, exact=True).last.click()
    ready(page)
    tab(page, active)
    expect(page.get_by_test_id("stAlertContentError")).to_have_count(0)


def run(page, workspace):
    tab(page, workspace)
    click(page, "运行 DeepSeek 智能体 / 重试" if LIVE else "运行模拟智能体")


def confirm(page, pid, kind):
    r = next(r for r in reversed(service.list_runs(pid)) if any(s["kind"] == kind for s in r["output"]["suggestions"]))
    label = f'{r["role"]} → {"、".join(r["output"]["recipients"])} · {r["id"]}'
    box = page.get_by_test_id("stExpander").filter(has=page.get_by_text(label, exact=True))
    if not box.get_by_role("button", name="确认建议：" + kind, exact=True).is_visible():
        box.locator("summary").click()
    click(page, "确认建议：" + kind)


def source(page, anonymous, original):
    tab(page, "采访")
    page.get_by_role("textbox", name="匿名来源", exact=True).fill(anonymous)
    page.get_by_role("textbox", name="材料原文", exact=True).fill(original)
    click(page, "保存访谈摘录")


if __name__ == "__main__":
    if LIVE and not load_config().api_key:
        sys.exit("真实模式需要服务端密钥，未发送请求。")
    python = ROOT / ".acceptance-venv/Scripts/python.exe"
    if not python.exists():
        python = ROOT / ".venv/Scripts/python.exe"
    process = start(server_env=SERVER_ENV, python=python, cwd=APPDIR)
    pids = [process.pid]
    try:
        with sync_playwright() as p:
            def open_page():
                browser = p.chromium.launch(executable_path=str(CHROME) if CHROME else None, headless=True)
                page = browser.new_page(viewport={"width":1580,"height":1100})
                page.goto(URL)
                expect(page.get_by_role("heading", name="口述史探究与写作", exact=True)).to_be_visible()
                ready(page)
                return browser,page
            browser,page = open_page()
            if APPDIR != ROOT and not LIVE:
                expect(page.get_by_test_id("stSidebar").get_by_text(re.compile("服务端密钥：未配置"))).to_be_visible()
            # 新建项目完全由页面执行，不预置学生材料、说法、稿件或角色输出。
            name = f'第5步端到端（虚构匿名·{TAG}）' + uuid4().hex[:6]
            question = "校园读书节从哪一年开始？哪些材料能核实？"
            page.get_by_role("textbox", name="项目名称", exact=True).fill(name)
            page.get_by_role("textbox", name="调查问题", exact=True).fill(question)
            click(page, "创建并打开项目")
            pid = next(x["id"] for x in storage.list_projects() if x["name"] == name)
            if LIVE:
                page.get_by_test_id("stSidebar").get_by_text(service.DEEPSEEK, exact=True).click()
                ready(page)
            run(page, "采访")
            assert [r["role"] for r in service.list_runs(pid)] == ["访谈策划员"]
            source(page, "校刊练习材料（虚构匿名）", "校刊记载：2012年已举办校园读书节。")
            source(page, "受访者甲（虚构匿名）", "我好像在2010年前后参加过读书节，具体哪一年记不清。")
            run(page, "采访")
            tab(page, "证据")
            page.get_by_role("textbox", name="待核对的说法", exact=True).fill("校园读书节首次举办于2012年。")
            page.get_by_text("关联此来源", exact=True).nth(0).click()
            page.get_by_role("textbox", name="材料支持范围（能支持什么、不能支持什么）", exact=True).nth(0).fill("只证明2012年已举办，不能证明首次。")
            click(page, "保存说法与核对结果")
            cid = wf.project_data(pid)["claims"][0]["id"]
            run(page, "证据")
            confirm(page, pid, "需补证")
            click(page, "确认保存核对结果")
            supplement = wf.project_data(pid)["tasks"][0]
            browser.close()
            process.terminate(); process.wait(timeout=15)
            process = start(server_env=SERVER_ENV, python=python, cwd=APPDIR)
            pids.append(process.pid)
            browser,page = open_page()
            select(page, "重新打开项目", name + " · " + pid[:8])
            if LIVE:
                page.get_by_test_id("stSidebar").get_by_text(service.DEEPSEEK, exact=True).click()
                ready(page)
            tab(page, "证据")
            expect(page.get_by_text(f'需补证 · 待处理 · {supplement["id"]}', exact=True)).to_be_visible()
            page.get_by_role("textbox", name="新材料匿名来源", exact=True).fill("活动照片文字说明（虚构匿名）")
            page.get_by_role("textbox", name="新材料原文", exact=True).fill("活动照片说明：2012年校园读书节现场，未注明届次。")
            page.get_by_role("textbox", name="材料提交说明", exact=True).fill("重启后补充同期材料，仍没有首次举办依据。")
            click(page, "提交新材料")
            click(page, "返回原说法核对")
            page.get_by_text("关联此来源", exact=True).nth(2).click()
            page.get_by_role("textbox", name="材料支持范围（能支持什么、不能支持什么）", exact=True).nth(2).fill("支持2012年有活动现场，不能确定首次。")
            click(page, "保存说法与核对结果")
            run(page, "证据")
            click(page, "确认保存核对结果")
            assert wf.project_data(pid)["claims"][0]["id"] == cid
            page.get_by_role("textbox", name="重新核对的处理结果", exact=True).fill("校刊与照片说明均只支持已举办，首次年份仍待确认，写作将限定措辞。")
            click(page, "完成重新核对")
            page.get_by_role("heading", name="补访 / 补证待办与历史", exact=True).scroll_into_view_if_needed()
            page.screenshot(path=str(artifacts / f"step5-{TAG}-supplement.png"), full_page=True)
            tab(page, "写作")
            def draft(text):
                page.get_by_role("textbox", name="稿件内容", exact=True).fill(text)
                page.get_by_role("combobox", name="本版本引用的说法", exact=True).click()
                page.get_by_role("option", name=wf.project_data(pid)["claims"][0]["statement"] + " · " + cid, exact=True).click()
                page.keyboard.press("Escape")
                click(page, "保存为独立新版本")
            draft("校园读书节首次举办于2012年。")
            run(page, "写作")
            confirm(page, pid, "需改写")
            rewrite = next(t for t in wf.project_data(pid)["tasks"] if t["kind"] == "需改写")
            # 同一说法编号收缩支持范围，旧稿引用仍保持当时的“首次”记录。
            tab(page, "证据")
            select(page, "编辑说法", "校园读书节首次举办于2012年。")
            page.get_by_role("textbox", name="待核对的说法", exact=True).fill("校园读书节于2012年已举办。")
            select(page, "核对状态", "有材料支持")
            click(page, "保存说法与核对结果")
            tab(page, "写作")
            draft("据校刊记载，2012年已举办校园读书节。开办年份仍待确认。")
            versions = wf.project_data(pid)["drafts"]
            select(page, "已保存的修订版本", f'2 · {versions[1]["id"]}')
            page.get_by_role("textbox", name="修订说明", exact=True).fill("保留同一说法编号，删除首次，交代出处与待确认信息。")
            click(page, "标记为待复核")
            select(page, "模拟检查的稿件版本", f'版本 2 · {versions[1]["id"]}')
            run(page, "写作")
            last = service.list_runs(pid)[-1]
            assert last["role"] == "形成性评价员"
            assert next(f["result"] for f in last["output"]["findings"] if "result" in f) == "可提交"
            state_before_human = next(t for t in wf.project_data(pid)["tasks"] if t["id"] == rewrite["id"])["state"]
            assert state_before_human == "待复核"
            select(page, "查看稿件版本", f'1 · {versions[0]["id"]}')
            assert wf.project_data(pid)["drafts"][0]["references"][0]["statement"] == "校园读书节首次举办于2012年。"
            select(page, "查看稿件版本", f'2 · {versions[1]["id"]}')
            page.get_by_text("本版本引用记录（保存时的证据快照）", exact=True).click()
            references = page.get_by_test_id("stExpander").filter(has=page.get_by_text("本版本引用记录（保存时的证据快照）", exact=True))
            expect(references.get_by_text("校刊记载：2012年已举办校园读书节。", exact=True)).to_be_visible()
            page.get_by_text("本版本引用记录（保存时的证据快照）", exact=True).scroll_into_view_if_needed()
            page.screenshot(path=str(artifacts / f"step5-{TAG}-trace.png"), full_page=True)
            page.get_by_role("heading", name="DeepSeek 协作记录" if LIVE else "模拟协作记录", exact=True).scroll_into_view_if_needed()
            page.screenshot(path=str(artifacts / f"step5-{TAG}-handoffs.png"), full_page=True)
            page.get_by_role("textbox", name="复核结果说明", exact=True).fill("用户决定完成：限定表述与出处相符，首次仍待确认。")
            click(page, "保存复核结果")
            final = wf.project_data(pid)
            assert next(t for t in final["tasks"] if t["id"] == rewrite["id"])["state"] == "已完成"
            assert next(t for t in final["tasks"] if t["id"] == supplement["id"])["state"] == "已完成"
            assert len(final["drafts"]) == 2
            assert {r["role"] for r in service.list_runs(pid)} == set(service.ROLE_FUNCTIONS)
            assert service.list_failures(pid) == []
            browser.close()
        (artifacts / f"step5-{TAG}.json").write_text(json.dumps({"passed":True,"real_api_call":LIVE,"mode":MODE,"model":load_config().model if LIVE else "本地规则", "project_id":pid,"name":name,"question":question,"claim_id":cid,"source_ids":[s["id"] for s in final["sources"]],"draft_ids":[d["id"] for d in final["drafts"]],"restart_processes":pids,"supplement_task":supplement["id"],"rewrite_task":rewrite["id"],"state_after_model":state_before_human,"state_after_user":"已完成","roles":[r["role"] for r in service.list_runs(pid)],"database":"data/acceptance-step5.sqlite3"},ensure_ascii=False,indent=2),encoding="utf-8")
        print("PASS: 第5步 " + MODE + " 从页面新建项目、五角色、补证重启续接、同一说法两版本、用户决定完成复核")
    finally:
        process.terminate(); process.wait(timeout=15)
