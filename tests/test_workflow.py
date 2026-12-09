import json
import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import storage
import workflow as wf


class WorkflowTest(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.patch = patch.object(storage, "DB_PATH", Path(self.folder.name) / "projects.sqlite3")
        self.patch.start()
        # 模拟第 1 步数据库，在迁移前已有项目。
        with sqlite3.connect(storage.DB_PATH) as conn:
            conn.execute("CREATE TABLE projects(id TEXT PRIMARY KEY,name TEXT NOT NULL,question TEXT NOT NULL)")
            conn.execute("INSERT INTO projects VALUES('legacy','旧项目','旧问题')")
        conn.close()
        storage.initialize()
        self.pid = storage.create_project("甲项目（虚构）", "什么资料能核实？")
        self.other = storage.create_project("乙项目（虚构）", "另一个问题")
        self.sid = wf.add_source(self.pid, "甲（虚构匿名）", "我记得那时已有书摊，年份不明。")
        self.cid = wf.save_claim(self.pid, "1998年开业", "待确认", {self.sid: "只有回忆，不能确认年份"})

    def tearDown(self):
        self.patch.stop()
        self.folder.cleanup()

    def test_migration_and_demo_idempotent(self):
        wf.seed_demo()
        wf.seed_demo()
        storage.initialize()
        self.assertEqual(next(p for p in storage.list_projects() if p["id"] == "legacy")["question"], "旧问题")
        self.assertEqual(len(wf.project_data(storage.DEMO_ID)["sources"]), 2)

    def test_material_return_and_reopen(self):
        for kind in ("需补访", "需补证"):
            tid = wf.create_task(self.pid, self.cid, kind, "缺少年份", "寻找营业记录")
            storage.initialize()
            task = next(t for t in wf.project_data(self.pid)["tasks"] if t["id"] == tid)
            self.assertEqual(task["state"], "待处理")
            with self.assertRaises(ValueError):
                wf.finish_material(self.pid, tid, "尚未提交")
            new_sid = wf.submit_material(self.pid, tid, "乙（虚构匿名）", "记录只证明2001年营业", "已找到记录")
            with self.assertRaises(ValueError):
                wf.finish_material(self.pid, tid, "还没有关联")
            wf.save_claim(self.pid, "1998年开业", "待确认", {self.sid: "回忆", new_sid: "仍不支持开业年份"}, self.cid)
            wf.finish_material(self.pid, tid, "仍无法确认，写作需注明")
            task = next(t for t in wf.project_data(self.pid)["tasks"] if t["id"] == tid)
            self.assertEqual([e["state"] for e in task["events"]], ["待处理", "材料已提交", "已完成"])
            self.assertEqual(task["events"][1]["source_id"], new_sid)
        self.assertEqual(wf.project_data(self.pid)["state"], "证据核对中")

    def test_rewrite_versions_snapshots_and_review(self):
        old = wf.save_draft(self.pid, "书摊从1998年起每天营业。", [self.cid])
        tid = wf.create_task(self.pid, self.cid, "需改写", "依据不足以支持每天营业", "交代回忆与待确认信息", old, "书摊从1998年起每天营业。")
        with self.assertRaises(ValueError):
            wf.submit_revision(self.pid, tid, old, "重复原稿")
        wf.save_claim(self.pid, "开业年份未知", "仅有单一来源", {self.sid: "只能支持个人回忆"}, self.cid)
        revision = wf.save_draft(self.pid, "据甲回忆，当时已有书摊，开业年份待确认。", [self.cid])
        wf.submit_revision(self.pid, tid, revision, "降低确定程度并交代来源")
        storage.initialize()
        data = wf.project_data(self.pid)
        self.assertEqual(len(data["drafts"]), 2)
        self.assertEqual(data["drafts"][0]["references"][0]["statement"], "1998年开业")
        self.assertEqual(data["drafts"][1]["references"][0]["statement"], "开业年份未知")
        self.assertEqual(data["tasks"][0]["state"], "待复核")
        self.assertEqual(json.loads(data["tasks"][0]["evidence_snapshot"])["statement"], "1998年开业")
        self.assertEqual([t["kind"] for t in data["tasks"]], ["需改写"])
        wf.review_revision(self.pid, tid, False, "仍需补充限定语")
        wf.submit_revision(self.pid, tid, revision, "人工确认引用")
        wf.review_revision(self.pid, tid, True, "表述与依据一致")
        self.assertEqual(wf.project_data(self.pid)["tasks"][0]["state"], "已完成")

    def test_project_isolation_and_validation(self):
        alien_source = wf.add_source(self.other, "其他项目来源", "不应混用")
        for action in [
            lambda: wf.save_claim(self.pid, "混用", "待确认", {alien_source: "支持"}),
            lambda: wf.save_claim(self.other, "修改", "待确认", {alien_source: "支持"}, self.cid),
            lambda: wf.save_draft(self.other, "跨项目引用", [self.cid]),
            lambda: wf.create_task(self.other, self.cid, "需补访", "缺口", "追问"),
            lambda: wf.save_claim(self.pid, "说法", "未知状态", {self.sid: "范围"}),
            lambda: wf.save_claim(self.pid, "说法", "待确认", {self.sid: " "}),
        ]:
            with self.assertRaises(ValueError):
                action()
        draft = wf.save_draft(self.pid, "原句", [self.cid])
        with self.assertRaises(ValueError):
            wf.create_task(self.pid, self.cid, "需改写", "原因", "修改", draft, "并非原句")
        tid = wf.create_task(self.pid, self.cid, "需补访", "缺口", "追问")
        with self.assertRaises(ValueError):
            wf.submit_material(self.other, tid, "匿名", "原文", "结果")
        self.assertEqual(wf.project_data(self.other)["claims"], [])
        self.assertEqual(wf.project_data(self.other)["tasks"], [])
