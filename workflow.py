"""可独立调用的项目工作流。所有写入在单个 SQLite 事务中校验项目归属。"""
import json
from uuid import uuid4
from storage import connect, DEMO_ID

CHECK_STATES = ("有材料支持", "仅有单一来源", "存在分歧", "待确认")


def initialize_schema(conn):
    statements = [
        "CREATE TABLE IF NOT EXISTS sources(id TEXT PRIMARY KEY, project_id TEXT NOT NULL REFERENCES projects(id), anonymous TEXT NOT NULL, original TEXT NOT NULL)",
        "CREATE TABLE IF NOT EXISTS claims(id TEXT PRIMARY KEY, project_id TEXT NOT NULL REFERENCES projects(id), statement TEXT NOT NULL, status TEXT NOT NULL)",
        "CREATE TABLE IF NOT EXISTS claim_sources(claim_id TEXT REFERENCES claims(id), source_id TEXT REFERENCES sources(id), support TEXT NOT NULL, PRIMARY KEY(claim_id,source_id))",
        "CREATE TABLE IF NOT EXISTS drafts(id TEXT PRIMARY KEY, project_id TEXT NOT NULL REFERENCES projects(id), version INTEGER NOT NULL, content TEXT NOT NULL, created_at TEXT DEFAULT CURRENT_TIMESTAMP, UNIQUE(project_id,version))",
        "CREATE TABLE IF NOT EXISTS draft_refs(draft_id TEXT REFERENCES drafts(id), claim_id TEXT REFERENCES claims(id), snapshot TEXT NOT NULL, PRIMARY KEY(draft_id,claim_id))",
        "CREATE TABLE IF NOT EXISTS tasks(id TEXT PRIMARY KEY, project_id TEXT NOT NULL REFERENCES projects(id), kind TEXT NOT NULL, claim_id TEXT NOT NULL REFERENCES claims(id), state TEXT NOT NULL, gap TEXT NOT NULL, next_action TEXT NOT NULL, sentence TEXT NOT NULL DEFAULT '', original_draft_id TEXT REFERENCES drafts(id), evidence_snapshot TEXT NOT NULL, created_at TEXT DEFAULT CURRENT_TIMESTAMP)",
        "CREATE TABLE IF NOT EXISTS task_events(id INTEGER PRIMARY KEY, task_id TEXT NOT NULL REFERENCES tasks(id), state TEXT NOT NULL, result TEXT NOT NULL, source_id TEXT REFERENCES sources(id), draft_id TEXT REFERENCES drafts(id), created_at TEXT DEFAULT CURRENT_TIMESTAMP)",
        "CREATE TABLE IF NOT EXISTS migrations(name TEXT PRIMARY KEY)",
    ]
    for statement in statements:
        conn.execute(statement)


def required(value, label):
    value = value.strip()
    if not value:
        raise ValueError(f"请填写{label}。")
    return value


def owned(conn, table, project_id, record_id):
    # table 仅由本模块常量调用，不接受用户传入表名。
    row = conn.execute(f"SELECT * FROM {table} WHERE id=? AND project_id=?", (record_id, project_id)).fetchone()
    if row is None:
        raise ValueError("记录不存在或不属于当前项目。")
    return dict(row)


def snapshot(conn, project_id, claim_id):
    claim = owned(conn, "claims", project_id, claim_id)
    claim["sources"] = [dict(r) for r in conn.execute(
        "SELECT s.*, cs.support FROM claim_sources cs JOIN sources s ON s.id=cs.source_id WHERE cs.claim_id=?", (claim_id,))]
    return claim


def event(conn, task_id, state, result, source_id=None, draft_id=None):
    conn.execute("INSERT INTO task_events(task_id,state,result,source_id,draft_id) VALUES(?,?,?,?,?)",
                 (task_id, state, result, source_id, draft_id))


def add_source(project_id, anonymous, original):
    anonymous, original = required(anonymous, "匿名来源"), required(original, "原文")
    with connect() as conn:
        if not conn.execute("SELECT 1 FROM projects WHERE id=?", (project_id,)).fetchone():
            raise ValueError("项目不存在。")
        sid = "S-" + str(uuid4())
        conn.execute("INSERT INTO sources VALUES(?,?,?,?)", (sid, project_id, anonymous, original))
        return sid


def save_claim(project_id, statement, status, supports, claim_id=None):
    statement = required(statement, "说法")
    if status not in CHECK_STATES:
        raise ValueError("无效的核对状态。")
    if not supports:
        raise ValueError("请关联至少一个来源并填写支持范围。")
    with connect() as conn:
        if claim_id:
            owned(conn, "claims", project_id, claim_id)
        for sid, support in supports.items():
            owned(conn, "sources", project_id, sid)
            required(support, "材料支持范围")
        if claim_id:
            conn.execute("UPDATE claims SET statement=?,status=? WHERE id=?", (statement, status, claim_id))
            conn.execute("DELETE FROM claim_sources WHERE claim_id=?", (claim_id,))
        else:
            claim_id = "C-" + str(uuid4())
            conn.execute("INSERT INTO claims VALUES(?,?,?,?)", (claim_id, project_id, statement, status))
        conn.executemany("INSERT INTO claim_sources VALUES(?,?,?)", [(claim_id, sid, text.strip()) for sid, text in supports.items()])
        return claim_id


def save_draft(project_id, content, claim_ids):
    content = required(content, "稿件内容")
    with connect() as conn:
        conn.execute("BEGIN IMMEDIATE")
        refs = [snapshot(conn, project_id, cid) for cid in set(claim_ids)]
        if not conn.execute("SELECT 1 FROM projects WHERE id=?", (project_id,)).fetchone():
            raise ValueError("项目不存在。")
        version = conn.execute("SELECT COALESCE(MAX(version),0)+1 FROM drafts WHERE project_id=?", (project_id,)).fetchone()[0]
        did = "D-" + str(uuid4())
        conn.execute("INSERT INTO drafts(id,project_id,version,content) VALUES(?,?,?,?)", (did, project_id, version, content))
        conn.executemany("INSERT INTO draft_refs VALUES(?,?,?)", [(did, ref["id"], json.dumps(ref, ensure_ascii=False)) for ref in refs])
        return did


def create_task(project_id, claim_id, kind, gap, next_action, draft_id=None, sentence=""):
    if kind not in ("需补访", "需补证", "需改写"):
        raise ValueError("无效的任务类型。")
    gap, next_action = required(gap, "缺口或改写原因"), required(next_action, "下一步动作")
    with connect() as conn:
        ref = snapshot(conn, project_id, claim_id)
        if kind == "需改写":
            draft = owned(conn, "drafts", project_id, draft_id)
            sentence = required(sentence, "稿件原句")
            if sentence not in draft["content"]:
                raise ValueError("稿件原句必须出现在所选版本中。")
            saved_ref = conn.execute("SELECT snapshot FROM draft_refs WHERE draft_id=? AND claim_id=?", (draft_id, claim_id)).fetchone()
            if not saved_ref:
                raise ValueError("对应证据必须是所选稿件保存时引用的说法。")
            ref = json.loads(saved_ref[0])
        else:
            draft_id, sentence = None, ""
        tid = "T-" + str(uuid4())
        state = "待改写" if kind == "需改写" else "待处理"
        conn.execute("INSERT INTO tasks(id,project_id,kind,claim_id,state,gap,next_action,sentence,original_draft_id,evidence_snapshot) VALUES(?,?,?,?,?,?,?,?,?,?)",
                     (tid, project_id, kind, claim_id, state, gap, next_action, sentence, draft_id, json.dumps(ref, ensure_ascii=False)))
        event(conn, tid, state, "任务已创建")
        return tid


def submit_material(project_id, task_id, anonymous, original, result):
    anonymous, original, result = required(anonymous, "匿名来源"), required(original, "新材料原文"), required(result, "处理结果")
    with connect() as conn:
        task = owned(conn, "tasks", project_id, task_id)
        if task["kind"] == "需改写" or task["state"] not in ("待处理", "材料已提交"):
            raise ValueError("当前任务不能提交补充材料。")
        sid = "S-" + str(uuid4())
        conn.execute("INSERT INTO sources VALUES(?,?,?,?)", (sid, project_id, anonymous, original))
        conn.execute("UPDATE tasks SET state='材料已提交' WHERE id=?", (task_id,))
        event(conn, task_id, "材料已提交", result, source_id=sid)
        return sid


def finish_material(project_id, task_id, result):
    result = required(result, "核对结果")
    with connect() as conn:
        task = owned(conn, "tasks", project_id, task_id)
        if task["kind"] == "需改写" or task["state"] != "材料已提交":
            raise ValueError("请先提交新材料。")
        submitted = [r[0] for r in conn.execute("SELECT source_id FROM task_events WHERE task_id=? AND source_id IS NOT NULL", (task_id,))]
        linked = {r[0] for r in conn.execute("SELECT source_id FROM claim_sources WHERE claim_id=?", (task["claim_id"],))}
        if not set(submitted).issubset(linked):
            raise ValueError("请先在原说法中关联已提交的新材料，保存重新核对结果。")
        conn.execute("UPDATE tasks SET state='已完成' WHERE id=?", (task_id,))
        event(conn, task_id, "已完成", result)


def submit_revision(project_id, task_id, draft_id, result):
    result = required(result, "修订说明")
    with connect() as conn:
        task = owned(conn, "tasks", project_id, task_id)
        draft = owned(conn, "drafts", project_id, draft_id)
        if task["kind"] != "需改写" or task["state"] != "待改写":
            raise ValueError("当前任务不在待改写状态。")
        old = owned(conn, "drafts", project_id, task["original_draft_id"])
        if draft["version"] <= old["version"] or draft["content"] == old["content"]:
            raise ValueError("请选择内容已修改的后续版本。")
        if not conn.execute("SELECT 1 FROM draft_refs WHERE draft_id=? AND claim_id=?", (draft_id, task["claim_id"])).fetchone():
            raise ValueError("修订稿必须保留对应证据的引用。")
        conn.execute("UPDATE tasks SET state='待复核' WHERE id=?", (task_id,))
        event(conn, task_id, "待复核", result, draft_id=draft_id)


def review_revision(project_id, task_id, approved, result):
    result = required(result, "复核结果")
    with connect() as conn:
        task = owned(conn, "tasks", project_id, task_id)
        if task["kind"] != "需改写" or task["state"] != "待复核":
            raise ValueError("当前任务不在待复核状态。")
        state = "已完成" if approved else "待改写"
        conn.execute("UPDATE tasks SET state=? WHERE id=?", (state, task_id))
        event(conn, task_id, state, result)


def project_data(project_id):
    with connect() as conn:
        data = {table: [dict(r) for r in conn.execute(f"SELECT * FROM {table} WHERE project_id=? ORDER BY rowid", (project_id,))]
                for table in ("sources", "claims", "drafts", "tasks")}
        for claim in data["claims"]:
            claim["sources"] = snapshot(conn, project_id, claim["id"])["sources"]
        for draft in data["drafts"]:
            draft["references"] = [json.loads(r[0]) for r in conn.execute("SELECT snapshot FROM draft_refs WHERE draft_id=?", (draft["id"],))]
        for task in data["tasks"]:
            task["events"] = [dict(r) for r in conn.execute("SELECT * FROM task_events WHERE task_id=? ORDER BY id", (task["id"],))]
        # 项目状态由已持久保存的任务推导，重启后保持一致，不另存易失同步的副本。
        pending = [t for t in data["tasks"] if t["state"] != "已完成"]
        data["state"] = "待办处理中" if pending else ("写作中" if data["drafts"] else ("证据核对中" if data["claims"] else "采访中"))
        return data


def seed_demo():
    with connect() as conn:
        conn.execute("BEGIN IMMEDIATE")
        if conn.execute("SELECT 1 FROM migrations WHERE name='step2_demo'").fetchone():
            return
        conn.execute("INSERT INTO sources VALUES(?,?,?,?)", ("S-DEMO-001", DEMO_ID, "受访者甲（虚构匿名）", "我记得上初中时街角已有书摊，具体年份记不清。"))
        conn.execute("INSERT INTO sources VALUES(?,?,?,?)", ("S-DEMO-002", DEMO_ID, "练习用营业记录（虚构资料）", "2001年9月：书摊本月营业20天；未记载首次开业日期。"))
        for cid, statement, status, sid, support in [
            ("C-DEMO-001", "书摊于1998年开业。", "待确认", "S-DEMO-001", "仅支持初中时期已有书摊的个人回忆，无法确定1998年开业。"),
            ("C-DEMO-002", "2001年9月书摊有营业记录。", "有材料支持", "S-DEMO-002", "支持2001年9月有营业活动，不支持首次开业年份或每天营业。")]:
            conn.execute("INSERT INTO claims VALUES(?,?,?,?)", (cid, DEMO_ID, statement, status))
            conn.execute("INSERT INTO claim_sources VALUES(?,?,?)", (cid, sid, support))
        conn.execute("INSERT INTO drafts(id,project_id,version,content) VALUES(?,?,?,?)", ("D-DEMO-001", DEMO_ID, 1, "【虚构匿名练习初稿，含待改写句】书摊从2001年9月起每天都营业。开业年份仍待确认。"))
        ref = snapshot(conn, DEMO_ID, "C-DEMO-002")
        conn.execute("INSERT INTO draft_refs VALUES(?,?,?)", ("D-DEMO-001", "C-DEMO-002", json.dumps(ref, ensure_ascii=False)))
        conn.execute("INSERT INTO migrations VALUES('step2_demo')")
