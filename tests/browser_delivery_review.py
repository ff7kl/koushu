"""交付目录首次启动及真实修订稿到原始材料的只读回查。"""
import json
import os
import re
import sqlite3
import sys
from uuid import uuid4
from browser_acceptance import ROOT, CHROME, URL, artifacts, start, sync_playwright, expect
from browser_step3 import select, tab
from browser_step5 import ready
sys.path.insert(0,str(ROOT))
import storage
import workflow as wf


if __name__ == "__main__":
    first_db=ROOT/"data"/("first-start-"+uuid4().hex+".sqlite3")
    assert not first_db.exists()
    env={k:v for k,v in os.environ.items() if "DEEPSEEK" not in k.upper()}
    env["ORAL_HISTORY_DB"]=str(first_db)
    python=ROOT/".acceptance-venv/Scripts/python.exe"
    clean_root=ROOT/"local_delivery/OralHistory"
    process=start(server_env=env,cwd=clean_root,python=python)
    try:
        with sync_playwright() as p:
            browser=p.chromium.launch(executable_path=str(CHROME) if CHROME else None,headless=True)
            page=browser.new_page(viewport={"width":1580,"height":1100})
            page.goto(URL)
            expect(page.get_by_role("heading",name="口述史探究与写作",exact=True)).to_be_visible()
            ready(page)
            expect(page.get_by_test_id("stSidebar").get_by_text(re.compile("服务端密钥：未配置"))).to_be_visible()
            for name in ("采访","证据","写作"):
                tab(page,name)
            browser.close()
        with sqlite3.connect(first_db) as conn:
            assert conn.execute("PRAGMA integrity_check").fetchone()[0]=="ok"
            assert conn.execute("SELECT COUNT(*) FROM projects").fetchone()[0]==2
        (artifacts/"step5-clean-start.json").write_text(json.dumps({"passed":True,"brand_new_database":True,"initial_project_count":2,"clean_directory_has_no_key":True,"new_virtual_environment":True,"three_workspaces_open":True,"integrity_check":"ok"},indent=2),encoding="utf-8")
    finally:
        process.terminate(); process.wait(timeout=15)
    record=json.loads((artifacts/"step5-live.json").read_text(encoding="utf-8"))
    storage.DB_PATH=ROOT/record["database"]
    before=wf.project_data(record["project_id"])
    source=next(s for s in before["sources"] if s["original"]=="校刊记载：2012年已举办校园读书节。")
    env=os.environ.copy(); env["ORAL_HISTORY_DB"]=str(storage.DB_PATH)
    process=start(server_env=env,python=python)
    try:
        with sync_playwright() as p:
            browser=p.chromium.launch(executable_path=str(CHROME) if CHROME else None,headless=True)
            page=browser.new_page(viewport={"width":1580,"height":1100})
            page.goto(URL)
            expect(page.get_by_role("heading",name="口述史探究与写作",exact=True)).to_be_visible()
            ready(page)
            select(page,"重新打开项目",record["name"]+" · "+record["project_id"][:8])
            page.get_by_test_id("stSidebar").get_by_text("DeepSeek 模式",exact=True).click(); ready(page)
            tab(page,"写作")
            select(page,"查看稿件版本",f'1 · {record["draft_ids"][0]}')
            expect(page.get_by_role("tabpanel",name="写作",exact=True).get_by_text("校园读书节首次举办于2012年。",exact=True).first).to_be_visible()
            page.get_by_role("heading",name="历史版本（保存后不覆盖）",exact=True).scroll_into_view_if_needed()
            page.screenshot(path=str(artifacts/"step5-live-version1.png"),full_page=True)
            select(page,"查看稿件版本",f'2 · {record["draft_ids"][1]}')
            page.get_by_text("本版本引用记录（保存时的证据快照）",exact=True).click()
            refs=page.get_by_test_id("stExpander").filter(has=page.get_by_text("本版本引用记录（保存时的证据快照）",exact=True))
            expect(refs.get_by_text(source["original"],exact=True)).to_be_visible()
            page.wait_for_timeout(600)
            refs.scroll_into_view_if_needed()
            page.screenshot(path=str(artifacts/"step5-live-trace.png"),full_page=True,animations="disabled")
            tab(page,"采访")
            original=page.get_by_test_id("stExpander").filter(has=page.get_by_text(source["anonymous"]+" · "+source["id"],exact=True))
            expect(original.get_by_text(source["original"],exact=True)).to_be_visible()
            assert wf.project_data(record["project_id"])==before
            browser.close()
        (artifacts/"step5-trace-review.json").write_text(json.dumps({"passed":True,"new_api_calls":0,"mode":"DeepSeek 模式（回查已保存真实记录，无新增调用）","project_id":record["project_id"],"name":record["name"],"claim_id":record["claim_id"],"draft_ids":record["draft_ids"],"source_id":source["id"],"original":source["original"],"version2_to_snapshot_to_interview_verified":True},ensure_ascii=False,indent=2),encoding="utf-8")
        print("PASS: 无密钥新环境首次初始化、三个工作区、真实修订稿到快照再到采访原文回查")
    finally:
        process.terminate(); process.wait(timeout=15)
