"""Chat page: one chat for teachers. It answers doubts or writes new questions, depending on
the message, using only the part of the textbook chosen in the sidebar. Phones fold the sidebar
away, so the current textbook choice is also shown in the bar above the chat.
"""
import html
import re

import streamlit as st

import api_client
import chat_store
import mobile_ui
import style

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


try:
    catalog = load_catalog()
except api_client.BackendError as exc:
    catalog = []
    st.error(str(exc))

# Chapters for the currently selected class (read before the widgets so labels are right).
_grade_now = st.session_state.get("grade_choice", "All classes")
_chapters = next((g["chapters"] for g in catalog if g["grade"] == _grade_now), [])
by_key: dict[str, dict] = {c["key"]: c for c in _chapters}
if st.session_state.get("chapter_choice") not in (None, "All chapters", *by_key):
    st.session_state.chapter_choice = "All chapters"  # class changed: reset the chapter


# ---- sidebar: textbook scope ---------------------------------------------------------
with st.sidebar:
    style.sidebar_top()
    st.markdown('<div class="side-label" style="margin-bottom:0.75rem">Textbook scope</div>',
                unsafe_allow_html=True)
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
        on_change=mobile_ui.request_close,  # phones: back to the chat once a chapter is picked
    )
    chosen = st.session_state.get("chapter_choice")
    if chosen in by_key and by_key[chosen]["sections"]:
        sections = by_key[chosen]["sections"]
        with st.expander(f"Topics in this chapter ({len(sections)})"):  # folded: keeps chats in view
            st.markdown("\n".join(f"- {s}" for s in sections))  # one per line
    st.markdown('<div class="side-rule"></div>', unsafe_allow_html=True)
    history_box = st.container()  # filled at the end of the run, after any new message is saved

# ---- top context bar (brand shows here on phones, where the sidebar is folded) ----------------
st.markdown(f'<div class="topbar"><span class="brand">{style.BRAND}</span>'
            f'<span class="scope-pill"><span class="dot"></span>'
            f'<span class="txt">{html.escape(current_scope_label())}</span>'
            f'<span class="mi chev">expand_more</span></span></div>',
            unsafe_allow_html=True)

grade = None if st.session_state.get("grade_choice", "All classes") == "All classes" \
    else st.session_state.grade_choice
chapter = st.session_state.get("chapter_choice")
chapter = chapter if grade and chapter in by_key else None


# ---- conversation ---------------------------------------------------------------------
_CITE = re.compile(r"\[(\d{1,2})\]")
# "Offer: Would you like the answer key?" (plus any rule just above it) -> just the question.
_OFFER = re.compile(r"(?:^[ \t]*(?:-{3,}|\*{3,}|_{3,})[ \t]*\n\s*)?^[ \t]*[*_]*Offer[*_]*\s*:[*_]*[ \t]*",
                    re.IGNORECASE | re.MULTILINE)
# Difficulty markers the model writes: **(Easy)**, (Medium), **Hard**, (Easy, 2 marks)
_LEVEL = re.compile(r"\*\*\(?(Easy|Medium|Hard)\)?\*\*|\((Easy|Medium|Hard)(?:\s*[,;]\s*([^)]*))?\)")


def _level_tag(m: re.Match) -> str:
    level = m.group(1) or m.group(2)
    extra = f" ({m.group(3)})" if m.group(3) else ""
    return f'<span class="tag">{level}</span>{extra}'


def show_answer(text: str):
    """Answer markdown with [n] citations in mono accent and difficulty markers as small tags."""
    # The answer is model output: neutralise anything tag-like, but keep maths such as x < 5.
    safe = re.sub(r"<(?=[A-Za-z/!?])", "&lt;", text)
    safe = _OFFER.sub("", safe)  # the model sometimes labels its closing question "Offer:"
    safe = _LEVEL.sub(_level_tag, safe)
    st.markdown(_CITE.sub(r'<span class="cite">[\1]</span>', safe), unsafe_allow_html=True)


def render_sources(citations: list[dict], key: str):
    """Compact disclosure: one mono line per source; the excerpt shows as a tooltip."""
    if not citations:
        return
    # Labels look like "Class 7 Part 2 · Ch 6 Constructions and Tilings · 6.1 Geometric ... · pp.136-137".
    # When every source is from the same chapter, show just "pp.136-137 — 6.1 Geometric ...".
    parts = [c["label"].split(" · ") for c in citations]
    same_chapter = all(len(p) >= 3 for p in parts) and len({tuple(p[:2]) for p in parts}) == 1
    with st.expander(f"Textbook sources ({len(citations)})", icon=":material/library_books:",
                     key=f"src_{key}"):
        lines = []
        for c, p in zip(citations, parts):
            text = f"{p[-1]} — {' · '.join(p[2:-1]) or p[1]}" if same_chapter else c["label"]
            # One line only: a blank line inside raw HTML would end the HTML block in markdown.
            tip = html.escape(f'{c["label"]} — ' + " ".join(c["text"].split())[:300], quote=True)
            lines.append(f'<div class="src-line" title="{tip}"><span class="n">[{c["n"]}]</span> '
                         f'{html.escape(text)}</div>')
        st.markdown("".join(lines), unsafe_allow_html=True)


def hook(role: str):
    st.markdown(f'<span class="msg-hook msg-{role}"></span>', unsafe_allow_html=True)  # CSS hook


for i, msg in enumerate(st.session_state.messages):
    with st.chat_message(msg["role"]):
        hook(msg["role"])
        if msg["role"] == "assistant":
            render_sources(msg.get("citations", []), key=str(i))
            show_answer(msg["content"])
        else:
            st.markdown(msg["content"])

if prompt := st.chat_input("Ask a doubt or request questions…"):
    with st.chat_message("user"):
        hook("user")
        st.markdown(prompt)
    history = [{"role": m["role"], "content": m["content"]} for m in st.session_state.messages]
    res = None
    with st.chat_message("assistant"):
        hook("assistant")
        with st.spinner("Reading the textbook…"):
            try:
                res = api_client.rag_chat(prompt, history, grade=grade, chapter=chapter)
            except api_client.BackendError as exc:
                st.error(str(exc))  # not saved; the sidebar below still renders
        if res:
            render_sources(res["citations"], key=str(len(st.session_state.messages) + 1))
            show_answer(res["answer"])
    if res:
        st.session_state.messages += [
            {"role": "user", "content": prompt},
            {"role": "assistant", "content": res["answer"], "citations": res["citations"]},
        ]


# ---- sidebar: chats --------------------------------------------------------------------
def _new_chat():
    chat_store.new_chat()
    mobile_ui.request_close()


def _open_chat(chat_id: str):
    chat_store.open_chat(chat_id)
    mobile_ui.request_close()


chat_store.save_current(grade, chapter)
with history_box:
    st.markdown('<div class="side-label">Chats</div>', unsafe_allow_html=True)
    st.button("New chat", key="new_chat", icon=":material/add:", on_click=_new_chat,
              width="stretch", disabled=not st.session_state.messages)
    chats = chat_store.recent()
    for c in chats:
        with st.container(key=f"row_{c['id']}", horizontal=True, wrap=False, gap="small",
                          vertical_alignment="center"):
            st.button(c["title"], key=f"open_{c['id']}", on_click=_open_chat,
                      args=(c["id"],), width="stretch",
                      type="secondary" if c["id"] == st.session_state.current_chat else "tertiary")
            st.button("", icon=":material/delete:", key=f"del_{c['id']}", help="Delete this chat",
                      on_click=chat_store.delete_chat, args=(c["id"],), type="tertiary")
    if not chats:
        st.markdown('<div class="side-foot">Your chats will appear here.</div>', unsafe_allow_html=True)

chat_store.sync()
mobile_ui.mount()
