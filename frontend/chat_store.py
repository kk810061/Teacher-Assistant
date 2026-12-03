"""Saved chats, kept in the teacher's own browser (localStorage).

The app has no logins, and Streamlit Community Cloud doesn't keep files, so history is stored
per browser: each teacher sees only the chats made on their own device, and nothing is stored
on the server. A tiny st.components.v2 component reads the saved chats once per session and
writes them back whenever they change.
"""
from __future__ import annotations

import json
import time
import uuid

import streamlit as st

STORAGE_KEY = "mta_chats_v1"
MAX_CHATS = 50
TITLE_CHARS = 48
SAVED_SNIPPET_CHARS = 300  # citation text kept per source (the UI shows ~160)

_JS = """
export default function ({ data, setStateValue }) {
  const KEY = data.storage_key;
  try {
    if (!data.loaded) {
      setStateValue("stored", window.localStorage.getItem(KEY) || "");
    } else if (typeof data.save === "string") {
      if (window.localStorage.getItem(KEY) !== data.save) window.localStorage.setItem(KEY, data.save);
    }
  } catch (e) {
    // Storage blocked (private mode, full): history then lasts for this visit only.
    if (!data.loaded) setStateValue("stored", "");
  }
}
"""

_component = st.components.v2.component("mta_chat_store", js=_JS)


def _state():
    ss = st.session_state
    ss.setdefault("chats", {})  # id -> {id, title, updated, grade, chapter, messages}
    ss.setdefault("current_chat", None)  # id of the open chat, None = new (unsaved) chat
    ss.setdefault("chats_loaded", False)
    ss.setdefault("messages", [])
    return ss


def sync() -> None:
    """Mount the storage component: load saved chats on the first run, save on later runs.
    Call once per script run, after any changes to the chats."""
    ss = _state()
    payload = {"storage_key": STORAGE_KEY, "loaded": ss.chats_loaded}
    if ss.chats_loaded:
        payload["save"] = json.dumps(list(ss.chats.values()), ensure_ascii=False)
    with st.container(height=1, border=False):  # keep the invisible element from taking space
        result = _component(key="chat_store", data=payload, height=0,
                            on_stored_change=lambda: None)
    stored = getattr(result, "stored", None)
    if not ss.chats_loaded and stored is not None:
        try:
            saved = {c["id"]: c for c in json.loads(stored or "[]") if isinstance(c, dict) and "id" in c}
        except (ValueError, TypeError):
            saved = {}
        ss.chats = {**saved, **ss.chats}  # keep anything made before loading finished
        ss.chats_loaded = True
        st.rerun()


def _slim(messages: list[dict]) -> list[dict]:
    """Messages as stored: citations keep only what the sources list shows."""
    out = []
    for m in messages:
        item = {"role": m["role"], "content": m["content"]}
        if m.get("citations"):
            item["citations"] = [{"n": c["n"], "label": c["label"],
                                  "text": c["text"][:SAVED_SNIPPET_CHARS]} for c in m["citations"]]
        out.append(item)
    return out


def save_current(grade: str | None, chapter: str | None) -> None:
    """Store the open conversation (creating a chat entry on its first message)."""
    ss = _state()
    if not ss.messages:
        return
    if ss.current_chat not in ss.chats:
        first = next((m["content"] for m in ss.messages if m["role"] == "user"), "New chat")
        title = " ".join(first.split())
        title = title if len(title) <= TITLE_CHARS else title[:TITLE_CHARS].rsplit(" ", 1)[0] + "…"
        ss.current_chat = uuid.uuid4().hex[:10]
        ss.chats[ss.current_chat] = {"id": ss.current_chat, "title": title}
    ss.chats[ss.current_chat].update(
        updated=time.time(), grade=grade, chapter=chapter, messages=_slim(ss.messages))
    # Keep the newest MAX_CHATS.
    for old in sorted(ss.chats.values(), key=lambda c: c.get("updated", 0))[:-MAX_CHATS]:
        ss.chats.pop(old["id"], None)


def recent() -> list[dict]:
    return sorted(_state().chats.values(), key=lambda c: c.get("updated", 0), reverse=True)


# ---- button callbacks (run before the script, so they may set widget values) ------------
def new_chat() -> None:
    ss = _state()
    ss.messages = []
    ss.current_chat = None


def open_chat(chat_id: str) -> None:
    ss = _state()
    chat = ss.chats.get(chat_id)
    if not chat:
        return
    ss.current_chat = chat_id
    ss.messages = [dict(m) for m in chat.get("messages", [])]
    # Restore the textbook choice the chat was using.
    ss.grade_choice = chat.get("grade") or "All classes"
    ss.chapter_choice = chat.get("chapter") or "All chapters"


def delete_chat(chat_id: str) -> None:
    ss = _state()
    ss.chats.pop(chat_id, None)
    if ss.current_chat == chat_id:
        new_chat()
