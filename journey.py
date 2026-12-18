"""五步探究导航与按版本回查的证据关系图。"""
from html import escape
import streamlit as st

STAGES = ["拟采访提纲", "检查采访材料", "核对说法", "整理成文", "评价复核"]


def next_step(data, runs):
    if not data["sources"]:
        if any(r["role"] == "访谈策划员" for r in runs):
            return 1, "记录采访原话，保留受访者不确定的细节。"
        return 0, "先拟定访谈提纲。已有材料也可以直接进入第二步。"
    pending = [t for t in data["tasks"] if t["state"] != "已完成"]
    if any(t["kind"] != "需改写" for t in pending):
        return 2, "还有补访或补证任务，请核对新增材料。"
    if not data["claims"]:
        return 2, "选出一句需要核实的说法，标出它的依据。"
    if not data["drafts"]:
        return 3, "根据核对结果撰写初稿，并关联证据记录。"
    if any(t["state"] == "待改写" for t in pending):
        return 3, "对照修改建议保存修订版，再提交复核。"
    if not data["drafts"][-1]["references"]:
        return 3, "最新稿件没有关联出处，请选中依据并另存一版。"
    if pending:
        return 4, "修订稿已提交，请与老师共同复核。"
    return 4, "查看最新版本的出处与反馈，确认结论没有超出证据范围。"


def stage_picker(pid, data, runs):
    suggested, tip = next_step(data, runs)
    key = pid + ":step"
    if key not in st.session_state:
        st.session_state[key] = STAGES[suggested]
    with st.container(key="journey"):
        selected = st.radio("探究进度", STAGES, horizontal=True, key=key, label_visibility="collapsed")
        if __import__("storage").course_session():
            from team_view import guide
            guide(STAGES.index(selected))
        st.caption(f"建议第 {suggested + 1} 步　{tip}")
    return STAGES.index(selected)


def evidence_map(refs, version=None):
    """Use stored snapshots only when rendering historical drafts."""
    if not refs:
        st.caption("尚未关联证据记录。")
        return
    title = f"第 {version} 版保存时的出处" if version else "当前证据关系"
    parts = [f'<section class="evidence-tree"><header>{title}</header>']
    for ref in refs:
        parts.append(f'<article><div><b>{escape(ref["statement"])}</b>'
                     f'<span>{escape(ref["status"])}</span></div>')
        for source in ref["sources"]:
            parts.append(f'<details open><summary>{escape(source["anonymous"])}</summary>'
                         f'<blockquote>{escape(source["original"])}</blockquote>'
                         f'<p><strong>支持范围</strong>　{escape(source["support"])}</p></details>')
        if not ref["sources"]:
            parts.append('<p>这条说法还没有关联原文。</p>')
        parts.append('</article>')
    st.html("".join(parts) + "</section>")
