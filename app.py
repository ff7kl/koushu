import sqlite3
from pathlib import Path
import streamlit as st
import storage
import workflow
import agent_service
from student_pages import main

st.set_page_config(page_title="口述史探究与写作", layout="wide", initial_sidebar_state="expanded")
st.markdown('<style>' + (Path(__file__).parent / 'student.css').read_text(encoding='utf-8') + '</style>', unsafe_allow_html=True)
try:
    storage.initialize()
    workflow.seed_demo()
    agent_service.initialize()
    agent_service.seed_demo()
    main()
except sqlite3.Error:
    st.error("暂时无法保存或读取项目。请保留当前页面，联系老师检查本机存储后重试。")
