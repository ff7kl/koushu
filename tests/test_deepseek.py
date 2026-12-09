"""无密钥的受控 API 响应测试；不进行任何真实 API 请求。"""
from contextlib import contextmanager
from io import BytesIO
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from urllib.error import HTTPError, URLError
from uuid import uuid4

import storage
import workflow as wf
import agent_service as service
from deepseek_client import Config, DeepSeekClient, RoleError, load_config
from deepseek_roles import task_input, output_schema, messages
from simulated_agents import RoleInput, ROLE_FUNCTIONS, ROLES


class ControlledAPI:
    """在 HTTP 传输边界替代服务，客户端、提示词、解析和存储仍执行生产代码。"""
    def __init__(self, change=None, error=None):
        self.change, self.error, self.calls = change, error, []

    def __call__(self, request, timeout):
        payload = json.loads(request.data)
        self.calls.append(payload)  # 故意不读取或记录 Authorization。
        if self.error:
            raise self.error
        data = RoleInput(**json.loads(payload["messages"][1]["content"]))
        role = next(r for r in ROLES if "系统的" + r + "。" in payload["messages"][0]["content"])
        obj = ROLE_FUNCTIONS[role](data).to_dict()
        if role == "形成性评价员":
            next(f for f in obj["findings"] if "result" in f)["sentence"] = data.draft["content"]
        content = self.change(obj, role, data) if self.change else json.dumps(obj, ensure_ascii=False)
        response = {"choices": [{"message": {"content": content}, "finish_reason": "stop"}]}
        return BytesIO(json.dumps(response, ensure_ascii=False).encode())


class DeepSeekTest(unittest.TestCase):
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
        self.client = DeepSeekClient(Config(uuid4().hex, "controlled-api-test", 1))

    def tearDown(self):
        self.patch.stop()
        self.folder.cleanup()

    def run_mode(self, workspace, **kwargs):
        return service.run_collaboration(self.pid, workspace, mode=service.DEEPSEEK, client=self.client, **kwargs)

    def test_all_roles_through_chat_completions(self):
        fake = ControlledAPI()
        with patch("deepseek_client.urlopen", fake):
            self.run_mode("采访")
            self.run_mode("证据", claim_id=self.first["id"])
            self.run_mode("写作", draft_id=self.draft["id"])
        runs = service.list_runs(self.pid)
        self.assertEqual({r["role"] for r in runs}, set(ROLES))
        self.assertTrue(all(r["mode"] == service.DEEPSEEK and r["model"] == "controlled-api-test" for r in runs))
        self.assertTrue(all(r["decisions"] == [] for r in runs))
        self.assertEqual(wf.project_data(self.pid)["tasks"], [])
        for call in fake.calls:
            self.assertEqual(call["response_format"], {"type": "json_object"})
            self.assertFalse(call["stream"])
        writer = next(r for r in runs if r["role"] == "写作引导员")
        tid = service.confirm_suggestion(self.pid, writer["id"], 0)
        self.assertEqual(service.confirm_suggestion(self.pid, writer["id"], 0), tid)
        self.assertEqual(service.get_run(self.pid, writer["id"])["decisions"][0]["target_id"], tid)
        self.assertEqual(wf.project_data(self.pid)["tasks"][0]["kind"], "需改写")

    def test_keep_first_and_revised_snapshot_routes(self):
        fake = ControlledAPI()
        with patch("deepseek_client.urlopen", fake):
            self.run_mode("写作", draft_id=self.draft["id"], intent="保留首次，补充依据")
        self.assertEqual(service.list_runs(self.pid)[-1]["role"], "证据核对员")
        self.assertEqual(service.list_runs(self.pid)[-1]["output"]["suggestions"][0]["kind"], "需补证")
        revised = wf.save_draft(self.pid, "据校刊记载，2012年已举办校园读书节。开办年份仍待确认。", [self.held["id"]])
        with patch("deepseek_client.urlopen", fake):
            self.run_mode("写作", draft_id=revised)
        evaluation = service.list_runs(self.pid)[-1]
        self.assertTrue(evaluation["output"]["summary"].startswith("可提交"))
        self.assertEqual(evaluation["output"]["draft_id"], revised)
        self.assertEqual(len(wf.project_data(self.pid)["drafts"]), 2)
        self.assertEqual(wf.project_data(self.pid)["tasks"], [])

    def test_invalid_outputs_never_enter_workflow(self):
        def modify(field, value):
            def change(obj, role, data):
                if field == "source": obj["citations"][0]["source_id"] = value
                elif field == "quote": obj["citations"][0]["quote"] = value
                elif field == "advice": obj["findings"][0]["advice"] = value
                elif field == "project": obj["project_id"] = value
                elif field == "missing": obj.pop("citations")
                elif field == "type": obj["suggestions"] = "不是数组"
                elif field == "unsupported":
                    obj["findings"][0]["advice"] = "继续写作"
                    obj["suggestions"] = []
                return json.dumps(obj, ensure_ascii=False)
            return change
        cases = [("invalid_json", lambda *_: "{不是JSON"), ("empty", lambda *_: "  "),
                 ("source_reference", modify("source", "S-NOT-IN-PROJECT")),
                 ("reference", modify("quote", "校刊记载：这是首次活动。")),
                 ("schema", modify("advice", "直接定稿")), ("schema", modify("missing", None)),
                 ("schema", modify("type", None)), ("identity", modify("project", "其他项目")),
                 ("support_boundary", modify("unsupported", None))]
        before = wf.project_data(self.pid)
        for code, change in cases:
            with self.subTest(code=code):
                with patch("deepseek_client.urlopen", ControlledAPI(change=change)):
                    with self.assertRaises(RoleError) as caught:
                        self.run_mode("证据", claim_id=self.first["id"])
                self.assertEqual(caught.exception.code, code)
                self.assertEqual(wf.project_data(self.pid), before)
                self.assertEqual(service.list_runs(self.pid), [])
        self.assertEqual(len(service.list_failures(self.pid)), len(cases))

    def test_bad_first_role_stops_next_role(self):
        fake = ControlledAPI(change=lambda *_: "[]")
        with patch("deepseek_client.urlopen", fake):
            with self.assertRaises(RoleError):
                self.run_mode("采访")
        self.assertEqual(len(fake.calls), 1)
        self.assertEqual(service.list_runs(self.pid), [])
        self.assertEqual(service.list_failures(self.pid)[0]["role"], "访谈策划员")

    def test_routing_conflict_regenerates_once_before_saving(self):
        attempts = []
        def change(obj, role, data):
            attempts.append(role)
            if len(attempts) == 1:
                obj["suggestions"] = []
            return json.dumps(obj, ensure_ascii=False)
        with patch("deepseek_client.urlopen", ControlledAPI(change=change)):
            self.run_mode("证据", claim_id=self.first["id"])
        self.assertEqual(len(attempts), 2)
        self.assertEqual(len(service.list_runs(self.pid)), 1)
        self.assertEqual(wf.project_data(self.pid), self.data)
        self.assertEqual(service.list_failures(self.pid), [])

    def test_persistent_routing_conflict_is_blocked_after_two_attempts(self):
        def change(obj, *_):
            obj["suggestions"] = []
            return json.dumps(obj, ensure_ascii=False)
        fake = ControlledAPI(change=change)
        with patch("deepseek_client.urlopen", fake):
            with self.assertRaises(RoleError) as caught:
                self.run_mode("证据", claim_id=self.first["id"])
        self.assertEqual(caught.exception.code, "routing")
        self.assertEqual(len(fake.calls), 2)
        self.assertEqual(service.list_runs(self.pid), [])
        self.assertEqual(wf.project_data(self.pid), self.data)

    def test_forged_draft_sentence_and_version(self):
        for field in ("sentence", "version"):
            def change(obj, role, data):
                if field == "sentence": obj["findings"][0]["sentence"] = "这句话不在原稿中。"
                else: obj["version"] = 999
                return json.dumps(obj, ensure_ascii=False)
            with patch("deepseek_client.urlopen", ControlledAPI(change=change)):
                with self.assertRaises(RoleError) as caught:
                    self.run_mode("写作", draft_id=self.draft["id"])
            self.assertEqual(caught.exception.code, "draft_reference")
        self.assertEqual(service.list_runs(self.pid), [])

    def test_server_binds_omitted_metadata_but_not_business_fields(self):
        def omit(obj, role, data):
            for key in ("draft_id", "version", "scope"):
                obj.pop(key)
            return json.dumps(obj, ensure_ascii=False)
        with patch("deepseek_client.urlopen", ControlledAPI(change=omit)):
            self.run_mode("写作", draft_id=self.draft["id"])
        evaluation = next(r for r in service.list_runs(self.pid) if r["role"] == "形成性评价员")
        self.assertEqual(evaluation["output"]["draft_id"], self.draft["id"])
        self.assertEqual(evaluation["output"]["version"], 1)

    def test_prompt_schema_describes_exact_role_contract(self):
        data = service.context(self.pid, draft_id=self.draft["id"])
        for role in ROLES:
            payload = task_input(data, role)
            schema = output_schema(role, payload)
            self.assertEqual(set(schema["required"]), {"project_id", "role", "summary", "recipients", "citations", "findings", "suggestions"})
            self.assertFalse(schema["additionalProperties"])
            self.assertIn("JSON Schema", messages(payload, role)[0]["content"])
        review = output_schema("访谈复核员", task_input(data, "访谈复核员"))
        self.assertEqual(review["properties"]["suggestions"]["items"]["properties"]["kind"]["enum"], ["需补访"])

    def test_evaluator_forged_sentence_stops_handoff(self):
        def change(obj, role, data):
            if role == "形成性评价员":
                next(f for f in obj["findings"] if "result" in f)["sentence"] = "不存在于本版本的句子。"
            return json.dumps(obj, ensure_ascii=False)
        with patch("deepseek_client.urlopen", ControlledAPI(change=change)):
            with self.assertRaises(RoleError) as caught:
                self.run_mode("写作", draft_id=self.draft["id"])
        self.assertEqual(caught.exception.code, "draft_reference")
        self.assertEqual([r["role"] for r in service.list_runs(self.pid)], ["写作引导员"])
        self.assertEqual(wf.project_data(self.pid), self.data)

    def test_unexpected_transport_error_is_redacted(self):
        fake = ControlledAPI(error=ValueError("never display request headers"))
        with patch("deepseek_client.urlopen", fake):
            with self.assertRaises(RoleError) as caught:
                self.run_mode("证据", claim_id=self.first["id"])
        self.assertEqual(caught.exception.code, "request")
        self.assertNotIn("headers", str(caught.exception))

    def test_http_timeout_and_auth_failures_are_safe(self):
        for code, error in [("timeout", TimeoutError()), ("network", URLError("untrusted raw details")),
                            ("http_401", HTTPError("https://api.deepseek.com", 401, "raw private error", {}, BytesIO(b"private"))),
                            ("http_429", HTTPError("https://api.deepseek.com", 429, "rate", {}, BytesIO(b"private")))]:
            with patch("deepseek_client.urlopen", ControlledAPI(error=error)):
                with self.assertRaises(RoleError) as caught:
                    self.run_mode("证据", claim_id=self.first["id"])
            self.assertEqual(caught.exception.code, code)
            self.assertNotIn("private", str(caught.exception))
        self.assertEqual(service.list_runs(self.pid), [])
        self.assertEqual(wf.project_data(self.pid), self.data)

    def test_config_and_missing_key_preserve_simulation(self):
        config = load_config(environ={}, secrets={})
        self.assertFalse(config.api_key)
        env_value, secret_value = uuid4().hex, uuid4().hex
        config = load_config(environ={"DEEPSEEK_API_KEY": env_value}, secrets={"deepseek": {"api_key": secret_value, "model": "configured-model"}})
        self.assertEqual(config.api_key, env_value)
        self.assertEqual(config.model, "configured-model")
        self.assertNotIn(env_value, repr(config))
        self.client = DeepSeekClient(load_config(environ={}, secrets={}))
        with self.assertRaises(RoleError) as caught:
            self.run_mode("采访")
        self.assertEqual(caught.exception.code, "missing_key")
        service.run_collaboration(self.pid, "采访")
        self.assertEqual(len(service.list_runs(self.pid)), 3)
        self.assertTrue(all(r["mode"] == service.SIMULATION for r in service.list_runs(self.pid)))

    def test_legacy_confirmations_migrate_without_business_changes(self):
        service.run_collaboration(self.pid, "证据", claim_id=self.first["id"])
        run = service.list_runs(self.pid)[-1]
        tid = service.confirm_suggestion(self.pid, run["id"], 0)
        before = wf.project_data(self.pid)
        with storage.connect() as conn:
            conn.execute("DELETE FROM agent_decisions WHERE run_id=?", (run["id"],))
        service.initialize()
        self.assertEqual(service.get_run(self.pid, run["id"])["decisions"][0]["target_id"], tid)
        self.assertEqual(wf.project_data(self.pid), before)

    def test_payload_minimization(self):
        data = service.context(self.pid, [self.first["id"]])
        checked = task_input(data, "证据核对员")
        self.assertEqual(len(checked.sources), 1)
        self.assertIsNone(checked.draft)
        data = service.context(self.pid, draft_id=self.draft["id"])
        writing = task_input(data, "写作引导员")
        self.assertEqual([c["id"] for c in writing.claims], [self.held["id"]])
        self.assertEqual(len(writing.sources), 1)
        self.assertNotIn(self.data["sources"][1]["id"], json.dumps(writing.__dict__))
        review = task_input(data, "访谈复核员")
        self.assertIsNone(review.draft)

    def test_api_wrapper_empty_and_truncated_response(self):
        cases = [(b"{}", "api_response"), (b"", "api_response"),
                 (json.dumps({"choices": [{"finish_reason": "length", "message": {"content": "{}"}}]}).encode(), "incomplete")]
        for raw, code in cases:
            with patch("deepseek_client.urlopen", return_value=BytesIO(raw)):
                with self.assertRaises(RoleError) as caught:
                    self.client.complete([])
            self.assertEqual(caught.exception.code, code)

    def test_controlled_acceptance_artifact(self):
        fake = ControlledAPI()
        with patch("deepseek_client.urlopen", fake):
            self.run_mode("写作", draft_id=self.draft["id"])
        valid = next(r for r in service.list_runs(self.pid) if r["role"] == "形成性评价员")
        def forged(obj, *_):
            obj["citations"][0]["quote"] = "这是不存在的原文。"
            return json.dumps(obj, ensure_ascii=False)
        with patch("deepseek_client.urlopen", ControlledAPI(change=forged)):
            with self.assertRaises(RoleError):
                self.run_mode("证据", claim_id=self.first["id"])
        failure = service.list_failures(self.pid)[-1]
        artifact = {"origin": "受控 API 响应测试，非真实 DeepSeek 调用", "real_api_call": False,
                    "success": {k: valid[k] for k in ("role", "mode", "model", "validation_state", "parent_id", "output")},
                    "failure": failure, "business_data_preserved": wf.project_data(self.pid) == self.data}
        root = Path(__file__).resolve().parents[1] / "artifacts"
        root.mkdir(exist_ok=True)
        (root / "step4-controlled-api.json").write_text(json.dumps(artifact, ensure_ascii=False, indent=2), encoding="utf-8")
