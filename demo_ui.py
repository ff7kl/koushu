"""唯一的体验示范：五步对应五个角色，复用原存储和角色服务。"""
from uuid import uuid4
import streamlit as st
import storage
import workflow as wf
import agent_service as service
import agent_ui as ai
from journey import evidence_map

STEPS=["1 设计采访","2 复核材料","3 核对证据","4 修改初稿","5 复核修订"]
ROLES=["访谈策划员","访谈复核员","证据核对员","写作引导员","形成性评价员"]
JOURNAL="校刊记载：2012年已举办校园读书节。"
MEMORY="我好像在2010年前后参加过读书节，具体哪一年记不清。"
FIRST="校园读书节首次举办于2012年。"
REVISION="据校刊记载，2012年已举办校园读书节。开办年份仍待确认。"


def create_demo():
    pid="example-v2-"+str(uuid4())
    with storage.connect() as conn:
        conn.execute("INSERT INTO projects VALUES(?,?,?)",(pid,"校园读书节体验（虚构匿名）","校园读书节从哪一年开始？哪些材料能核实？"))
    return pid


def save_materials(pid,journal,memory):
    data=wf.project_data(pid)
    if data["sources"]:
        raise ValueError("练习材料已保存，直接请复核员检查即可。")
    wf.required(journal,"校刊原文"); wf.required(memory,"采访原话")
    wf.add_source(pid,"校刊摘录（虚构）",journal)
    wf.add_source(pid,"受访者甲（虚构）",memory)


def save_claim(pid,statement,scope):
    data=wf.project_data(pid)
    return wf.save_claim(pid,statement,"待确认",{data["sources"][0]["id"]:scope},data["claims"][0]["id"] if data["claims"] else None)


def save_draft(pid,text,revision=False):
    data=wf.project_data(pid)
    if not data["claims"]: raise ValueError("请先完成第三步，保存证据说法。")
    if data["drafts"] and data["drafts"][-1]["content"]==text: return
    cid=data["claims"][0]["id"]
    if revision:
        if not data["drafts"]: raise ValueError("请先保存初稿。")
        wf.save_claim(pid,"校园读书节于2012年已举办。","仅有单一来源",{data["sources"][0]["id"]:"支持2012年已举办，不支持首次。"},cid)
    wf.save_draft(pid,text,[cid])


def goto(step):
    st.session_state["demo.step"]=STEPS[step]


def page(public=False):
    if public:
        st.caption("基于证据推理的初中探究性写作多智能体系统　／　口述史采访与写作")
    st.title("校园读书节从哪一年开始？")
    if not storage.course_session() or not st.session_state.get("demo.project"): st.caption("校史调查　／　全部人物、校刊和作品均为虚构。")
    if not storage.course_session(): st.write("按五步依次试用五位助手。")
    demos=[p for p in storage.list_projects() if p["id"].startswith("example-v2-")]
    pid=st.session_state.get("demo.project")
    if pid not in {p["id"] for p in demos}:
        pid=demos[0]["id"] if demos else None
    if not pid:
        st.info("受访者记得自己在2010年前后参加过读书节，校刊只留下了2012年的记录。哪些话能写进校史？")
        st.markdown("**调查路线**　设计采访、复核材料、核对证据、修改初稿、评价复核。")
        if st.button("开始这次体验",type="primary"):
            st.session_state["demo.project"]=create_demo(); goto(0); st.rerun()
        return
    st.session_state["demo.project"]=pid
    selected=st.session_state["demo.step"] if storage.course_session() else st.radio("体验进度",STEPS,horizontal=True,key="demo.step")
    index=STEPS.index(selected)
    data=wf.project_data(pid)
    if not storage.course_session(): st.subheader(ROLES[index])
    if index==0:
        st.write("受访者只记得大概的年份。怎样追问，才能找到可以核对的线索？")
        ai.run_button(pid,ROLES[0],"生成采访提纲")
    elif index==1:
        st.write("假设你已经采访并找到校刊。下面是虚构材料，读完后点击保存，再请复核员检查。")
        if not data["sources"]:
            with st.form(pid+":demo_materials"):
                journal=st.text_area("校刊摘录（虚构）",value=JOURNAL,disabled=public)
                memory=st.text_area("受访者甲的原话（虚构）",value=MEMORY,disabled=public)
                if public:
                    journal,memory=JOURNAL,MEMORY
                save=st.form_submit_button("保存这两份练习材料")
            if save: ai.action(save_materials,pid,journal,memory,message="两份练习材料已保存，现在请复核员检查。")
        else:
            for s in data["sources"]:
                st.markdown("**"+s["anonymous"]+"**"); st.text(s["original"])
            ai.run_button(pid,ROLES[1],"检查材料中的模糊之处")
    elif index==2:
        st.write("校刊写着当年“已举办”，这能证明那年是“首次”吗？请核对员帮你判断。")
        if not data["sources"]:
            st.info("先到第二步保存材料。")
        else:
            with st.form(pid+":demo_claim"):
                initial=data["claims"][0]["statement"] if data["claims"] else FIRST
                statement=st.text_input("待核对的说法",value=initial,disabled=public)
                scope=st.text_input("你认为材料能支持什么？",value="支持2012年已举办，不支持首次。",disabled=public)
                if public:
                    statement,scope=initial,"支持2012年已举办，不支持首次。"
                save=st.form_submit_button("保存这条说法与依据")
            if save: ai.action(save_claim,pid,statement,scope,message="已保存。现在请核对员反馈。")
            if data["claims"]:
                evidence_map(data["claims"])
                ai.run_button(pid,ROLES[2],"核对这条说法",cid=data["claims"][0]["id"])
    elif index==3:
        st.write("先保存有问题的初稿，请引导员指出原因；再由你调整措辞，保存成另一版。")
        if not data["claims"]:
            st.info("先完成第三步，保存证据说法。")
        elif not data["drafts"]:
            with st.form(pid+":demo_first"):
                text=st.text_area("练习初稿",value=FIRST,disabled=public)
                if public: text=FIRST
                save=st.form_submit_button("保存初稿")
            if save: ai.action(save_draft,pid,text,message="初稿已保存。请引导员给建议。")
        else:
            st.markdown("**已保存的初稿**"); st.text(data["drafts"][0]["content"])
            ai.run_button(pid,ROLES[3],"请引导员指出修改方向",did=data["drafts"][0]["id"])
            guide=any(r["role"]==ROLES[3] for r in service.list_runs(pid))
            if guide:
                with st.form(pid+":demo_revision"):
                    text=st.text_area("修订稿" if public else "由你修改的稿件",value=REVISION if len(data["drafts"])==1 else data["drafts"][-1]["content"],disabled=public)
                    if public:
                        text=REVISION
                        st.caption("公开演示使用固定修订稿。请对照原句查看证据范围的变化。")
                    else:
                        st.caption("此处提供练习措辞供你编辑；点击保存前不会写入作品。")
                    save=st.form_submit_button("保存为修订稿")
                if save: ai.action(save_draft,pid,text,True,message="修订稿已另存，初稿仍保留。可以到第五步复核。")
    else:
        st.write("评价员只看你保存的修订版和它的出处。可提交是建议，不等于自动完成教师复核。")
        if len(data["drafts"])<2:
            st.info("先在第四步保存修订稿。")
        else:
            st.markdown("**你的修订稿**"); st.text(data["drafts"][-1]["content"])
            evidence_map(data["drafts"][-1]["references"], data["drafts"][-1]["version"])
            ai.run_button(pid,ROLES[4],"复核这份修订稿",did=data["drafts"][-1]["id"])
            with st.expander("比较初稿、修订稿与原始出处"):
                for d in data["drafts"]:
                    st.markdown(f'**版本 {d["version"]}**'); st.text(d["content"])
                st.markdown("**原始校刊**"); st.text(data["sources"][0]["original"])
    review = None
    if index == 1 and storage.course_session() and {s["original"] for s in data["sources"]} == {JOURNAL, MEMORY}:
        review = ("校刊能确认 2012 年已举办读书节。受访者只记得大致年份，两份材料都无法确定首届年份。",
                  "您参加时读几年级？还留着当年的照片或活动通知吗？")
    ai.feedback(pid,[ROLES[index]],data,lesson_review=review)
    st.divider()
    a,b=st.columns(2)
    if index>0: a.button("上一步",on_click=goto,args=(index-1,))
    if index<4: b.button("下一步",on_click=goto,args=(index+1,),type="primary")
    elif set(r["role"] for r in service.list_runs(pid))==set(ROLES):
        st.success("五位助手已体验完。你的材料和两个版本都已保留，未完成的待办仍需人工处理。")
    with st.expander("需要从头再试一次？"):
        if st.button("重新开始这一个案例"):
            if public:
                ai.clear_guest()
            else:
                st.session_state["demo.project"]=create_demo(); goto(0)
            st.rerun()
