"""学生网站：清楚的入口、三个工作区和可读反馈，业务保存沿用 workflow。"""
import html
import streamlit as st
import storage
import workflow as wf
import agent_service as service
import agent_ui as ai
from project_catalog import category
from journey import STAGES, stage_picker, evidence_map

WORKSPACES = ["准备采访", "核对说法", "整理成文"]


def role_map():
    st.markdown("**五步探究，五位学习助手**")
    st.markdown("- **采访准备与记录**　访谈策划员帮你拟提纲，访谈复核员检查原话、提醒追问。\n- **证据核对**　证据核对员检查材料能支持什么。\n- **写作与复核**　写作引导员提出修改问题，形成性评价员复核修订稿。")


def navigate(view, pid=None):
    st.session_state["seen_intro"] = True
    st.session_state["student.view"] = view
    if pid:
        st.session_state["student.project"] = pid


def switch(workspace, claim_id=None):
    st.session_state[st.session_state["student.project"] + ":step"] = STAGES[1 if workspace == WORKSPACES[0] else 2]
    if claim_id:
        st.session_state[f'{st.session_state["student.project"]}:claim_choice'] = claim_id


def project_list(projects):
    students = [p for p in projects if category(p) == "student"]
    if not students:
        st.info("你还没有探究项目。选一个想弄清的问题，开始你的第一次采访吧。")
        st.button("新建我的第一个项目", on_click=navigate, args=("new",), type="primary")
    for p in students:
        with st.container(border=True):
            st.subheader(p["name"])
            st.write(p["question"])
            st.button("继续这个项目", key="open:" + p["id"], on_click=navigate, args=("project", p["id"]))
    if st.session_state.get("student.details"):
        with st.expander("老师查看：历史示例与验收项目"):
            for p in projects:
                if category(p) != "student":
                    st.button(p["name"], key="archive:"+p["id"], on_click=navigate, args=("project",p["id"]))


def home(projects):
    st.title("一段回忆，如何成为有出处的故事？")
    st.markdown('<p class="purpose">在这里，你可以准备采访、核对不同说法，再把发现写成自己的作品。五位学习助手会给你提纲、证据反馈和修改提示。</p>', unsafe_allow_html=True)
    a,b=st.columns([1,1])
    a.button("开始我的探究", type="primary", on_click=navigate, args=("new",), use_container_width=True)
    b.button("查看使用教程" if storage.course_session() else "先看一个示例", on_click=navigate, args=("examples",), use_container_width=True)
    st.divider()
    st.subheader("你来调查和写作，助手帮你想得更清楚")
    for title, text in [("准备采访", "把想弄清的问题变成采访提纲，保留受访者的原话。"),
                        ("核对说法", "看看材料支持什么，哪些地方还需要追问或找资料。"),
                        ("整理成文", "自己写下发现，请助手给建议，留下每一版稿件和出处。")]:
        st.markdown(f"**{title}**　{text}")
    with st.expander("五位助手分别在哪里？"):
        role_map()
    st.divider()
    st.subheader("继续我的项目")
    project_list(projects)


def submit_project():
    st.session_state["new.pending"]=True


def save_new_project():
    try:
        pid=storage.create_project(st.session_state["new.name"],st.session_state["new.question"])
    except ValueError as exc:
        st.session_state["new.error"]=str(exc)
    else:
        navigate("project",pid)


def new_project():
    if not storage.course_session(): st.title("开始一个探究项目")
    st.write("想一想：你想听谁讲述哪段经历？又想弄清楚什么？问题不必一次写得完美，采访后还可以继续核对。")
    with st.form("student.new"):
        st.text_input("项目名称", key="new.name", placeholder="例如：老街上的第一家书店", max_chars=100)
        st.text_area("你想弄清的问题", key="new.question", placeholder="例如：这家书店从哪一年开始营业？哪些回忆和资料能帮助核实？", max_chars=2000)
        st.form_submit_button("创建项目，准备采访", type="primary",on_click=submit_project)
    if "new.error" in st.session_state:
        st.error(st.session_state.pop("new.error"))


def examples():
    from demo_ui import page
    page()


def source_details(refs, data):
    aliases={s["id"]:s["anonymous"] for s in data["sources"]}
    if not refs:
        st.write("这一版还没有关联出处。下次保存时，请选择对应的证据说法。")
    for ref in refs:
        st.markdown("**这版稿件引用的说法**："+ref["statement"])
        st.caption("当时的判断："+ref["status"])
        for s in ref["sources"]:
            st.markdown("**"+aliases.get(s["id"],s["anonymous"])+"**")
            st.text(s["original"])
            st.write("支持范围："+s["support"])
            if st.session_state.get("student.details"):
                st.caption("来源编号："+s["id"])


def interview(pid,data,step):
    if step == 0:
        st.subheader("准备采访，让每一次提问更有收获")
        st.write("访谈策划员会围绕你的调查问题，给出可以问的问题。你可以自己选择和调整，再去亲自采访。")
        ai.run_button(pid,"访谈策划员","请策划员帮我拟提纲")
        ai.feedback(pid,["访谈策划员"],data)
    else:
        st.subheader("保存原话与出处")
        st.write("把原话记下来，先别把模糊的记忆改成确定的事实。也可以在这里保存校刊等资料的摘录。")
        with st.form(pid+":source",clear_on_submit=True):
            who=st.text_input("这份材料来自谁或哪里？",placeholder="使用匿名称呼，例如：受访者甲、校刊摘录")
            text=st.text_area("原文或采访原话",height=150,placeholder="尽量保留原话，包括“大概”“记不清”等表达。")
            save=st.form_submit_button("保存这份材料",type="primary")
        if save:
            ai.action(wf.add_source,pid,who,text,message="材料已保存。可以请复核员帮你检查了。")
        if data["sources"]:
            ai.run_button(pid,"访谈复核员","请复核员检查这些材料")
            ai.feedback(pid,["访谈复核员"],data)
        st.subheader("我的材料")
        if not data["sources"]:
            st.caption("还没有材料。保存上方的原文后，它会留在这里，重新打开项目也能找到。")
        for s in data["sources"]:
            with st.expander(s["anonymous"]):
                st.text(s["original"])
                if st.session_state.get("student.details"):
                    st.caption("来源编号："+s["id"])


def save_claim(pid,statement,status,supports,cid):
    saved=wf.save_claim(pid,statement,status,supports,cid)
    st.session_state["student.focus_claim"]=saved


def evidence(pid,data):
    st.subheader("核对说法：材料到底能说明什么？")
    st.write("先写出一句需要核实的说法，再选择相关材料。来源存在，并不意味着它能支持这句话的全部意思。")
    if not data["sources"]:
        st.info("你还没有保存材料。先到第二步整理原文，再来核对说法。")
        st.button("去保存采访材料",on_click=switch,args=(WORKSPACES[0],))
        return
    claims={c["id"]:c for c in data["claims"]}; sources={s["id"]:s for s in data["sources"]}
    key=pid+":claim_choice"
    focus=st.session_state.pop("student.focus_claim",None)
    if focus in claims: st.session_state[key]=focus
    chosen=st.selectbox("选择一条说法",["new"]+list(claims),index=len(claims),format_func=lambda i:"添加一条新说法" if i=="new" else claims[i]["statement"],key=key)
    current=claims.get(chosen)
    prefix=pid+":"+chosen
    statement=st.text_area("你需要核对的说法",value=current["statement"] if current else "",key=prefix+":statement",placeholder="例如：这项活动首次举办于2012年。")
    selected=st.multiselect("哪些材料与它有关？",list(sources),default=[s["id"] for s in current["sources"]] if current else [],format_func=lambda i:sources[i]["anonymous"],key=prefix+":links",placeholder="选择已保存的材料")
    old={s["id"]:s["support"] for s in current["sources"]} if current else {}
    supports={}
    for sid in selected:
        st.caption(sources[sid]["anonymous"])
        st.text(sources[sid]["original"])
        supports[sid]=st.text_area("它能支持什么？还有什么不能确定？",value=old.get(sid,""),key=prefix+sid+":scope")
    status=st.selectbox("你目前的判断",wf.CHECK_STATES,index=wf.CHECK_STATES.index(current["status"]) if current else 3,key=prefix+":status")
    if st.button("保存这条证据记录",type="primary"):
        ai.action(save_claim,pid,statement,status,supports,current["id"] if current else None,message="证据记录已保存。可以请核对员给你反馈。")
    if current:
        evidence_map([current])
        ai.run_button(pid,"证据核对员","请核对员帮我检查",cid=current["id"])
        ai.feedback(pid,["证据核对员"],data)
        with st.expander("自己添加补访或补证待办"):
            with st.form(prefix+":manual_task"):
                kind=st.radio("还需要做什么？",["需补访","需补证"],format_func=lambda v:ai.ACTION_NAMES[v],horizontal=True)
                gap=st.text_area("还缺少什么？")
                question=st.text_area("接下来要问什么或寻找什么？")
                submit=st.form_submit_button("加入我的待办")
            if submit: ai.action(wf.create_task,pid,current["id"],kind,gap,question,message="已加入待办。")
    material_tasks(pid,data)


def material_tasks(pid,data):
    tasks=[t for t in data["tasks"] if t["kind"]!="需改写"]
    pending=[t for t in tasks if t["state"]!="已完成"]
    if not tasks: return
    st.subheader("接下来要做的事")
    for t in pending:
        with st.expander(ai.ACTION_NAMES[t["kind"]]+"："+t["gap"],expanded=True):
            st.write("你的下一步："+t["next_action"])
            st.caption("进展："+t["state"])
            with st.form(t["id"]+":new_material",clear_on_submit=True):
                who=st.text_input("补充材料的匿名来源")
                quote=st.text_area("补充的原话或原文")
                result=st.text_area("这次补充发现了什么？")
                submit=st.form_submit_button("提交补充材料")
            if submit: ai.action(wf.submit_material,pid,t["id"],who,quote,result,message="补充材料已保存。请回到原说法，关联这份材料并重新核对。")
            st.button("回到这条说法重新核对",key=t["id"]+":return",on_click=switch,args=(WORKSPACES[1],t["claim_id"]))
            if t["state"]=="材料已提交":
                with st.form(t["id"]+":finish"):
                    result=st.text_area("重新核对后，你的结论是什么？")
                    submit=st.form_submit_button("保存处理结果，完成本次待办")
                if submit: ai.action(wf.finish_material,pid,t["id"],result,message="本次补充任务已完成，处理记录已保留。")
    completed=[t for t in tasks if t["state"]=="已完成"]
    if completed:
        with st.expander("已完成的补充任务"):
            for t in completed:
                st.write("**"+ai.ACTION_NAMES[t["kind"]]+"**："+t["gap"])
                for e in t["events"]: st.write(e["state"]+"："+e["result"])


def writing(pid,data,review_only=False):
    if review_only:
        st.subheader("核对稿件与出处")
        if not data["drafts"]:
            st.info("先在第四步保存一版稿件，再回到这里。")
            return
        review(pid,data)
        return
    st.subheader("把发现写成自己的作品")
    st.write("写下你目前能说明的事情，交代材料出处，也保留分歧与待确认的信息。每次保存都会留下独立版本。")
    latest=data["drafts"][-1] if data["drafts"] else None
    claims={c["id"]:c for c in data["claims"]}
    key=pid+":write:"+(latest["id"] if latest else "first")
    with st.form(key):
        content=st.text_area("我的稿件",value=latest["content"] if latest else "",height=240,placeholder="这是你的写作区域。助手会给建议，不会替你自动改写。")
        refs=st.multiselect("这版稿件依据了哪些说法？",list(claims),default=[r["id"] for r in latest["references"] if r["id"] in claims] if latest else [],format_func=lambda i:claims[i]["statement"],placeholder="选择对应的证据记录")
        save=st.form_submit_button("保存这一版稿件",type="primary")
    if save: ai.action(save_draft,pid,content,refs,message="这一版稿件已保存。原先的版本也保留着。")
    if not latest:
        st.caption("先保存初稿，就可以请写作引导员给建议。没有证据时也能存稿，但请继续补上出处。")
        return
    review(pid,data)


def review(pid,data):
    drafts={d["id"]:d for d in data["drafts"]}
    focus=st.session_state.pop("student.focus_draft",None)
    if focus in drafts:
        st.session_state[pid+":feedback_version"]=focus
        st.session_state[pid+":history_version"]=focus
    if not storage.course_session() and st.session_state.get(pid+":step") != STAGES[4]:
        st.subheader("请哪位助手帮你看？")
    selected=st.selectbox("这次反馈针对哪一版？",list(drafts),index=len(drafts)-1,format_func=lambda i:f'版本 {drafts[i]["version"]}',key=pid+":feedback_version")
    if st.session_state.get(pid+":step") == STAGES[4]:
        st.text(drafts[selected]["content"])
        evidence_map(drafts[selected]["references"], drafts[selected]["version"])
    choice=st.radio("如果原句超出了证据范围，你准备怎样做？",["按现有材料调整表述","保留原判断，继续找依据"],horizontal=True,key=pid+":intent")
    intent="限定为某年已举办" if choice=="按现有材料调整表述" else "保留首次，补充依据"
    if storage.course_session():
        final = st.session_state.get(pid+":step") == STAGES[4]
        role = "形成性评价员" if final else "写作引导员"
        ai.run_button(pid,role,"请评价员复核这一版" if final else "请引导员给修改建议",did=selected,intent=intent)
        ai.feedback(pid,[role],data,draft_id=selected)
        if final:
            rewrite_tasks(pid,data)
        else:
            st.caption("保存修订版后，进入第五步查看历史版本、出处与复核待办。")
        return
    a,b=st.columns(2)
    with a: ai.run_button(pid,"写作引导员","请引导员给修改建议",did=selected,intent=intent)
    with b: ai.run_button(pid,"形成性评价员","请评价员复核这一版",did=selected,intent=intent)
    ai.feedback(pid,["写作引导员","形成性评价员"],data,draft_id=selected)
    with st.expander("我的历史稿件与出处"):
        version=st.selectbox("查看保存的版本",list(drafts),index=len(drafts)-1,format_func=lambda i:f'版本 {drafts[i]["version"]}',key=pid+":history_version")
        st.text(drafts[version]["content"])
        st.markdown("**这版文字的出处**")
        source_details(drafts[version]["references"],data)
    rewrite_tasks(pid,data)


def save_draft(pid,content,refs):
    st.session_state["student.focus_draft"]=wf.save_draft(pid,content,refs)


def rewrite_tasks(pid,data):
    tasks=[t for t in data["tasks"] if t["kind"]=="需改写"]
    if not tasks: return
    st.subheader("我的修改与复核待办")
    drafts={d["id"]:d for d in data["drafts"]}
    for t in tasks:
        with st.expander(("已完成" if t["state"]=="已完成" else t["state"])+"："+t["gap"],expanded=t["state"]!="已完成"):
            st.write("原句："); st.text(t["sentence"])
            st.write("修改方向："+t["next_action"])
            if t["state"]=="待改写":
                with st.form(t["id"]+":revision"):
                    revision=st.selectbox("选择你已保存的修订版",list(drafts),index=len(drafts)-1,format_func=lambda i:f'版本 {drafts[i]["version"]}')
                    result=st.text_area("你改了什么？为什么这样改？")
                    submit=st.form_submit_button("提交这版，等待复核")
                if submit: ai.action(wf.submit_revision,pid,t["id"],revision,result,message="修订版已交回复核。助手的建议不会自动替你完成这一步。")
            if t["state"]=="待复核":
                st.info("修订版已提交。即使助手建议可提交，也需要你与老师决定是否完成复核。")
                with st.form(t["id"]+":review"):
                    approved=st.radio("共同确认的结论",["通过","继续修改"],horizontal=True)
                    result=st.text_area("复核说明")
                    submit=st.form_submit_button("确认复核结果")
                if submit: ai.action(wf.review_revision,pid,t["id"],approved=="通过",result,message="复核结果已保存。")
            if t["state"]=="已完成":
                for e in t["events"]: st.write(e["state"]+"："+e["result"])


def main():
    if st.session_state.pop("new.pending",False):
        save_new_project()
    projects=storage.list_projects()
    view=st.session_state.get("student.view","home")
    if storage.course_session() and view in ("home","team"):
        from team_view import gallery
        gallery(navigate, view=="team")
        return
    if storage.course_session():
        from team_view import header, guide
        with st.container(key="observatory"):
            header(navigate)
            if view=="new":
                guide(0,"开始一个探究项目","写下一个你想通过采访弄清的问题。")
            elif view=="projects":
                guide(2,"我的探究项目","在这里继续本次会话中的调查。")
            elif view=="examples" and not st.session_state.get("demo.project"):
                guide(1,"使用教程","跟随五位伙伴，完成一次校园读书节调查。")
            if view=="project" or (view=="examples" and st.session_state.get("demo.project")):
                studio(view,projects)
            else:
                with st.container(key="paper"):
                    content(view,projects)
                    st.divider()
                    ai.mode_selector()
        return
    with st.sidebar:
        st.markdown("### 口述史探究与写作")
        st.caption("听见经历，核实说法，写下自己的发现。")
        if storage.course_session():
            st.button("智能体团队",on_click=navigate,args=("team",),use_container_width=True)
        for label,target in [("首页","home"),("我的项目","projects"),("新建探究项目","new"),("使用教程" if storage.course_session() else "体验示例","examples")]:
            st.button(label,on_click=navigate,args=(target,),use_container_width=True)
        ai.mode_selector()
    content(view, projects)


def studio(view, projects):
    from team_view import orbit, TEAM
    from journey import next_step
    from demo_ui import STEPS
    tutorial = view == "examples"
    pid = st.session_state["demo.project" if tutorial else "student.project"]
    data = wf.project_data(pid)
    runs = service.list_runs(pid)
    stages = STEPS if tutorial else STAGES
    key = "demo.step" if tutorial else pid + ":step"
    suggested, tip = next_step(data, runs)
    index = stages.index(st.session_state.setdefault(key, stages[0 if tutorial else suggested]))
    if tutorial:
        done = {i for i, role in enumerate(TEAM) if any(r["role"]==role[0] for r in runs)}
    else:
        done = {i for i, complete in enumerate([
            data["sources"] or any(r["role"]==TEAM[0][0] for r in runs),
            data["sources"], data["claims"], data["drafts"],
            data["drafts"] and any(r["role"]==TEAM[4][0] and r["output"].get("draft_id")==data["drafts"][-1]["id"] for r in runs)
        ]) if complete}
    with st.container(key="studio"):
        left,right = st.columns([3.6,1], gap="medium")
        with right:
            orbit(key,stages,index,done)
        with left, st.container(key="paper"):
            label = "使用教程　·　虚构材料" if tutorial else "自主探究"
            st.html(f'<div class="phase">✦　{label}　 /　{index+1:02d}　{TEAM[index][1]}</div>')
            content(view, projects)
            if not tutorial and suggested!=index:
                st.caption("下一步建议　"+tip)
            st.divider()
            ai.mode_selector()


def content(view,projects):
    if st.session_state.get("student.notice"):
        st.success(st.session_state.pop("student.notice"))
    if view=="home": home(projects)
    elif view=="projects":
        if not storage.course_session():
            st.title("我的探究项目")
        elif any(category(x)=="student" for x in projects):
            st.button("新建探究项目",on_click=navigate,args=("new",),type="primary")
        project_list(projects)
    elif view=="new": new_project()
    elif view=="examples": examples()
    else:
        pid=st.session_state.get("student.project")
        project=next((p for p in projects if p["id"]==pid),None)
        if not project:
            navigate("home"); st.rerun()
        st.title(project["name"])
        if category(project)!="student":
            st.caption("虚构匿名示例。这里的材料与作品是练习用的，不是真实历史。")
        st.markdown('<div class="question"><strong>我想弄清的问题</strong><br>'+html.escape(project["question"])+ '</div>',unsafe_allow_html=True)
        if not storage.course_session(): st.caption("采访、证据判断与写作由你完成；助手的反馈供你选择和修改。")
        if not storage.course_session():
            with st.expander("五位助手分别在哪里？"):
                role_map()
        data=wf.project_data(pid)
        step=STAGES.index(st.session_state[pid+":step"]) if storage.course_session() else stage_picker(pid,data,service.list_runs(pid))
        if step<2: interview(pid,data,step)
        elif step==2: evidence(pid,data)
        else: writing(pid,data,review_only=step==4)
        ai.history(pid)
