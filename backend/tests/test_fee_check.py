"""The optional local fee checker (SC-5.71): off by default, and it can only send a figure to a person."""

import httpx
import pytest

from pce.ai import providers
from pce.extraction import fee_check
from pce.extraction.layout import Cell, Line, PageInfo
from pce.extraction.models import Evidence, Fact, Review

LOCAL = "openai:small@http://127.0.0.1:8091/v1"


def _page(number: int = 1, engine: str = "pdfplumber", text: str = "Custody fee") -> PageInfo:
    return PageInfo(number, 600, 800, engine, [Line(number, [Cell(text, (10, 10, 90, 20))], engine)])


def _fact(value: str, page: int = 1, p: float | None = 0.95, status: str = "accepted") -> Fact:
    ev = Evidence(page=page, bbox=[100, 10, 130, 20], snippet=f"row {value}")
    return Fact(
        key=f"f:{value}:{page}",
        kind="fee_mention",
        field="rate_pct",
        label="Custody fee",
        value=value,
        evidence=ev,
        review=Review(status=status, p_right=p),
    )


@pytest.fixture
def server(monkeypatch):
    sent, box = [], {"text": ""}

    def complete(self, prompt, system="", max_tokens=0, step=""):
        sent.append(prompt)
        if isinstance(box["text"], Exception):
            raise box["text"]
        return providers.Completion(box["text"], self.model)

    monkeypatch.setattr(providers.Provider, "complete", complete)
    monkeypatch.setenv("PCE_FEE_CHECK_MODEL", LOCAL)
    return sent, box


def test_off_by_default(server, monkeypatch):
    monkeypatch.delenv("PCE_FEE_CHECK_MODEL")
    f = _fact("0.40")
    assert fee_check.apply([f], [_page()]) is None
    assert not server[0] and f.review.status == "accepted"


def test_no_or_unclear_goes_to_a_person_and_values_stay(server):
    sent, box = server
    box["text"] = "1: y\n2: n\n3: perhaps"
    facts = [_fact("0.40"), _fact("0.50"), _fact("0.60")]
    assert fee_check.apply(facts, [_page()]) is None
    assert len(sent) == 1
    assert [f.review.status for f in facts] == ["accepted", "needs_review", "needs_review"]
    assert [f.review.reasons for f in facts] == [[], ["fee_check_no"], ["fee_check_unclear"]]
    assert [f.value for f in facts] == ["0.40", "0.50", "0.60"]
    assert facts[1].extra["review"]["status"] == "needs_review"  # what the app stores


def test_asks_only_about_what_would_pass_unchecked(server):
    sent, box = server
    box["text"] = "1: y"
    low, unscored = _fact("1.1", p=0.5), _fact("1.2", p=None)
    flagged, scanned = _fact("1.3", status="needs_review"), _fact("1.4", page=2)
    facts = [low, unscored, flagged, scanned, _fact("0.40")]
    fee_check.apply(facts, [_page(), _page(2, "rapidocr")])
    assert len(sent) == 1 and "1. 0.40 %" in sent[0] and "1.1" not in sent[0]
    assert flagged.review.status == "needs_review"  # a yes never accepts anything


def test_dead_server_changes_nothing_and_says_so(server):
    server[1]["text"] = httpx.ConnectError("down")
    f = _fact("0.40", page=3)
    assert fee_check.apply([f], [_page(3)]) == "The fee checker did not run on these pages: 3."
    assert f.review.status == "accepted" and not f.review.checks


def test_hosted_model_is_refused_and_time_is_bounded(server, monkeypatch):
    sent, _ = server
    monkeypatch.setenv("PCE_FEE_CHECK_MODEL", "anthropic:claude-opus-5-6")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "x")
    monkeypatch.delenv("PCE_ALLOW_EXTERNAL_AI", raising=False)
    assert "pages: 1" in fee_check.apply([_fact("0.40")], [_page()])
    monkeypatch.setenv("PCE_FEE_CHECK_MODEL", LOCAL)
    monkeypatch.setenv("PCE_FEE_CHECK_SECONDS", "0")
    assert "pages: 1" in fee_check.apply([_fact("0.40")], [_page()])
    assert not sent


def test_account_numbers_are_masked(server):
    sent, box = server
    box["text"] = "1: y"
    iban = "CH9300762011623852957"
    fee_check.apply([_fact("0.40")], [_page(text=f"Account {iban}")])
    assert iban not in sent[0]
