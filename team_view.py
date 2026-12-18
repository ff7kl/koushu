import base64
from pathlib import Path
import streamlit as st

TEAM = [
    ("访谈策划员", "设计采访", "把想弄清的事，变成一个好问题。", "我会帮你缩小调查范围，拟定开放式问题。遇到记忆模糊的细节，我还会帮你设计追问。", "访谈提纲交给访谈复核员，供采访结束后逐项对照。"),
    ("访谈复核员", "整理材料", "听清原话里那些不确定的地方。", "我会对照提纲检查访谈记录，区分亲历和转述，指出还缺少哪些时间、地点或人物线索。", "原话和出处交给证据核对员，需要追问的细节交回访谈策划员。"),
    ("证据核对员", "核对说法", "看看每份材料能把结论推到哪一步。", "我会比较不同来源，区分相互印证、存在分歧和暂时无法判断的内容。你来决定是否补充材料。", "核对结果与原文一起交给写作引导员和形成性评价员。"),
    ("写作引导员", "整理成文", "让每一句判断都能找到出处。", "我会对照稿件和证据，标出遗漏的出处、失准的引用和过度推断。修改哪一句、怎样改，由你决定。", "你保存的不同稿件版本会交给形成性评价员复核。"),
    ("形成性评价员", "评价复核", "回看修改前后，解释判断为何改变。", "我会检查问题能否核实、说法能否追溯、分歧是否写清。你和老师共同决定是否完成复核。", "缺少材料时回到证据核对，表达不准确时回到写作修订。"),
]


@st.cache_data(show_spinner=False)
def artwork():
    return base64.b64encode(Path(__file__).with_name("team.png").read_bytes()).decode()


def choose(i):
    st.session_state["seen_intro"] = True
    st.session_state["team.index"] = i
    st.session_state["student.view"] = "team"


def header(navigate):
    st.markdown("<style>.st-key-ensemble button:before,.guideArt,.st-key-orbit button:before{background-image:url(data:image/png;base64,"+artwork()+")}</style>", unsafe_allow_html=True)
    with st.container(key="skyNav"):
        cols = st.columns([2,1,1,1,1])
        cols[0].markdown("✦　口述史探究与写作")
        for col, label, view in zip(cols[1:], ["首页","智能体团队","我的项目","使用教程"], ["home","team","projects","examples"]):
            col.button(label, key="nav_"+view, on_click=navigate, args=(view,), use_container_width=True)


def select_stage(key, value):
    st.session_state[key] = value


def orbit(key, stages, index, done):
    with st.container(key="orbit"):
        for i,(name,stage,*_) in enumerate(TEAM):
            label = ("✓ " if i in done and i != index else "") + name
            st.button(label, key=f"orbit{i}", type="primary" if i==index else "secondary",
                      help=stage, on_click=select_stage, args=(key,stages[i]),use_container_width=True)


def guide(index, title=None, subtitle=None):
    name, stage, line, *_ = TEAM[index]
    st.html(f'<section class="guide"><span class="guideArt st-key-sprite{index}" aria-hidden="true"></span><div><small>✦　{stage if not title else name}</small><h2>{title or name}</h2><p>{subtitle or line}</p></div></section>')


def gallery(navigate, detail=False):
    with st.container(key="observatory"):
        header(navigate)
        if not detail:
            st.html('<div class="skyTitle"><h1>基于证据推理的<br>初中探究性写作多智能体系统</h1><p>—— 以口述史采访与写作为例 ——</p></div>')
        else:
            st.html('<div class="skyTitle compact"><h1>认识五位探究伙伴</h1></div>')
        current = st.session_state.get("team.index",0)
        with st.container(key="ensemble"):
            for i,(name,stage,*_) in enumerate(TEAM):
                st.button(name, key=f"sprite{i}", help=f"{stage} · {TEAM[i][2]}", type="primary" if detail and current==i else "secondary",
                          on_click=choose,args=(i,),use_container_width=True)
            if not detail and not st.session_state.get("seen_intro"):
                st.html('<div class="awakening" aria-hidden="true"><span class="orb"><i></i></span></div>')
        if detail:
            name,stage,tagline,description,handoff = TEAM[current]
            st.html(f'<section class="profile"><div><small>{stage}</small><h2>{name}</h2></div><div><strong>{tagline}</strong><p>{description}</p><p>{handoff}</p></div></section>')
        with st.container(key="enter"):
            st.button("开启探索", type="primary", on_click=navigate, args=("new",))
            if not detail:
                st.button("开始教程", on_click=navigate, args=("examples",))
