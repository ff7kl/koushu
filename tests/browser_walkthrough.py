"""从空练习到五角色和修订版，全部通过学生页面完成。"""
import sys,os,json
from uuid import uuid4
from browser_acceptance import ROOT,CHROME,URL,start,sync_playwright,expect,artifacts
from browser_student_site import click,radio,select,ready
sys.path.insert(0,str(ROOT))
import storage,workflow as wf,agent_service as service


if __name__=="__main__":
    storage.DB_PATH=ROOT/"data"/("walkthrough-check-"+uuid4().hex[:8]+".sqlite3")
    env=os.environ.copy(); env["ORAL_HISTORY_DB"]=str(storage.DB_PATH)
    process=start(server_env=env)
    try:
        with sync_playwright() as p:
            b=p.chromium.launch(executable_path=str(CHROME) if CHROME else None,headless=True)
            page=b.new_page(viewport={"width":1440,"height":1150}); page.goto(URL)
            expect(page.get_by_role("button",name="先看一个示例",exact=True)).to_be_visible(); ready(page)
            page.get_by_text("学习助手设置",exact=True).click()
            page.get_by_test_id("stSidebar").get_by_text("示例练习",exact=True).click(); ready(page)
            click(page,"先看一个示例"); click(page,"从第一步开始练习")
            pid=storage.list_projects()[0]["id"]
            assert pid.startswith("example-walk-")
            assert not wf.project_data(pid)["drafts"] and not wf.project_data(pid)["sources"]
            expect(page.get_by_text("三个工作区，五位学习助手",exact=True)).to_be_visible()
            page.screenshot(path=str(artifacts/"walkthrough-start.png"),full_page=True)
            click(page,"请策划员帮我拟提纲")
            click(page,"去做这一步")
            for who,text in [("校刊摘录（虚构）","校刊记载：2012年已举办校园读书节。"),("受访者甲（虚构）","我好像在2010年前后参加过读书节，具体哪一年记不清。")]:
                page.get_by_role("textbox",name="这份材料来自谁或哪里？",exact=True).fill(who)
                page.get_by_role("textbox",name="原文或采访原话",exact=True).fill(text)
                click(page,"保存这份材料")
            click(page,"请复核员检查这些材料")
            click(page,"去做这一步")
            page.get_by_role("textbox",name="你需要核对的说法",exact=True).fill("校园读书节首次举办于2012年。")
            select(page,"哪些材料与它有关？","校刊摘录（虚构）",True)
            page.get_by_role("textbox",name="它能支持什么？还有什么不能确定？",exact=True).fill("支持2012年已举办，不支持首次。")
            click(page,"保存这条证据记录")
            click(page,"请核对员帮我检查")
            click(page,"去做这一步")
            page.get_by_role("textbox",name="我的稿件",exact=True).fill("校园读书节首次举办于2012年。")
            select(page,"这版稿件依据了哪些说法？","校园读书节首次举办于2012年。",True)
            click(page,"保存这一版稿件")
            click(page,"请引导员给修改建议")
            click(page,"去做这一步")
            page.get_by_role("textbox",name="你需要核对的说法",exact=True).fill("校园读书节于2012年已举办。")
            select(page,"你目前的判断","仅有单一来源")
            click(page,"保存这条证据记录")
            click(page,"去做这一步")
            page.get_by_role("textbox",name="我的稿件",exact=True).fill("据校刊记载，2012年已举办校园读书节。开办年份仍待确认。")
            click(page,"保存这一版稿件")
            click(page,"请评价员复核这一版")
            expect(page.get_by_text("从头练习完成：你已体验完五位助手",exact=True)).to_be_visible()
            assert set(r["role"] for r in service.list_runs(pid))==set(service.ROLE_FUNCTIONS)
            assert len(wf.project_data(pid)["drafts"])==2
            assert page.get_by_test_id("stJson").count()==0
            b.close()
        (artifacts/"walkthrough-check.json").write_text(json.dumps({"passed":True,"real_api_call":False,"starts_empty":True,"all_five_roles":True,"saved_versions":2,"project_id":pid},indent=2),encoding="utf-8")
        print("PASS: 从头练习10步，五角色全部操作，两稿可回查，没有预造学生材料")
    finally:
        process.terminate(); process.wait(timeout=15)
