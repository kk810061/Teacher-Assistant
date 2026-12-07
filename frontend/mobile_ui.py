"""Small phone-only behaviours Streamlit doesn't offer:

- close the sidebar after the teacher picks a chat, starts a new chat or picks a chapter
  (on phones the sidebar covers the whole screen, so otherwise they must close it by hand);
- tapping the scope pill above the chat opens the sidebar (it's where the scope is changed).

Done with a tiny st.components.v2 component whose JavaScript runs in the app page. On wider
screens (sidebar beside the chat) it does nothing.
"""
from __future__ import annotations

import streamlit as st

PHONE_QUERY = "(max-width: 640px)"

_JS = """
export default function ({ data }) {
  const phone = () => window.matchMedia(data.query).matches;
  const expandBtn = () => document.querySelector('[data-testid="stExpandSidebarButton"]');
  const collapseBtn = () => document.querySelector('[data-testid="stSidebarCollapseButton"] button');
  const sidebarOpen = () => {
    const s = document.querySelector('[data-testid="stSidebar"]');
    return !!s && s.getBoundingClientRect().right > 40;
  };

  if (!window.__mtaPillHandler) {  // once per page: the pill opens the sidebar on phones
    window.__mtaPillHandler = true;
    document.addEventListener("click", (e) => {
      if (phone() && e.target.closest(".scope-pill") && !sidebarOpen()) expandBtn()?.click();
    });
  }

  // Close after a pick: data.close changes each time Python asks for it.
  if (data.close && data.close !== window.__mtaLastClose) {
    window.__mtaLastClose = data.close;
    if (phone()) setTimeout(() => { if (sidebarOpen()) collapseBtn()?.click(); }, 60);
  }
}
"""

_component = st.components.v2.component("mta_mobile_ui", js=_JS)


def request_close() -> None:
    """Ask for the sidebar to close on phones (call from a widget callback)."""
    st.session_state["_close_sidebar"] = st.session_state.get("_close_sidebar", 0) + 1


def mount() -> None:
    """Mount once per run (anywhere; it renders nothing)."""
    with st.container(height=1, border=False):
        _component(key="mta_mobile_ui", height=0,
                   data={"query": PHONE_QUERY, "close": st.session_state.get("_close_sidebar", 0)})
