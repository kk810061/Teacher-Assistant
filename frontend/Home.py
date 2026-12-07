"""Maths teaching assistant (Streamlit entry point).  Run:  streamlit run frontend/Home.py

Two pages, switched at the top of the sidebar:
- Chat (chat_page.py): answers doubts and writes questions from the NCERT textbooks.
- Question paper (paper_page.py): photos of a handwritten paper -> the school's Word format.
"""
import streamlit as st

import style

st.set_page_config(page_title="Maths Teaching Assistant", page_icon="📘", layout="centered")
style.apply()

page = st.navigation(
    [st.Page("chat_page.py", title="Chat", icon=":material/chat:", default=True),
     st.Page("paper_page.py", title="Question paper", icon=":material/description:",
             url_path="question-paper")],
    position="hidden",  # the switch is drawn by style.sidebar_top()
)
page.run()
