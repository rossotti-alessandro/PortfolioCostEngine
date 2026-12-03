"""SC-7.8: costs the holdings imply are listed even when no document quantifies them.

Before, each bank was expected to show only a service fee, custody and brokerage. A fund whose KID gave
no transaction costs, or a USD holding paying an FX margin, left no trace, so the cost picture could read
complete. Product gaps now become unknown atoms; implicit costs go to a separate list that never enters
the totals (Ale, 2026-11-25).
"""

from __future__ import annotations

from decimal import Decimal

from pce.analysis import analyse
from pce.demo.spec import PROPOSAL_DEFAULTS
from pce.finance.checklist import hidden_costs
from pce.finance.isin import make_synthetic_isin

ISIN = make_synthetic_isin("CHECK00001")
BASE = {"currency": "CHF", "fee_code": None, "measurement": None, "extra": {}, "status": "extracted"}


def _fund(kid_rows: dict[str, str], ccy: str = "CHF") -> tuple[list[dict], list[dict]]:
    docs = [
        {"id": 1, "filename": "assets.pdf", "doc_type": "portfolio_statement",
         "profile": {"institution": "Synthetic Bank", "jurisdiction": "CH", "as_of": "2026-09-30",
                     "currency": "CHF"}},
        {"id": 2, "filename": "kid.pdf", "doc_type": "kid", "profile": {"institution": "Synthetic AM"}},
    ]  # fmt: skip
    facts = [
        {**BASE, "id": 1, "document_id": 1, "key": "position:1", "kind": "position", "field": "market_value",
         "label": "Synthetic Equity Fund", "value": "100000.00", "currency": ccy, "isin": ISIN},
        {**BASE, "id": 2, "document_id": 1, "key": "fx:USD", "kind": "fx", "field": "fx_rate",
         "label": "USD/CHF", "value": "0.90", "currency": None},
    ]  # fmt: skip
    for i, (code, pct) in enumerate(kid_rows.items()):
        facts.append(
            {**BASE, "id": 10 + i, "document_id": 2, "key": f"product:{ISIN}:{code}", "kind": "product_cost",
             "field": "pct", "label": code, "value": pct, "currency": None, "isin": ISIN, "fee_code": code,
             "measurement": "estimated"}
        )  # fmt: skip
    return docs, facts


def _atoms(r: dict, code: str) -> list[dict]:
    return [a for a in r["current"]["atoms"] if a["instrument_id"] == ISIN and a["fee_code"] == code]


def test_kid_without_transaction_costs_leaves_them_unknown_not_zero() -> None:
    r = analyse({"domicile": "CH"}, *_fund({"FUND_ONGOING": "0.80"}), PROPOSAL_DEFAULTS)
    [tx] = _atoms(r, "FUND_TRANSACTION")
    assert tx["measurement"] == "unknown" and tx["amount"] is None
    assert r["current"]["is_complete"] is False
    assert r["current"]["total_known"] == "800.00"  # the unknown adds nothing to the total


def test_kid_with_transaction_costs_counts_them_once() -> None:
    r = analyse(
        {"domicile": "CH"}, *_fund({"FUND_ONGOING": "0.80", "FUND_TRANSACTION": "0.10"}), PROPOSAL_DEFAULTS
    )
    [tx] = _atoms(r, "FUND_TRANSACTION")
    assert tx["measurement"] == "estimated" and tx["amount"] == "100.00"


def test_foreign_holding_lists_an_fx_margin_outside_the_totals() -> None:
    chf = analyse({"domicile": "CH"}, *_fund({"FUND_ONGOING": "0.80"}), PROPOSAL_DEFAULTS)
    usd = analyse({"domicile": "CH"}, *_fund({"FUND_ONGOING": "0.80"}, "USD"), PROPOSAL_DEFAULTS)
    assert not any(h["fee_code"] == "FX_MARGIN" for h in chf["hidden_costs"])
    [fx] = [h for h in usd["hidden_costs"] if h["fee_code"] == "FX_MARGIN"]
    assert fx["status"] == "not_estimated" and fx["basis"] == "90000.00"
    assert not any(a["fee_code"] == "FX_MARGIN" for a in usd["current"]["atoms"])
    assert any(c["key"] == "hidden_costs" for c in usd["checks"])


def test_an_evidenced_cost_is_not_listed_again_as_hidden() -> None:
    h = [{"institution": "B", "asset_class": "EQUITY", "currency": "CHF", "value": Decimal("1000")}]
    codes = {x.fee_code for x in hidden_costs(h, "CHF", {("B", "STAMP_DUTY_CH")})}
    assert codes == {"BID_ASK_SPREAD"}
    [cash] = hidden_costs([{**h[0], "asset_class": "CASH"}], "CHF", set())
    assert cash.fee_code == "CASH_DRAG" and cash.status == "not_estimated"  # SC-7.14: listed, not invented


# ---------------------------------------------------------------- SC-7.27: missing cost types
FOREIGN = "US0378331005"  # a valid foreign ISIN; values below are SYNTHETIC


def _h(ac: str, isin: str | None = None, value: str = "100000") -> dict:
    return {"institution": "B", "asset_class": ac, "currency": "CHF", "value": Decimal(value), "isin": isin}


def _trade(isin: str, side: str = "buy", gross: str = "100000") -> dict:
    return {"institution": "B", "booking_date": "2026-03-02", "side": side, "isin": isin, "currency": "CHF",
            "gross": gross, "jurisdiction": "LU"}  # fmt: skip


def _row(rows: list, code: str):
    [r] = [x for x in rows if x.fee_code == code]
    return r


def test_spread_is_a_sourced_range_per_asset_class_and_zero_at_nav() -> None:
    eq, fund, etf = (
        make_synthetic_isin("SPREADEQ01"),
        make_synthetic_isin("SPREADFD01"),
        make_synthetic_isin("SPREADETF1"),
    )
    holdings = [_h("EQUITY", eq), _h("FUND", fund), _h("ETF", etf)]
    trades = [_trade(eq), _trade(fund), _trade(etf, "sell", "-50000")]
    r = _row(
        hidden_costs(holdings, "CHF", set(), trades=trades, trade_years={"B": Decimal(1)}), "BID_ASK_SPREAD"
    )
    # equity 100,000 × 0.03..0.08 %, fund 0, ETF 50,000 × 0.015..0.465 %
    assert (r.status, r.low, r.high) == ("range", Decimal("37.50"), Decimal("312.50"))
    assert "ESMA TRV" in r.method and "Borsa Italiana" in r.method and "3 trades" in r.method


def test_spread_of_an_unknown_asset_class_is_not_invented() -> None:
    eq = make_synthetic_isin("SPREADEQ02")
    rows = hidden_costs([_h("EQUITY", eq)], "CHF", set(), trades=[_trade(eq), _trade(FOREIGN)])
    r = _row(rows, "BID_ASK_SPREAD")
    assert (r.low, r.high) == (Decimal("30.00"), Decimal("80.00"))  # the unknown trade adds nothing
    assert "1 trades of an unknown asset class" in r.note and "lower bound" in r.method
    [only] = [
        x
        for x in hidden_costs([_h("OTHER")], "CHF", set(), trades=[_trade(FOREIGN)])
        if x.fee_code == "BID_ASK_SPREAD"
    ]
    assert only.status == "not_estimated" and only.low is None


def test_structured_product_without_kid_gets_a_market_range_with_kid_none() -> None:
    sp = "CH1234567894"
    [row] = [
        x
        for x in hidden_costs([_h("STRUCTURED", sp)], "CHF", set(), unpriced={sp})
        if x.key.endswith("SP_COSTS")
    ]
    assert (row.status, row.low, row.high) == ("range", Decimal("200.00"), Decimal("1600.00"))
    assert "ESMA" in row.method
    assert not [
        x
        for x in hidden_costs([_h("STRUCTURED", sp)], "CHF", set(), unpriced=set())
        if x.key.endswith("SP_COSTS")
    ]


def test_withholding_tax_is_listed_for_foreign_holdings_never_estimated() -> None:
    rows = hidden_costs([_h("EQUITY", FOREIGN), _h("EQUITY", "CH0012032048")], "CHF", set())
    w = _row(rows, "WHT_UNRECLAIMED")
    assert (w.status, w.low, w.basis) == ("not_estimated", None, Decimal("100000"))
    assert not [
        x
        for x in hidden_costs([_h("EQUITY", "CH0012032048")], "CHF", set())
        if x.fee_code == "WHT_UNRECLAIMED"
    ]


def test_retrocession_check_when_the_bank_holding_funds_discloses_none() -> None:
    docs, facts = _fund({"FUND_ONGOING": "0.80"})
    r = analyse({"domicile": "CH"}, docs, facts, PROPOSAL_DEFAULTS)
    assert any(c["key"] == "retro_unknown:Synthetic Bank" for c in r["checks"])
    docs.append(
        {
            "id": 3,
            "filename": "costs.pdf",
            "doc_type": "cost_report",
            "profile": {"institution": "Synthetic Bank", "jurisdiction": "CH"},
        }
    )
    facts.append({**BASE, "id": 30, "document_id": 3, "key": "reported:retrocessions", "kind": "reported",
                  "field": "retrocessions_received", "label": "Retrocessions", "value": "120.00",
                  "fee_code": "RETRO_RECEIVED", "measurement": "observed"})  # fmt: skip
    r2 = analyse({"domicile": "CH"}, docs, facts, PROPOSAL_DEFAULTS)
    assert not any(c["key"].startswith("retro_unknown") for c in r2["checks"])
    assert r2["current"]["total_known"] == r["current"]["total_known"]  # retrocessions are never added
