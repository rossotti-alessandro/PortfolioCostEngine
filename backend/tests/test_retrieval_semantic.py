"""Document search with local models (SC-21.4): when used, when it refuses, what it keeps. SYNTHETIC."""

import socket
from typing import ClassVar

import numpy as np
import pytest

from pce.retrieval import answer as qa
from pce.retrieval import hybrid, semantic
from pce.retrieval.index import Passage

LINES = ["Custody of securities", "0.25% p.a., minimum CHF 300.00", "Depotgebühr 0.30% p.a.", "Opening hours"]
ITEMS = [
    Passage(7, "SYNTHETIC.pdf", 1, (0.0, float(i), 1.0, 1.0), t, t, "Bank A") for i, t in enumerate(LINES)
]


class Encoder:
    """Knows that a safekeeping question and a "Depotgebühr" mean the same; counts what it is given."""

    calls: ClassVar[list[int]] = []

    def __init__(self, folder):
        pass

    def encode(self, texts):
        self.calls.append(len(texts))
        return np.array([[1.0, 0.0] if "Depot" in t or "safekeeping" in t else [0.0, 1.0] for t in texts])


class Reranker:
    score: ClassVar = {LINES[2]: 0.9, LINES[0]: 0.6, LINES[1]: 0.5}

    def __init__(self, folder):
        pass

    def scores(self, question, texts):
        if "safekeeping" not in question:
            return [0.1] * len(texts)
        return [max((s for line, s in self.score.items() if t.startswith(line)), default=0.01) for t in texts]


@pytest.fixture
def models(tmp_path, monkeypatch):
    """Both model folders "installed", with small stand-ins for the networks."""
    for m in ("encoder", "reranker"):
        (tmp_path / m).mkdir()
        (tmp_path / m / "model.onnx").touch()
    monkeypatch.setenv("PCE_SEARCH_MODELS", str(tmp_path))
    monkeypatch.setattr(hybrid, "_memory_limit_mb", lambda: None)
    monkeypatch.setattr(semantic, "Encoder", Encoder)
    monkeypatch.setattr(semantic, "Reranker", Reranker)
    monkeypatch.setattr(Encoder, "calls", [])
    yield
    hybrid.forget(7)


def test_finds_by_meaning_what_shares_no_word(models):
    res = qa.ask("What does safekeeping cost?", ITEMS)
    assert res.status == "lines_only" and res.citations[0].text == "Depotgebühr 0.30% p.a."


def test_line_with_the_figure_comes_before_its_label(models):
    texts = [p.text for p in hybrid.search("safekeeping", ITEMS, 3)]
    assert texts.index("0.25% p.a., minimum CHF 300.00") < texts.index("Custody of securities")


def test_low_best_score_is_not_found(models):
    assert qa.ask("What is the hurdle rate?", ITEMS).status == "not_found"
    assert qa.ask("What is the custody fee?", []).status == "not_found"


def test_low_score_still_shows_the_fee_type_asked_for(models):
    res = qa.ask("What is the custody fee?", ITEMS)
    assert [c.text for c in res.citations] == ["Depotgebühr 0.30% p.a."]


def test_a_named_fee_shows_every_bank_and_no_other_fee():
    """SYNTHETIC two-bank client; the scores are what the real reranker gave the Italian question."""
    lines = [
        (1, "Diritti di custodia 1'912.97", 0.37),
        (1, "Commissioni di intermediazione 2'333.44", 0.33),
        (1, "Liquidità", 0.03),
        (2, "Custody fees 2'604.40", 0.005),
    ]
    items = [Passage(d, f"{d}.pdf", 1, (0.0, 0.0, 1.0, 1.0), t, t) for d, t, _ in lines]
    pool, scores = [0, 1, 2], [s for *_, s in lines][:3]  # the other bank's line is not even a candidate
    assert hybrid.choose("Quanto sono i diritti di custodia?", items, [0, 3], pool, scores) == [0, 3]
    # a question that names more than the fee keeps the other strong line, never the weak one
    assert hybrid.choose("Diritti di custodia sui titoli esteri", items, [0, 3], pool, scores) == [0, 3, 1]


def test_document_is_embedded_once_and_forgotten_on_erasure(models):
    hybrid.search("safekeeping", ITEMS, 5)
    hybrid.search("safekeeping", ITEMS, 5)
    assert Encoder.calls.count(len(ITEMS)) == 1 and 7 in hybrid._VECTORS
    hybrid.forget(7)
    assert 7 not in hybrid._VECTORS


def test_keyword_search_answers_without_models(models, monkeypatch, tmp_path):
    monkeypatch.setattr(hybrid, "_memory_limit_mb", lambda: 512)
    assert not hybrid.available()  # a small machine would run out of memory
    monkeypatch.setattr(hybrid, "_memory_limit_mb", lambda: None)
    assert hybrid.available()
    (tmp_path / "reranker" / "model.onnx").unlink()
    assert not hybrid.available()  # never fetched at run time: a missing model stays missing
    assert qa.ask("custody of securities", ITEMS).citations[0].text == "Custody of securities"
    assert Encoder.calls == []


@pytest.mark.skipif(
    not (hybrid.DEFAULT_DIR / "reranker" / "model.onnx").is_file(), reason="search models not installed"
)
def test_real_models_answer_across_languages_without_a_network(monkeypatch):
    def refuse(*_a, **_k):
        raise AssertionError("document search opened a network connection")

    monkeypatch.setattr(socket, "socket", refuse)
    monkeypatch.setenv("PCE_SEARCH_MODELS", str(hybrid.DEFAULT_DIR))
    monkeypatch.setattr(hybrid, "_memory_limit_mb", lambda: None)
    try:
        res = qa.ask("Quanto costa la custodia dei titoli?", ITEMS)
        assert res.citations and res.citations[0].text in LINES[:3]
        assert qa.ask("Who won the football match?", ITEMS).status == "not_found"
    finally:
        hybrid.forget(7)
