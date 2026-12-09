"""使用真实浏览器和生产数据库的虚构匿名验收；不删除已有项目。"""
import json
import sqlite3
from datetime import datetime
from browser_acceptance import ROOT, CHROME, URL, artifacts, start, sync_playwright, expect


def db(sql, params=()):
    conn = sqlite3.connect(ROOT / "data/projects.sqlite3")
    try:
        return conn.execute(sql, params).fetchall()
    finally:
        conn.close()


def saved(page, button):
    active_tab = page.locator('[role="tab"][aria-selected="true"]').inner_text()
    page.get_by_role("button", name=button, exact=True).click()
    page.wait_for_timeout(1000)
    expect(page.get_by_text("已保存。", exact=False)).to_be_visible()
    expect(page.locator('[data-stale="true"]')).to_have_count(0)
    page.get_by_role("tab", name=active_tab, exact=True).click()
    (artifacts / "step2-last-page.txt").write_text(page.locator("body").inner_text(), encoding="utf-8")
    page.screenshot(path=str(artifacts / "step2-last-page.png"), full_page=True)
    assert page.get_by_test_id("stException").count() == 0


def select(page, label, option):
    active_tab = page.locator('[role="tab"][aria-selected="true"]').inner_text()
    box = page.get_by_test_id("stSelectbox").filter(has=page.get_by_text(label, exact=True))
    box.locator('[data-baseweb="select"]').click()
    search = box.locator("input")
    if search.count() and search.first.is_editable():
        search.first.fill(option)
    page.get_by_role("option", name=option, exact=True).click()
    page.wait_for_timeout(500)
    expect(page.get_by_test_id("stStatusWidget")).not_to_be_visible(timeout=30000)
    expect(page.get_by_role("tab", name=active_tab, exact=True)).to_have_count(1, timeout=30000)
    page.get_by_role("tab", name=active_tab, exact=True).click()


if __name__ == "__main__":
    old_projects = db("SELECT id,name,question FROM projects")
    process = start()
    pids = [process.pid]
    try:
        with sync_playwright() as p:
            def open_page():
                browser = p.chromium.launch(executable_path=str(CHROME) if CHROME else None, headless=True)
                page = browser.new_page(viewport={"width": 1500, "height": 1100})
                page.goto(URL)
                expect(page.get_by_role("heading", name="老街书摊的回忆（虚构示例）")).to_be_visible()
                return browser, page

            browser, page = open_page()
            name = "第2步浏览器验收（虚构匿名）" + datetime.now().strftime("%H%M%S")
            page.get_by_role("textbox", name="项目名称", exact=True).fill(name)
            page.get_by_role("textbox", name="调查问题", exact=True).fill("虚构书摊何时营业？")
            page.get_by_role("button", name="创建并打开项目").click()
            page.wait_for_timeout(1000)
            expect(page.get_by_role("heading", name=name, exact=True)).to_be_visible()
            expect(page.get_by_role("textbox", name="匿名来源", exact=True)).to_have_count(1)
            pid = db("SELECT id FROM projects WHERE name=?", (name,))[0][0]
            page.get_by_role("textbox", name="匿名来源", exact=True).fill("甲（虚构匿名）")
            page.get_by_role("textbox", name="材料原文", exact=True).fill("我记得2001年已有书摊，哪天营业记不清。")
            saved(page, "保存访谈摘录")
            sid = db("SELECT id FROM sources WHERE project_id=?", (pid,))[0][0]
            page.get_by_role("tab", name="证据", exact=True).click()
            page.get_by_role("textbox", name="待核对的说法", exact=True).fill("2001年书摊已营业。")
            page.get_by_text("关联此来源", exact=True).click()
            page.get_by_role("textbox", name="材料支持范围（能支持什么、不能支持什么）", exact=True).fill("仅支持个人回忆，不支持每天营业。")
            saved(page, "保存说法与核对结果")
            cid = db("SELECT id FROM claims WHERE project_id=?", (pid,))[0][0]
            select(page, "编辑说法", "2001年书摊已营业。")
            page.get_by_role("textbox", name="缺少的细节或依据", exact=True).fill("缺少营业记录")
            page.get_by_role("textbox", name="要追问的问题或要寻找的材料", exact=True).fill("寻找2001年营业记录")
            saved(page, "保存补访 / 补证待办")
            tid = db("SELECT id FROM tasks WHERE project_id=?", (pid,))[0][0]
            page.get_by_role("tab", name="写作", exact=True).click()

            def save_draft(content):
                page.get_by_role("textbox", name="稿件内容", exact=True).fill(content)
                page.get_by_role("combobox", name="本版本引用的说法", exact=True).click()
                page.get_by_role("option", name=f"2001年书摊已营业。 · {cid}", exact=True).click()
                page.keyboard.press("Escape")
                saved(page, "保存为独立新版本")

            save_draft("2001年书摊每天都营业。")
            page.get_by_role("textbox", name="需改写的稿件原句", exact=True).fill("2001年书摊每天都营业。")
            page.get_by_role("textbox", name="改写原因", exact=True).fill("回忆不能支持每天营业")
            page.get_by_role("textbox", name="改写建议 / 下一步动作", exact=True).fill("加上来源与待确认说明")
            saved(page, "标记需改写")
            save_draft("据甲回忆，2001年已有书摊；具体营业天数仍待确认。")
            dids = db("SELECT id FROM drafts WHERE project_id=? ORDER BY version", (pid,))
            select(page, "已保存的修订版本", f"2 · {dids[1][0]}")
            page.get_by_role("textbox", name="修订说明", exact=True).fill("限定为个人回忆，注明待确认")
            saved(page, "标记为待复核")
            page.screenshot(path=str(artifacts / "step2-before-restart.png"), full_page=True)
            browser.close()
            process.terminate()
            process.wait(timeout=15)
            process = start()
            pids.append(process.pid)
            browser, page = open_page()
            select(page, "重新打开项目", f"{name} · {pid[:8]}")
            page.get_by_role("tab", name="证据", exact=True).click()
            expect(page.get_by_text("缺口 / 原因： 缺少营业记录", exact=False)).to_be_visible()
            page.get_by_role("textbox", name="新材料匿名来源", exact=True).fill("练习营业记录（虚构）")
            page.get_by_role("textbox", name="新材料原文", exact=True).fill("2001年9月营业20天，不含开业日期。")
            page.get_by_role("textbox", name="材料提交说明", exact=True).fill("补充虚构记录")
            saved(page, "提交新材料")
            page.get_by_role("button", name="返回原说法核对", exact=True).click()
            page.wait_for_timeout(700)
            page.get_by_role("tab", name="证据", exact=True).click()
            expect(page.get_by_role("textbox", name="待核对的说法", exact=True)).to_have_value("2001年书摊已营业。")
            page.get_by_text("关联此来源", exact=True).nth(1).click()
            page.get_by_role("textbox", name="材料支持范围（能支持什么、不能支持什么）", exact=True).nth(1).fill("支持2001年9月营业20天，不能推断每天营业。")
            select(page, "核对状态", "有材料支持")
            saved(page, "保存说法与核对结果")
            page.get_by_role("textbox", name="重新核对的处理结果", exact=True).fill("已核对原说法，记录支持有营业活动。")
            saved(page, "完成重新核对")
            page.screenshot(path=str(artifacts / "step2-material-complete.png"), full_page=True)
            page.get_by_role("tab", name="写作", exact=True).click()
            select(page, "查看稿件版本", f"1 · {dids[0][0]}")
            expect(page.get_by_text("2001年书摊每天都营业。", exact=True).first).to_be_visible()
            select(page, "查看稿件版本", f"2 · {dids[1][0]}")
            expect(page.get_by_text("据甲回忆，2001年已有书摊；具体营业天数仍待确认。", exact=True)).to_be_visible()
            page.get_by_role("textbox", name="复核结果说明", exact=True).fill("表述已与证据支持范围一致")
            saved(page, "保存复核结果")
            page.screenshot(path=str(artifacts / "step2-rewrite-complete.png"), full_page=True)
            assert not page.get_by_test_id("stException").count()
            assert db("SELECT state FROM tasks WHERE id=?", (tid,))[0][0] == "已完成"
            assert db("SELECT kind,state FROM tasks WHERE project_id=? ORDER BY rowid", (pid,)) == [("需补访", "已完成"), ("需改写", "已完成")]
            assert all(row in db("SELECT id,name,question FROM projects") for row in old_projects)
            # 页面切回第 1 步已有项目，确保无此项目的来源或任务泄漏。
            legacy = next(row for row in old_projects if row[0] != "demo-fictional-001")
            select(page, "重新打开项目", f"{legacy[1]} · {legacy[0][:8]}")
            page.get_by_role("tab", name="采访", exact=True).click()
            expect(page.get_by_role("heading", name=legacy[1], exact=True)).to_be_visible()
            assert page.get_by_text("甲（虚构匿名） · " + sid, exact=True).count() == 0
            browser.close()
            (artifacts / "step2-acceptance.json").write_text(json.dumps({"passed": True, "project_id": pid, "name": name,
                "source_id": sid, "claim_id": cid, "draft_ids": dids, "process_ids": pids,
                "legacy_projects_preserved": len(old_projects), "deepseek_environment_removed": True}, ensure_ascii=False, indent=2), encoding="utf-8")
            print("PASS: 页面创建、两条回退、完整重启续接、两版旧稿、旧项目与隔离")
    finally:
        process.terminate()
        process.wait(timeout=15)
