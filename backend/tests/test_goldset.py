"""SC-17.18: the gold registry covers every document family, stays held out, and its SYNTHETIC
ex-post reports and trade advices are internally consistent."""

from __future__ import annotations

import json
import re
from decimal import Decimal
from pathlib import Path

import pdfplumber

from pce.evaluation import goldset
from pce.evaluation.factory.corpus import Unit
from pce.evaluation.realistic import documents

ROOT = Path(__file__).resolve().parents[2]


def test_every_family_has_digital_gold() -> None:
    cov = goldset.coverage()
    assert {f for f in goldset.FAMILIES if cov[f]["digital"] == 0} == set()


def test_gold_pages_are_held_out_from_the_tuning_pages_and_match_their_labels() -> None:
    tuned = {p["file"] for p in json.loads((ROOT / "data/specimens/ocrbench/pages.json").read_text())}
    pages = json.loads((ROOT / "data/gold/pages.json").read_text())
    assert {p["file"] for p in pages} & tuned == set()
    labelled = set(re.findall(r"^## (\S+)", (ROOT / "data/gold/fees.txt").read_text(), re.M))
    built = set(json.loads((ROOT / "data/gold/fees.json").read_text())["pages"])
    assert labelled == built == {p["id"] for p in pages}


def test_load_returns_expected_values_or_none() -> None:
    assert goldset.load("no-such-file.pdf") is None
    tariff = goldset.load("tariff-vontobel-eam-custody-it.pdf")
    assert tariff is not None and tariff.layer == "gold_pages" and tariff.family == "tariff_ch"
    assert any(f.value == "0,300 %" for f in tariff.fees)
    kid = goldset.load("kid-21shares-ch0454664001-en.pdf")
    assert kid is not None  # in ocrbench and KID gold: both layers merged
    assert {f.isin for f in kid.fees if f.fee_code} == {"CH0454664001"}
    assert any(f.fee_code is None for f in kid.fees)
    report = goldset.load("synthetic-ex-post-report-01-ch_ticino_it.pdf")
    assert report is not None and report.synthetic and report.currency == "CHF"
    assert "MGMT_DISCRETIONARY" in {f.fee_code for f in report.fees}


def test_spot_check_sample_is_seeded_and_ten_percent() -> None:
    a, b = goldset.sample(), goldset.sample()
    assert a == b
    total = sum(
        len(p["items"]) for p in json.loads((ROOT / "data/gold/fees.json").read_text())["pages"].values()
    )
    assert abs(len(a) - round((total + 4) * 0.10)) <= 1


def test_gold_page_units_are_always_held_out() -> None:
    unit = Unit("g-x-p1", "dev-side.pdf", "tariff_ch", "de", "digital", Path("x.pdf"), heldout=True)
    assert unit.split == "heldout"


def _amounts(gold: documents.DocGold) -> dict[str, Decimal]:
    return {f["fee_code"]: Decimal(f["value"]) for f in gold.fees if f["unit"] == "amount"}


def test_synthetic_expost_and_trade_advice_reconcile_and_say_synthetic(tmp_path: Path) -> None:
    golds = documents.build(tmp_path)
    assert {g.family for g in golds} == {"ex_post_report", "trade_advice"}
    for g in golds:
        amounts = _amounts(g)
        if g.family == "ex_post_report":
            parts = sum(v for k, v in amounts.items() if k.isupper() and k != "RETRO_RECEIVED")
            assert parts == Decimal(g.total), g.file
        else:
            assert Decimal(g.total) > sum(amounts.values()) > 0, g.file
        with pdfplumber.open(tmp_path / g.file) as pdf:
            text = pdf.pages[0].extract_text()
        assert "SYNTHETIC" in text
        assert "(Synthetic)" in text
