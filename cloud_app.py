"""Streamlit Community Cloud 课程版。每个浏览器会话独立保存。"""
import streamlit as st
import storage
from app import render

if "guest.db" not in st.session_state:
    st.session_state["guest.db"] = storage.GuestDatabase(course=True)
with storage.guest_session(st.session_state["guest.db"]):
    render()
