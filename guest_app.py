"""独立访客演示入口。"""
import streamlit as st
import storage
from app import render


if "guest.db" not in st.session_state:
    st.session_state["guest.db"] = storage.GuestDatabase()
with storage.guest_session(st.session_state["guest.db"]):
    render()
