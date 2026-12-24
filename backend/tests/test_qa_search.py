"""The document search benchmark (SC-21.4): its question set is sound and its measures count right."""

from pce.evaluation import qa_search


def test_question_set_is_sound():
    packs, questions = qa_search.load()
    answerable = [q for q in questions if q.document]
    assert len(questions) >= 200 and len(questions) - len(answerable) >= 40
    assert {q.language for q in questions} == {"it", "de", "fr", "en"}
    assert len({(q.pack, q.text) for q in questions}) == len(questions)
    files = [d["file"] for docs in packs.values() for d in docs]
    assert len(files) == len(set(files))  # no document is in both the dev and the held-out half
    assert all(q.lines for q in answerable)


def row(doc, rank, refused=False, cross=False):
    return {
        "doc": doc, "rank": rank, "near": bool(rank), "pool": bool(rank), "cross": cross, "refused": refused,
        "right_doc": rank == 1, "top": 0.1 if refused else 0.9, "seconds": 1.0,
    }  # fmt: skip


def test_summary_keeps_right_and_wrong_refusals_apart():
    rows = [row("a", 1), row("a", 4, cross=True), row("b", None, refused=True), row(None, None, refused=True)]
    s = qa_search.summary(rows)
    assert (s["@1"], s["@5"]) == (33.3, 66.7)
    assert (s["refused, rightly"], s["refused, wrongly"]) == (100.0, 33.3)
    assert (s["@5 same language"], s["@5 other language"]) == (50.0, 100.0)
    assert s["AUC"] == 0.83


def test_near_counts_two_lines_in_the_same_document():
    right = {("a", 10)}
    assert qa_search.near(("a", 12), right) and not qa_search.near(("a", 13), right)
    assert not qa_search.near(("b", 10), right)
