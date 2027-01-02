"""Second synthetic prospect (P-2077: Italian bank in EUR, US broker in USD) and real public documents.

P-2077 checks FX conversion at the rates printed on the client's own documents and the honest case where
the proposal is not cheaper. The public PDFs are third-party copyright, so they are not in git: run
``python -m pce.demo.public_corpus`` to fetch them; each test skips when its file is absent.
"""

from decimal import Decimal as Dec
from pathlib import Path

import pytest

from pce.demo import public_corpus
from pce.demo.archetypes import generate
from pce.demo.offline import load_folder, run
from pce.extraction.parsers import extract


@pytest.fixture(scope="module")
def p2077(tmp_path_factory) -> Path:
    out = tmp_path_factory.mktemp("p2077")
    generate(out)
    return out


def test_p2077_documents_classified(p2077):
    docs, _ = load_folder(p2077)
    assert "unknown" not in {d["doc_type"] for d in docs}


def test_p2077_converts_at_printed_rates_and_reports_no_saving(p2077):
    a = run(p2077)
    assert Dec(a["aum"]["total"]) == Dec("1821750.00")  # 1,050,000 EUR x 0.9350 + 1,050,000 USD x 0.8000
    cur = a["scenarios"]["current_comparable"]
    assert Dec(cur["total_known"]) == Dec("25264.35")
    assert cur["is_complete"] is False  # broker custody and the iShares KID are missing, not zero
    cmp = a["scenarios"]["same_holdings"]["comparison"]
    assert Dec(cmp["annual_saving"]) == Dec("-2588.07")  # proposal costs more on known costs
    assert all(c["status"] == "pass" for c in a["checks"] if c["key"].startswith("reconcile:"))
    assert any("printed rate" in c["title"] for c in a["checks"])


def _public(name: str) -> tuple[dict, dict]:
    entry = next(e for e in public_corpus.entries() if e["file"] == name)
    path = public_corpus.TARGET / name
    if not path.exists():
        pytest.skip(f"{name} not fetched (python -m pce.demo.public_corpus)")
    res, _ = extract(name, path.read_bytes())
    return res.model_dump(mode="json"), public_corpus.expected(entry)


@pytest.mark.parametrize("name", [e["file"] for e in public_corpus.entries()])
def test_public_document_matches_manifest(name):
    res, exp = _public(name)
    assert res["profile"]["doc_type"] == exp.pop("doc_type")
    facts = {f["key"]: f for f in res["facts"]}
    for key, want in exp.items():
        if key.startswith("meta:issuing_entity.jurisdiction"):
            assert facts["meta:issuing_entity"]["extra"]["jurisdiction"] == want
            continue
        got = facts[key]
        assert Dec(str(got["value"])) == Dec(want.split()[0]), key
        assert got["evidence"]["page"] >= 1 and got["evidence"]["bbox"], key  # every value has a source box


def _pdf(tmp_path: Path, name: str, title: str, rows: list[tuple[str, str]]) -> tuple[dict, list]:
    from pce.demo.generate import Doc

    d = Doc(tmp_path / name, title)
    d.header("Synthetic Fund Management Ltd", "Dublin, Ireland", title, "ISIN IE00B4L5Y983")
    for label, value in rows:
        d.row([(50, label, "l"), (400, value, "l")])
    d.save()
    res, _ = extract(name, (tmp_path / name).read_bytes())
    return res.model_dump(mode="json"), res.facts


def test_kid_with_wrapped_cost_label_and_curly_apostrophe(tmp_path):
    # Real KIDs wrap "Frais de gestion et autres frais administratifs..." over two lines (corpus finding).
    res, facts = _pdf(
        tmp_path,
        "kid_fr.pdf",
        "Document d’informations clés",
        [("Frais de gestion et", "0,20 % de la valeur de votre investissement par an"), ("autres frais", "")],
    )
    assert res["profile"]["doc_type"] == "kid"
    assert {f.key: f.value for f in facts}.get("kid:FUND_ONGOING") == "0.20"


def test_fund_factsheet_is_not_a_statement_or_kid(tmp_path):
    res, _ = _pdf(
        tmp_path,
        "factsheet.pdf",
        "Monthly factsheet · Key information document available",
        [("Positions", "Market value"), ("Ongoing charges", "0.20%")],
    )
    assert res["profile"]["doc_type"] == "unknown"


def test_fund_yearly_report_is_not_the_clients_statement(tmp_path):
    """SYNTHETIC: what a fund holds is never what the client holds, whatever its tables look like."""
    rows = [
        ("Sondervermögen", "Verwahrstelle"),
        ("Positions", "Market value"),
        ("Synthetic One AG CH0012005267", "10 100.00 1,000.00"),
    ]
    res, facts = _pdf(tmp_path, "fund_report.pdf", "Jahresbericht zum 31.12.2025", rows)
    assert res["profile"]["doc_type"] == "unknown"
    assert any("fund report" in w for w in res["profile"]["warnings"])
    assert not [f for f in facts if f.kind == "position"]


def test_yearly_report_to_a_client_stays_a_statement(tmp_path):
    """SYNTHETIC: a bank names its client statement a yearly report too; it prints no fund accounts."""
    rows = [("Portfolio statement", ""), ("Positions", "Market value")]
    res, _ = _pdf(tmp_path, "client_report.pdf", "Annual report to our client", rows)
    assert res["profile"]["doc_type"] == "portfolio_statement"


def test_kid_value_on_the_line_below_its_label(tmp_path):
    from pce.demo.generate import Doc

    d = Doc(tmp_path / "kid_it.pdf", "Documento contenente le informazioni chiave")
    d.header(
        "Synthetic SGR S.p.A.", "Milano", "Documento contenente le informazioni chiave", "ISIN IE00B4L5Y983"
    )
    d.row([(50, "Commissioni di gestione e", "l")])
    d.row([(50, "altri costi amministrativi", "l"), (400, "1,20 % del valore", "l")])
    d.row([(50, "Totale", "l"), (400, "250,000", "l")])  # an ambiguous amount must not fail the document
    d.save()
    res, _ = extract("kid_it.pdf", (tmp_path / "kid_it.pdf").read_bytes())
    assert {f.key: f.value for f in res.facts}.get("kid:FUND_ONGOING") == "1.20"


def test_statement_without_isins_reconciles_holdings_to_account_totals(tmp_path):
    # UK platform statements (corpus: Fidelity QPR) list "Quantity | Price | Value" in GBP, no ISIN column,
    # wrap long fund names, put cash on the next line, and end with an allocation table of weights.
    from pce.demo.generate import Doc

    d = Doc(tmp_path / "uk.pdf", "Portfolio report")
    d.header("Synthetic Platform Ltd", "London", "SYNTHETIC Portfolio report", "Valuation of each investment")
    d.row([(50, "Investment", "l"), (300, "Quantity", "r"), (400, "Price", "r"), (500, "Value", "r")])
    d.row(
        [
            (50, "Alpha Global Equity W Acc", "l"),
            (300, "1,000.00", "r"),
            (400, "£2.50", "r"),
            (500, "£2,500.00", "r"),
        ]
    )
    d.row([(50, "Beta Very Long Fund Name Accumulation", "l")])
    d.row([(300, "200.00", "r"), (400, "£10.00", "r"), (500, "£2,000.00", "r")])
    d.row([(50, "Money held as cash", "l"), (500, "£500.00", "r")])
    d.row([(50, "Total account value", "l"), (500, "£5,000.00", "r")])
    d.row([(50, "Name", "l"), (300, "Charge", "r"), (400, "Rating", "r"), (500, "Weight", "r")])
    d.row([(50, "4 Gamma Income I Acc", "l"), (300, "0.80", "r"), (400, "5.93", "r"), (500, "4.75", "r")])
    d.save()
    res, _ = extract("uk.pdf", (tmp_path / "uk.pdf").read_bytes())
    pos = {f.label: (f.value, f.currency) for f in res.facts if f.kind == "position"}
    assert res.profile.doc_type == "portfolio_statement"
    assert sum(Dec(v) for v, _ in pos.values()) == Dec("5000.00")  # the weight row is not a holding
    assert pos["Beta Very Long Fund Name Accumulation"] == ("2000.00", "GBP")
    assert all(f.evidence.bbox for f in res.facts if f.kind == "position")


def test_holdings_table_with_cost_columns_and_symbol_in_header(tmp_path):
    # AJ Bell-style layout (corpus): "Price (£) | Value (£) | Cost (£) | Change (%)", a wide total row,
    # then a capital-gains disposal table with an ISIN that is not a holding.
    from pce.demo.generate import Doc

    d = Doc(tmp_path / "uk2.pdf", "Client valuation")
    d.header("Synthetic Platform Ltd", "London", "SYNTHETIC client report", "Valuation breakdown")
    cols = [(50, "l"), (250, "r"), (310, "r"), (370, "r"), (430, "r"), (490, "r")]

    def row(*cells: str) -> None:
        d.row([(x, t, a) for (x, a), t in zip(cols, cells, strict=False)])

    row("Holding name", "Quantity", "Price (£)", "Value (£)", "Cost (£)", "Change (%)")
    row("ALPHA EQUITY I ACC", "1,000.00000", "2.50000", "2,500.00", "2,000.00", "25.00")
    row("BETA BOND FUND INC", "400.00000", "5.00000", "2,000.00", "2,100.00", "-4.76")
    row("Total", "4,500.00", "4,100.00", "9.76")
    row("Date", "ISIN", "Holding name", "Quantity", "Proceeds (£)", "Profit/loss (£)")
    row("16/04/2019", "IE00B3NS4D25", "Sold Fund", "100.00", "£1,000.00", "£200.00")
    d.save()
    res, _ = extract("uk2.pdf", (tmp_path / "uk2.pdf").read_bytes())
    pos = {f.label: (f.value, f.currency) for f in res.facts if f.kind == "position"}
    assert res.profile.doc_type == "portfolio_statement"
    assert pos == {"ALPHA EQUITY I ACC": ("2500.00", "GBP"), "BETA BOND FUND INC": ("2000.00", "GBP")}
    assert {f.key: f.value for f in res.facts}["total:assets"] == "4500.00"


def test_possible_misses_flag_unread_cost_lines_only():
    from pce.extraction.layout import Cell, Line, PageInfo
    from pce.extraction.models import Evidence, Fact
    from pce.extraction.parsers import _possible_misses

    def line(y: float, *cells: str) -> Line:
        return Line(
            page=1,
            cells=[Cell(c, (50.0 + 200 * i, y, 150.0 + 200 * i, y + 10)) for i, c in enumerate(cells)],
            engine="t",
        )

    page = PageInfo(
        1,
        595,
        842,
        "t",
        [
            line(100, "Custody fee", "0.15%"),  # read below: covered
            line(130, "Brokerage commission", "CHF 1,250.00"),  # not read: a possible miss
            line(160, "Custody account maintenance", "06"),  # table of contents page number: ignored
        ],
    )
    read = Fact(
        key="fee:CUSTODY_FEE",
        kind="fee_rule",
        field="rate",
        label="Custody fee",
        value="0.15",
        evidence=Evidence(page=1, bbox=[250, 100, 350, 110]),
    )
    misses = _possible_misses([page], [read])
    assert [m["text"] for m in misses] == ["Brokerage commission CHF 1,250.00"]


def test_rows_without_a_symbol_keep_the_tables_currency(tmp_path):
    # US statements (corpus: Fidelity investment report) print "$" on the first row of a table only. The
    # rows below are in the same currency; the old code labelled them with the CHF fallback.
    from pce.demo.generate import Doc

    d = Doc(tmp_path / "us.pdf", "Investment report")
    d.header("Synthetic Brokerage LLC", "Boston, MA 02110", "SYNTHETIC investment report", "Holdings")
    cols = [(50, "l"), (300, "r"), (380, "r"), (460, "r")]

    def row(*cells: str) -> None:
        d.row([(x, t, a) for (x, a), t in zip(cols, cells, strict=False)])

    row("Description", "Quantity", "Price Per Unit", "Ending Market Value")
    row("ALPHA INC (ALP)", "25.00", "$525.31", "$13,132.75")
    row("BETA CORP (BET)", "100.00", "42.97", "4,297.00")
    d.save()
    res, _ = extract("us.pdf", (tmp_path / "us.pdf").read_bytes())
    pos = {f.label: (f.value, f.currency) for f in res.facts if f.kind == "position"}
    assert pos == {"ALPHA INC (ALP)": ("13132.75", "USD"), "BETA CORP (BET)": ("4297.00", "USD")}


def test_overview_total_larger_than_holdings_raises_an_alarm(tmp_path):
    # AJ Bell demo report (corpus, SC-9.6): the overview prints the account total including cash and
    # off-panel policies; the holdings tables add up to their own smaller totals, so the old reconciliation
    # passed while AUM was 20% short. The larger printed total must raise an alarm.
    from pce.demo.generate import Doc
    from pce.demo.offline import run

    folder = tmp_path / "pack"
    folder.mkdir()
    d = Doc(folder / "uk3.pdf", "Client valuation")
    d.header("Synthetic Platform Ltd", "London", "SYNTHETIC client valuation", "Valuation overview")
    cols = [(50, "l"), (250, "r"), (310, "r"), (370, "r"), (430, "r"), (490, "r")]

    def row(*cells: str) -> None:
        d.row([(x, t, a) for (x, a), t in zip(cols, cells, strict=False)])

    row("Pension cash", "£2,000.00")
    row("Total", "£10,000.00")
    row("Holding name", "Quantity", "Price (£)", "Value (£)", "Cost (£)", "Change (%)")
    row("ALPHA EQUITY I ACC", "1,000.00000", "5.00000", "5,000.00", "4,000.00", "25.00")
    row("BETA BOND FUND INC", "600.00000", "5.00000", "3,000.00", "3,100.00", "-3.23")
    row("Total", "8,000.00", "7,100.00", "12.68")
    d.save()
    a = run(folder)
    checks = {c["key"]: c for c in a["checks"]}
    assert checks["printed_total:1"]["status"] == "fail"
    assert "10,000.00" in checks["printed_total:1"]["detail"]


def test_holdings_rows_us_statements_print(tmp_path):
    # Fidelity US sample (SC-9.6 found 17 of 34 holdings): a footnote letter after the price, a short
    # position with a negative value, bonds priced per 100 of face value, and quantities with three
    # decimals ("500.000"), which are ambiguous on their own but settled by quantity x price = value.
    from pce.demo.generate import Doc

    d = Doc(tmp_path / "us2.pdf", "Investment report")
    d.header("Synthetic Brokerage LLC", "Boston", "SYNTHETIC investment report", "Holdings")
    cols = [(50, "l"), (230, "r"), (300, "r"), (370, "r"), (440, "r"), (510, "r")]

    def row(*cells: str) -> None:
        d.row([(x, t, a) for (x, a), t in zip(cols, cells, strict=False)])

    row("Description", "Quantity", "Price Per Unit", "Ending Market Value", "Cost Basis")
    row("ALPHA INC (ALP)", "25.00", "$525.31", "$13,132.75", "$9,350.12")
    row("BETA COM (BET)", "30.00", "203.15A", "6,094.50", "4,149.75")
    row("GAMMA GROUP LTD (GAM)", "-100.00", "137.10", "-13,710.00", "-14,510.99")
    row("DELTA REIT INC (DLT)", "500.000", "10.57", "5,285.00", "unknown")
    row("EPSILON CORP NT 6% 12/15/13", "5,000.00", "$101.250", "$5,062.50", "$10,000.00")
    d.save()
    res, _ = extract("us2.pdf", (tmp_path / "us2.pdf").read_bytes())
    pos = {f.label: f.value for f in res.facts if f.kind == "position"}
    assert pos == {
        "ALPHA INC (ALP)": "13132.75",
        "BETA COM (BET)": "6094.50",
        "GAMMA GROUP LTD (GAM)": "-13710.00",
        "DELTA REIT INC (DLT)": "5285.00",
        "EPSILON CORP NT 6% 12/15/13": "5062.50",
    }


def test_section_subtotals_are_not_the_account_total(tmp_path):
    # Fidelity US sample: "Total Mutual Funds (12% of account holdings)" closes a section, "Total Holdings"
    # closes the account. Adding section subtotals gave a statement total of 99,966.96 for 278,922.20.
    from pce.demo.generate import Doc

    d = Doc(tmp_path / "us3.pdf", "Investment report")
    d.header("Synthetic Brokerage LLC", "Boston", "SYNTHETIC investment report", "Holdings")
    cols = [(50, "l"), (300, "r"), (380, "r"), (460, "r"), (530, "r")]

    def row(*cells: str) -> None:
        d.row([(x, t, a) for (x, a), t in zip(cols, cells, strict=False)])

    row("Description", "Quantity", "Price Per Unit", "Ending Market Value", "Cost Basis")
    row("ALPHA FUND CL I (ALF)", "100.00", "$10.00", "$1,000.00", "$900.00")
    row("Total Mutual Funds (40% of account holdings)", "$1,000.00", "$900.00", "$100.00")
    row("BETA INC (BET)", "30.00", "$50.00", "$1,500.00", "$1,000.00")
    row("Total Stocks (60% of account holdings)", "$1,500.00", "$1,000.00", "$500.00")
    row("Total Holdings", "$2,500.00", "$1,900.00", "$600.00")
    d.save()
    res, _ = extract("us3.pdf", (tmp_path / "us3.pdf").read_bytes())
    assert {f.key: f.value for f in res.facts}["total:assets"] == "2500.00"
    assert sorted(f.value for f in res.facts if f.kind == "position") == ["1000.00", "1500.00"]


def test_holdings_that_add_up_to_the_printed_total_are_not_replaced(tmp_path):
    # Fidelity US sample (SC-5.83): the reader by column titles dropped the bonds priced per 100 of face and
    # took the asset split for holdings, so 278,922.20 was read as 375,858.20.
    from pce.demo.generate import Doc

    d = Doc(tmp_path / "us4.pdf", "Investment report")
    d.header("Synthetic Brokerage LLC", "Boston", "SYNTHETIC investment report", "Account overview")

    def row(xs: tuple[int, ...], *cells: str) -> None:
        d.row([(x, t, "l" if i == 0 else "r") for i, (x, t) in enumerate(zip(xs, cells, strict=False))])

    split = (300, 450, 530)
    row(split, "Holding Type", "Market Value", "Account*")
    row(split, "Stocks", "$4,000", "20%")
    row(split, "Bonds", "15,500", "78")
    row(split, "Core Account", "500", "2")
    row(split, "Total", "$20,000", "100%")
    d.c.showPage()
    d.page += 1
    d.header("Synthetic Brokerage LLC", "Boston", "SYNTHETIC investment report", "Holdings")
    cols = (50, 280, 350, 440, 530)
    row(cols, "Description", "Quantity", "Price Per Unit", "Ending Market Value", "Cost Basis")
    row(cols, "ALPHA CORE FUND (ALF)", "500.00", "$1.00", "$500.00", "$500.00")
    row(cols, "BETA INC (BET)", "30.00", "50.00", "1,500.00", "1,000.00")
    row(cols, "GAMMA INC (GAM)", "50.00", "50.00", "2,500.00", "2,000.00")
    row(cols, "DELTA CORP SR NT", "10000.00", "101.00", "10,100.00", "9,900.00")
    row(cols, "EPSILON CORP BOND", "5000.00", "108.00", "5,400.00", "5,000.00")
    row(cols, "Total Holdings", "$20,000.00", "$18,400.00", "$1,600.00")
    d.save()
    res, _ = extract("us4.pdf", (tmp_path / "us4.pdf").read_bytes())
    read = {(f.evidence.page, f.value) for f in res.facts if f.kind == "position"}
    assert read == {(2, "500.00"), (2, "1500.00"), (2, "2500.00"), (2, "10100.00"), (2, "5400.00")}


def test_a_second_person_in_the_file_raises_an_alarm(tmp_path):
    # AJ Bell demo report (corpus): one PDF holds Mr M Thomas's report, then Mr K Adams's from page 16.
    # Adding both people's holdings into one prospect's AUM must not pass silently.
    from pce.demo.generate import Doc
    from pce.demo.offline import run

    folder = tmp_path / "pack"
    folder.mkdir()
    d = Doc(folder / "two.pdf", "Client valuation")
    cols = [(50, "l"), (250, "r"), (310, "r"), (370, "r"), (430, "r")]

    def row(*cells: str) -> None:
        d.row([(x, t, a) for (x, a), t in zip(cols, cells, strict=False)])

    for person, holding in (("Mr A Alpha", "ALPHA EQUITY I ACC"), ("Mrs B Beta", "BETA BOND FUND INC")):
        d.header("Synthetic Platform Ltd", "London", "SYNTHETIC client valuation", person)
        row("Holding name", "Quantity", "Price (£)", "Value (£)", "Cost (£)")
        row(holding, "1,000.00000", "5.00000", "5,000.00", "4,000.00")
        row("Total", "5,000.00", "4,000.00")
        d.c.showPage()
        d.page += 1
    d.save()
    checks = {c["key"]: c for c in run(folder)["checks"]}
    assert checks["second_person:1"]["status"] == "fail"
    assert "page 2" in checks["second_person:1"]["detail"]
    assert "Beta" not in checks["second_person:1"]["detail"]  # names stay in the document, not in checks


def test_one_person_on_every_page_raises_no_alarm(tmp_path):
    from pce.demo.generate import Doc
    from pce.demo.offline import run

    folder = tmp_path / "pack"
    folder.mkdir()
    d = Doc(folder / "one.pdf", "Client valuation")
    for _ in range(2):
        d.header("Synthetic Platform Ltd", "London", "SYNTHETIC client valuation", "Mr A Alpha")
        d.c.showPage()
        d.page += 1
    d.save()
    assert not [c for c in run(folder)["checks"] if c["key"].startswith("second_person")]


def test_account_breakdown_adds_cash_and_policies_once(tmp_path):
    # AJ Bell demo report (corpus): the overview's "Cash | Assets | Total" breakdown carries the cash of
    # every account and off-panel policies that no holdings table lists, while the "Assets" of the dealing
    # accounts are the holdings tables read on later pages. AUM was 20% short.
    from pce.demo.generate import Doc
    from pce.demo.offline import run

    folder = tmp_path / "pack"
    folder.mkdir()
    d = Doc(folder / "uk4.pdf", "Client valuation")
    d.header("Synthetic Platform Ltd", "London", "SYNTHETIC client valuation", "Valuation breakdown")
    cols = [(50, "l"), (250, "r"), (310, "r"), (370, "r"), (430, "r"), (490, "r")]

    def row(*cells: str) -> None:
        d.row([(x, t, a) for (x, a), t in zip(cols, cells, strict=False)])

    row("Pension", "Cash", "Assets", "Total")
    row("Pension cash", "£1,500.00", "-", "£1,500.00")
    row("Dealing account", "£500.00", "£8,000.00", "£8,500.00")
    row("INSURANCE POLICY", "-", "£3,000.00", "£3,000.00")
    row("Total", "£13,000.00")
    row("Holding name", "Quantity", "Price (£)", "Value (£)", "Cost (£)", "Change (%)")
    row("ALPHA EQUITY I ACC", "1,000.00000", "5.00000", "5,000.00", "4,000.00", "25.00")
    row("BETA BOND FUND INC", "600.00000", "5.00000", "3,000.00", "3,100.00", "-3.23")
    row("Total", "8,000.00", "7,100.00", "12.68")
    d.save()
    a = run(folder)
    checks = {c["key"]: c for c in a["checks"]}
    assert checks["reconcile:1"]["status"] == "pass", checks["reconcile:1"]["detail"]
    assert "printed_total:1" not in checks
    res, _ = extract("uk4.pdf", (folder / "uk4.pdf").read_bytes())  # GBP: no FX rate, so not in a["holdings"]
    values = sorted(Dec(f.value) for f in res.facts if f.kind == "position")
    assert values == [Dec(v) for v in ("500.00", "1500.00", "3000.00", "3000.00", "5000.00")]


def test_isin_printed_below_a_row_without_one_does_not_count_the_holding_twice(tmp_path):
    # SC-17.6, found by re-running the statements scorer: the Fidelity US sample prints
    # "GENERAL MOTORS ... | 209.00 | 35.56 | 7,432.04" and "ISIN: US37045V1008" on the next line. The row was
    # read once without an ISIN and again with it, so AUM was 2.7% too high (the reconciliation alarm fired).
    from pce.demo.generate import Doc
    from pce.finance.isin import make_synthetic_isin

    isin = make_synthetic_isin("GAMMA00001")
    d = Doc(tmp_path / "us2.pdf", "Investment report")
    d.header("Synthetic Brokerage LLC", "Boston", "SYNTHETIC investment report", "Holdings")
    cols = [(50, "l"), (300, "r"), (380, "r"), (460, "r")]

    def row(*cells: str) -> None:
        d.row([(x, t, a) for (x, a), t in zip(cols, cells, strict=False)])

    row("Description", "Quantity", "Price Per Unit", "Ending Market Value")
    row("ALPHA INC (ALP)", "25.00", "$525.31", "$13,132.75")
    row("GAMMA CO USD0.01 (GAM)", "209.00", "35.56", "7,432.04")
    row(f"ISIN: {isin}")
    d.save()
    res, _ = extract("us2.pdf", (tmp_path / "us2.pdf").read_bytes())
    pos = sorted(((f.label, f.value, f.isin) for f in res.facts if f.kind == "position"), key=str)
    assert pos == [("ALPHA INC (ALP)", "13132.75", None), ("GAMMA CO USD0.01 (GAM)", "7432.04", isin)]
