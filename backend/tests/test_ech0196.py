"""SC-7.28: the Swiss e-tax statement (eCH-0196) attached as XML gives withholding tax a measured range.

All statements here are SYNTHETIC: made-up bank, client and amounts.
"""

from __future__ import annotations

import io
from decimal import Decimal

from pypdf import PdfWriter

from pce.analysis import analyse
from pce.demo.spec import PROPOSAL_DEFAULTS
from pce.extraction import ech0196
from pce.extraction.parsers import extract
from pce.finance.checklist import hidden_costs

NESTLE, ROCHE_FOREIGN = "CH0038863350", "US0378331005"
XML = f"""<?xml version="1.0" encoding="UTF-8"?>
<taxStatement xmlns="http://www.ech.ch/xmlns/eCH-0196/2" id="SYNTHETIC-1" creationDate="2026-01-15T00:00:00"
  taxPeriod="2025" periodFrom="2025-01-01" periodTo="2025-12-31" country="CH" canton="TI"
  totalTaxValue="250000" totalGrossRevenueA="1000" totalGrossRevenueB="2000" totalWithHoldingTaxClaim="350"
  minorVersion="2">
  <institution name="SYNTHETIC Bank SA"/>
  <client clientNumber="SYNTHETIC-0001" firstName="Synthetic" lastName="Client"/>
  <listOfExpenses totalExpenses="190" totalExpensesDeductible="190">
    <expense name="Depotgebuehren" amountCurrency="CHF" expenses="150" expenseType="22"/>
    <expense name="Nicht anrechenbare Quellensteuer" amountCurrency="CHF" expenses="40" expenseType="17"/>
  </listOfExpenses>
  <listOfSecurities totalTaxValue="250000" totalGrossRevenueA="1000" totalGrossRevenueB="2000"
    totalWithHoldingTaxClaim="350" totalLumpSumTaxCredit="550" totalNonRecoverableTax="300">
    <depot depotNumber="SYNTHETIC-D1">
      <security positionId="1" country="CH" currency="CHF" quotationType="PIECE" securityCategory="SHARE"
        securityName="Synthetic Swiss Share" isin="{NESTLE}">
        <payment paymentDate="2025-04-20" quotationType="PIECE" quantity="100" amountCurrency="CHF"
          grossRevenueA="1000" withHoldingTaxClaim="350"/>
      </security>
      <security positionId="2" country="DE" currency="EUR" quotationType="PIECE" securityCategory="SHARE"
        securityName="Synthetic German Share" isin="{ROCHE_FOREIGN}">
        <payment paymentDate="2025-05-10" quotationType="PIECE" quantity="50" amountCurrency="EUR"
          grossRevenueB="2000" lumpSumTaxCredit="1" lumpSumTaxCreditPercent="27.5"
          lumpSumTaxCreditAmount="550" nonRecoverableTaxPercent="15" nonRecoverableTaxAmount="300"/>
      </security>
    </depot>
  </listOfSecurities>
</taxStatement>""".encode()


def _pdf(attach: bytes | None) -> bytes:
    w = PdfWriter()
    w.add_blank_page(595, 842)
    if attach is not None:
        w.add_attachment("SYNTHETIC-steuerauszug.xml", attach)
    buf = io.BytesIO()
    w.write(buf)
    return buf.getvalue()


def test_attached_xml_gives_reclaimable_and_lost_tax_with_evidence_and_no_client_data() -> None:
    res = ech0196.parse(ech0196.embedded_xml(_pdf(XML)))
    assert res.profile.doc_type == "tax_statement" and res.profile.institution == "SYNTHETIC Bank SA"
    assert (res.profile.period_start, res.profile.period_end) == ("2025-01-01", "2025-12-31")
    by_field = {f.field: f for f in res.facts}
    abroad, lost = by_field["wht_reclaimable_abroad"], by_field["wht_lost"]
    assert abroad.value == "250" and abroad.isin == ROCHE_FOREIGN  # 550 credit − 300 creditable in CH (DA-1)
    assert lost.value == "40"  # expense type 17 only; custody (22) is not tax
    assert len(res.facts) == 2  # the Swiss 35 % claim comes back through the tax return: not a cost
    assert abroad.evidence.sheet == "eCH-0196 XML" and abroad.evidence.cell == "security[2]/payment[1]"
    dump = res.model_dump_json()
    assert "Synthetic Client" not in dump and "SYNTHETIC-0001" not in dump and "Client" not in dump


def test_extract_routes_a_pdf_with_the_xml_and_leaves_other_pdfs_alone() -> None:
    res, _pages = extract("SYNTHETIC-tax.pdf", _pdf(XML))
    assert res.profile.doc_type == "tax_statement" and len(res.facts) == 2
    assert ech0196.embedded_xml(_pdf(None)) is None
    assert ech0196.embedded_xml(_pdf(b"<other xmlns='urn:x'/>")) is None


def test_hostile_or_broken_xml_is_rejected_not_crashed() -> None:
    bomb = (
        b'<?xml version="1.0"?><!DOCTYPE t [<!ENTITY a "aaaa"><!ENTITY b "&a;&a;&a;">]>'
        b'<taxStatement xmlns="http://www.ech.ch/xmlns/eCH-0196/2">&b;</taxStatement>'
    )
    assert ech0196.parse(bomb) is None
    assert ech0196.parse(b"<taxStatement xmlns='http://www.ech.ch/xmlns/eCH-0196/2'>") is None


def test_withholding_row_becomes_a_range_from_lost_to_lost_plus_reclaimable() -> None:
    h = [{"institution": "B", "asset_class": "EQUITY", "currency": "EUR", "value": Decimal("50000"),
          "isin": ROCHE_FOREIGN}]  # fmt: skip
    [row] = [x for x in hidden_costs(h, "CHF", set(), wht={"B": (Decimal(40), Decimal(250))})
             if x.fee_code == "WHT_UNRECLAIMED"]  # fmt: skip
    assert (row.status, row.low, row.high) == ("range", Decimal("40.00"), Decimal("290.00"))
    assert "eCH-0196" in row.method


def test_analysis_reads_the_statement_and_leaves_the_totals_alone() -> None:
    docs = [
        {"id": 1, "filename": "assets.pdf", "doc_type": "portfolio_statement",
         "profile": {"institution": "SYNTHETIC Bank SA", "jurisdiction": "CH", "as_of": "2025-12-31",
                     "currency": "CHF"}},
    ]  # fmt: skip
    base = {"currency": "CHF", "fee_code": None, "measurement": None, "extra": {}, "status": "extracted"}
    facts = [
        {**base, "id": 1, "document_id": 1, "key": "position:1", "kind": "position", "field": "market_value",
         "label": "Synthetic German Share", "value": "50000.00", "isin": ROCHE_FOREIGN},
    ]  # fmt: skip
    before = analyse({"domicile": "CH"}, docs, facts, PROPOSAL_DEFAULTS)
    res = ech0196.parse(XML)
    docs.append(
        {"id": 2, "filename": "tax.pdf", "doc_type": "tax_statement", "profile": res.profile.model_dump()}
    )
    facts += [
        {**f.model_dump(), "id": 10 + i, "document_id": 2, "status": "extracted"}
        for i, f in enumerate(res.facts)
    ]
    after = analyse({"domicile": "CH"}, docs, facts, PROPOSAL_DEFAULTS)
    [row] = [h for h in after["hidden_costs"] if h["fee_code"] == "WHT_UNRECLAIMED"]
    assert (row["status"], row["low"], row["high"]) == ("range", "40.00", "290.00")
    assert after["current"]["total_known"] == before["current"]["total_known"]
