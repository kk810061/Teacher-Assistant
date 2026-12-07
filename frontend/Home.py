"""Maths teaching assistant (Streamlit entry point).  Run:  streamlit run frontend/Home.py

One chat for teachers: it answers doubts or writes new questions, depending on the message,
using only the part of the textbook chosen in the sidebar. (Question paper generation will be
added as a second page later, via st.navigation.)

Look: neutral greys, one blue accent, pure-black dark mode (theme tokens live in
.streamlit/config.toml). Custom elements pick their light/dark colour with CSS light-dark(),
which follows the color-scheme Streamlit sets on .stApp. Phones fold the sidebar away, so the
current textbook choice is also shown in the bar above the chat.
"""
import html
import re

import streamlit as st

import api_client
import chat_store
import mobile_ui

CSS = """
/* ---- design tokens (light, dark) ---- */
.stApp {
  --mta-bg: light-dark(#FFFFFF, #000000);
  --mta-primary: light-dark(#004AC6, #8CA8FF);
  --mta-surface-low: light-dark(#FAFAFA, #0A0A0A);
  --mta-surface: light-dark(#F4F4F5, #141414);
  --mta-surface-high: light-dark(#E4E4E7, #1C1C1C);
  --mta-text: light-dark(#09090B, #FAFAFA);
  --mta-muted: light-dark(#52525B, #A1A1AA);
  --mta-outline: light-dark(#E4E4E7, #262626);
  --mta-error: light-dark(#BA1A1A, #FFB4AB);
  --mta-ink: light-dark(#18181B, #F4F4F5);
  --mta-on-ink: light-dark(#FFFFFF, #09090B);
  --mta-mono: "Spline Sans Mono", ui-monospace, monospace;
  --mta-head: "Red Hat Text", sans-serif;
}
.mi { font-family: "Material Symbols Rounded"; font-weight: normal; font-style: normal; line-height: 1;
  display: inline-block; vertical-align: middle; -webkit-font-smoothing: antialiased; }

/* ---- top context bar ---- */
.block-container { padding-top: 3.25rem; }
.topbar { display: flex; align-items: center; gap: 0.75rem; padding: 0.5rem 0 0.75rem;
  margin-bottom: 1.75rem; border-bottom: 1px solid var(--mta-outline); }
/* the scope bar stays pinned under the app header while the conversation scrolls */
[data-testid="stElementContainer"]:has(.topbar) { position: sticky; top: 3.75rem; z-index: 50;
  background: var(--mta-bg);
  /* also cover list numbers that sit just outside the text column (shadows never add a scrollbar) */
  box-shadow: -3rem 0 0 var(--mta-bg), 3rem 0 0 var(--mta-bg); }
.topbar .brand { display: none; align-items: center; gap: 0.4rem; font-family: var(--mta-head);
  font-weight: 600; font-size: 1rem; }
.scope-pill { display: inline-flex; align-items: center; gap: 0.45rem; min-width: 0; max-width: 100%;
  padding: 0.25rem 0.75rem; border-radius: 999px; border: 1px solid var(--mta-outline);
  background: var(--mta-surface-low); font-size: 0.75rem; font-weight: 500; letter-spacing: 0.2px; }
.scope-pill .dot { width: 0.5rem; height: 0.5rem; border-radius: 999px; background: var(--mta-primary);
  flex-shrink: 0; }
.scope-pill .txt { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.scope-pill .chev { display: none; font-size: 1rem; color: var(--mta-muted); margin-left: -0.15rem; }

/* ---- sidebar ---- */
[data-testid="stSidebar"] .brand { display: flex; align-items: center; gap: 0.5rem; margin: 0 0 1.25rem;
  font-family: var(--mta-head); font-weight: 600; font-size: 1.125rem; letter-spacing: -0.2px; }
.brand .mi { color: var(--mta-primary); font-size: 1.25rem; }
.side-label { font-size: 0.6875rem; font-weight: 500; letter-spacing: 0.4px; text-transform: uppercase;
  color: var(--mta-muted); margin: 0 0 0.25rem; }
.side-rule { border-top: 1px solid var(--mta-outline); margin: 1.25rem 0 1rem; }
.side-foot { margin-top: 0.75rem;
  font-size: 0.75rem; color: var(--mta-muted); }
[data-testid="stSidebar"] [data-testid="stWidgetLabel"] p { font-size: 0.75rem; font-weight: 500;
  color: var(--mta-muted); }
[data-testid="stSidebar"] [data-testid="stExpander"] details { border: 1px solid var(--mta-outline);
  background: var(--mta-surface); border-radius: 8px; }
[data-testid="stSidebar"] [data-testid="stExpander"] summary p { font-size: 0.75rem; font-weight: 500; }
[data-testid="stSidebar"] [data-testid="stExpander"] li,
[data-testid="stSidebar"] [data-testid="stExpander"] li p { font-size: 0.75rem; color: var(--mta-muted); }

/* New chat button */
.st-key-new_chat button { background: var(--mta-surface); border: 1px solid var(--mta-outline); }
.st-key-new_chat button:hover { background: var(--mta-surface-high); border-color: var(--mta-outline); }

/* chat history list */
[class*="st-key-row_"] { border-radius: 8px; border: 1px solid transparent; padding: 0 0.25rem 0 0;
  transition: background 120ms ease-out; }
[class*="st-key-row_"]:hover { background: var(--mta-surface); }
[class*="st-key-row_"]:has(button[kind="secondary"]) { background: var(--mta-surface-high);
  border-color: var(--mta-outline); }
[class*="st-key-open_"] button { justify-content: flex-start; padding: 0.4rem 0.5rem; min-height: 2.2rem;
  border: none !important; background: transparent !important; }
[class*="st-key-open_"] button > div, [class*="st-key-open_"] button span { width: 100%; justify-content: flex-start; }
[class*="st-key-open_"] button p { text-align: left; white-space: nowrap; overflow: hidden;
  text-overflow: ellipsis; font-size: 0.875rem; color: var(--mta-muted); }
[class*="st-key-open_"] button[kind="secondary"] p, [class*="st-key-row_"]:hover [class*="st-key-open_"] p {
  color: var(--mta-text); }
[class*="st-key-del_"] button { color: var(--mta-muted); opacity: 0; transition: opacity 120ms, color 120ms; }
[class*="st-key-row_"]:hover [class*="st-key-del_"] button,
[class*="st-key-row_"]:has(button[kind="secondary"]) [class*="st-key-del_"] button { opacity: 1; }
[class*="st-key-del_"] button:hover { color: var(--mta-error); }
/* touch screens: no hover to reveal the delete icon, and finger-sized targets */
@media (hover: none) {
  [class*="st-key-del_"] button { opacity: 0.7; min-width: 2.75rem; min-height: 2.75rem; }
  [class*="st-key-open_"] button { min-height: 2.75rem; }
  .st-key-new_chat button { min-height: 2.75rem; }
}

/* dropdowns are pick-only (no typing): the "Open" arrow button is stretched over the whole box, so a
   tap never lands in the text field (no text cursor, no selection handles, no keyboard on phones) */
[data-testid="stSelectbox"] [role="group"] { position: relative; }
[data-testid="stSelectbox"] input { pointer-events: none; user-select: none; -webkit-user-select: none;
  caret-color: transparent; }
[data-testid="stSelectbox"] [role="group"] > button { position: absolute; inset: 0; width: 100%;
  display: flex; justify-content: flex-end; align-items: center; padding-right: 0.6rem;
  background: transparent; cursor: pointer; }

/* ---- conversation ---- */
[data-testid^="stChatMessageAvatar"] { display: none; }
[data-testid="stChatMessage"] { padding: 0; gap: 0; background: transparent; margin-bottom: 2rem; }
[data-testid="stElementContainer"]:has(.msg-hook) { display: none; }
[data-testid="stChatMessage"]:has(.msg-user) { width: fit-content; max-width: 85%; margin-left: auto;
  padding: 0.5rem 1rem; border-radius: 12px; background: var(--mta-surface);
  border: 1px solid var(--mta-outline); }
[data-testid="stChatMessage"]:has(.msg-user) p { font-size: 1rem; line-height: 1.6; }
[data-testid="stChatMessage"]:has(.msg-assistant) p,
[data-testid="stChatMessage"]:has(.msg-assistant) li { font-size: 1rem; line-height: 1.65; }
[data-testid="stChatMessage"] h1, [data-testid="stChatMessage"] h2 { font-family: var(--mta-head);
  font-size: 1.5rem; font-weight: 600; letter-spacing: -0.3px; line-height: 1.25; margin-top: 0.5rem; }
[data-testid="stChatMessage"] h3, [data-testid="stChatMessage"] h4 { font-family: var(--mta-head);
  font-size: 1.125rem; font-weight: 600; letter-spacing: -0.2px; margin-top: 0.5rem; }
[data-testid="stChatMessage"] li::marker { color: var(--mta-muted); font-family: var(--mta-mono); }
[data-testid="stChatMessage"] hr { border-color: var(--mta-outline); }

/* citation markers and difficulty tags */
.cite { font-family: var(--mta-mono); font-size: 0.6875rem; font-weight: 500; color: var(--mta-primary);
  white-space: nowrap; }
.tag { display: inline-block; font-size: 0.6875rem; font-weight: 500; letter-spacing: 0.4px;
  line-height: 1.45; padding: 0.05rem 0.3rem; border-radius: 4px; background: var(--mta-surface-high);
  color: var(--mta-muted); margin-right: 0.25rem; vertical-align: 0.1em; }

/* sources disclosure: compact, above the answer */
[class*="st-key-src_"] { width: fit-content !important; max-width: 100%; margin-bottom: 0.5rem; }
[class*="st-key-src_"] details { border: 1px solid var(--mta-outline); background: var(--mta-surface-low);
  border-radius: 8px; }
[class*="st-key-src_"] summary { padding: 0.3rem 0.6rem; min-height: 0; }
[class*="st-key-src_"] summary, [class*="st-key-src_"] summary p, [class*="st-key-src_"] summary span {
  font-size: 0.75rem !important; color: var(--mta-muted); }
[class*="st-key-src_"] summary:hover p, [class*="st-key-src_"] summary:hover span { color: var(--mta-text); }
.src-line { font-family: var(--mta-mono); font-size: 0.8125rem; line-height: 1.55; color: var(--mta-muted);
  margin: 0 0 0.25rem; cursor: help; }
.src-line .n { color: var(--mta-primary); }

/* long maths lines and tables scroll sideways instead of overflowing the screen */
[data-testid="stChatMessage"] .katex-display, [data-testid="stChatMessage"] table {
  overflow-x: auto; overflow-y: hidden; display: block; }

/* ---- composer ---- */
[data-testid="stChatInput"] { border-radius: 16px; border: 1px solid var(--mta-outline);
  background: var(--mta-surface); transition: border-color 120ms ease-out; }
[data-testid="stChatInput"]:focus-within { border-color: var(--mta-primary); }
[data-testid="stChatInput"] > div { background: transparent; border: none; }
[data-testid="stChatInputSubmitButton"] { border-radius: 999px; background: var(--mta-ink);
  color: var(--mta-on-ink); }
[data-testid="stChatInputSubmitButton"]:disabled { opacity: 0.35; }

/* ---- phones ---- */
@media (max-width: 640px) {
  .block-container { padding: 3.6rem 0.9rem 7rem 0.9rem; }
  .topbar { gap: 0.5rem; margin-bottom: 1.25rem; }
  /* brand shrinks to its icon so the scope pill gets the room; the pill opens the sidebar */
  .topbar .brand { display: inline-flex; flex-shrink: 0; }
  .topbar .brand span:last-child { display: none; }
  .topbar .brand .mi { font-size: 1.35rem; color: var(--mta-primary); }
  .scope-pill { cursor: pointer; padding: 0.35rem 0.6rem 0.35rem 0.75rem; font-size: 0.8rem; }
  .scope-pill .chev { display: inline-block; }
  [data-testid="stChatMessage"] { margin-bottom: 1.5rem; }
  .src-line { font-size: 0.75rem; }
  [data-testid="stChatMessage"]:has(.msg-user) { max-width: 94%; }
  [data-testid="stChatMessage"] h1, [data-testid="stChatMessage"] h2 { font-size: 1.3rem; }
}
"""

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

BRAND = '<span class="mi">menu_book</span><span>Maths Assistant</span>'

# ---- sidebar: textbook scope ---------------------------------------------------------
with st.sidebar:
    st.markdown(f'<div class="brand">{BRAND}</div>'
                '<div class="side-label" style="margin-bottom:0.75rem">Textbook scope</div>',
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
st.markdown(f'<div class="topbar"><span class="brand">{BRAND}</span>'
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
