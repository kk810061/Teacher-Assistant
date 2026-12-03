"""Syllabus Q&A and practice question suggestions (Feature 1)."""
import streamlit as st

import api_client

st.set_page_config(page_title="Syllabus Chat", page_icon="💬", layout="wide")
st.title("Syllabus Chat")

if "rag_history" not in st.session_state:
    st.session_state.rag_history = []  # [{role, content, citations?}]


@st.cache_data(ttl=60)
def load_units():
    return api_client.rag_units()


# ---- sidebar controls -------------------------------------------------------
with st.sidebar:
    mode_label = st.radio("Mode", ["Ask a question", "Suggest practice questions"])
    mode = "suggest" if mode_label.startswith("Suggest") else "answer"

    try:
        units = load_units()
    except api_client.BackendError as exc:
        units = []
        st.error(str(exc))
    unit_options = ["All units"] + [u["unit"] for u in units]
    unit_choice = st.selectbox(
        "Unit filter", unit_options,
        format_func=lambda u: u if u == "All units" else f"Unit {u}",
    )
    unit = None if unit_choice == "All units" else unit_choice
    if unit:
        topics = next((u["topics"] for u in units if u["unit"] == unit), [])
        if topics:
            st.caption("Topics: " + "; ".join(topics[:12]))

    num_q, difficulty = 5, "mixed"
    if mode == "suggest":
        num_q = st.slider("Number of questions", 1, 15, 5)
        difficulty = st.selectbox("Difficulty", ["mixed", "easy", "medium", "hard"])

    if st.button("Clear chat"):
        st.session_state.rag_history = []
        st.rerun()


def render_citations(citations: list[dict]):
    if not citations:
        return
    with st.expander(f"Sources ({len(citations)})"):
        for c in citations:
            pages = f"p.{c['page_start']}" if c["page_start"] == c["page_end"] else \
                f"pp.{c['page_start']}-{c['page_end']}"
            head = " · ".join(x for x in [
                f"[{c['n']}]",
                f"Unit {c['unit']}" if c["unit"] else "",
                c["topic"], pages, c["source_file"],
            ] if x)
            st.markdown(f"**{head}**  \n<small>similarity {c['similarity']:.2f}</small>",
                        unsafe_allow_html=True)
            st.text(c["text"][:1500])


# ---- conversation -----------------------------------------------------------
for turn in st.session_state.rag_history:
    with st.chat_message(turn["role"]):
        st.markdown(turn["content"])
        render_citations(turn.get("citations", []))

placeholder = ("Topic to write questions on, e.g. 'normalization'"
               if mode == "suggest" else "Ask about the syllabus…")
if prompt := st.chat_input(placeholder):
    with st.chat_message("user"):
        st.markdown(prompt)
    history = [{"role": t["role"], "content": t["content"]} for t in st.session_state.rag_history]
    with st.chat_message("assistant"):
        with st.spinner("Searching the syllabus…"):
            try:
                res = api_client.rag_chat(prompt, history, unit, mode, num_q, difficulty)
            except api_client.BackendError as exc:
                st.error(str(exc))
                st.stop()
        st.markdown(res["answer"])
        render_citations(res["citations"])
        if res.get("provider"):
            st.caption(f"Answered by {res['provider']}")
    st.session_state.rag_history += [
        {"role": "user", "content": prompt},
        {"role": "assistant", "content": res["answer"], "citations": res["citations"]},
    ]
