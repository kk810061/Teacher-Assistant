"""Streamlit entry point.  Run:  streamlit run frontend/app.py"""
import streamlit as st

import api_client

st.set_page_config(page_title="Exam & Syllabus Assistant", page_icon="📘", layout="wide")

st.title("Exam & Syllabus Assistant")
st.write(
    "Use the sidebar to open a tool:\n\n"
    "- **Syllabus Chat**: ask questions about the Maths textbooks (Classes 6–8) and get answers with chapter/page "
    "sources, or generate practice questions on a topic.\n"
    "- **Question Paper** *(coming next)*: turn photos of question pages into a formatted Word paper."
)

with st.expander("Backend status"):
    try:
        info = api_client.health()
        providers = info.get("providers", [])
        if providers:
            for p in providers:
                cd = p["cooldown_remaining_s"]
                st.write(f"- `{p['name']}`" + (f" (cooling down {cd:.0f}s)" if cd else " ready"))
        else:
            st.warning("No LLM providers configured. Add API keys to `.env` and restart the backend.")
    except api_client.BackendError as exc:
        st.error(str(exc))
