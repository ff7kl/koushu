import sqlite3
from pathlib import Path
import streamlit as st
import storage
import workflow
import agent_service
from student_pages import main

def render(public=False):
    st.set_page_config(page_title="证据推理 · 口述史探究与写作", layout="wide", initial_sidebar_state="collapsed" if public else "expanded")
    st.markdown('<style>' + (Path(__file__).parent / 'student.css').read_text(encoding='utf-8') + '</style>', unsafe_allow_html=True)
    try:
        storage.initialize()
        agent_service.initialize()
        if not storage.is_guest():
            workflow.seed_demo()
            agent_service.seed_demo()
        elif storage.course_session():
            st.caption("课程体验　项目仅在当前会话内保存，刷新后可能丢失。请勿填写真实姓名、联系方式或未经授权的访谈。")
        else:
            st.caption("访客体验　仅使用虚构材料和规则反馈。刷新或关闭页面后将无法找回本次内容。")
        if public:
            from demo_ui import page
            page(public=True)
        else:
            main()
    except sqlite3.Error:
        st.error("暂时无法保存或读取项目。请保留当前页面，联系老师检查存储后重试。")


if __name__ == "__main__":
    render()
