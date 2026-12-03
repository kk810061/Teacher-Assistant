from app.config import get_settings
from app.rag.chunking import (
    chunk_paragraphs,
    normalize_unit,
    pages_to_paragraphs,
    roman_to_int,
)

REGEX = get_settings().unit_heading_regex


def test_roman_and_unit_normalization():
    assert roman_to_int("iv") == 4 and roman_to_int("XII") == 12
    assert normalize_unit("III") == "3" and normalize_unit("02") == "2"


def test_unit_and_topic_detection():
    pages = [
        (1, "UNIT I: INTRODUCTION\nA database is an organised collection of data.\n\n"
            "1.1 Data Models\nThe relational model stores data in tables."),
        (2, "Unit-II Normalization\n2.1 First Normal Form\nAtomic values only.\n\n"
            "FUNCTIONAL DEPENDENCIES\nX determines Y."),
    ]
    paras = pages_to_paragraphs(pages, REGEX)
    by_text = {p.text: p for p in paras}
    assert by_text["A database is an organised collection of data."].unit == "1"
    assert by_text["A database is an organised collection of data."].topic == "Introduction"
    rel = by_text["The relational model stores data in tables."]
    assert (rel.unit, rel.topic, rel.page) == ("1", "1.1 Data Models", 1)
    assert by_text["Atomic values only."].unit == "2"
    assert by_text["Atomic values only."].topic == "2.1 First Normal Form"
    assert by_text["X determines Y."].topic == "Functional Dependencies"


def _para_pages(unit, n_paras, words_each, start_page=1):
    text = "\n\n".join(
        " ".join(f"w{i}_{j}" for j in range(words_each)) + "." for i in range(n_paras)
    )
    return [(start_page, f"UNIT {unit}\n{text}")]


def test_chunks_never_cross_units_and_respect_size():
    pages = _para_pages(1, 10, 40) + _para_pages(2, 10, 40, start_page=2)
    chunks = chunk_paragraphs(pages_to_paragraphs(pages, REGEX), "s.pdf", max_words=100, overlap_words=40)
    assert {c.unit for c in chunks} == {"1", "2"}
    for c in chunks:
        assert len(c.text.split()) <= 100
    # unit 1 chunks only come from page 1
    assert all(c.page_start == c.page_end == 1 for c in chunks if c.unit == "1")
    # ids are deterministic and unique
    assert len({c.id for c in chunks}) == len(chunks)


def test_overlap_carries_tail_paragraph():
    pages = _para_pages(1, 4, 40)
    chunks = chunk_paragraphs(pages_to_paragraphs(pages, REGEX), "s.pdf", max_words=90, overlap_words=45)
    assert len(chunks) >= 2
    last_para_of_first = chunks[0].text.split("\n\n")[-1]
    assert chunks[1].text.startswith(last_para_of_first)


def test_long_paragraph_is_split():
    pages = [(3, "UNIT 4\n" + " ".join(f"x{i}" for i in range(1000)) + ".")]
    chunks = chunk_paragraphs(pages_to_paragraphs(pages, REGEX), "s.pdf", max_words=300, overlap_words=50)
    assert len(chunks) >= 4
    assert all(len(c.text.split()) <= 300 for c in chunks)
    assert all(c.page_start == 3 and c.unit == "4" for c in chunks)
