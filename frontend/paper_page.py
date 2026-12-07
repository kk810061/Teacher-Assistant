"""Question paper page: photos of a handwritten paper -> the school's Word format.

1. Photos: add the pages, turn them upright, put them in order, then "Read the pages" (one
   Gemini vision call).
2. Review (required: handwriting gets misread): the photos beside every field the model read,
   with the automatic checks on top. Errors block the download, warnings don't.
3. Download the .docx.

Everything lives in st.session_state (keys start with "pp_"); widget keys use each section's and
question's stable "_id", so deleting one doesn't shift the others' fields.
"""
from __future__ import annotations

import hashlib
import io
import uuid

import streamlit as st
from PIL import Image, ImageOps

import api_client
import style

st.set_page_config(page_title="Question paper · Maths Assistant", layout="wide")

MAX_PHOTOS = 10
KINDS = {"mcq": "Multiple choice", "assertion_reason": "Assertion-Reason", "short": "Short answer",
         "long": "Long answer", "other": "Other"}
EXAMS = ["PERIODIC TEST - I", "PERIODIC TEST - II", "PERIODIC TEST - III", "FIRST TERM EXAMINATION",
         "HALF YEARLY EXAMINATION", "SECOND TERM EXAMINATION", "ANNUAL EXAMINATION"]

CSS = """
.block-container { max-width: 1240px; padding-top: 3.25rem; }
.pp-title { font-family: var(--mta-head); font-size: 1.5rem; font-weight: 600; letter-spacing: -0.3px;
  margin: 0 0 0.15rem; }
.pp-sub { color: var(--mta-muted); font-size: 0.875rem; margin: 0 0 1.25rem; }
.pp-steps { display: flex; gap: 0.4rem; flex-wrap: wrap; margin: 0 0 1.5rem; }
.pp-step { font-size: 0.75rem; font-weight: 500; padding: 0.2rem 0.65rem; border-radius: 999px;
  border: 1px solid var(--mta-outline); color: var(--mta-muted); }
.pp-step.on { color: var(--mta-text); border-color: var(--mta-primary); }
.pp-step .n { font-family: var(--mta-mono); color: var(--mta-primary); margin-right: 0.3rem; }
.pp-note { font-size: 0.75rem; color: var(--mta-muted); line-height: 1.45; }
.pp-issue { font-size: 0.8125rem; line-height: 1.5; margin: 0.15rem 0; display: flex; gap: 0.4rem; }
.pp-issue .mi { font-size: 1rem; margin-top: 0.1rem; }
.pp-issue.error .mi { color: var(--mta-error); }
.pp-issue.warning .mi { color: light-dark(#A16207, #FACC15); }
.pp-issue .where { font-family: var(--mta-mono); font-size: 0.75rem; color: var(--mta-muted);
  white-space: nowrap; }
.pp-qno { font-family: var(--mta-mono); font-size: 0.75rem; color: var(--mta-primary); }
/* the Exam box takes typed names too, so undo the app-wide pick-only dropdown rule for it */
.st-key-pq_h_exam input { pointer-events: auto; user-select: auto; -webkit-user-select: auto;
  caret-color: auto; }
.st-key-pq_h_exam [role="group"] > button { position: static; width: auto; padding-right: 0; }
/* review: the photo column stays in view while the fields scroll (desktop) */
@media (min-width: 900px) {
  [data-testid="stColumn"]:has(.st-key-pp_photos_col) { position: sticky; top: 3.75rem; align-self: flex-start;
    max-height: calc(100vh - 4.5rem); overflow-y: auto; }
}
@media (max-width: 640px) {
  .block-container { padding: 3.6rem 0.9rem 4rem 0.9rem; }
  .pp-title { font-size: 1.3rem; }
  /* page photos two per row instead of one under another */
  .st-key-pp_grid [data-testid="stHorizontalBlock"] { flex-wrap: wrap; gap: 0.5rem; }
  .st-key-pp_grid [data-testid="stColumn"] { flex: 1 1 calc(50% - 0.5rem) !important;
    min-width: calc(50% - 0.5rem) !important; max-width: calc(50% - 0.25rem); }
  .st-key-pp_grid button { min-width: 2.2rem; padding: 0; }
  .st-key-pp_strip { flex-direction: row !important; overflow-x: auto; scroll-snap-type: x mandatory;
    gap: 0.6rem; padding-bottom: 0.4rem; }
  .st-key-pp_strip > [data-testid="stElementContainer"] { flex: 0 0 82%; width: 82% !important;
    scroll-snap-align: start; }
}
"""
st.markdown(f"<style>{CSS}</style>", unsafe_allow_html=True)


# ---- state ----------------------------------------------------------------------------
def _init():
    ss = st.session_state
    ss.setdefault("pp_pages", [])      # [{"id", "name", "data", "rotate"}]
    ss.setdefault("pp_paper", None)    # paper dict (with "_id"s) once read
    ss.setdefault("pp_stage", "photos")
    ss.setdefault("pp_upload_n", 0)


_init()
ss = st.session_state


def _uid() -> str:
    return uuid.uuid4().hex[:8]


def _with_ids(paper: dict) -> dict:
    for s in paper.get("sections", []):
        s["_id"] = _uid()
        for q in s.get("questions", []):
            q["_id"] = _uid()
    return paper


def _clear_fields():
    for k in [k for k in ss if k.startswith("pq_")]:
        del ss[k]


# ---- photos ---------------------------------------------------------------------------
@st.cache_data(max_entries=60, show_spinner=False)
def upright(data: bytes, rotate: int, side: int = 2000) -> bytes:
    """The photo as JPEG: EXIF-upright, then turned `rotate` degrees clockwise, long side <= side."""
    img = ImageOps.exif_transpose(Image.open(io.BytesIO(data)))
    if rotate % 360:
        img = img.rotate(-rotate, expand=True)
    img = img.convert("RGB")
    img.thumbnail((side, side))
    out = io.BytesIO()
    img.save(out, "JPEG", quality=85)
    return out.getvalue()


def _index(pid: str) -> int | None:
    return next((i for i, p in enumerate(ss.pp_pages) if p["id"] == pid), None)


# Buttons name the photo by id, not position, so a quick second tap can't act on a stale order.
def _turn(pid: str, by: int):
    if (i := _index(pid)) is not None:
        ss.pp_pages[i]["rotate"] = (ss.pp_pages[i]["rotate"] + by) % 360


def _move(pid: str, by: int):
    i = _index(pid)
    pages = ss.pp_pages
    if i is not None and 0 <= i + by < len(pages):
        pages[i], pages[i + by] = pages[i + by], pages[i]


def _remove(pid: str):
    if (i := _index(pid)) is not None:
        ss.pp_pages.pop(i)


def _read_pages():
    try:
        photos = [upright(p["data"], p["rotate"]) for p in ss.pp_pages]
        paper = api_client.paper_extract(photos)
    except api_client.BackendError as exc:
        ss.pp_error = str(exc)
        return
    except Exception:  # noqa: BLE001 - a broken photo file
        ss.pp_error = "One of the photos couldn't be opened. Remove it and add it again."
        return
    _clear_fields()
    ss.pp_paper = _with_ids(paper)
    ss.pp_stage = "review"


def photos_step():
    up = st.file_uploader("Add photos of the question pages", type=["jpg", "jpeg", "png", "webp"],
                          accept_multiple_files=True, key=f"pp_upload_{ss.pp_upload_n}",
                          help="Clear, flat photos in daylight read best. Up to 10 pages.")
    if up:
        known = {p["id"] for p in ss.pp_pages}
        for f in up:
            data = f.getvalue()
            pid = hashlib.sha1(data).hexdigest()[:12]
            if pid not in known and len(ss.pp_pages) < MAX_PHOTOS:
                try:
                    Image.open(io.BytesIO(data)).verify()
                except Exception:  # noqa: BLE001
                    st.toast(f"{f.name} isn't a photo the app can read.")
                    continue
                ss.pp_pages.append({"id": pid, "name": f.name, "data": data, "rotate": 0})
                known.add(pid)
        ss.pp_upload_n += 1  # a fresh, empty uploader
        st.rerun()

    pages = ss.pp_pages
    if not pages:
        st.markdown('<p class="pp-note">Add the pages in order. You can turn each one upright and '
                    're-order them before reading.</p>', unsafe_allow_html=True)
        return

    st.markdown(f'<div class="side-label" style="margin-top:0.5rem">Pages ({len(pages)})</div>',
                unsafe_allow_html=True)
    cols = st.container(key="pp_grid").columns(4)
    for i, p in enumerate(pages):
        with cols[i % 4]:
            with st.container(border=True, key=f"pp_page_{p['id']}"):
                st.image(upright(p["data"], p["rotate"], 700), caption=f"Page {i + 1}", width="stretch")
                with st.container(horizontal=True, gap="small", horizontal_alignment="center"):
                    st.button("", icon=":material/rotate_left:", key=f"pp_l_{p['id']}", type="tertiary",
                              help="Turn left", on_click=_turn, args=(p["id"], -90))
                    st.button("", icon=":material/rotate_right:", key=f"pp_r_{p['id']}", type="tertiary",
                              help="Turn right", on_click=_turn, args=(p["id"], 90))
                    st.button("", icon=":material/arrow_back:", key=f"pp_b_{p['id']}", type="tertiary",
                              help="Move earlier", on_click=_move, args=(p["id"], -1), disabled=i == 0)
                    st.button("", icon=":material/arrow_forward:", key=f"pp_f_{p['id']}", type="tertiary",
                              help="Move later", on_click=_move, args=(p["id"], 1), disabled=i == len(pages) - 1)
                    st.button("", icon=":material/delete:", key=f"pp_x_{p['id']}", type="tertiary",
                              help="Remove", on_click=_remove, args=(p["id"],))

    if err := ss.pop("pp_error", None):
        st.error(err)
    with st.container(horizontal=True, vertical_alignment="center", gap="medium"):
        if st.button("Read the pages", type="primary", icon=":material/document_scanner:"):
            with st.spinner("Reading the handwriting… this takes up to a minute."):
                _read_pages()
            st.rerun()
        if ss.pp_paper:
            st.button("Back to the review", on_click=lambda: ss.update(pp_stage="review"))
    st.markdown('<p class="pp-note">The photos are sent to Google Gemini to be read. Don\'t include '
                'students\' names or other personal details in them.</p>', unsafe_allow_html=True)


# ---- review ---------------------------------------------------------------------------
def field(widget, key: str, obj: dict, name: str, *, to_widget=None, from_widget=None, **kw):
    """A widget bound to obj[name]: starts from the read value, writes edits back."""
    if key not in ss:
        v = obj.get(name)
        ss[key] = to_widget(v) if to_widget else v
    value = widget(key=key, **kw)
    obj[name] = from_widget(value) if from_widget else value
    return value


def _lines(v):
    return "\n".join(v or [])


def _unlines(v):
    return [x.strip() for x in (v or "").split("\n") if x.strip()]


def _text(v):
    return v or ""


def _num_or_none(v):
    return None if v is None else float(v)


def _set_section_marks(section: dict, key: str):
    m = ss.get(key)
    if m is None:
        return
    for q in section["questions"]:
        q["marks"] = float(m)
        ss[f"pq_{q['_id']}_marks"] = float(m)


def _add_question(section: dict):
    nums = [int(q["number"]) for s in ss.pp_paper["sections"] for q in s["questions"]
            if str(q.get("number", "")).isdigit()]
    section["questions"].append({"_id": _uid(), "number": str(max(nums, default=0) + 1),
                                 "kind": "short", "text": "", "options": [], "parts": [],
                                 "marks": None, "has_figure": False, "unclear": []})


def _delete_question(section: dict, qid: str):
    section["questions"] = [q for q in section["questions"] if q["_id"] != qid]


def _add_section():
    n = len(ss.pp_paper["sections"])
    ss.pp_paper["sections"].append({"_id": _uid(), "title": f"Section {chr(65 + n)}",
                                    "instruction": "", "marks_note": "", "questions": []})


def _delete_section(sid: str):
    ss.pp_paper["sections"] = [s for s in ss.pp_paper["sections"] if s["_id"] != sid]


def _start_over():
    ss.pp_pages, ss.pp_paper, ss.pp_stage = [], None, "photos"
    _clear_fields()


def header_fields(h: dict):
    c1, c2, c3 = st.columns([2, 1.2, 0.8])
    exam = (h.get("exam") or "").strip().upper()
    options = EXAMS if not exam or exam in EXAMS else [exam, *EXAMS]
    with c1:
        field(st.selectbox, "pq_h_exam", h, "exam", label="Exam", options=options, index=None,
              placeholder="Choose or type", accept_new_options=True,
              to_widget=lambda v: (v or "").strip().upper() or None)
    with c2:
        field(st.text_input, "pq_h_subject", h, "subject", label="Subject", to_widget=_text)
    with c3:
        field(st.text_input, "pq_h_grade", h, "grade", label="Class", to_widget=_text)
    c1, c2, c3 = st.columns(3)
    with c1:
        field(st.text_input, "pq_h_date", h, "date", label="Date", placeholder="dd/mm/yyyy", to_widget=_text)
    with c2:
        field(st.text_input, "pq_h_duration", h, "duration", label="Duration", placeholder="1 hr.",
              to_widget=_text)
    with c3:
        field(st.number_input, "pq_h_max", h, "max_marks", label="Max. Marks", min_value=0.0,
              step=1.0, format="%g", to_widget=_num_or_none, from_widget=_num_or_none)


def question_fields(section: dict, q: dict):
    k = f"pq_{q['_id']}"
    with st.container(border=True, key=f"pp_q_{q['_id']}"):
        c = st.columns([0.7, 1.6, 0.9, 1.1, 0.5], vertical_alignment="bottom")
        with c[0]:
            field(st.text_input, f"{k}_no", q, "number", label="No.", to_widget=_text)
        with c[1]:
            field(st.selectbox, f"{k}_kind", q, "kind", label="Type", options=list(KINDS),
                  format_func=KINDS.get, filter_mode=None)
        with c[2]:
            field(st.number_input, f"{k}_marks", q, "marks", label="Marks", min_value=0.0, step=0.5,
                  format="%g", to_widget=_num_or_none, from_widget=_num_or_none)
        with c[3]:
            field(st.checkbox, f"{k}_fig", q, "has_figure", label="Has a figure",
                  to_widget=bool)
        with c[4]:
            st.button("", icon=":material/delete:", key=f"{k}_del", type="tertiary", help="Delete question",
                      on_click=_delete_question, args=(section, q["_id"]))
        field(st.text_area, f"{k}_text", q, "text", label="Question", to_widget=_text, height="content")
        if q["kind"] == "mcq" or q.get("options"):
            field(st.text_area, f"{k}_opts", q, "options", label="Options (one per line, without (a), (b)…)",
                  to_widget=_lines, from_widget=_unlines, height="content")
        if q.get("parts") or ss.get(f"{k}_show_parts"):
            rows = [{"label": p.get("label", ""), "text": p.get("text", ""), "marks": p.get("marks")}
                    for p in q.get("parts", [])]
            edited = st.data_editor(
                rows, key=f"{k}_parts", num_rows="dynamic", width="stretch", hide_index=True,
                column_config={
                    "label": st.column_config.TextColumn("Part", width="small"),
                    "text": st.column_config.TextColumn("Text", width="large"),
                    "marks": st.column_config.NumberColumn("Marks", width="small", min_value=0, step=0.5),
                })
            q["parts"] = [{"label": r.get("label") or "", "text": r.get("text") or "",
                           "marks": None if r.get("marks") is None else float(r["marks"])}
                          for r in edited if (r.get("text") or r.get("label"))]
        else:
            st.button("Add sub-parts (a), (b)…", key=f"{k}_addparts", type="tertiary",
                      icon=":material/add:", on_click=lambda kk=k: ss.update({f"{kk}_show_parts": True}))
        if q.get("unclear"):
            st.caption("Couldn't read clearly: " + ", ".join(q["unclear"]) + ". Check against the photo.")


def section_fields(s: dict, i: int):
    k = f"pq_{s['_id']}"
    count = len(s["questions"])
    with st.expander(f"{s.get('title') or f'Section {i + 1}'} · {count} question{'s' * (count != 1)}",
                     expanded=True, key=f"pp_sec_{s['_id']}"):
        c1, c2 = st.columns([1, 1])
        with c1:
            field(st.text_input, f"{k}_title", s, "title", label="Section title", to_widget=_text)
        with c2:
            field(st.text_input, f"{k}_note", s, "marks_note", label="Marks note (optional)",
                  placeholder="5 × 3 = 15", to_widget=_text)
        field(st.text_input, f"{k}_instr", s, "instruction", label="Instruction (optional)",
              placeholder="Choose the correct answer.", to_widget=_text)
        with st.container(horizontal=True, vertical_alignment="bottom", gap="small"):
            # applies as soon as it changes; "Set" re-applies after single questions were edited
            st.number_input("Marks for every question here", key=f"{k}_fill", min_value=0.0, step=0.5,
                            format="%g", value=None, width=230,
                            on_change=_set_section_marks, args=(s, f"{k}_fill"))
            st.button("Set", key=f"{k}_fillbtn", on_click=_set_section_marks, args=(s, f"{k}_fill"))
        for q in s["questions"]:
            question_fields(s, q)
        with st.container(horizontal=True, gap="small"):
            st.button("Add question", key=f"{k}_addq", icon=":material/add:", on_click=_add_question,
                      args=(s,))
            st.button("Delete section", key=f"{k}_dels", icon=":material/delete:", type="tertiary",
                      on_click=_delete_section, args=(s["_id"],))


def issues_panel(issues: list[dict]):
    errors = [i for i in issues if i["level"] == "error"]
    warnings = [i for i in issues if i["level"] == "warning"]
    if not issues:
        st.success("All checks passed.", icon=":material/check_circle:")
        return
    title = (f"{len(errors)} to fix" if errors else "Ready") + (f" · {len(warnings)} to look at" if warnings else "")
    with st.expander(title, icon=":material/error:" if errors else ":material/task_alt:", expanded=True):
        lines = []
        for i in errors + warnings:
            icon = "error" if i["level"] == "error" else "warning"
            lines.append(f'<div class="pp-issue {i["level"]}"><span class="mi">{icon}</span>'
                         f'<span><span class="where">{_esc(i["where"])}</span> {_esc(i["message"])}</span></div>')
        st.markdown("".join(lines), unsafe_allow_html=True)


def _esc(s: str) -> str:
    import html

    return html.escape(s or "")


@st.cache_data(max_entries=8, show_spinner=False)
def _render(paper_json: str) -> tuple[bytes, str]:
    import json

    return api_client.paper_render(json.loads(paper_json))


def review_step():
    paper = ss.pp_paper
    left, right = st.columns([2, 3], gap="large")
    with left:
        with st.container(key="pp_photos_col"):
            with st.expander(f"Photos ({len(ss.pp_pages)})", expanded=True, icon=":material/photo_library:"):
                with st.container(key="pp_strip"):  # phones: a sideways strip, not a long column
                    for i, p in enumerate(ss.pp_pages):
                        st.image(upright(p["data"], p["rotate"], 1400), caption=f"Page {i + 1}",
                                 width="stretch")
            st.button("Change photos", icon=":material/arrow_back:", type="tertiary",
                      on_click=lambda: ss.update(pp_stage="photos"))
    with right:
        st.markdown('<div class="side-label">Header</div>', unsafe_allow_html=True)
        header_fields(paper["header"])
        for note in paper.get("notes") or []:
            st.info(note, icon=":material/info:")
        st.markdown('<div class="side-label" style="margin-top:1rem">Questions</div>', unsafe_allow_html=True)
        for i, s in enumerate(paper["sections"]):
            section_fields(s, i)
        st.button("Add section", icon=":material/add:", on_click=_add_section)

        # checks and download, after every edit has been written back into `paper`
        st.markdown('<div class="side-label" style="margin-top:1.5rem">Checks</div>', unsafe_allow_html=True)
        try:
            issues = api_client.paper_check(paper)
        except api_client.BackendError as exc:
            st.error(str(exc))
            return
        issues_panel(issues)
        blocked = any(i["level"] == "error" for i in issues)
        import json

        with st.container(horizontal=True, gap="medium", vertical_alignment="center"):
            if blocked:
                st.button("Download Word paper", icon=":material/download:", type="primary", disabled=True,
                          help="Fix the items marked in red first.")
            else:
                try:
                    data, name = _render(json.dumps(paper, sort_keys=True))
                except api_client.BackendError as exc:
                    st.error(str(exc))
                else:
                    st.download_button("Download Word paper", data, file_name=name, type="primary",
                                       icon=":material/download:",
                                       mime="application/vnd.openxmlformats-officedocument.wordprocessingml.document")
            st.button("Start a new paper", type="tertiary", on_click=_start_over)


# ---- page -----------------------------------------------------------------------------
with st.sidebar:
    style.sidebar_top()
    st.markdown('<div class="side-label" style="margin-top:0.5rem">How it works</div>'
                '<p class="pp-note">1. Add photos of a handwritten paper.<br>'
                '2. Check what was read against the photos and fix any mistakes.<br>'
                '3. Download it in the school\'s Word format.</p>'
                '<p class="pp-note">Diagrams aren\'t copied: the paper leaves a marked space to '
                'paste them in Word.</p>', unsafe_allow_html=True)

stage = ss.pp_stage if ss.pp_paper else "photos"
steps = [("photos", "Photos"), ("review", "Review"), ("review", "Download")]
st.markdown('<div class="pp-title">Question paper</div>'
            '<p class="pp-sub">Turn a handwritten paper into the school\'s Word format.</p>'
            '<div class="pp-steps">'
            + "".join(f'<span class="pp-step{" on" if s == stage else ""}"><span class="n">{n}</span>{label}</span>'
                      for n, (s, label) in enumerate(steps, 1))
            + "</div>", unsafe_allow_html=True)

if stage == "photos":
    photos_step()
else:
    review_step()
