"""Agent teams of the bench: what an answer may do to a figure, and what the report counts."""

import json

import httpx
import pytest

from pce.ai import providers
from pce.evaluation.factory import agents, corpus, methods
from pce.evaluation.metrics import GoldItem
from pce.extraction.layout import Cell, Line, PageInfo
from pce.extraction.models import Evidence, Fact, Review


def _fact(value: str, label: str, y: int = 10, status: str = "accepted", p: float | None = None) -> Fact:
    return Fact(
        key=label,
        kind="fee_rule",
        field="rate_pct",
        label=label,
        value=value,
        evidence=Evidence(page=1, bbox=[100, y, 130, y + 10], snippet=label, engine="test"),
        review=Review(status=status, p_right=p),
    )


def _page() -> list[PageInfo]:
    rows = [("Custody fee", "0.40 %", 10), ("Portfolio value", "1.20 %", 40), ("Entry fee", "3.00 %", 70)]
    lines = [
        Line(
            1,
            [
                Cell(a, (10, y, 90, y + 10), [(0, (10, y, 90, y + 10))]),
                Cell(b, (100, y, 130, y + 10), [(0, (100, y, 130, y + 10))]),
            ],
            "t",
            1.0,
        )
        for a, b, y in rows
    ]
    return [PageInfo(1, 200.0, 200.0, "t", lines)]


@pytest.fixture
def bench(tmp_path, monkeypatch):
    """One stored reading of one page; ``ask`` stands in for the model and records each call."""
    unit = corpus.Unit("p1", "d1", "tariff", "en", "digital", tmp_path / "digital.pdf", [])
    facts = [_fact("0.40", "Custody fee", 10), _fact("1.20", "Portfolio value", 40)]
    monkeypatch.setattr(methods, "OUT", tmp_path / "methods")
    monkeypatch.setattr(agents, "OUT", tmp_path / "agents")
    monkeypatch.setattr(methods, "CURRENT_SET", "s")
    monkeypatch.setattr(methods, "METHODS", dict(methods.METHODS))
    monkeypatch.setattr(agents, "METHODS", methods.METHODS)
    monkeypatch.setattr(agents, "_pages", lambda u, r: _page())
    path = methods._store("s", "app", unit)
    path.parent.mkdir(parents=True)
    path.write_text(
        json.dumps({"secs": 1.0, "error": "", "facts": [f.model_dump(mode="json") for f in facts]})
    )
    calls = []

    def answer_with(*texts):
        left = list(texts)

        def complete(self, prompt, images=(), system="", max_tokens=0, step=""):
            calls.append((self.model, step))
            out = left.pop(0)
            if isinstance(out, Exception):
                raise out
            return providers.Completion(out, self.model, 100, 10, 2.0)

        monkeypatch.setattr(providers.Provider, "complete", complete)

    return unit, answer_with, calls


MODELS = {
    "a": "openai:a@http://127.0.0.1:1/v1",
    "b": {"spec": "openai:b@http://127.0.0.1:2/v1", "max_tokens": 9},
}


def _names(team, model, accept=("fee+heading",)):
    spec = {"reader": ["app"], "team": [team], "model": [model], "accept": list(accept)}
    return agents.team_methods([spec], MODELS)


def test_single_agent_checks_and_finds_in_one_call(bench):
    unit, answer_with, calls = bench
    answer_with("1: y y\n2: n y\nMISSED\nEntry fee | 3.00 %\nInvented fee | 7.77 %")
    (rule,) = _names("single", "a")
    methods._base_job(("s", "app+single(a)", unit))
    facts = methods._hybrid("s", methods.METHODS[rule], unit)["facts"]
    assert calls == [("a", "fee+heading+search")]
    assert [(f.value, f.review.status) for f in facts] == [
        ("0.40", "accepted"),
        ("1.20", "needs_review"),
        ("3.00", "needs_review"),  # printed on the page, for a person; the invented 7.77 is gone
    ]


def test_multi_agent_asks_one_call_per_question_each_on_its_model(bench):
    unit, answer_with, calls = bench
    answer_with("1: y\n2: y", "1: y\n2: n", "NONE")
    (rule,) = _names("multi", {"fee": "a", "heading": "b", "search": "a"})
    methods._base_job(("s", methods.METHODS[rule].parts[0], unit))
    assert calls == [("a", "fee"), ("b", "heading"), ("a", "search")]
    facts = methods._hybrid("s", methods.METHODS[rule], unit)["facts"]
    assert [f.review.status for f in facts] == ["accepted", "needs_review"]


def test_model_that_does_not_answer_is_skipped_not_scored(bench):
    unit, answer_with, _ = bench
    answer_with(httpx.ConnectError("down"))
    (rule,) = _names("single", "a")
    _, status, _ = methods._base_job(("s", "app+single(a)", unit))
    assert status.startswith("skip")
    assert methods._hybrid("s", methods.METHODS[rule], unit) is None


def test_account_numbers_on_the_page_never_reach_the_model(bench, monkeypatch):
    unit, answer_with, calls = bench
    iban = "CH93 0076 2011 6238 5295 7"
    line = Line(1, [Cell(f"Account {iban}", (10, 90, 90, 99), [(0, (10, 90, 90, 99))])], "t", 1.0)
    monkeypatch.setattr(agents, "_pages", lambda u, r: [PageInfo(1, 200.0, 200.0, "t", [line])])
    answer_with("1: y y\n2: y y\nMISSED\nNONE")
    sent = []
    real = providers.Provider.complete
    monkeypatch.setattr(
        providers.Provider, "complete", lambda self, p, **k: sent.append(p) or real(self, p, **k)
    )
    _names("single", "a")
    methods._base_job(("s", "app+single(a)", unit))
    assert len(calls) == 1 and iban not in sent[0]


def test_no_or_unclear_answer_is_never_a_yes():
    votes, _ = agents.parse("1: y y\n2: y\n3: maybe\n4: y y y\nrow 5: y y", ("fee", "heading"))
    assert votes == {1: {"fee": True, "heading": True}}
    f = _fact("0.40", "Custody fee", p=0.95)
    assert not agents.accept("fee+heading", f)
    f.extra["agents"] = {"fee": True}
    assert not agents.accept("fee+heading", f)


def test_rules_combine_by_and():
    f = _fact("0.40", "Custody fee", status="needs_review", p=0.95)
    f.extra["agents"] = {"fee": True, "heading": True}
    assert agents.accept("fee+heading", f) and agents.accept("trust+fee", f)
    assert not agents.accept("app+fee", f)
    f.review.p_right = None  # not measured is not safe
    assert not agents.accept("trust", f)


def test_config_mistakes_fail_before_any_reading():
    base = {"reader": ["app"], "team": ["single"], "model": ["a"], "accept": ["fee"]}
    with pytest.raises(ValueError, match="accept rule"):
        agents.team_methods([{**base, "accept": ["always"]}], MODELS)
    with pytest.raises(ValueError, match="base reader"):
        agents.team_methods([{**base, "reader": ["router"]}], MODELS)
    with pytest.raises(ValueError, match="one model"):
        agents.team_methods([{**base, "model": [{"fee": "a", "heading": "b", "search": "a"}]}], MODELS)


def test_report_counts_only_pages_every_method_read():
    def row(method, page, free, right):
        zero = {"secs": 1.0, "tokens_in": 0, "tokens_out": 0, "found": 5, "gold": 10, "reported": 10}
        return {"method": method, "page": page, "doc": page, "free": free, "right": right, **zero}

    rows = [row("app", "p1", 10, 5), row("app", "p2", 10, 10), row("team", "p1", 5, 5)]
    line = next(ln for ln in agents.report(rows).splitlines() if ln.startswith("| team |"))
    assert "+50.0 [+50.0, +50.0]" in line and "| 100.0% |" in line
    assert "| app | 50.0% | - | 100.0% | 50.0% |" in agents.report(rows)  # p2 is left out
    assert "No page" in agents.report([rows[1], rows[2]])


def test_agents_are_graded_as_judges_and_silence_stops_a_figure(bench):
    unit, answer_with, _ = bench
    unit.gold.append(
        GoldItem(file="p1", page=1, value="0.40 %", label="Custody fee", bbox=[100, 10, 130, 20])
    )
    answer_with("1: y y\nMISSED\nNONE")  # nothing said on figure 2, which is a balance
    names = _names("single", "a")
    methods._base_job(("s", "app+single(a)", unit))
    rows = agents.answers("s", [unit], names)
    assert "| app+single(a) | fee | 2 | 1/1 (100%) | 0/1 (0%) | 1 |" in agents.answer_report(rows)


def test_trials_repeat_the_same_team_under_its_own_name(bench):
    spec = {"reader": ["app"], "team": ["multi"], "model": ["a"], "accept": ["fee"], "trials": 2}
    assert agents.team_methods([spec], MODELS) == ["app+multi(a) > fee", "app+multi(a) try 2 > fee"]


def test_checker_is_asked_only_about_figures_that_would_pass(bench):
    unit, answer_with, calls = bench
    path = methods._store("s", "app", unit)
    d = json.loads(path.read_text())
    probs = [None, 0.95]  # only the second figure would pass
    for f, p in zip(d["facts"], probs, strict=True):
        f["review"]["p_right"] = p
    path.write_text(json.dumps(d))
    answer_with("1: n")
    base = {"reader": ["app"], "model": ["a"], "only": "trust", "accept": ["trust+fee"]}
    (rule,) = agents.team_methods([{**base, "team": ["checker"]}], MODELS)
    methods._base_job(("s", "app+checker(a) on trust", unit))
    facts = methods._hybrid("s", methods.METHODS[rule], unit)["facts"]
    assert len(calls) == 1
    assert [f.extra.get("agents") for f in facts] == [None, {"fee": False}]
    assert [f.review.status for f in facts] == ["needs_review", "needs_review"]
    with pytest.raises(ValueError, match="checker"):
        agents.team_methods([{**base, "team": ["single"]}], MODELS)
