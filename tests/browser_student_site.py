"""学生界面验收：无默认 JSON、项目隔离、五角色与独立版本。"""
import os,sys,json
from pathlib import Path
from uuid import uuid4
from browser_acceptance import ROOT,CHROME,URL,start,sync_playwright,expect,artifacts
sys.path.insert(0,str(ROOT))
import storage,agent_service as service,workflow as wf


def ready(page):
    page.wait_for_timeout(700)
    expect(page.get_by_test_id("stStatusWidget")).not_to_be_visible(timeout=30000)
    assert page.get_by_test_id("stException").count()==0


def click(page,label):
    page.get_by_role("button",name=label,exact=True).click(); ready(page)
    if page.get_by_test_id("stAlertContentError").count():
        print(page.get_by_test_id("stAlertContentError").all_inner_texts(),flush=True)
        page.screenshot(path=str(artifacts/"student-ui-error.png"),full_page=True)
    assert page.get_by_test_id("stAlertContentError").count()==0


def radio(page,label):
    page.get_by_text(label,exact=True).click(); ready(page)


def select(page,label,value,multi=False):
    box=page.get_by_test_id("stMultiSelect" if multi else "stSelectbox").filter(has=page.get_by_text(label,exact=True))
    box.locator('[data-baseweb="select"]').click()
    page.get_by_role("option",name=value,exact=True).click()
    page.keyboard.press("Escape"); ready(page)


if __name__=="__main__":
    storage.DB_PATH=ROOT/"data"/("student-interface-check-"+uuid4().hex[:8]+".sqlite3")
    storage.initialize(); service.initialize()
    archived=storage.create_project("第5步端到端（虚构匿名）历史测试","不应出现在学生首页")
    env=os.environ.copy(); env["ORAL_HISTORY_DB"]=str(storage.DB_PATH)
    process=start(server_env=env)
    try:
        with sync_playwright() as p:
            browser=p.chromium.launch(executable_path=str(CHROME) if CHROME else None,headless=True)
            page=browser.new_page(viewport={"width":1440,"height":1050}); page.goto(URL)
            expect(page.get_by_role("heading",name="一段回忆，如何成为有出处的故事？",exact=True)).to_be_visible(); ready(page)
            assert page.get_by_text("不应出现在学生首页",exact=True).count()==0
            assert page.get_by_test_id("stJson").count()==0
            page.screenshot(path=str(artifacts/"student-home.png"),full_page=True)
            page.get_by_text("学习助手设置",exact=True).click()
            page.get_by_test_id("stSidebar").get_by_text("示例练习",exact=True).click(); ready(page)
            click(page,"开始我的探究")
            page.get_by_role("textbox",name="项目名称",exact=True).fill("我的读书节调查（虚构材料）")
            page.get_by_role("textbox",name="你想弄清的问题",exact=True).fill("校园读书节从哪一年开始？")
            click(page,"创建项目，准备采访")
            pid=storage.list_projects()[0]["id"]
            click(page,"请策划员帮我拟提纲")
            radio(page,"检查采访材料")
            page.get_by_role("textbox",name="这份材料来自谁或哪里？",exact=True).fill("校刊摘录（虚构）")
            page.get_by_role("textbox",name="原文或采访原话",exact=True).fill("校刊记载：2012年已举办校园读书节。")
            click(page,"保存这份材料")
            click(page,"请复核员检查这些材料")
            radio(page,"核对说法")
            page.get_by_role("textbox",name="你需要核对的说法",exact=True).fill("校园读书节首次举办于2012年。")
            select(page,"哪些材料与它有关？","校刊摘录（虚构）",True)
            page.get_by_role("textbox",name="它能支持什么？还有什么不能确定？",exact=True).fill("支持2012年已举办，不支持首次。")
            click(page,"保存这条证据记录")
            click(page,"请核对员帮我检查")
            click(page,"加入待办：补充材料")
            radio(page,"整理成文")
            page.get_by_role("textbox",name="我的稿件",exact=True).fill("校园读书节首次举办于2012年。")
            select(page,"这版稿件依据了哪些说法？","校园读书节首次举办于2012年。",True)
            click(page,"保存这一版稿件")
            click(page,"请引导员给修改建议")
            click(page,"加入待办：修改这句话")
            radio(page,"核对说法")
            page.get_by_role("textbox",name="你需要核对的说法",exact=True).fill("校园读书节于2012年已举办。")
            select(page,"你目前的判断","仅有单一来源")
            click(page,"保存这条证据记录")
            radio(page,"整理成文")
            page.get_by_role("textbox",name="我的稿件",exact=True).fill("据校刊记载，2012年已举办校园读书节。开办年份仍待确认。")
            click(page,"保存这一版稿件")
            click(page,"请评价员复核这一版")
            assert service.list_runs(pid)[-1]["role"]=="形成性评价员"
            assert service.list_runs(pid)[-1]["output"]["draft_id"]==wf.project_data(pid)["drafts"][-1]["id"]
            assert page.get_by_test_id("stJson").count()==0
            assert page.get_by_test_id("stCode").count()==0
            page.get_by_role("textbox",name="你改了什么？为什么这样改？",exact=True).fill("删除首次，交代来源与待确认信息。")
            click(page,"提交这版，等待复核")
            assert next(t for t in wf.project_data(pid)["tasks"] if t["kind"]=="需改写")["state"]=="待复核"
            page.screenshot(path=str(artifacts/"student-writing.png"),full_page=True)
            page.get_by_text("我的历史稿件与出处",exact=True).click(); ready(page)
            expect(page.get_by_text("校刊记载：2012年已举办校园读书节。",exact=True).last).to_be_visible()
            assert len(wf.project_data(pid)["drafts"])==2
            assert wf.project_data(pid)["drafts"][0]["references"][0]["statement"]=="校园读书节首次举办于2012年。"
            click(page,"我的项目")
            expect(page.get_by_role("heading",name="我的读书节调查（虚构材料）",exact=True)).to_be_visible()
            assert page.get_by_text("第5步端到端（虚构匿名）历史测试",exact=True).count()==0
            click(page,"体验示例"); click(page,"开始这次体验")
            assert storage.list_projects()[0]["id"].startswith("example-")
            browser.close()
        (artifacts/"student-interface-check.json").write_text(json.dumps({"passed":True,"real_api_call":False,"project_id":pid,"five_roles":True,"no_default_json":True,"archive_hidden":True,"two_drafts_preserved":True,"newest_version_feedback":True,"manual_review_required":True},indent=2),encoding="utf-8")
        print("PASS: 学生首页、隐藏历史测试、五角色中文反馈、两个版本、手动复核、独立示例；无真实 API 调用")
    finally:
        process.terminate(); process.wait(timeout=15)
