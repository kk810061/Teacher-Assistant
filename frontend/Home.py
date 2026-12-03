"""Maths teaching assistant (Streamlit entry point).  Run:  streamlit run frontend/Home.py

One chat for teachers: it answers doubts or writes new questions, depending on the message,
using only the part of the textbook chosen in the sidebar. (Question paper generation will be
added as a second page later, via st.navigation.)

The class/chapter picker lives in the sidebar; phones fold the sidebar away, so the current
choice is also shown as a line above the chat.
"""
import streamlit as st

import api_client

st.set_page_config(page_title="Maths Teaching Assistant", page_icon="📘", layout="centered")

st.markdown(
    """
    <style>
    /* Phones: tighter margins, smaller title, room above the chat box */
    @media (max-width: 640px) {
      .block-container { padding: 1.5rem 0.75rem 7rem 0.75rem; }
      h1 { font-size: 1.55rem !important; padding-bottom: 0.25rem; }
      [data-testid="stChatMessage"] { padding: 0.5rem 0.25rem; gap: 0.5rem; }
      [data-testid="stChatMessageAvatarUser"], [data-testid="stChatMessageAvatarAssistant"] {
        width: 1.75rem; height: 1.75rem; }
    }
    /* Dropdowns are pick-only (no typing): show a hand pointer, not a text cursor */
    [data-testid="stSelectbox"] input, [data-testid="stSelectbox"] [data-baseweb="select"] > div {
      cursor: pointer !important; caret-color: transparent; }
    /* Long maths lines and tables scroll sideways instead of overflowing the screen */
    [data-testid="stChatMessage"] .katex-display, [data-testid="stChatMessage"] table {
      overflow-x: auto; overflow-y: hidden; display: block; }
    </style>
    """,
    unsafe_allow_html=True,
)

if "messages" not in st.session_state:
    st.session_state.messages = []  # [{role, content, citations?}]


@st.cache_data(ttl=300, show_spinner="Loading the textbooks…")
def load_catalog():
    return api_client.rag_catalog()


def chapter_name(ch: dict) -> str:
    prefix = f"Part {ch['part']} · " if ch["part"] else ""
    return f"{prefix}Ch {ch['number']}: {ch['title']}"


def current_scope_label() -> str:
    grade = st.session_state.get("grade_choice", "All classes")
    chapter = st.session_state.get("chapter_choice", "All chapters")
    if grade == "All classes":
        return "All classes"
    if chapter == "All chapters":
        return f"Class {grade} · all chapters"
    return f"Class {grade} · {chapter_name(by_key[chapter])}" if chapter in by_key else f"Class {grade}"


st.title("Maths Teaching Assistant")

try:
    catalog = load_catalog()
except api_client.BackendError as exc:
    catalog = []
    st.error(str(exc))

# Chapters for the currently selected class (read before the widgets so the panel title is right).
_grade_now = st.session_state.get("grade_choice", "All classes")
_chapters = next((g["chapters"] for g in catalog if g["grade"] == _grade_now), [])
by_key: dict[str, dict] = {c["key"]: c for c in _chapters}
if st.session_state.get("chapter_choice") not in (None, "All chapters", *by_key):
    st.session_state.chapter_choice = "All chapters"  # class changed: reset the chapter

# ---- textbook picker (sidebar) ------------------------------------------------------
with st.sidebar:
    st.header("📘 Textbook")
    st.caption("The assistant uses only the part of the textbook you choose here.")
    st.selectbox(
        "Class", ["All classes", *[g["grade"] for g in catalog]], key="grade_choice",
        format_func=lambda g: g if g == "All classes" else f"Class {g}",
        filter_mode=None,  # plain dropdown: no typing cursor, no phone keyboard popping up
    )
    st.selectbox(
        "Chapter", ["All chapters", *by_key], key="chapter_choice",
        format_func=lambda k: k if k == "All chapters" else chapter_name(by_key[k]),
        disabled=not by_key,
        help=None if by_key else "Choose a class first.",
        filter_mode=None,
    )
    chosen = st.session_state.get("chapter_choice")
    if chosen in by_key and by_key[chosen]["sections"]:
        st.markdown("**Topics in this chapter**")
        st.markdown("\n".join(f"- {s}" for s in by_key[chosen]["sections"]))  # one per line
    if st.session_state.messages and st.button("New chat", use_container_width=True):
        st.session_state.messages = []
        st.rerun()

# On phones the sidebar is folded away, so show the current choice above the chat.
st.caption(f"📘 Textbook: **{current_scope_label()}** · change it in the sidebar")

grade = None if st.session_state.get("grade_choice", "All classes") == "All classes" \
    else st.session_state.grade_choice
chapter = st.session_state.get("chapter_choice")
chapter = chapter if grade and chapter in by_key else None


# ---- chat ---------------------------------------------------------------------
def render_sources(citations: list[dict]):
    if not citations:
        return
    with st.expander(f"Textbook sources ({len(citations)})"):
        for c in citations:
            st.markdown(f"**[{c['n']}] {c['label']}**")
            excerpt = c["text"][:1200] + ("…" if len(c["text"]) > 1200 else "")
            st.caption(excerpt.replace("\n", "  \n"))  # wraps on small screens, unlike st.text


for msg in st.session_state.messages:
    with st.chat_message(msg["role"]):
        st.markdown(msg["content"])
        render_sources(msg.get("citations", []))

if prompt := st.chat_input("Ask a doubt, or ask for questions…"):
    with st.chat_message("user"):
        st.markdown(prompt)
    history = [{"role": m["role"], "content": m["content"]} for m in st.session_state.messages]
    with st.chat_message("assistant"):
        with st.spinner("Reading the textbook…"):
            try:
                res = api_client.rag_chat(prompt, history, grade=grade, chapter=chapter)
            except api_client.BackendError as exc:
                st.error(str(exc))
                st.stop()
        st.markdown(res["answer"])
        render_sources(res["citations"])
    st.session_state.messages += [
        {"role": "user", "content": prompt},
        {"role": "assistant", "content": res["answer"], "citations": res["citations"]},
    ]
