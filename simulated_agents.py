"""五个无网络、无数据库副作用的规则角色；第四步可替换函数实现，沿用输入输出契约。"""
from dataclasses import asdict, dataclass, field
import re

ROLES = ("访谈策划员", "访谈复核员", "证据核对员", "写作引导员", "形成性评价员")
SCOPE = "模拟规则只识别校园读书节的固定校刊/筹备记录句式、首次与已举办的差别，以及明确的含糊回忆。其他材料仅反馈待人工判断，不代表事实核验。"


@dataclass
class RoleInput:
    project_id: str
    question: str
    sources: list
    claims: list
    draft: dict | None = None
    handoffs: list = field(default_factory=list)
    intent: str = "限定为某年已举办"


@dataclass
class RoleOutput:
    project_id: str
    role: str
    summary: str
    recipients: list
    citations: list = field(default_factory=list)
    findings: list = field(default_factory=list)
    suggestions: list = field(default_factory=list)
    draft_id: str | None = None
    version: int | None = None
    scope: str = SCOPE

    def to_dict(self):
        return asdict(self)


def citation(source, support, claim_id=None):
    return {"source_id": source["id"], "quote": source["original"], "support": support, "claim_id": claim_id}


def suggestion(kind, claim_id, reason, action, sentence="", draft_id=None):
    return dict(kind=kind, claim_id=claim_id, reason=reason, next_action=action, sentence=sentence, draft_id=draft_id)


def known_record(source):
    for kind, pattern in [
        ("已举办", r"校刊记载：(\d{4})年已举办校园读书节。"),
        ("首次", r"活动筹备记录：校园读书节首次举办于(\d{4})年。"),
    ]:
        match = re.fullmatch(pattern, source["original"])
        if match:
            return kind, match[1]
    return None


def vague(source):
    return any(word in source["original"] for word in ("记不清", "好像", "大概"))


def planner(data):
    findings = [{"question": "请描述你亲历的校园活动，并说明大约年份及可查找的记录。", "claim_id": None, "source_id": None}]
    for output in data.handoffs:
        for item in output.get("suggestions", []):
            if item["kind"] in ("需补访", "需补证"):
                matching = [c for c in output["citations"] if c.get("claim_id") == item["claim_id"] or item["claim_id"] is None]
                findings.append({"question": item["next_action"], "claim_id": item["claim_id"], "source_id": matching[0]["source_id"] if matching else None})
    for source in data.sources:
        if vague(source):
            claim = next((c for c in data.claims if any(s["id"] == source["id"] for s in c["sources"])), None)
            findings.append({"question": "你当时是否亲自参加？能否用年级、照片或活动记录缩小年份范围？", "source_id": source["id"], "claim_id": claim["id"] if claim else None})
    return RoleOutput(data.project_id, "访谈策划员", "已生成采访提纲与有编号锚点的补访问题。", ["访谈复核员", "学生"],
                      [citation(s, "线索仅用于设计追问，不是年份已核实的结论") for s in data.sources], findings)


def reviewer(data):
    findings, suggestions, citations = [], [], []
    for source in data.sources:
        text = source["original"]
        marker = "转述" if "听说" in text else ("亲历（自述，未独立核实）" if any(w in text for w in ("我参加", "参加过", "我亲眼")) else "未说明 / 资料记录")
        claim = next((c for c in data.claims if any(s["id"] == source["id"] for s in c["sources"])), None)
        cid = claim["id"] if claim else None
        citations.append(citation(source, "保留原话；亲历或转述标记依据字面表述，需学生判断", cid))
        findings.append({"source_id": source["id"], "quote": text, "experience": marker,
                         "detail_to_ask": "参与方式与准确年份" if vague(source) else "暂无规则识别的缺口，仍需人工判断",
                         "handoff": "访谈策划员" if vague(source) else "证据核对员"})
        if vague(source):
            suggestions.append(suggestion("需补访", cid, "受访者年份含糊，不能作为准确起始年份。", "你是否亲历？能否提供年级、照片或活动记录帮助确认年份？"))
    return RoleOutput(data.project_id, "访谈复核员", "已保留带编号原文并标记亲历、转述及待补问细节。", ["证据核对员", "访谈策划员"], citations, findings, suggestions)


def checker(data):
    citations, findings, suggestions = [], [], []
    for claim in data.claims:
        sources = claim["sources"]
        records = [(s, known_record(s)) for s in sources if known_record(s)]
        match = re.fullmatch(r"校园读书节(首次举办于|于)(\d{4})年(已举办)?。", claim["statement"])
        status, advice = "待确认", "待确认"
        support = "超出模拟规则范围，需学生人工核对；不能据此自动判定。"
        if any(vague(s) for s in sources) and not records:
            advice, support = "需补访", "含糊的个人回忆不能确认准确年份。"
        elif match and records:
            target, first = match[2], match[1] == "首次举办于"
            first_years = {r[1] for _, r in records if r[0] == "首次"}
            held_years = {r[1] for _, r in records if r[0] == "已举办"}
            if len(first_years) > 1 or (first_years and first and target not in first_years) or (first_years and held_years and min(held_years) < min(first_years)):
                status, advice, support = "存在分歧", "待确认", "记录中的起始年份相互不一致；需保留分歧，不能直接确定首次年份。"
            elif first and target not in first_years:
                advice, support = "需补证", f"校刊只证明某年已经举办，不能证明首次举办于{target}年。"
            elif (first and target in first_years) or (not first and target in held_years | first_years):
                status, advice = ("有材料支持" if len(records) > 1 else "仅有单一来源"), "继续写作"
                support = f"字面记录支持{target}年{'首次举办' if first else '已举办'}；资料真实性及独立性仍由学生核查。"
        for source in sources:
            citations.append(citation(source, support, claim["id"]))
        findings.append({"claim_id": claim["id"], "statement": claim["statement"], "status": status, "advice": advice, "support": support})
        if advice in ("需补访", "需补证"):
            action = "寻找首次活动的筹备记录、最早活动通知或更早校刊，并核对起始年份。" if advice == "需补证" else "你是否亲历？能否用年级、照片或活动记录缩小年份范围？"
            suggestions.append(suggestion(advice, claim["id"], support, action))
    return RoleOutput(data.project_id, "证据核对员", "已按说法列出支持范围与后续建议；仅为规则反馈。", ["写作引导员", "形成性评价员", "访谈策划员"], citations, findings, suggestions)


def assess_draft(data):
    draft = data.draft
    if not draft:
        raise ValueError("请先保存并选择稿件版本。")
    refs = draft["references"]
    sources = [s for c in refs for s in c["sources"]]
    text = draft["content"]
    first = re.fullmatch(r"校园读书节首次举办于(\d{4})年。", text)
    safe = re.fullmatch(r"(?:据)?校刊记载，(\d{4})年已举办校园读书节。(?:开办年份仍待确认。|不同资料对开办年份存在分歧，仍待确认。)?", text)
    citations = [citation(s, s["support"], c["id"]) for c in refs for s in c["sources"]]
    if first:
        if any(c["status"] == "存在分歧" for c in refs):
            return "依据不足", "证据快照标有分歧，不能把首次年份写成确定事实。", citations
        records = [known_record(s) for s in sources]
        first_years = {r[1] for r in records if r and r[0] == "首次"}
        held_years = {r[1] for r in records if r and r[0] == "已举办"}
        if first_years == {first[1]} and not any(y < first[1] for y in held_years):
            return "可提交", "首次年份有对应字面记录，仍须学生确认资料真实性。", citations
        if first_years and (first_years != {first[1]} or any(y < first[1] for y in held_years)):
            return "依据不足", "所引记录存在年份分歧，不能确定首次年份。", citations
        if first[1] in held_years and data.intent == "限定为某年已举办":
            return "措辞需改", "已有某年举办的依据，但“首次”超出了支持范围。", citations
        return "依据不足", "保留首次结论需要首次活动依据；现有材料不能支持。", citations
    if safe and any(known_record(s) == ("已举办", safe[1]) for s in sources):
        if any(c["status"] == "存在分歧" for c in refs) and "存在分歧" not in text:
            return "措辞需改", "该版本证据快照存在分歧，稿件尚未明确交代分歧。", citations
        return "可提交", "表述限定为校刊记载的已举办年份，没有把它当成首次年份。", citations
    return "依据不足", "超出模拟稿件句式范围，或未引用对应材料。需学生人工判断，不自动判为可提交。", citations


def guide(data):
    result, reason, citations = assess_draft(data)
    items = []
    if result != "可提交" and citations and not reason.startswith("超出模拟"):
        items.append(suggestion("需改写" if result == "措辞需改" else "需补证", citations[0]["claim_id"], reason,
                                "这份材料说明的是首次，还是那一年已经举办？你准备保留结论并补证，还是缩小表述范围？",
                                data.draft["content"], data.draft["id"]))
    return RoleOutput(data.project_id, "写作引导员", reason, ["学生", "形成性评价员"] if result != "依据不足" else ["学生", "证据核对员"],
                      citations, [{"result": result, "sentence": data.draft["content"], "guiding_question": "哪些词超出了现有材料能支持的范围？"}], items,
                      data.draft["id"], data.draft["version"])


def evaluator(data):
    result, reason, citations = assess_draft(data)
    if result == "可提交" and "哪一年" not in data.question:
        result, reason = "依据不足", "当前规则不能判断此调查问题是否可核实，需人工评价，不自动判为可提交。"
    findings = [
        {"dimension": "问题可核实", "feedback": "调查问题可通过校刊、筹备记录与采访核查。" if "哪一年" in data.question else "当前规则不能判断该调查问题，需人工评价。"},
        {"dimension": "说法可追溯", "feedback": f"本版本保留{len(citations)}条来源引用快照。" if citations else "未找到本版本引用记录。"},
        {"dimension": "分歧表达准确", "feedback": reason},
        {"result": result, "feedback": reason},
    ]
    target = "学生" if result == "可提交" else ("写作引导员" if result == "措辞需改" else "证据核对员")
    return RoleOutput(data.project_id, "形成性评价员", f"{result}：{reason}", [target], citations, findings,
                      draft_id=data.draft["id"], version=data.draft["version"])


ROLE_FUNCTIONS = dict(zip(ROLES, (planner, reviewer, checker, guide, evaluator)))


def validate_output(data, output):
    if output.project_id != data.project_id or output.role not in ROLES:
        raise ValueError("角色输出的项目编号或角色无效。")
    sources = {s["id"]: s for s in data.sources}
    for claim in data.claims:
        sources.update({s["id"]: s for s in claim["sources"]})
    if data.draft:
        for ref in data.draft["references"]:
            sources.update({s["id"]: s for s in ref["sources"]})
    claim_ids = {c["id"] for c in data.claims} | ({c["id"] for c in data.draft["references"]} if data.draft else set())
    if output.draft_id and (not data.draft or output.draft_id != data.draft["id"] or output.version != data.draft["version"]):
        raise ValueError("输出稿件版本与输入不一致。")
    for item in output.citations:
        source = sources.get(item["source_id"])
        if not source or source["project_id"] != data.project_id or not item["quote"] or item["quote"] not in source["original"]:
            raise ValueError("引用来源不属于当前项目，或原文摘录不在材料中。")
        if item.get("claim_id") and item["claim_id"] not in claim_ids:
            raise ValueError("引用说法不在本次输入中。")
    for item in output.findings:
        if item.get("source_id") and item["source_id"] not in sources:
            raise ValueError("反馈来源不在本次输入中。")
        if item.get("quote") and item["quote"] not in sources[item["source_id"]]["original"]:
            raise ValueError("反馈原文不在材料中。")
    for item in output.suggestions:
        if item["claim_id"] and item["claim_id"] not in claim_ids:
            raise ValueError("建议说法不在本次输入中。")
        if item["sentence"] and (not data.draft or item["sentence"] not in data.draft["content"]):
            raise ValueError("建议中的原句不在所选稿件中。")
    return output.to_dict()
