"""模拟协作适配层：只新增运行记录，业务写入复用 workflow 接口。"""
from dataclasses import asdict
import hashlib
import json
from threading import RLock
from uuid import uuid4
from storage import connect
import workflow as wf
from simulated_agents import RoleInput, ROLE_FUNCTIONS, validate_output
from deepseek_client import DeepSeekClient, RoleError, load_config
from deepseek_roles import task_input, run_role

DEMO_ID = "demo-campus-step3"
LOCK = RLock()
SIMULATION = "模拟模式"
DEEPSEEK = "DeepSeek 模式"


def initialize():
    with connect() as conn:
        conn.execute("CREATE TABLE IF NOT EXISTS agent_runs(id TEXT PRIMARY KEY, project_id TEXT NOT NULL REFERENCES projects(id), role TEXT NOT NULL, input_json TEXT NOT NULL, output_json TEXT NOT NULL, context_hash TEXT NOT NULL, parent_id TEXT REFERENCES agent_runs(id), created_at TEXT DEFAULT CURRENT_TIMESTAMP)")
        conn.execute("CREATE TABLE IF NOT EXISTS agent_confirmations(fingerprint TEXT PRIMARY KEY, project_id TEXT NOT NULL REFERENCES projects(id), run_id TEXT NOT NULL REFERENCES agent_runs(id), task_id TEXT NOT NULL REFERENCES tasks(id))")
        columns = {r[1] for r in conn.execute("PRAGMA table_info(agent_runs)")}
        for name, declaration in (("mode", "TEXT NOT NULL DEFAULT '模拟模式'"), ("model", "TEXT"), ("validation_state", "TEXT NOT NULL DEFAULT '历史模拟记录'")):
            if name not in columns:
                conn.execute(f"ALTER TABLE agent_runs ADD COLUMN {name} {declaration}")
        conn.execute("CREATE TABLE IF NOT EXISTS agent_failures(id TEXT PRIMARY KEY, project_id TEXT NOT NULL REFERENCES projects(id), role TEXT NOT NULL, mode TEXT NOT NULL, model TEXT, code TEXT NOT NULL, message TEXT NOT NULL, source_ids TEXT NOT NULL, draft_id TEXT, created_at TEXT DEFAULT CURRENT_TIMESTAMP)")
        conn.execute("CREATE TABLE IF NOT EXISTS agent_decisions(id INTEGER PRIMARY KEY, project_id TEXT NOT NULL REFERENCES projects(id), run_id TEXT NOT NULL REFERENCES agent_runs(id), action TEXT NOT NULL, target_id TEXT NOT NULL, created_at TEXT DEFAULT CURRENT_TIMESTAMP, UNIQUE(run_id,action,target_id))")
        conn.execute("INSERT OR IGNORE INTO agent_decisions(project_id,run_id,action,target_id) SELECT project_id,run_id,'确认待办建议',task_id FROM agent_confirmations")


def seed_demo(project_id=DEMO_ID, name="校园读书节起始年份（虚构匿名模拟）"):
    with LOCK:
        with connect() as conn:
            if conn.execute("SELECT 1 FROM projects WHERE id=?", (project_id,)).fetchone():
                return
            conn.execute("INSERT INTO projects VALUES(?,?,?)", (project_id, name, "校园读书节从哪一年开始？哪些材料能核实？"))
        sid = wf.add_source(project_id, "校刊练习材料（虚构匿名）", "校刊记载：2012年已举办校园读书节。")
        vague = wf.add_source(project_id, "受访者甲（虚构匿名）", "我好像在2010年前后参加过读书节，具体哪一年记不清。")
        wf.save_claim(project_id, "校园读书节首次举办于2012年。", "待确认", {sid: "只证明2012年已举办，不证明首次。"})
        held = wf.save_claim(project_id, "校园读书节于2012年已举办。", "仅有单一来源", {sid: "支持2012年已举办；不支持首次年份。"})
        wf.save_claim(project_id, "读书节约从2010年开始。", "待确认", {vague: "含糊的亲历回忆，不能确定年份。"})
        wf.save_draft(project_id, "校园读书节首次举办于2012年。", [held])


def digest(value):
    return hashlib.sha256(json.dumps(value, ensure_ascii=False, sort_keys=True).encode()).hexdigest()


def context(project_id, claim_ids=None, draft_id=None, intent="限定为某年已举办"):
    with connect() as conn:
        project = conn.execute("SELECT * FROM projects WHERE id=?", (project_id,)).fetchone()
    if not project:
        raise ValueError("项目不存在。")
    data = wf.project_data(project_id)
    by_claim = {c["id"]: c for c in data["claims"]}
    if claim_ids is not None and not set(claim_ids).issubset(by_claim):
        raise ValueError("说法不属于当前项目。")
    claims = [by_claim[i] for i in claim_ids] if claim_ids is not None else data["claims"]
    draft = None
    if draft_id:
        draft = next((d for d in data["drafts"] if d["id"] == draft_id), None)
        if not draft:
            raise ValueError("稿件不属于当前项目。")
    if intent not in ("限定为某年已举办", "保留首次，补充依据"):
        raise ValueError("无效的写作选择。")
    # 读取已有角色交接与手动任务缺口，策划员可复用复核员/核对员的反馈。
    handoffs = [r["output"] for r in list_runs(project_id)][-6:]
    for task in data["tasks"]:
        if task["kind"] == "需补访" and task["state"] != "已完成":
            handoffs.append({"project_id": project_id, "suggestions": [{"kind": "需补访", "claim_id": task["claim_id"], "next_action": task["next_action"]}],
                             "citations": [{"source_id": s["id"], "claim_id": task["claim_id"], "quote": s["original"], "support": s["support"]} for s in json.loads(task["evidence_snapshot"])["sources"]]})
    return RoleInput(project_id, project["question"], data["sources"], claims, draft, handoffs, intent)


def context_hash(data):
    value = asdict(data)
    value.pop("handoffs")
    return digest(value)


def list_runs(project_id):
    with connect() as conn:
        return [dict(r) | {"input": json.loads(r["input_json"]), "output": json.loads(r["output_json"]),
                          "decisions": [dict(d) for d in conn.execute("SELECT * FROM agent_decisions WHERE run_id=? ORDER BY id", (r["id"],))]}
                for r in conn.execute("SELECT * FROM agent_runs WHERE project_id=? ORDER BY rowid", (project_id,))]


def list_failures(project_id):
    with connect() as conn:
        return [dict(r) for r in conn.execute("SELECT * FROM agent_failures WHERE project_id=? ORDER BY rowid", (project_id,))]


def decision(project_id, run_id, action, target_id):
    with connect() as conn:
        conn.execute("INSERT OR IGNORE INTO agent_decisions(project_id,run_id,action,target_id) VALUES(?,?,?,?)", (project_id, run_id, action, target_id))


def record(data, role, parent_id=None, mode=SIMULATION, client=None):
    if mode not in (SIMULATION, DEEPSEEK):
        raise ValueError("未知运行模式。")
    if mode == DEEPSEEK:
        client = client or DeepSeekClient(load_config())
        data = task_input(data, role)
    with connect() as conn:
        for handoff in data.handoffs:
            if handoff.get("project_id") != data.project_id:
                raise ValueError("交接材料项目编号不一致。")
            for quote in handoff.get("citations", []):
                source = wf.owned(conn, "sources", data.project_id, quote["source_id"])
                if not quote.get("quote") or quote["quote"] not in source["original"]:
                    raise ValueError("交接摘录不在原材料中。")
                if quote.get("claim_id"):
                    wf.owned(conn, "claims", data.project_id, quote["claim_id"])
    try:
        result = run_role(client, data, role) if mode == DEEPSEEK else ROLE_FUNCTIONS[role](data)
        output = validate_output(data, result)
    except RoleError as exc:
        with connect() as conn:
            conn.execute("INSERT INTO agent_failures(id,project_id,role,mode,model,code,message,source_ids,draft_id) VALUES(?,?,?,?,?,?,?,?,?)",
                         ("F-" + str(uuid4()), data.project_id, role, mode, client.config.model if client else None, exc.code,
                          str(exc), json.dumps([s["id"] for s in data.sources]), data.draft["id"] if data.draft else None))
        raise
    if output["role"] != role:
        raise ValueError("输出角色与被调用角色不一致。")
    canonical = context(data.project_id, [c["id"] for c in data.claims], data.draft["id"] if data.draft else None, data.intent)
    # 再按真实库校验所有引文；即使未来实现换为模型输出也不信任其编号和摘录。
    with connect() as conn:
        for item in output["citations"]:
            source = wf.owned(conn, "sources", data.project_id, item["source_id"])
            if item["quote"] not in source["original"]:
                raise ValueError("原文摘录不在数据库材料中。")
        rid = "R-" + str(uuid4())
        conn.execute("INSERT INTO agent_runs(id,project_id,role,input_json,output_json,context_hash,parent_id,mode,model,validation_state) VALUES(?,?,?,?,?,?,?,?,?,?)",
                     (rid, data.project_id, role, json.dumps(asdict(data), ensure_ascii=False), json.dumps(output, ensure_ascii=False), context_hash(canonical), parent_id,
                      mode, client.config.model if client else None, "结构与引用校验通过；语义待人工确认"))
    return rid, output


def run_collaboration(project_id, workspace, claim_id=None, draft_id=None, intent="限定为某年已举办", mode=SIMULATION, client=None):
    if mode not in (SIMULATION, DEEPSEEK):
        raise ValueError("未知运行模式。")
    if mode == DEEPSEEK:
        client = client or DeepSeekClient(load_config())
    data = context(project_id, [claim_id] if claim_id else None, draft_id, intent)
    if workspace == "采访":
        roles = ["访谈策划员", "访谈复核员", "访谈策划员"] if data.sources else ["访谈策划员"]
    elif workspace == "证据":
        if not claim_id:
            raise ValueError("请先选择已保存的说法。")
        roles = ["证据核对员"]
    elif workspace == "写作":
        if not draft_id:
            raise ValueError("请先保存稿件。")
        roles = ["写作引导员", "形成性评价员"]
    else:
        raise ValueError("未知工作区。")
    parent, outputs = None, []
    for role in roles:
        parent, output = record(data, role, parent, mode, client)
        data.handoffs.append(output)
        outputs.append(output)
    # 评价后实际调用接收角色，不仅展示路由标签。
    if workspace == "写作":
        target = outputs[-1]["recipients"][0]
        if target in ("写作引导员", "证据核对员"):
            if target == "证据核对员":
                data.claims = data.draft["references"]
                # 保留首次时，把稿件原句作为核对命题；编号仍对应本版本的引用说法。
                if data.claims and "首次" in data.draft["content"]:
                    data.claims = [dict(data.claims[0], statement=data.draft["content"])]
            record(data, target, parent, mode, client)
    return f"{mode}协作已完成，输出已保存；结构与引用校验不代表判断正确，请人工审核后按需确认建议。"


def get_run(project_id, run_id):
    row = next((r for r in list_runs(project_id) if r["id"] == run_id), None)
    if not row:
        raise ValueError("协作记录不属于当前项目。")
    return row


def run_single_role(project_id, role, claim_id=None, draft_id=None, intent="限定为某年已举办", mode=SIMULATION):
    if role not in ROLE_FUNCTIONS:
        raise ValueError("请选择一个学习助手。")
    data = context(project_id, [claim_id] if claim_id else None, draft_id, intent)
    if role == "访谈复核员" and not data.sources:
        raise ValueError("请先保存一份采访材料，再请复核员帮你看。")
    if role == "证据核对员" and not claim_id:
        raise ValueError("请先保存并选择一条需要核对的说法。")
    if role in ("写作引导员", "形成性评价员") and not draft_id:
        raise ValueError("请先保存稿件，再请助手反馈。")
    client = DeepSeekClient(load_config()) if mode == DEEPSEEK else None
    parent, output = record(data, role, mode=mode, client=client)
    if role == "形成性评价员" and output["recipients"][0] in ("写作引导员", "证据核对员"):
        data.handoffs.append(output)
        target = output["recipients"][0]
        if target == "证据核对员":
            data.claims = data.draft["references"]
            if data.claims and "首次" in data.draft["content"]:
                data.claims = [dict(data.claims[0], statement=data.draft["content"])]
        record(data, target, parent, mode, client)
    return parent


def confirm_suggestion(project_id, run_id, index):
    with LOCK:
        run = get_run(project_id, run_id)
        try:
            item = run["output"]["suggestions"][index]
        except (IndexError, TypeError):
            raise ValueError("建议不存在。")
        if item["kind"] not in ("需补访", "需补证", "需改写") or not item["claim_id"]:
            raise ValueError("请先为该来源建立对应说法，再运行模拟以创建可追溯待办。")
        key = digest({"project_id": project_id, **item})
        with connect() as conn:
            found = conn.execute("SELECT task_id FROM agent_confirmations WHERE fingerprint=?", (key,)).fetchone()
        if found:
            decision(project_id, run_id, "确认待办建议", found[0])
            return found[0]
        original = run["input"]
        current = context(project_id, [c["id"] for c in original["claims"]], original["draft"]["id"] if original["draft"] else None, original["intent"])
        if context_hash(current) != run["context_hash"]:
            raise ValueError("材料或说法已变化，请重新运行模拟后再确认。")
        # 校验当前材料和说法归属；草稿引用使用其保存时快照，不改写旧引用。
        with connect() as conn:
            wf.owned(conn, "claims", project_id, item["claim_id"])
            for quote in run["output"]["citations"]:
                source = wf.owned(conn, "sources", project_id, quote["source_id"])
                if quote["quote"] not in source["original"]:
                    raise ValueError("引用已经不匹配，请重新运行模拟。")
        # 同一建议跨重复运行也复用相同待办；同时可恢复任务已落盘而映射尚未落盘的情况。
        existing = next((t for t in wf.project_data(project_id)["tasks"] if
            (t["kind"], t["claim_id"], t["gap"], t["next_action"], t["sentence"], t["original_draft_id"]) ==
            (item["kind"], item["claim_id"], item["reason"], item["next_action"], item["sentence"] if item["kind"] == "需改写" else "", item["draft_id"] if item["kind"] == "需改写" else None)), None)
        tid = existing["id"] if existing else wf.create_task(project_id, item["claim_id"], item["kind"], item["reason"], item["next_action"], item["draft_id"], item["sentence"])
        with connect() as conn:
            conn.execute("INSERT INTO agent_confirmations VALUES(?,?,?,?)", (key, project_id, run_id, tid))
        decision(project_id, run_id, "确认待办建议", tid)
        return tid


def accept_evidence(project_id, run_id):
    run = get_run(project_id, run_id)
    if run["role"] != "证据核对员" or run["input"]["draft"]:
        raise ValueError("只有证据核对员结果可保存为证据。")
    original = run["input"]
    current = context(project_id, [c["id"] for c in original["claims"]], original["draft"]["id"] if original["draft"] else None, original["intent"])
    if context_hash(current) != run["context_hash"]:
        raise ValueError("材料或说法已变化，请重新运行核对后再保存。")
    for finding in run["output"]["findings"]:
        sources = [q for q in run["output"]["citations"] if q["claim_id"] == finding["claim_id"]]
        wf.save_claim(project_id, finding["statement"], finding["status"], {q["source_id"]: q["support"] for q in sources}, finding["claim_id"])
        decision(project_id, run_id, "确认保存核对结果", finding["claim_id"])
    return "核对结果已通过原工作流保存。"
