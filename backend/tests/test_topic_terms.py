from app.rag.topic_terms import build_vocab, names_maths_term

CATALOG = [{"grade": "6", "chapters": [
    {"title": "Number Play", "sections": ["3.1 Numbers Can Tell Us Things", "3.4 Kaprekar's Wonder"]},
    {"title": "Lines and Angles", "sections": ["2.4 Ray", "2.7 Making Rotating Arms"]},
]}]


def test_vocab_includes_maths_words_and_title_words():
    v = build_vocab(CATALOG)
    assert names_maths_term("What is a ray?", v)
    assert names_maths_term("explain Kaprekar's routine", v)  # from a section title
    assert names_maths_term("What are integers?", v)  # common maths word, plural
    assert names_maths_term("What is HCF?", v)


def test_generic_and_request_words_do_not_count():
    v = build_vocab(CATALOG)
    for q in ["Give case study questions on the human heart", "Explain the water cycle",
              "What are the parts of a plant?", "Tell me about the solar system", "Making things"]:
        assert not names_maths_term(q, v), q
