"""模型 JSON 的严格结构、动作和引用校验；不声称能判定证据的语义真伪。"""
from dataclasses import fields
import json
from deepseek_client import RoleError
from simulated_agents import RoleOutput, validate_output, assess_draft, checker, known_record

RESULTS = {"可提交", "措辞需改", "依据不足"}
ADVICE = {"继续写作", "需补访", "需补证", "待确认"}
STATUS = {"有材料支持", "仅有单一来源", "存在分歧", "待确认"}
RECIPIENTS = {
    "访谈策划员": {"访谈复核员", "学生"},
    "访谈复核员": {"证据核对员", "访谈策划员"},
    "证据核对员": {"写作引导员", "形成性评价员", "访谈策划员"},
    "写作引导员": {"学生", "形成性评价员", "证据核对员"},
    "形成性评价员": {"学生", "写作引导员", "证据核对员"},
}


def reject(message="模型字段、类型或动作不符合角色契约。", code="schema"):
    raise RoleError(code, message)


def text(value, blank=False):
    return isinstance(value, str) and (blank or bool(value.strip())) and len(value) <= 30000


def shape(item, required, nullable=(), blanks=()):
    if not isinstance(item, dict) or set(item) != set(required):
        reject()
    for key in required:
        if key in nullable and item[key] is None:
            continue
        if not text(item[key], key in blanks):
            reject()


def parse_output(raw, data, role):
    if not isinstance(raw, str) or not raw.strip():
        reject("模型返回空内容，未进入后续角色。", "empty")
    def unique(pairs):
        result = {}
        for key, value in pairs:
            if key in result:
                reject("模型 JSON 存在重复字段。", "invalid_json")
            result[key] = value
        return result
    try:
        obj = json.loads(raw, object_pairs_hook=unique, parse_constant=lambda _: reject("模型 JSON 含非法数值。", "invalid_json"))
    except (json.JSONDecodeError, RecursionError):
        reject("模型内容不是可解析的 JSON 对象。", "invalid_json")
    core = {"project_id", "role", "summary", "recipients", "citations", "findings", "suggestions"}
    if not isinstance(obj, dict) or not core.issubset(obj) or not set(obj).issubset({f.name for f in fields(RoleOutput)}):
        reject()
    # 元数据由服务端绑定；若模型主动返回，则下方仍严格核对，绝不修正错误引用。
    draft = data.draft if role in ("写作引导员", "形成性评价员") else None
    obj.setdefault("draft_id", draft["id"] if draft else None)
    obj.setdefault("version", draft["version"] if draft else None)
    obj.setdefault("scope", "模型建议；结构与引用校验通过不代表证据支持判断，须人工确认。")
    for key in ("project_id", "role", "summary", "scope"):
        if not text(obj[key]):
            reject()
    if obj["project_id"] != data.project_id or obj["role"] != role:
        reject("模型返回了错误的项目或角色。", "identity")
    for key in ("recipients", "citations", "findings", "suggestions"):
        if not isinstance(obj[key], list) or len(obj[key]) > 100:
            reject()
    if not obj["recipients"] or any(not isinstance(v, str) or v not in RECIPIENTS[role] for v in obj["recipients"]):
        reject()
    if role in ("写作引导员", "形成性评价员"):
        if not data.draft or obj["draft_id"] != data.draft["id"] or type(obj["version"]) is not int or obj["version"] != data.draft["version"]:
            reject("模型引用的稿件编号或版本不匹配。", "draft_reference")
    elif obj["draft_id"] is not None or obj["version"] is not None:
        reject()
    claims = {c["id"]: c for c in data.draft["references"]} if data.draft else {}
    claims.update({c["id"]: c for c in data.claims})
    for quote in obj["citations"]:
        shape(quote, ("source_id", "claim_id", "quote", "support"), nullable=("claim_id",))
        if role in ("证据核对员", "写作引导员", "形成性评价员") and claims and quote["claim_id"] is None:
            reject("模型未把引文关联到对应说法。", "source_reference")
        if quote["claim_id"] is not None:
            claim = claims.get(quote["claim_id"])
            if not claim or quote["source_id"] not in {s["id"] for s in claim["sources"]}:
                reject("模型引用的来源没有关联到对应说法。", "source_reference")
    if role in ("写作引导员", "形成性评价员") and claims and not obj["citations"]:
        reject("写作或评价输出缺少对应版本的来源引文。", "source_reference")
    allowed_actions = {"访谈策划员": set(), "访谈复核员": {"需补访"}, "证据核对员": {"需补访", "需补证"}, "写作引导员": {"需改写", "需补证"}, "形成性评价员": set()}
    for item in obj["suggestions"]:
        shape(item, ("kind", "claim_id", "reason", "next_action", "sentence", "draft_id"), nullable=("claim_id", "draft_id"), blanks=("sentence",))
        if item["kind"] not in allowed_actions[role] or (item["claim_id"] is not None and item["claim_id"] not in claims):
            reject()
        if item["kind"] == "需改写":
            if not data.draft or item["draft_id"] != data.draft["id"] or not item["sentence"] or item["sentence"] not in data.draft["content"]:
                reject("模型需改写原句不在对应稿件版本中。", "draft_reference")
            if not any(q["claim_id"] == item["claim_id"] for q in obj["citations"]):
                reject()
        elif item["draft_id"] is not None and (not data.draft or item["draft_id"] != data.draft["id"]):
            reject()
        if item["sentence"] and (not data.draft or item["sentence"] not in data.draft["content"]):
            reject("模型引用的原句不在稿件中。", "draft_reference")
    findings = obj["findings"]
    if not findings:
        reject()
    for f in findings:
        if role == "访谈策划员":
            shape(f, ("question", "claim_id", "source_id"), nullable=("claim_id", "source_id"))
        elif role == "访谈复核员":
            shape(f, ("source_id", "quote", "experience", "detail_to_ask", "handoff"))
            if f["experience"] not in ("转述", "亲历（自述，未独立核实）", "未说明 / 资料记录") or f["handoff"] not in ("访谈策划员", "证据核对员"):
                reject()
        elif role == "证据核对员":
            shape(f, ("claim_id", "statement", "status", "advice", "support"))
            if f["claim_id"] not in claims or f["statement"] != claims[f["claim_id"]]["statement"] or f["status"] not in STATUS or f["advice"] not in ADVICE:
                reject()
            if not any(q["claim_id"] == f["claim_id"] for q in obj["citations"]):
                reject()
        elif role == "写作引导员":
            shape(f, ("result", "sentence", "guiding_question"))
            if f["result"] not in RESULTS or f["sentence"] not in data.draft["content"]:
                reject("写作反馈动作或稿件原句不匹配。", "draft_reference")
        else:
            if isinstance(f, dict) and set(f) == {"dimension", "feedback"}:
                shape(f, ("dimension", "feedback"))
            else:
                shape(f, ("result", "feedback", "sentence"))
                if f["result"] not in RESULTS:
                    reject()
                if f["sentence"] not in data.draft["content"]:
                    reject("评价所引原句不在当前稿件版本中。", "draft_reference")
        if f.get("claim_id") is not None and f["claim_id"] not in claims:
            reject("反馈关联的说法不在本次输入中。", "source_reference")
    if role == "证据核对员" and (len(findings) != len(claims) or {f["claim_id"] for f in findings} != set(claims)):
        reject()
    if role == "证据核对员":
        for f in findings:
            actions = [s["kind"] for s in obj["suggestions"] if s["claim_id"] == f["claim_id"]]
            if f["advice"] in ("需补访", "需补证") and (not actions or set(actions) != {f["advice"]}):
                reject("证据建议与待办动作不一致。", "routing")
            if f["advice"] in ("继续写作", "待确认") and actions:
                reject("该说法的建议不应同时创建补访或补证动作。", "routing")
    if role == "访谈复核员" and {f["source_id"] for f in findings} != {s["id"] for s in data.sources}:
        reject()
    if role == "写作引导员":
        if len(findings) != 1:
            reject()
        result = findings[0]["result"]
        kinds = {s["kind"] for s in obj["suggestions"]}
        if (result == "可提交" and kinds) or (result == "措辞需改" and kinds != {"需改写"}) or (result == "依据不足" and kinds - {"需补证"}):
            reject("写作反馈与回退动作不一致。", "routing")
    if role == "形成性评价员":
        dimensions = [f["dimension"] for f in findings if "dimension" in f]
        results = [f["result"] for f in findings if "result" in f]
        if len(dimensions) != 3 or set(dimensions) != {"问题可核实", "说法可追溯", "分歧表达准确"} or len(results) != 1:
            reject()
        target = {"可提交": "学生", "措辞需改": "写作引导员", "依据不足": "证据核对员"}[results[0]]
        if obj["recipients"] != [target]:
            reject("评价结果与交接对象不一致。", "routing")
    try:
        output = RoleOutput(**obj)
        validate_output(data, output)
    except (ValueError, KeyError, TypeError):
        reject("来源编号、引用摘录或稿件原句校验失败。", "reference")
    # 仅对已知虚构样例加确定性支持边界约束；不把通用语义核验伪装成已解决。
    if role in ("写作引导员", "形成性评价员") and data.draft and data.draft["content"] == "校园读书节首次举办于2012年。":
        expected, _, _ = assess_draft(data)
        if {f["result"] for f in findings if "result" in f} != {expected}:
            reject("校刊的已举办记录不能直接支持首次判断，模型分流已拦截。", "support_boundary")
    if role == "证据核对员":
        expected = checker(data)
        for f, e in zip(findings, expected.findings):
            claim = claims[f["claim_id"]]
            if claim["statement"] == "校园读书节首次举办于2012年。" and any(known_record(s) for s in claim["sources"]):
                e = next(x for x in expected.findings if x["claim_id"] == f["claim_id"])
                if f["advice"] != e["advice"]:
                    reject("首次判断的模型建议超出了已知样例证据范围。", "support_boundary")
    return output
