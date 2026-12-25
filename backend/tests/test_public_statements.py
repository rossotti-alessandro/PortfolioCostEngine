"""Real public statements stay read as well as they were (SC-5.83).

PRs #180 and #265 each broke the Fidelity US sample unnoticed: the scorer existed, nothing ran it. The PDFs
are third-party and not in git: CI downloads all but AJ Bell's (refused), a missing file skips its test
(``python3 data/specimens/tools/fetch.py``). ``max_error_pct`` in gold.json is today's gap to the hand-checked
total: lower it when the reader improves, never raise it to get green.
"""

import importlib.util
import json
from decimal import Decimal
from pathlib import Path

import pytest

SCORE = Path(__file__).resolve().parents[2] / "data" / "specimens" / "statements" / "score.py"
spec = importlib.util.spec_from_file_location("statement_score", SCORE)
score = importlib.util.module_from_spec(spec)
spec.loader.exec_module(score)
GOLD = {k: v for k, v in json.loads(SCORE.with_name("gold.json").read_text()).items() if k.endswith(".pdf")}


@pytest.mark.parametrize("name", GOLD)
def test_statement_is_read_no_worse(name):
    if not (score.SPECIMENS / name).exists():
        pytest.skip(f"{name} not fetched")
    gold = GOLD[name]
    row = score.score_one(name, gold)
    assert row.get("found") == row.get("gold")
    assert row.get("wrong_value", 0) == 0
    assert row["wrong_currency"] == 0
    assert row["aum_app"] != "none"
    error = abs(Decimal(row["aum_app"]) - Decimal(gold["holdings_total"])) / Decimal(gold["holdings_total"])
    assert error * 100 <= Decimal(gold["max_error_pct"])
    assert not row["silent_aum_error"]
