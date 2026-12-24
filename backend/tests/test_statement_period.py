"""SC-5.62: a statement that prints its fees for nine months is not shown as a year of fees. SYNTHETIC."""

from __future__ import annotations

from decimal import Decimal
from pathlib import Path

import pytest

from pce.analysis import analyse
from pce.demo.offline import load_folder
from pce.demo.spec import PROPOSAL_DEFAULTS
from pce.evaluation.realistic.generate import LAYOUTS, render


@pytest.mark.parametrize("layout", LAYOUTS, ids=lambda x: x.key)
def test_nine_months_of_statement_fees_become_a_year(tmp_path: Path, layout) -> None:
    gold = render(tmp_path / "statement.pdf", layout, 7)
    documents, facts = load_folder(tmp_path)
    prof = documents[0]["profile"]
    r = analyse({"domicile": "CH"}, documents, facts, PROPOSAL_DEFAULTS)
    [check] = [c for c in r["checks"] if c["key"].startswith("period:")]
    assert check["status"] == "warn"
    if layout.key == "broker_en_usd":  # prints no fee period: say so, never assume a year
        assert prof["period_start"] is None
        assert "not stated" in check["title"]
        return
    assert (prof["period_start"], prof["period_end"]) == ("2026-01-01", "2026-09-30")
    if layout.key == "it_bank_eur":  # no EUR/CHF rate on the page: unknown, not zero
        return
    printed = [Decimal(f["value"]) for f in gold.fees]
    year = sum(((v * 365 / 273).quantize(Decimal("0.01")) for v in printed), Decimal(0))
    # lines of one fee code are summed before rounding, so allow a cent a line
    assert abs(Decimal(r["current"]["billed_known"]) - year) <= Decimal("0.01") * len(printed)
