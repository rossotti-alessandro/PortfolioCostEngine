"""The gold gallery says for each label whether the app read it, and lists what it read on top (SC-17.38)."""

from __future__ import annotations

from pce.evaluation import gallery
from pce.evaluation.metrics import GoldItem


def _fact(label: str, value: str) -> dict:
    return {
        "key": label,
        "kind": "fee_mention",
        "field": "fee_pct",
        "label": label,
        "value": value,
        "unit": "percent",
        "status": "contractual",
        "evidence": {"page": 1, "snippet": f"{label} {value} %"},
        "confidence": 0.9,
        "method": "test",
        "extra": {"printed": f"{value} %"},
    }


def test_fee_items_mark_read_missed_and_extra():
    gold = [
        GoldItem(file="p", page=1, label="Custody fee", value="0.30 %"),
        GoldItem(file="p", page=1, label="Advisory fee", value="0.80 %"),
    ]
    items = gallery.fee_items(
        gold, [_fact("Custody fee", "0.30"), _fact("Performance 2025", "7.10")], (600, 800)
    )
    assert [(i["l"], i["s"]) for i in items] == [
        ("Custody fee", "check"),
        ("Advisory fee", "missed"),
        ("Performance 2025", "extra"),
    ]


def test_boxes_are_percent_of_the_page():
    assert gallery._box([60, 80, 120, 160], (600, 800)) == [10.0, 10.0, 10.0, 10.0]
    assert gallery._box(None, (600, 800)) is None
