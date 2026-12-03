"""Maths teaching assistant (Streamlit entry point).  Run:  streamlit run frontend/Home.py

One chat for teachers: it answers doubts or writes new questions, depending on the message,
using only the part of the textbook chosen in the sidebar. (Question paper generation will be
added as a second page later, via st.navigation.)

The class/chapter picker lives in the sidebar; phones fold the sidebar away, so the current
choice is also shown as a line above the chat.
"""
import html
import re

import streamlit as st

import api_client
import chat_store

ACCENT = "99, 102, 241"  # indigo, as r, g, b (readable on light and dark backgrounds)
CSS = """
/* ---- header ---- */
.app-head { display: flex; align-items: center; gap: 0.85rem; margin: 0.25rem 0 0.35rem; }
.app-logo { width: 2.75rem; height: 2.75rem; border-radius: 0.85rem; flex-shrink: 0;
  display: grid; place-items: center; font-size: 1.45rem; background: rgba(ACCENT, 0.15); }
.app-title { font-family: "Source Serif 4", Georgia, serif; font-weight: 700; font-size: 1.8rem;
  line-height: 1.15; letter-spacing: -0.01em; }
.scope { display: flex; flex-wrap: wrap; align-items: center; gap: 0.4rem 0.6rem; margin: 0.2rem 0 1.4rem; }
.scope-chip { display: inline-flex; align-items: center; gap: 0.35rem; font-size: 0.8rem; font-weight: 500;
  padding: 0.22rem 0.7rem; border-radius: 999px; background: rgba(ACCENT, 0.12);
  border: 1px solid rgba(ACCENT, 0.28); }
.scope-hint { font-size: 0.75rem; opacity: 0.55; }

/* ---- sidebar ---- */
.side-label { font-size: 0.7rem; font-weight: 600; letter-spacing: 0.09em; text-transform: uppercase;
  opacity: 0.6; margin: 0.35rem 0 0.15rem; }
.side-note { font-size: 0.8rem; opacity: 0.65; margin: 0 0 0.5rem; line-height: 1.4; }
.side-gap { height: 1px; background: rgba(128, 128, 128, 0.22); margin: 1.1rem 0 0.9rem; }
[data-testid="stSidebar"] [data-testid="stExpander"] details { border-color: rgba(128, 128, 128, 0.22); }
[data-testid="stSidebar"] [data-testid="stExpander"] summary p { font-size: 0.85rem; }

/* chat history list: left-aligned single-line titles, soft hover, tinted current chat */
[class*="st-key-open_"] button { justify-content: flex-start; padding: 0.3rem 0.6rem; min-height: 2.1rem;
  border: 1px solid transparent; transition: background 0.15s ease; }
[class*="st-key-open_"] button > div, [class*="st-key-open_"] button span { width: 100%; justify-content: flex-start; }
[class*="st-key-open_"] button p { text-align: left; white-space: nowrap; overflow: hidden;
  text-overflow: ellipsis; font-size: 0.88rem; }
[class*="st-key-open_"] button:hover { background: rgba(128, 128, 128, 0.12); }
[class*="st-key-open_"] button[kind="secondary"] { background: rgba(ACCENT, 0.14); border-color: rgba(ACCENT, 0.3); }
[class*="st-key-open_"] button[kind="secondary"] p { font-weight: 600; }
[class*="st-key-del_"] button { opacity: 0.4; transition: opacity 0.15s ease; }
[class*="st-key-del_"] button:hover { opacity: 1; }

/* ---- dropdowns are pick-only (no typing): hand pointer, no text cursor ---- */
[data-testid="stSelectbox"] input, [data-testid="stSelectbox"] [data-baseweb="select"] > div {
  cursor: pointer !important; caret-color: transparent; }

/* ---- chat ---- */
[data-testid="stChatMessage"] { padding: 0.85rem 1rem; border-radius: 1.1rem; gap: 0.75rem;
  background: transparent; }
[data-testid="stChatMessage"]:has(.msg-user) { flex-direction: row-reverse; width: auto;
  max-width: 88%; margin-left: auto;
  background: rgba(ACCENT, 0.10); border: 1px solid rgba(ACCENT, 0.18); }
[data-testid="stElementContainer"]:has(> div > div > .msg-user),
[data-testid="stElementContainer"]:has(.msg-user) { display: none; }
[data-testid="stChatMessage"] h1,[data-testid="stChatMessage"] h2, [data-testid="stChatMessage"] h3 {
  font-size: 1.15rem; margin-top: 0.4rem; }
[data-testid="stChatMessage"] [data-testid="stExpander"] details { border-color: rgba(128, 128, 128, 0.22); }
[data-testid="stChatMessage"] [data-testid="stExpander"] summary p { font-size: 0.85rem; opacity: 0.8; }
[data-testid="stChatInput"] { border-radius: 1rem; }

/* citation markers [n] and the compact sources list */
.cite { color: rgb(ACCENT); background: rgba(ACCENT, 0.13); border-radius: 0.35rem; padding: 0 0.28rem;
  font-size: 0.8em; font-weight: 600; white-space: nowrap; }
.src { font-size: 0.85rem; line-height: 1.4; margin: 0 0 0.7rem 0; }
.src .snip { opacity: 0.68; }

/* long maths lines and tables scroll sideways instead of overflowing the screen */
[data-testid="stChatMessage"] .katex-display, [data-testid="stChatMessage"] table {
  overflow-x: auto; overflow-y: hidden; display: block; }

/* ---- phones ---- */
@media (max-width: 640px) {
  .block-container { padding: 3.75rem 0.75rem 7rem 0.75rem; }
  .app-logo { width: 2.3rem; height: 2.3rem; font-size: 1.2rem; border-radius: 0.7rem; }
  .app-title { font-size: 1.4rem; }
  [data-testid="stChatMessage"] { padding: 0.6rem 0.6rem; gap: 0.5rem; }
  [data-testid="stChatMessage"]:has(.msg-user) { max-width: 94%; }
}
""".replace("ACCENT", ACCENT)

st.set_page_config(page_title="Maths Teaching Assistant", page_icon="📘", layout="centered")

st.markdown(f"<style>{CSS}</style>", unsafe_allow_html=True)

chat_store._state()  # messages, saved chats, open chat id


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


st.markdown('<div class="app-head"><div class="app-logo">📘</div>'
            '<div class="app-title">Maths Teaching Assistant</div></div>', unsafe_allow_html=True)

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
    st.markdown('<div class="side-label">Textbook</div><div class="side-note">The assistant uses only '
                'the part of the textbook you choose here.</div>', unsafe_allow_html=True)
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
        sections = by_key[chosen]["sections"]
        with st.expander(f"Topics in this chapter ({len(sections)})"):  # folded: keeps chats in view
            st.markdown("\n".join(f"- {s}" for s in sections))  # one per line
    st.markdown('<div class="side-gap"></div>', unsafe_allow_html=True)
    history_box = st.container()  # filled at the end of the run, after any new message is saved

# On phones the sidebar is folded away, so show the current choice above the chat.
st.markdown(f'<div class="scope"><span class="scope-chip">📘 {html.escape(current_scope_label())}</span>'
            '<span class="scope-hint">Change it in the sidebar</span></div>', unsafe_allow_html=True)

grade = None if st.session_state.get("grade_choice", "All classes") == "All classes" \
    else st.session_state.grade_choice
chapter = st.session_state.get("chapter_choice")
chapter = chapter if grade and chapter in by_key else None


# ---- chat ---------------------------------------------------------------------
SNIPPET_CHARS = 160
_CITE = re.compile(r"\[(\d{1,2})\]")


def show_answer(text: str):
    """Markdown answer with citation markers like [2] shown in blue."""
    # The answer is model output: neutralise anything tag-like, but keep maths such as x < 5.
    safe = re.sub(r"<(?=[A-Za-z/!?])", "&lt;", text)
    st.markdown(_CITE.sub(r'<span class="cite">[\1]</span>', safe), unsafe_allow_html=True)


def render_sources(citations: list[dict]):
    """Compact list: one line per source (number, place in the book) and a short snippet."""
    if not citations:
        return
    with st.expander(f"Textbook sources ({len(citations)})"):
        for c in citations:
            snippet = " ".join(c["text"].split())
            if len(snippet) > SNIPPET_CHARS:
                snippet = snippet[:SNIPPET_CHARS].rsplit(" ", 1)[0] + "…"
            snippet = html.escape(snippet)
            st.markdown(
                f'<div class="src"><span class="cite">[{c["n"]}]</span> '
                f'<b>{html.escape(c["label"])}</b><br><span class="snip">{snippet}</span></div>',
                unsafe_allow_html=True,
            )


AVATARS = {"user": ":material/person:", "assistant": ":material/auto_stories:"}


def show_user(text: str):
    st.markdown('<span class="msg-user"></span>', unsafe_allow_html=True)  # CSS hook
    st.markdown(text)


for msg in st.session_state.messages:
    with st.chat_message(msg["role"], avatar=AVATARS[msg["role"]]):
        if msg["role"] == "assistant":
            show_answer(msg["content"])
        else:
            show_user(msg["content"])
        render_sources(msg.get("citations", []))

if prompt := st.chat_input("Ask a doubt, or ask for questions…"):
    with st.chat_message("user", avatar=AVATARS["user"]):
        show_user(prompt)
    history = [{"role": m["role"], "content": m["content"]} for m in st.session_state.messages]
    res = None
    with st.chat_message("assistant", avatar=AVATARS["assistant"]):
        with st.spinner("Reading the textbook…"):
            try:
                res = api_client.rag_chat(prompt, history, grade=grade, chapter=chapter)
            except api_client.BackendError as exc:
                st.error(str(exc))  # not saved; the sidebar below still renders
        if res:
            show_answer(res["answer"])
            render_sources(res["citations"])
    if res:
        st.session_state.messages += [
            {"role": "user", "content": prompt},
            {"role": "assistant", "content": res["answer"], "citations": res["citations"]},
        ]


# ---- chat history (lower part of the sidebar) ----------------------------------------
chat_store.save_current(grade, chapter)
with history_box:
    st.markdown('<div class="side-label">Chats</div>', unsafe_allow_html=True)
    st.button("New chat", icon=":material/add:", on_click=chat_store.new_chat, width="stretch",
              disabled=not st.session_state.messages)
    chats = chat_store.recent()
    if not chats:
        st.caption("Your chats are saved in this browser and will appear here.")
    for c in chats:
        with st.container(horizontal=True, wrap=False, gap="small", vertical_alignment="center"):
            st.button(c["title"], key=f"open_{c['id']}", on_click=chat_store.open_chat,
                      args=(c["id"],), width="stretch",
                      type="secondary" if c["id"] == st.session_state.current_chat else "tertiary")
            st.button("", icon=":material/delete:", key=f"del_{c['id']}", help="Delete this chat",
                      on_click=chat_store.delete_chat, args=(c["id"],), type="tertiary")
    if chats:
        st.caption("Saved in this browser only.")

chat_store.sync()
