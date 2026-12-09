import os,sys
from uuid import uuid4
from browser_acceptance import ROOT,CHROME,URL,start,sync_playwright,expect,artifacts
from browser_student_site import ready,click
sys.path.insert(0,str(ROOT))
import storage,agent_service as service,workflow as wf

if __name__=='__main__':
    storage.DB_PATH=ROOT/('data/demo-v2-check-'+uuid4().hex+'.sqlite3')
    env=os.environ.copy();env['ORAL_HISTORY_DB']=str(storage.DB_PATH)
    process=start(server_env=env)
    try:
        with sync_playwright() as p:
            b=p.chromium.launch(executable_path=str(CHROME) if CHROME else None,headless=True)
            page=b.new_page(viewport={'width':1440,'height':1050});page.goto(URL)
            expect(page.get_by_role('button',name='先看一个示例',exact=True)).to_be_visible();ready(page)
            page.get_by_text('学习助手设置',exact=True).click()
            page.get_by_test_id('stSidebar').get_by_text('示例练习',exact=True).click();ready(page)
            click(page,'先看一个示例');click(page,'开始这次体验')
            pid=storage.list_projects()[0]['id']
            assert not wf.project_data(pid)['drafts']
            click(page,'生成采访提纲');click(page,'下一步')
            click(page,'保存这两份练习材料');click(page,'检查材料中的模糊之处');click(page,'下一步')
            click(page,'保存这条说法与依据');click(page,'核对这条说法');click(page,'下一步')
            click(page,'保存初稿');click(page,'请引导员指出修改方向');click(page,'保存为修订稿');click(page,'下一步')
            click(page,'复核这份修订稿')
            assert {r['role'] for r in service.list_runs(pid)}==set(service.ROLE_FUNCTIONS)
            assert len(wf.project_data(pid)['drafts'])==2
            assert page.get_by_test_id('stJson').count()==0
            page.screenshot(path=str(artifacts/'demo-v2.png'),full_page=True)
            b.close()
        print('PASS: 新五步体验、五角色、两稿及出处，无默认 JSON；规则模式')
    finally:
        process.terminate();process.wait(timeout=15)
