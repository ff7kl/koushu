"""Public boundaries: one session per guest, no network, local quota and navigation."""
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from io import BytesIO

import storage
import workflow
from deepseek_client import Config, DeepSeekClient, RoleError
from journey import next_step
from streamlit.testing.v1 import AppTest


class VisitorTest(unittest.TestCase):
    def test_course_routes(self):
        from test_deepseek import ControlledAPI
        fake = ControlledAPI()
        with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ, DEEPSEEK_API_KEY="fake-course-key"), patch("deepseek_client.__file__", str(Path(tmp)/"client.py")), patch("deepseek_client.urlopen", fake):
            app = AppTest.from_file(str(Path(__file__).parents[1] / "cloud_app.py")).run()
            def click(label):
                next(b for b in app.button if b.label == label).click().run()
                self.assertFalse(app.exception)
            self.assertIn("开始教程", [b.label for b in app.button])
            click("开启探索")
            app.text_input[0].set_value("老街")
            app.text_area[0].set_value("老街何时改造？")
            click("创建项目，准备采访")
            click("请策划员帮我拟提纲")
            self.assertEqual(len(fake.calls), 1)
            self.assertFalse(app.error)
            click("使用教程")
            click("开始这次体验")
            click("生成采访提纲")
            self.assertEqual(len(fake.calls), 1)
            self.assertFalse(app.error)

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        db = patch.object(storage, "DB_PATH", Path(folder.name) / "personal.sqlite3")
        db.start()
        self.addCleanup(db.stop)
        self.client = DeepSeekClient(Config("unused-key"))

    def test_two_sessions_and_private_storage_are_disjoint(self):
        storage.initialize()
        storage.create_project("个人项目", "调查问题")
        one, two = storage.GuestDatabase(), storage.GuestDatabase()
        self.addCleanup(one.close)
        self.addCleanup(two.close)
        with storage.guest_session(one):
            storage.initialize()
            pid = storage.create_project("甲", "问题")
            workflow.add_source(pid, "甲的来源", "虚构摘录")
            with storage.guest_session(two):
                storage.initialize()
                self.assertNotIn(pid, [p["id"] for p in storage.list_projects()])
                self.assertEqual(workflow.project_data(pid)["sources"], [])
                self.assertNotIn("个人项目", [p["name"] for p in storage.list_projects()])
            self.assertEqual(workflow.project_data(pid)["sources"][0]["original"], "虚构摘录")
        self.assertEqual(storage.list_projects()[0]["name"], "个人项目")

    @patch("deepseek_client.urlopen")
    def test_guest_never_sends_even_with_key(self, send):
        db = storage.GuestDatabase()
        self.addCleanup(db.close)
        with storage.guest_session(db), self.assertRaises(RoleError) as error:
            self.client.complete([])
        self.assertEqual(error.exception.code, "guest")
        send.assert_not_called()

    @patch.dict(os.environ, ORAL_HISTORY_DAILY_LIMIT="1")
    @patch("deepseek_client.urlopen")
    def test_quota_survives_client_change(self, send):
        send.return_value = BytesIO(b'{"choices":[{"finish_reason":"stop","message":{"content":"ok"}}]}')
        self.assertEqual(self.client.complete([]), "ok")
        with self.assertRaises(RoleError) as error:
            DeepSeekClient(Config("another-key")).complete([])
        self.assertEqual(error.exception.code, "quota")
        self.assertEqual(send.call_count, 1)

    def test_five_steps_and_snapshot(self):
        storage.initialize()
        pid = storage.create_project("练习", "调查问题")
        def step():
            return next_step(workflow.project_data(pid), [])[0]
        self.assertEqual(step(), 0)
        self.assertEqual(next_step(workflow.project_data(pid), [{"role":"访谈策划员"}])[0], 1)
        sid = workflow.add_source(pid, "甲", "虚构摘录")
        self.assertEqual(step(), 2)
        cid = workflow.save_claim(pid, "说法", "待确认", {sid:"旧判断"})
        self.assertEqual(step(), 3)
        workflow.save_draft(pid, "初稿", [cid])
        self.assertEqual(step(), 4)
        workflow.save_claim(pid, "修订", "有材料支持", {sid:"新判断"}, cid)
        self.assertEqual(workflow.project_data(pid)["drafts"][0]["references"][0]["sources"][0]["support"], "旧判断")

    def test_public_entry_has_only_fictional_inputs(self):
        app = AppTest.from_file(str(Path(__file__).parents[1] / "public_app.py")).run()
        self.assertFalse(app.exception)
        def click(label):
            next(b for b in app.button if b.label == label).click().run()
            self.assertFalse(app.exception)
        click("开始这次体验")
        click("下一步")
        self.assertEqual(len(app.text_area), 2)
        self.assertTrue(all(t.disabled for t in app.text_area))
        self.assertNotIn("开始我的探究", [b.label for b in app.button])
        self.assertFalse(any("智能助手" in r.options for r in app.radio))
        for label in ("保存这两份练习材料", "检查材料中的模糊之处", "下一步"):
            click(label)
        self.assertTrue(all(t.disabled for t in app.text_input))
        for label in ("保存这条说法与依据", "核对这条说法", "下一步", "保存初稿",
                      "请引导员指出修改方向", "保存为修订稿", "下一步", "复核这份修订稿"):
            click(label)
        self.assertTrue(any("开办年份仍待确认" in t.value for t in app.text))
        click("重新开始这一个案例")
        self.assertIn("开始这次体验", [b.label for b in app.button])
