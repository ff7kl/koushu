import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import storage
import workflow as wf
import agent_service as service
from simulated_agents import checker, evaluator, reviewer, validate_output, guide


class AgentTest(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.patch = patch.object(storage, "DB_PATH", Path(self.folder.name) / "test.sqlite3")
        self.patch.start()
        storage.initialize()
        service.initialize()
        service.seed_demo()
        self.pid = service.DEMO_ID
        self.data = wf.project_data(self.pid)
        self.first, self.held, self.vague = self.data["claims"]
        self.draft = self.data["drafts"][0]

    def tearDown(self):
        self.patch.stop()
        self.folder.cleanup()

    def test_five_roles_and_real_handoffs(self):
        service.run_collaboration(self.pid, "采访")
        service.run_collaboration(self.pid, "证据", self.first["id"])
        service.run_collaboration(self.pid, "写作", draft_id=self.draft["id"])
        runs = service.list_runs(self.pid)
        self.assertEqual({r["role"] for r in runs}, {"访谈策划员", "访谈复核员", "证据核对员", "写作引导员", "形成性评价员"})
        self.assertEqual(runs[1]["input"]["handoffs"][-1]["role"], "访谈策划员")
        self.assertEqual(runs[2]["input"]["handoffs"][-1]["role"], "访谈复核员")
        self.assertEqual(runs[-1]["role"], "写作引导员")
        self.assertEqual(runs[-1]["input"]["handoffs"][-1]["role"], "形成性评价员")
        self.assertIn("证据核对员", {o.get("role") for o in runs[-2]["input"]["handoffs"]})
        self.assertEqual(wf.project_data(self.pid)["tasks"], [])

    def test_evidence_and_wording_are_different(self):
        first = checker(service.context(self.pid, [self.first["id"]]))
        vague = checker(service.context(self.pid, [self.vague["id"]]))
        self.assertEqual(first.findings[0]["advice"], "需补证")
        self.assertEqual(vague.findings[0]["advice"], "需补访")
        data = service.context(self.pid, draft_id=self.draft["id"])
        self.assertEqual(evaluator(data).recipients, ["写作引导员"])
        self.assertEqual(guide(data).suggestions[0]["kind"], "需改写")
        data.intent = "保留首次，补充依据"
        self.assertEqual(evaluator(data).recipients, ["证据核对员"])
        self.assertEqual(guide(data).suggestions[0]["kind"], "需补证")
        service.run_collaboration(self.pid, "写作", draft_id=self.draft["id"], intent=data.intent)
        self.assertEqual(service.list_runs(self.pid)[-1]["role"], "证据核对员")
        self.assertEqual(service.list_runs(self.pid)[-1]["input"]["handoffs"][-1]["role"], "形成性评价员")

    def test_confirmation_idempotent_restart_and_existing_workflow(self):
        service.run_collaboration(self.pid, "证据", self.first["id"])
        run = service.list_runs(self.pid)[-1]
        tid = service.confirm_suggestion(self.pid, run["id"], 0)
        self.assertEqual(service.confirm_suggestion(self.pid, run["id"], 0), tid)
        storage.initialize()
        service.initialize()
        service.run_collaboration(self.pid, "证据", self.first["id"])
        self.assertEqual(service.confirm_suggestion(self.pid, service.list_runs(self.pid)[-1]["id"], 0), tid)
        self.assertEqual(len(wf.project_data(self.pid)["tasks"]), 1)
        sid = wf.submit_material(self.pid, tid, "筹备记录（虚构）", "活动筹备记录：校园读书节首次举办于2012年。", "补证")
        wf.save_claim(self.pid, self.first["statement"], "有材料支持", {self.data["sources"][0]["id"]: "已举办", sid: "首次记录"}, self.first["id"])
        wf.finish_material(self.pid, tid, "已核对首次记录")
        service.run_collaboration(self.pid, "证据", self.first["id"])
        self.assertEqual(service.list_runs(self.pid)[-1]["output"]["findings"][0]["advice"], "继续写作")
        service.accept_evidence(self.pid, service.list_runs(self.pid)[-1]["id"])

    def test_rewrite_keeps_draft_and_snapshots(self):
        service.run_collaboration(self.pid, "写作", draft_id=self.draft["id"])
        run = next(r for r in service.list_runs(self.pid) if r["role"] == "写作引导员")
        tid = service.confirm_suggestion(self.pid, run["id"], 0)
        revised = wf.save_draft(self.pid, "校刊记载，2012年已举办校园读书节。开办年份仍待确认。", [self.held["id"]])
        wf.submit_revision(self.pid, tid, revised, "删除首次，注明限制")
        service.run_collaboration(self.pid, "写作", draft_id=revised)
        self.assertTrue(service.list_runs(self.pid)[-1]["output"]["summary"].startswith("可提交"))
        data = wf.project_data(self.pid)
        self.assertEqual(len(data["drafts"]), 2)
        self.assertEqual(data["drafts"][0]["content"], self.draft["content"])
        self.assertEqual(data["tasks"][0]["kind"], "需改写")
        self.assertEqual(data["tasks"][0]["state"], "待复核")
        self.assertEqual(json.loads(data["tasks"][0]["evidence_snapshot"])["id"], self.held["id"])

    def test_unknown_and_forged_references_rejected(self):
        other = storage.create_project("其他项目", "哪一年")
        with self.assertRaises(ValueError):
            service.context(other, [self.first["id"]])
        with self.assertRaises(ValueError):
            service.context(other, draft_id=self.draft["id"])
        forged = service.context(self.pid)
        forged.handoffs = [{"project_id": other, "citations": [], "suggestions": []}]
        with self.assertRaises(ValueError):
            service.record(forged, "访谈策划员")
        data = service.context(self.pid)
        result = reviewer(data)
        result.citations[0]["quote"] = "伪造原文"
        with self.assertRaises(ValueError):
            validate_output(data, result)
        result = reviewer(data)
        result.citations[0]["source_id"] = "不存在的编号"
        with self.assertRaises(ValueError):
            validate_output(data, result)
        did = wf.save_draft(self.pid, "随便一种没有覆盖的表述。", [self.held["id"]])
        unknown = service.context(self.pid, draft_id=did)
        self.assertEqual(guide(unknown).suggestions, [])
        self.assertTrue(evaluator(unknown).summary.startswith("依据不足"))

    def test_stale_suggestion_and_conflict(self):
        service.run_collaboration(self.pid, "证据", self.first["id"])
        rid = service.list_runs(self.pid)[-1]["id"]
        sid = wf.add_source(self.pid, "新增（虚构）", "活动筹备记录：校园读书节首次举办于2010年。")
        with self.assertRaises(ValueError):
            service.confirm_suggestion(self.pid, rid, 0)
        wf.save_claim(self.pid, self.first["statement"], "存在分歧", {self.data["sources"][0]["id"]: "校刊", sid: "更早首次"}, self.first["id"])
        out = checker(service.context(self.pid, [self.first["id"]]))
        self.assertEqual(out.findings[0]["status"], "存在分歧")
        self.assertEqual(out.findings[0]["advice"], "待确认")

    def test_snapshot_disagreement_must_be_expressed(self):
        sid = self.data["sources"][0]["id"]
        wf.save_claim(self.pid, self.held["statement"], "存在分歧", {sid: "学生标记资料存在分歧"}, self.held["id"])
        did = wf.save_draft(self.pid, "校刊记载，2012年已举办校园读书节。", [self.held["id"]])
        self.assertTrue(evaluator(service.context(self.pid, draft_id=did)).summary.startswith("措辞需改"))
        did = wf.save_draft(self.pid, "校刊记载，2012年已举办校园读书节。不同资料对开办年份存在分歧，仍待确认。", [self.held["id"]])
        self.assertTrue(evaluator(service.context(self.pid, draft_id=did)).summary.startswith("可提交"))
        # 后来标记的分歧不会改写旧稿当时的引用快照。
        self.assertTrue(evaluator(service.context(self.pid, draft_id=self.draft["id"])).summary.startswith("措辞需改"))
