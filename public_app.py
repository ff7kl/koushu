"""公开入口仅运行固定虚构材料，不载入个人项目或模型配置。"""
import streamlit as st
import storage
from app import render

if "guest.db" not in st.session_state:
    st.session_state["guest.db"] = storage.GuestDatabase()
with storage.guest_session(st.session_state["guest.db"]):
    render(public=True)
