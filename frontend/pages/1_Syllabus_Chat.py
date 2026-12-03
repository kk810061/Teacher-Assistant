"""Textbook Q&A and practice question suggestions (Feature 1)."""
import streamlit as st

import api_client

st.set_page_config(page_title="Syllabus Chat", page_icon="💬", layout="wide")
st.title("Syllabus Chat")

if "rag_history" not in st.session_state:
    st.session_state.rag_history = []  # [{role, content, citations?}]


@st.cache_data(ttl=300)
def load_catalog():
    return api_client.rag_catalog()


def chapter_name(ch: dict) -> str:
    prefix = f"Part {ch['part']} · " if ch["part"] else ""
    return f"{prefix}Ch {ch['number']}: {ch['title']}"


# ---- sidebar controls -------------------------------------------------------
with st.sidebar:
    mode_label = st.radio("Mode", ["Ask a question", "Suggest practice questions"])
    mode = "suggest" if mode_label.startswith("Suggest") else "answer"

    try:
        catalog = load_catalog()
    except api_client.BackendError as exc:
        catalog = []
        st.error(str(exc))

    grades = [g["grade"] for g in catalog]
    grade_choice = st.selectbox(
        "Class", ["All classes", *grades],
        format_func=lambda g: g if g == "All classes" else f"Class {g}",
        help="Answers come only from the selected class's textbook.",
    )
    grade = None if grade_choice == "All classes" else grade_choice

    chapter = None
    if grade:
        chapters = next(g["chapters"] for g in catalog if g["grade"] == grade)
        by_key = {c["key"]: c for c in chapters}
        ch_choice = st.selectbox(
            "Chapter", ["All chapters", *by_key],
            format_func=lambda k: k if k == "All chapters" else chapter_name(by_key[k]),
        )
        if ch_choice != "All chapters":
            chapter = ch_choice
            sections = by_key[chapter]["sections"]
            if sections:
                with st.expander(f"Sections ({len(sections)})"):
                    st.markdown("\n".join(f"- {s}" for s in sections))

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
            st.markdown(f"**[{c['n']}] {c['label']}**  \n"
                        f"<small>{c['source_file']} · similarity {c['similarity']:.2f}</small>",
                        unsafe_allow_html=True)
            st.text(c["text"][:1500])


# ---- conversation -----------------------------------------------------------
for turn in st.session_state.rag_history:
    with st.chat_message(turn["role"]):
        st.markdown(turn["content"])
        render_citations(turn.get("citations", []))

placeholder = ("Topic to write questions on, e.g. 'prime factorisation'"
               if mode == "suggest" else "Ask about the textbook…")
if prompt := st.chat_input(placeholder):
    with st.chat_message("user"):
        st.markdown(prompt)
    history = [{"role": t["role"], "content": t["content"]} for t in st.session_state.rag_history]
    with st.chat_message("assistant"):
        with st.spinner("Searching the textbooks…"):
            try:
                res = api_client.rag_chat(prompt, history, grade=grade, chapter=chapter, mode=mode,
                                          num_questions=num_q, difficulty=difficulty)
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
