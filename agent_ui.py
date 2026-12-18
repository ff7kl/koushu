"""面向学生展示角色建议；技术数据仅在老师主动打开时出现。"""
import json
import streamlit as st
import storage
import agent_service as service
from deepseek_client import load_config, RoleError

ACTION_NAMES = {"需补访": "再问一次", "需补证": "补充材料", "需改写": "修改这句话"}


def action(function, *args, message="已保存。"):
    try:
        result = function(*args)
    except ValueError as exc:
        st.error(str(exc))
        return
    st.session_state["student.notice"] = message
    st.rerun()


def clear_guest():
    st.session_state["guest.db"].close()
    st.session_state.clear()


def mode_selector():
    if storage.is_guest():
        session = storage.course_session()
        if not session:
            st.caption("访客模式 · 仅当前页面可见")
        elif st.session_state.get("student.view") == "project":
            st.caption(f"DeepSeek · 剩余 {12-session.calls} 次请求 · 运行助手会发送相关匿名材料")
        with st.expander("结束体验"):
            st.write("将清除本次体验中的所有项目和稿件。")
            st.button("确认清除并重新开始", on_click=clear_guest)
        return
    try:
        configured = bool(load_config().api_key)
    except RoleError:
        configured = False
    if "student.feedback_mode" not in st.session_state:
        st.session_state["student.feedback_mode"] = "示例练习"
    with st.expander("学习助手设置"):
        st.radio("反馈方式", ["智能助手", "示例练习"], key="student.feedback_mode")
        st.caption("智能助手会把项目相关材料发送给 DeepSeek 并消耗额度。仅使用经授权的匿名材料。示例练习使用本地固定规则。")
        if not configured:
            st.caption("当前未配置智能助手。可以先体验虚构示例，或请老师完成配置。")
        st.checkbox("老师查看运行详情", key="student.details")


def mode():
    if storage.course_session() and st.session_state.get("student.view") == "project":
        return service.DEEPSEEK
    if storage.is_guest():
        return service.SIMULATION
    return service.DEEPSEEK if st.session_state.get("student.feedback_mode") == "智能助手" else service.SIMULATION


def run_button(pid, role, label, cid=None, did=None, intent="限定为某年已举办"):
    if storage.course_session() and mode() == service.DEEPSEEK:
        try:
            configured = bool(load_config().api_key)
        except RoleError:
            configured = False
        if not configured:
            st.warning("服务端未配置 DeepSeek，仍可保存项目或打开使用教程。")
            return
    if st.button(label, key=f"{pid}:run:{role}", type="primary"):
        try:
            with st.spinner(f"{role}正在阅读你的内容…"):
                service.run_single_role(pid, role, cid, did, intent, mode())
        except ValueError as exc:
            st.error("助手未完成反馈。已保存的内容仍在，请查看原因或进入使用教程。")
            with st.expander("查看原因"):
                st.write(str(exc))
        else:
            st.rerun()


def render_run(run, data, compact=False, lesson_review=None):
    out = run["output"]
    aliases = {s["id"]: s["anonymous"] for s in data["sources"]}
    st.markdown(f'**{run["role"]}的反馈**')
    if out["version"]:
        st.caption(f'稿件版本 {out["version"]}')
    review = run["role"] == "访谈复核员"
    if lesson_review and review and run["mode"] == service.SIMULATION:
        st.write(lesson_review[0])
        st.markdown("**追问**　" + lesson_review[1])
        if not compact:
            with st.expander("回看材料"):
                for item in out["findings"]:
                    st.write(aliases.get(item["source_id"], "采访材料") + " · " + item["experience"])
                    st.text(item["quote"])
        return
    if not review or run["mode"] == service.DEEPSEEK:
        st.write(out["summary"])
    gaps = []
    for item in out["findings"]:
        if "question" in item:
            st.write("• " + item["question"])
        elif "experience" in item:
            if not item["detail_to_ask"].startswith("暂无规则识别"):
                gaps.append(aliases.get(item["source_id"], "采访材料") + " · " + item["detail_to_ask"])
        elif "advice" in item:
            st.write("核对的说法：" + item["statement"])
            st.write("目前的判断：" + item["status"])
            st.write("这些材料能说明什么：" + item["support"])
        elif "dimension" in item:
            st.write(f'**{item["dimension"]}**：{item["feedback"]}')
        elif "guiding_question" in item:
            st.write("请想一想：" + item["guiding_question"])
        elif "result" in item:
            st.info("建议：" + item["result"] + "。是否采纳和完成复核，仍由你与老师决定。")
    if gaps:
        st.write("待核实：" + "；".join(gaps))
    elif review and run["mode"] == service.SIMULATION:
        st.write("暂未发现明显缺口，请对照原文确认。")
    if out["citations"] and not compact:
        with st.expander("助手依据了哪些材料？"):
            for q in out["citations"]:
                marker = next((f["experience"] for f in out["findings"] if "experience" in f and f["source_id"] == q["source_id"]), "")
                st.write(aliases.get(q["source_id"], "已保存的来源") + (" · " + marker if marker else ""))
                st.text(q["quote"])
                st.write("支持范围：" + q["support"])
    if not compact:
        for index, item in enumerate(out["suggestions"]):
            st.markdown("**接下来可以做**：" + item["next_action"])
            if item["sentence"]:
                st.write("需要留意的原句：")
                st.text(item["sentence"])
            if item["claim_id"] and st.button("加入待办：" + ACTION_NAMES[item["kind"]], key=f'{run["id"]}:{index}'):
                action(service.confirm_suggestion, run["project_id"], run["id"], index, message="已加入待办。你可以在当前项目继续处理。")
        if run["role"] == "证据核对员" and not run["input"]["draft"]:
            if st.button("我已核对，保存这份判断", key=run["id"] + ":accept"):
                action(service.accept_evidence, run["project_id"], run["id"], message="这份证据判断已保存。")
        if run["decisions"]:
            st.success("你已经采纳过这条反馈中的建议，相关记录已保留。")
        if st.session_state.get("student.details"):
            with st.expander("老师查看：字段与交接记录"):
                st.code(json.dumps({"input":run["input"],"output":out,"run_id":run["id"]},ensure_ascii=False,indent=2),language="json")


def feedback(pid, roles, data, draft_id=None, lesson_review=None):
    runs = [r for r in service.list_runs(pid) if r["role"] in roles]
    if draft_id is not None:
        runs = [r for r in runs if r["output"].get("draft_id") == draft_id]
    if not runs:
        return
    render_run(runs[-1], data, lesson_review=lesson_review)
    if len(runs) > 1:
        with st.expander("查看以前的反馈"):
            for r in reversed(runs[:-1]):
                render_run(r, data, compact=True)
                st.divider()


def history(pid):
    if not st.session_state.get("student.details"):
        return
    with st.expander("老师查看：协作与失败记录"):
        for r in service.list_runs(pid):
            st.write(f'{r["role"]}交给{"、".join(r["output"]["recipients"])}：{r["output"]["summary"]}')
        for f in service.list_failures(pid):
            st.write(f'{f["role"]}未完成反馈：{f["message"]}')
