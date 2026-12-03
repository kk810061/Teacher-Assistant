from app.rag.chunking import (
    chunk_paragraphs,
    clean_pages,
    detect_chapter,
    doc_to_paragraphs,
    parse_book_name,
    roman_to_int,
)


def body(n_words: int, tag: str) -> str:
    return "\n".join(" ".join(f"{tag}{i}_{j}" for j in range(10)) for i in range(n_words // 10)) + " end."


def textbook_chapter(first_printed: int = 13, n_body: int = 8, solutions: int = 2) -> list[str]:
    """Synthetic chapter laid out like the NCERT PDFs: alternating running headers,
    printed page numbers, a 'Reprint' footer, figure labels, and an appended answer key."""
    pages = [
        "LINES AND\nANGLES\n2\n2.1 Point\nA point marks a location. It has no size.\nP\nZ\nReprint 2026-27"
    ]
    for i in range(1, n_body):
        printed = first_printed + i
        header = "Ganita Prakash | Grade 6" if printed % 2 == 0 else "Lines and Angles"
        section = f"2.{i + 1} Topic {i}\n" if i % 3 == 0 else ""
        pages.append(f"{header}\n{printed}\n{section}{body(60, f'p{i}w')}\nFig. 2.{i}\nReprint 2026-27")
    for k in range(solutions):
        pages.append(f"[{k + 1}]\n" + ("CHAPTER 2 — SOLUTIONS\n" if k == 0 else "")
                     + f"Section 2.{k + 2} Page No. {first_printed + k}\nQ.1 Question?\nAns. Answer {k}.")
    return pages


def test_roman_and_book_names():
    assert roman_to_int("iv") == 4 and roman_to_int("XII") == 12
    b = parse_book_name("Class 7 part 1")
    assert (b.grade, b.part, b.label) == ("7", "1", "Class 7 Part 1")
    assert parse_book_name("Class 6").part == ""
    assert parse_book_name("Grade-8 Part II").part == "2"


def test_clean_pages_strips_boilerplate_and_maps_page_numbers():
    doc = clean_pages(textbook_chapter())
    all_lines = [ln for p in doc.pages for ln in p.lines]
    assert not any("Reprint" in ln or "Ganita Prakash" in ln for ln in all_lines)
    assert "P" not in all_lines and "Z" not in all_lines  # figure labels dropped
    assert doc.header_title == "Lines and Angles"
    assert [p.printed_page for p in doc.pages if not p.appendix] == list(range(13, 21))
    appendix = [p for p in doc.pages if p.appendix]
    assert len(appendix) == 2 and all(p.printed_page == 0 for p in appendix)
    assert doc.appendix_label == "Solutions"


def test_detect_chapter_number_and_title():
    doc = clean_pages(textbook_chapter())
    ch = detect_chapter(doc, "fegp102.pdf")
    assert (ch.number, ch.title) == (2, "Lines and Angles")
    assert detect_chapter(doc, "x.pdf", title_override="Custom").title == "Custom"


def test_title_from_first_page_caps_when_no_running_header():
    pages = ["PERIMETER AND\nAREA\n6\n6.1 Perimeter\nThe perimeter is the boundary length."]
    ch = detect_chapter(clean_pages(pages), "fegp106.pdf")
    assert (ch.number, ch.title) == (6, "Perimeter and Area")


def test_paragraph_sections_and_appendix():
    doc = clean_pages(textbook_chapter())
    paras = doc_to_paragraphs(doc, 2)
    assert paras[0].section == "2.1 Point" and paras[0].page == 13
    assert any(p.section == "2.4 Topic 3" for p in paras)
    sol = [p for p in paras if p.appendix]
    assert sol and all(p.section == "Solutions" and p.page == 0 for p in sol)


def _chunks(**kw):
    doc = clean_pages(textbook_chapter())
    ch = detect_chapter(doc, "fegp102.pdf")
    return chunk_paragraphs(doc_to_paragraphs(doc, ch.number), source_file="Class 6/fegp102.pdf",
                            book=parse_book_name("Class 6"), chapter=ch, **kw)


def test_chunks_size_metadata_and_appendix_separation():
    chunks = _chunks(max_words=150, overlap_words=40)
    assert all(len(c.text.split()) <= 150 for c in chunks)
    assert len({c.id for c in chunks}) == len(chunks)
    body_chunks = [c for c in chunks if not c.appendix]
    sol_chunks = [c for c in chunks if c.appendix]
    assert body_chunks and sol_chunks
    assert all(c.page_start >= 13 for c in body_chunks)
    assert all(c.page_start == 0 and c.section == "Solutions" for c in sol_chunks)
    m = body_chunks[0].metadata()
    assert m["grade"] == "6" and m["chapter"] == "2" and m["chapter_title"] == "Lines and Angles"
    assert None not in m.values()
    assert body_chunks[0].embed_text.startswith("Class 6 Mathematics, Chapter 2: Lines and Angles")


def test_chapter_key_includes_part():
    doc = clean_pages(textbook_chapter())
    ch = detect_chapter(doc, "gegp203.pdf")
    c = chunk_paragraphs(doc_to_paragraphs(doc, ch.number), source_file="x.pdf",
                         book=parse_book_name("Class 7 part 2"), chapter=ch)[0]
    assert c.chapter_key == "2.2" and c.metadata()["grade"] == "7"


def test_overlap_carries_tail_paragraph():
    chunks = [c for c in _chunks(max_words=150, overlap_words=70) if not c.appendix]
    assert len(chunks) >= 2
    last_para_of_first = chunks[0].text.split("\n\n")[-1]
    assert chunks[1].text.startswith(last_para_of_first)
