import unittest
import tempfile
from pathlib import Path
from unittest.mock import patch
import storage
import agent_service as service
from project_catalog import category, new_example, new_walkthrough


class DeliveryTest(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.patch = patch.object(storage, "DB_PATH", Path(self.folder.name) / "test.sqlite3")
        self.patch.start()
        storage.initialize()
        service.initialize()

    def tearDown(self):
        self.patch.stop()
        self.folder.cleanup()

    def test_empty_project_starts_with_planner_only(self):
        pid = storage.create_project("新项目（虚构匿名）", "校园读书节从哪一年开始？")
        service.run_collaboration(pid, "采访")
        self.assertEqual([r["role"] for r in service.list_runs(pid)], ["访谈策划员"])
        self.assertEqual(service.wf.project_data(pid)["sources"], [])

    def test_catalog_separates_tests_without_hiding_student_names(self):
        self.assertEqual(category({"id":"abc","name":"第5步端到端（虚构匿名）demo"}),"archive")
        self.assertEqual(category({"id":"abc","name":"第一次采访爷爷"}),"student")
        self.assertEqual(category({"id":"demo-campus-step3","name":"示例"}),"example")
        before=storage.list_projects()
        one,two=new_example(),new_example()
        self.assertNotEqual(one,two)
        self.assertTrue(all(p in storage.list_projects() for p in before))

    def test_individual_roles_reuse_saved_handoffs(self):
        pid=storage.create_project("我的调查","校园读书节从哪一年开始？")
        service.run_single_role(pid,"访谈策划员")
        service.wf.add_source(pid,"甲（虚构匿名）","我参加过活动，年份记不清。")
        service.run_single_role(pid,"访谈复核员")
        last=service.list_runs(pid)[-1]
        self.assertEqual(last["input"]["handoffs"][-1]["role"],"访谈策划员")

    def test_new_demo_starts_empty_and_preserves_versions(self):
        from demo_ui import create_demo, save_materials, save_claim, save_draft, JOURNAL, MEMORY, FIRST, REVISION
        pid=create_demo()
        data=service.wf.project_data(pid)
        self.assertFalse(data['sources'])
        self.assertFalse(data['drafts'])
        save_materials(pid,JOURNAL,MEMORY)
        save_claim(pid,FIRST,'只支持已举办')
        save_draft(pid,FIRST)
        save_draft(pid,REVISION,True)
        data=service.wf.project_data(pid)
        self.assertEqual(len(data['drafts']),2)
        self.assertEqual(data['drafts'][0]['references'][0]['statement'],FIRST)
