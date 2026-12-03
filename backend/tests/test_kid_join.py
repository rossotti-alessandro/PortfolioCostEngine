"""SC-9.8: a KID for the exact ISIN a client holds proves it is a packaged product, whatever its name.

Found by the realistic benchmark: French funds named like companies ("Comgest Monde C") were read as
equities, so their uploaded KIDs were ignored and the cost was reported complete without them.
"""

from __future__ import annotations

from pce.analysis import analyse
from pce.demo.spec import PROPOSAL_DEFAULTS
from pce.finance.isin import make_synthetic_isin

ISIN = make_synthetic_isin("MONDE00001")


def _facts(with_kid: bool) -> tuple[list[dict], list[dict]]:
    docs = [
        {"id": 1, "filename": "assets.pdf", "doc_type": "portfolio_statement",
         "profile": {"institution": "Synthetic Bank", "jurisdiction": "CH", "as_of": "2026-09-30",
                     "currency": "CHF"}},
        {"id": 2, "filename": "kid.pdf", "doc_type": "kid", "profile": {"institution": "Synthetic AM"}},
    ]  # fmt: skip
    base = {"currency": "CHF", "fee_code": None, "measurement": None, "extra": {}, "status": "extracted"}
    facts = [
        {**base, "id": 1, "document_id": 1, "key": "position:1", "kind": "position", "field": "market_value",
         "label": "Comgest Monde C", "value": "150000.00", "isin": ISIN},
    ]  # fmt: skip
    if with_kid:
        facts.append(
            {
                **base,
                "id": 2,
                "document_id": 2,
                "key": f"product:{ISIN}:ongoing",
                "kind": "product_cost",
                "field": "ongoing_pct",
                "label": "Ongoing charges",
                "value": "1.75",
                "currency": None,
                "isin": ISIN,
                "fee_code": "FUND_ONGOING",
                "measurement": "estimated",
            }
        )
    return docs, facts


def test_kid_for_the_held_isin_is_joined_even_when_the_name_looks_like_a_share() -> None:
    r = analyse({"domicile": "CH"}, *_facts(with_kid=True), PROPOSAL_DEFAULTS)
    atom = next(a for a in r["current"]["atoms"] if a["instrument_id"] == ISIN and a["role"] == "counted")
    assert atom["fee_code"] == "FUND_ONGOING"
    assert atom["amount"] == "2625.00"


def test_share_without_a_kid_still_gets_no_invented_product_cost() -> None:
    r = analyse({"domicile": "CH"}, *_facts(with_kid=False), PROPOSAL_DEFAULTS)
    assert not any(
        a["instrument_id"] == ISIN and a["fee_code"] == "FUND_ONGOING" for a in r["current"]["atoms"]
    )


def _kid_pages(perf_row: list[str]):
    from pce.extraction.layout import Cell, Line, PageInfo

    rows = [
        ["SYNTHETIC KID ISIN FR0011169341"],
        ["Frais de gestion et autres frais", "2,00% par an", "194 €"],
        perf_row,
    ]
    lines = [
        Line(
            1,
            [
                Cell(t, (50.0 + 200 * i, 100.0 + 20 * n, 240.0 + 200 * i, 112.0 + 20 * n))
                for i, t in enumerate(r)
            ],
            "pdfplumber-text",
        )
        for n, r in enumerate(rows)
    ]
    return [PageInfo(1, 595.0, 842.0, "pdfplumber-text", lines)]


def test_performance_fee_share_of_outperformance_is_not_a_rate_on_assets() -> None:
    """Found end to end (SC-9.8): "15% TTC au-delà de l'indice ... 5 €" was counted as 15% of the holding.
    The 15% applies to outperformance only; the KID's own cost-impact column (5 EUR on the 10,000 example)
    is the annual estimate: 0.05%."""
    from pce.extraction.models import DocType, DocumentProfile
    from pce.extraction.parsers import parse_kid

    prof = DocumentProfile(doc_type=DocType.KID, type_score=5)
    pages = _kid_pages(
        ["Commissions liées aux résultats", "15% TTC au-delà de l'indice Euro Stoxx TR.", "5 €"]
    )
    perf = next(f for f in parse_kid(pages, prof) if f.fee_code == "FUND_PERFORMANCE")
    assert perf.value == "0.05"
    assert perf.extra["share_of_outperformance_pct"] == "15"
    plain = _kid_pages(["Commissions liées aux résultats", "0,10% de la valeur", "10 €"])
    assert next(f for f in parse_kid(plain, prof) if f.fee_code == "FUND_PERFORMANCE").value == "0.10"


# SC-9.10: a plain bond has no ongoing charge; only a bond fund (or a KID for its ISIN) has one.
BOND = make_synthetic_isin("BOND000001")


def _bond(name: str, kid: bool = False) -> dict:
    docs, _ = _facts(with_kid=False)
    base = {"currency": "CHF", "fee_code": None, "measurement": None, "extra": {}, "status": "extracted"}
    facts = [
        {**base, "id": 1, "document_id": 1, "key": "position:1", "kind": "position", "field": "market_value",
         "label": name, "value": "100000.00", "isin": BOND},
    ]  # fmt: skip
    if kid:
        facts.append(
            {**base, "id": 2, "document_id": 2, "key": f"product:{BOND}:ongoing", "kind": "product_cost",
             "field": "ongoing_pct", "label": "Ongoing charges", "value": "0.40", "currency": None,
             "isin": BOND, "fee_code": "FUND_ONGOING", "measurement": "estimated"}
        )  # fmt: skip
    r = analyse({"domicile": "CH"}, docs, facts, PROPOSAL_DEFAULTS)
    return {a["fee_code"]: a for a in r["current"]["atoms"] if a["instrument_id"] == BOND}


def test_plain_bond_without_a_kid_has_no_product_cost() -> None:
    assert _bond("Synthetic Confederation 1.5% 2030 Bond") == {}


def test_bond_fund_without_a_kid_still_has_an_unknown_ongoing_charge() -> None:
    atoms = _bond("Synthetic Global Bond Fund I")
    assert atoms and all(a["amount"] is None for a in atoms.values())


def test_bond_with_a_kid_counts_its_ongoing_charge() -> None:
    assert _bond("Synthetic Confederation 1.5% 2030 Bond", kid=True)["FUND_ONGOING"]["amount"] == "400.00"


def _rows_page(rows: list[list[str]]):
    from pce.extraction.layout import Cell, Line, PageInfo

    def box(i: int, n: int) -> tuple[float, float, float, float]:
        return (50.0 + 200 * i, 100.0 + 14 * n, 240.0 + 200 * i, 110.0 + 14 * n)

    lines = [
        Line(1, [Cell(t, box(i, n)) for i, t in enumerate(r)], "pdfplumber-text") for n, r in enumerate(rows)
    ]
    return [PageInfo(1, 595.0, 842.0, "pdfplumber-text", lines)]


def test_kid_transaction_cost_printed_above_its_wrapped_label() -> None:
    """SC-16.8, found by the end-to-end run: PRIIPs KIDs print the rate of the transaction-cost row above
    the label ("0.06% des Werts ... / der Kosten, die anfallen ... / Transaktionskosten 5 CHF"), so 11 of 15
    real KIDs had their transaction costs shown as not determined. Layout as in the public KIDs, SYNTHETIC."""
    from pce.extraction.models import DocType, DocumentProfile
    from pce.extraction.parsers import parse_kid

    prof = DocumentProfile(doc_type=DocType.KID, type_score=5)
    de = _rows_page([
        ["SYNTHETIC KID ISIN FR0011169341"],
        ["Verwaltungsgebühren und"],
        ["0,7 % des Wertes Ihrer Anlage pro Jahr. Hierbei handelt es sich um eine"],
        ["sonstige Verwaltungs- oder", "72 EUR"],
        ["Betriebskosten"],
        ["0,06 % des Wertes Ihrer Anlage pro Jahr. Hierbei handelt es sich um eine"],
        ["Schätzung der Kosten, die anfallen, wenn wir die zugrunde liegenden Anlagen"],
        ["Transaktionskosten", "5 EUR"],
        ["für das Produkt kaufen oder verkaufen."],
    ])  # fmt: skip
    got = {f.fee_code: f.value for f in parse_kid(de, prof)}
    assert got["FUND_ONGOING"] == "0.7"
    assert got["FUND_TRANSACTION"] == "0.06"
    fr = _rows_page([
        ["SYNTHETIC KID ISIN FR0011169341"],
        ["0,46% de la valeur par an. Estimation des coûts encourus lorsque nous achetons"],
        ["Coûts de transac-"],
        ["et vendons les investissements sous-jacents au produit.", "46 EUR"],
    ])  # fmt: skip
    assert {f.fee_code: f.value for f in parse_kid(fr, prof)}["FUND_TRANSACTION"] == "0.46"
    de2 = _rows_page([
        ["SYNTHETIC KID ISIN FR0011169341"],
        ["0.68% des Wertes Ihrer Investition pro Jahr. Dies ist eine Schätzung der Kosten,"],
        ["die beim Kauf und Verkauf der zugrunde liegenden Anlagen für das Produkt"],
        ["Transaktionskosten", "68 USD"],
    ])  # fmt: skip
    assert {f.fee_code: f.value for f in parse_kid(de2, prof)}["FUND_TRANSACTION"] == "0.68"


def test_kid_transaction_rate_is_not_borrowed_from_the_ongoing_row() -> None:
    """Regression guard: with no rate of its own nearby, the transaction row stays unknown."""
    from pce.extraction.models import DocType, DocumentProfile
    from pce.extraction.parsers import parse_kid

    prof = DocumentProfile(doc_type=DocType.KID, type_score=5)
    page = _rows_page([
        ["SYNTHETIC KID ISIN FR0011169341"],
        ["0,7 % des Wertes Ihrer Anlage pro Jahr."],
        ["Verwaltungsgebühren", "72 EUR"],
        ["Transaktionskosten", "5 EUR"],
    ])  # fmt: skip
    assert "FUND_TRANSACTION" not in {f.fee_code for f in parse_kid(page, prof)}


def test_kid_ongoing_charge_in_the_awkward_layouts_of_real_kids() -> None:
    """SC-17.3, found by the KID gold set: 6 public KIDs printed the ongoing charge where the parser did not
    look. Each page reproduces one real layout with SYNTHETIC text."""
    from pce.extraction.models import DocType, DocumentProfile
    from pce.extraction.parsers import parse_kid

    prof = DocumentProfile(doc_type=DocType.KID, type_score=5)
    isin = ["SYNTHETIC KID ISIN FR0011169341"]

    def ongoing(rows: list[list[str]]) -> str | None:
        got = {f.fee_code: f.value for f in parse_kid(_rows_page([isin, *rows]), prof)}
        return got.get("FUND_ONGOING")

    # the rate shares the label's cell; the label shown is the words before the rate
    same_cell = [["Frais de gestion et autres frais 1,78 % de la valeur par an."], ["170,88 EUR"]]
    assert ongoing(same_cell) == "1.78"
    fact = next(f for f in parse_kid(_rows_page([isin, *same_cell]), prof) if f.fee_code == "FUND_ONGOING")
    assert fact.label == "Frais de gestion et autres frais"
    # the label is split into one cell per word, the rate is on the next line
    assert (
        ongoing([["Commissioni", "di", "gestione", "e", "altri"], ["0,30% del valore all'anno.", "30 EUR"]])
        == "0.30"
    )
    # the rate is two lines below the wrapped label, in brackets
    assert ongoing([
        ["Verwaltungsgebühren und", "Schätzung auf Grundlage der Kosten des"],
        ["sonstige Verwaltungs- oder", "letzten Jahres.", "USD 187"],
        ["Betriebskosten", "[1.83%]"],
    ]) == "1.83"  # fmt: skip
    # the rate is printed between the section heading and the label
    assert ongoing([
        ["Ongoing costs taken each year", "If you exit after 1 year"],
        ["0.65% of the value of your investment per year."],
        ["Management fees and other"],
        ["administrative or operating", "65 USD"],
    ]) == "0.65"  # fmt: skip


def test_kid_ongoing_charge_is_not_borrowed_from_a_rate_above_without_the_heading() -> None:
    """Regression guard for SC-17.3: a rate above the label is taken only right under the section heading."""
    from pce.extraction.models import DocType, DocumentProfile
    from pce.extraction.parsers import parse_kid

    prof = DocumentProfile(doc_type=DocType.KID, type_score=5)
    page = _rows_page([
        ["SYNTHETIC KID ISIN FR0011169341"],
        ["Exit costs", "We do not charge an exit fee."],
        ["0,50% of your investment before it is paid out."],
        ["Management fees and other"],
    ])  # fmt: skip
    assert "FUND_ONGOING" not in {f.fee_code for f in parse_kid(page, prof)}


def test_kid_rate_misread_on_a_poor_scan_is_left_unknown() -> None:
    """SC-17.7: a rate above any KID's range, or contradicting its own amount on 10,000, is a misread."""
    from pce.extraction.models import DocType, DocumentProfile
    from pce.extraction.parsers import parse_kid

    prof = DocumentProfile(doc_type=DocType.KID, type_score=5)

    def codes(ongoing: str, transaction: str) -> dict[str, str]:
        page = _rows_page([
            ["SYNTHETIC KID ISIN FR0011169341"],
            ["Management fees and other", ongoing],
            ["Transaction costs", transaction],
        ])  # fmt: skip
        return {f.fee_code: f.value for f in parse_kid(page, prof)}

    # "1.83%" read as "83%"; a 0.20% transaction cost read as "20%"
    assert codes("83 % of the value of your investment per year.", "20% of the value 20 EUR") == {}
    # the row's own amount: 0.03% would cost 3 EUR on 10,000, not 18
    assert "FUND_ONGOING" not in codes(
        "0.03% of the value of your investment per year. 18 EUR", "0.10% 10 EUR"
    )
    # a KID that adds growth or the entry charge to the value (0.40% -> 54 CHF) still counts
    assert codes("0.40% of the value of your investment per year. 54 CHF", "0.10% 10 EUR") == {
        "FUND_ONGOING": "0.40",
        "FUND_TRANSACTION": "0.10",
    }


def test_kid_label_misspelled_by_ocr_is_still_recognised() -> None:
    """SC-17.9: on fax-like scans OCR misspells the row label ("Fraís de gestion", "Transactlon costs"), so
    the cost was missed though its rate was read. On an OCR line the label is matched word by word against
    the KID label words; the label shown stays as read. A digital line is matched as printed."""
    from pce.extraction.models import DocType, DocumentProfile
    from pce.extraction.parsers import parse_kid

    prof = DocumentProfile(doc_type=DocType.KID, type_score=5)

    def codes(confidence: float) -> dict[str, str]:
        page = _rows_page([
            ["SYNTHETIC KID ISIN FR0011169341"],
            ["Fraís de gestion et autres frais", "1,78 % de la valeur 178 EUR"],
            ["Transactlon costs", "0.10% 10 EUR"],
        ])  # fmt: skip
        for ln in page[0].lines:
            ln.confidence = confidence
        return {f.fee_code: (f.value, f.label) for f in parse_kid(page, prof)}

    assert codes(0.9) == {
        "FUND_ONGOING": ("1.78", "Fraís de gestion et autres frais"),
        "FUND_TRANSACTION": ("0.10", "Transactlon costs"),
    }
    assert codes(1.0) == {}


def test_kid_isin_misread_on_a_poor_scan_is_repaired_by_its_check_digit() -> None:
    """SC-17.10: on fax-like scans the fund's ISIN was misread ("IEO0BYX4R502", "1E000HYFO765"), so no valid
    ISIN was found and the KID gave no costs at all. On OCR lines a misread is repaired only when exactly one
    look-alike reading passes the check digit; the analyst is told to check it. Never on a digital line."""
    from pce.extraction.models import DocType, DocumentProfile
    from pce.extraction.parsers import parse_kid, repair_isin

    assert repair_isin("IEO0BYX4R502") == "IE00BYX4R502"
    assert repair_isin("1E000HYFO765") == "IE000HYFO765"
    # Luxembourg codes are all digits: "S" and "O" there are 5 and 0
    assert repair_isin("LUO07S056S5S") == "LU0075056555"
    # two readings pass the check digit and the rules disagree: no answer rather than a wrong fund
    assert repair_isin("IEOOBKSBGS44") is None
    assert repair_isin("INFORMATIONS") is None  # a word, not a code

    def run(confidence: float) -> tuple[set[str], list[str]]:
        page = _rows_page([
            ["SYNTHETIC KID ISIN IEO0BYX4R502"],
            ["Management fees and other", "0.68% of the value 68 EUR"],
        ])  # fmt: skip
        for ln in page[0].lines:
            ln.confidence = confidence
        prof = DocumentProfile(doc_type=DocType.KID, type_score=5)
        return {f.isin for f in parse_kid(page, prof)}, prof.warnings

    isins, warnings = run(0.9)
    assert isins == {"IE00BYX4R502"}
    assert any("unclear copy" in w for w in warnings)
    assert run(1.0)[0] == set()


def test_kid_cost_printed_as_a_range_is_left_unknown() -> None:
    """SC-17.12: a multi-option insurance KID prints each cost as a range across its investment options
    ("da 1,3% a 3,3%"); the first number is not the product's rate, so the rate is unknown, with a warning."""
    from pce.extraction.models import DocType, DocumentProfile
    from pce.extraction.parsers import parse_kid

    def run(ongoing: str) -> tuple[dict[str, str], list[str]]:
        page = _rows_page([
            ["SYNTHETIC KID ISIN FR0011169341"],
            ["Commissioni di gestione", ongoing],
            ["Costi di uscita", "L'impatto dei costi", "da 0,0% a 0,1%"],
        ])  # fmt: skip
        prof = DocumentProfile(doc_type=DocType.KID, type_score=5)
        return {f.fee_code: f.value for f in parse_kid(page, prof)}, prof.warnings

    codes, warnings = run("da 1,3% a 3,3% del valore dell'investimento all'anno")
    assert codes == {}
    assert any("range" in w for w in warnings)
    assert run("1,30% del valore dell'investimento all'anno")[0] == {"FUND_ONGOING": "1.30"}
