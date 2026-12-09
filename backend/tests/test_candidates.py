"""SC-7.30: confident uncounted fee amounts become a separate range, never part of the total. SYNTHETIC."""

from pce.candidates import candidate_range

DOCS = {1: {"doc_type": "cash_statement", "institution": "Banca Test SA"}, 2: {"doc_type": "kid"}}


def mention(value: str, code: str = "CUSTODY_FEE", **kw) -> dict:
    m = {
        "id": int(value.replace(".", "")),
        "document_id": 1,
        "field": "amount",
        "label": "Custody fee",
        "value": value,
        "currency": "CHF",
        "fee_code": code,
        "status": "extracted",
        "extra": {"fee_context": "label", "separator_ambiguous": False},
        "evidence": {"confidence": 1.0},
    }
    return m | kw


def test_low_is_largest_amount_high_adds_distinct_amounts():
    r = candidate_range([mention("300.00"), mention("300.00"), mention("250.00")], DOCS, set(), "CHF")
    assert r is not None
    assert (r["low"], r["high"], r["currency"]) == ("300.00", "550.00", "CHF")
    assert [i["amount"] for i in r["items"]] == ["250.00", "300.00"]
    assert r["items"][0]["institution"] == "Banca Test"


def test_nothing_confident_gives_no_range():
    weak = [
        mention("1.00", field="rate_pct"),
        mention("2.00", status="accepted"),
        mention("3.00", status="rejected"),
        mention("4.00", code="BROKERAGE"),  # per trade, not annual
        mention("5.00", code="FEE_REBATE"),  # a credit
        mention("6.00", document_id=2),  # product document, not a charge on this client
        mention("7.00", currency="EUR"),
        mention("8.00", currency=None),
        mention("9.00", extra={"fee_context": "heading"}),
        mention("10.00", extra={"fee_context": "label", "separator_ambiguous": True}),
        mention("11.00", evidence={"confidence": 0.7}),
        mention("12.00", label="Fees › Total custody fees"),
        mention("13.00") | {"value": None},
    ]
    assert candidate_range(weak, DOCS, set(), "CHF") is None


def test_fee_already_in_the_total_is_not_repeated():
    counted = {("Banca Test", "CUSTODY_FEE")}
    assert candidate_range([mention("300.00")], DOCS, counted, "CHF") is None
    # an all-in fee replaces custody: a custody amount beside it is not an extra cost
    assert candidate_range([mention("300.00")], DOCS, {("Banca Test", "ALL_IN_FEE")}, "CHF") is None
    other = candidate_range([mention("300.00", code="REPORTING_FEE")], DOCS, counted, "CHF")
    assert other is not None and other["high"] == "300.00"
