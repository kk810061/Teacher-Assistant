"""Shared look for both pages: CSS on top of the theme in .streamlit/config.toml, the brand, and the
Chat / Question paper switch at the top of the sidebar.

Custom elements pick their light/dark colour with CSS light-dark(), which follows the
color-scheme Streamlit sets on .stApp.
"""
import streamlit as st

BRAND = '<span class="mi">menu_book</span><span>Maths Assistant</span>'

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

/* Chat / Question paper switch (two page links in one segmented box) */
.st-key-page_switch { background: var(--mta-surface); border: 1px solid var(--mta-outline);
  border-radius: 10px; padding: 3px; gap: 3px !important; margin-bottom: 1.25rem; }
.st-key-page_switch [data-testid="stPageLink"] { flex: 1 1 0; min-width: 0; }
.st-key-page_switch [data-testid="stPageLink"] a { justify-content: center; margin: 0; padding: 0.3rem 0.4rem;
  border-radius: 7px; }
.st-key-page_switch [data-testid="stPageLink"] a p, .st-key-page_switch [data-testid="stPageLink"] a span {
  font-size: 0.8125rem; white-space: nowrap; }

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


def apply() -> None:
    st.markdown(f"<style>{CSS}</style>", unsafe_allow_html=True)


def sidebar_top() -> None:
    """Brand, then the switch between the two pages (call inside `with st.sidebar`)."""
    st.markdown(f'<div class="brand">{BRAND}</div>', unsafe_allow_html=True)
    with st.container(key="page_switch", horizontal=True, gap="small"):
        st.page_link("chat_page.py", label="Chat", icon=":material/chat:")
        st.page_link("paper_page.py", label="Question paper", icon=":material/description:")
