"""QA judge checks and report (SC-9.13) on a hand-made SYNTHETIC run: no browser, no model."""

from __future__ import annotations

import json
from pathlib import Path

from pce.evaluation.qa_judge.__main__ import Verdict, report, score, truth, write_packet
from pce.evaluation.qa_judge.calibrate import Plant, calibrate
from pce.evaluation.qa_judge.checks import check_run, chf0
from pce.evaluation.qa_judge.rubric import FUNCTIONALITIES

IBAN = "CH93 0076 2011 6238 5295 7"  # SYNTHETIC, valid check digits


def _pack(tmp: Path) -> Path:
    pack = tmp / "pack"
    (pack / "work-a").mkdir(parents=True)
    (pack / "expected.json").write_text(
        json.dumps(
            {
                "engine": {
                    "total_known": "54638.47",
                    "billed_known": "1",
                    "embedded_known": "2",
                    "total_bps": "157.7",
                    "scope_aum": "3",
                },
                "fees_printed": "1",
                "fund_ocf": "2",
                "banks": [],
                "files": ["a.pdf"],
            }
        )
    )
    (pack / "work-a" / "gold.json").write_text(
        json.dumps({"pii": [{"kind": "iban", "text": IBAN, "page": 1}]})
    )
    return pack


def _run(tmp: Path, costs: str, report_text: str, lang: str = "en") -> Path:
    run = tmp / "run"
    cfg = run / f"{lang}-phone"
    cfg.mkdir(parents=True)
    base = {
        "ok": True,
        "note": "",
        "seconds": 1.0,
        "screenshot": "x.png",
        "console_errors": [],
        "failed_requests": [],
        "side_scroll_px": 0,
        "url": "/",
    }
    steps = [
        {**base, "id": "05-costs", "text": costs},
        {**base, "id": "09-report", "text": report_text, "side_scroll_px": 40},
    ]
    cfg.joinpath("steps.json").write_text(
        json.dumps({"config": {"lang": lang, "width": 390}, "steps": steps})
    )
    return run


def _it(tmp: Path) -> Path:
    p = tmp / "it.ts"
    p.write_text('export const IT = {\n  "Upload documents now": "Carica i documenti ora",\n};\n')
    return p


def test_clean_run_has_no_findings(tmp_path: Path) -> None:
    pack = _pack(tmp_path)
    run = _run(tmp_path, "Known annual cost CHF 54'638", "Total CHF 54'638, client Anna Rossi")
    found = check_run(run, pack, _it(tmp_path))
    assert [(f.step, f.what) for f in found] == [("09-report", "page scrolls sideways by 40 px")]


def test_leaks_wrong_total_zero_range_and_english_left(tmp_path: Path) -> None:
    pack = _pack(tmp_path)
    run = _run(
        tmp_path,
        "Totale CHF 50'000, costi nascosti CHF 0 – CHF 0. Upload documents now",
        f"IBAN {IBAN.replace(' ', '')} margine 0.4% CHF 54'638",
        lang="it",
    )
    whats = {
        (f.severity, f.step, f.what.split(":")[0].split(" (")[0]) for f in check_run(run, pack, _it(tmp_path))
    }
    assert ("blocker", "05-costs", "headline total CHF 54'638") in whats
    assert ("major", "05-costs", "zero range shown") in whats
    assert ("minor", "05-costs", "English left in the Italian UI") in whats
    assert ("blocker", "09-report", "client output shows the iban printed on a statement") in whats
    assert not any(
        "margine" in w for *_, w in whats
    )  # the analyst preview may say margin is never in the PDF


def test_missing_report_pdf_is_a_blocker_and_fails_report(tmp_path: Path) -> None:
    pack = _pack(tmp_path)
    run = _run(tmp_path, "CHF 54'638", "CHF 54'638")
    rec = json.loads((run / "en-phone/steps.json").read_text())
    rec["prospect"] = "7"
    (run / "en-phone/steps.json").write_text(json.dumps(rec))
    found = check_run(run, pack, _it(tmp_path))
    assert any(f.step == "12-report-pdf" and f.severity == "blocker" for f in found)
    md = report(run, found, {})
    assert "FAIL (report)" in md


def test_score_and_packet(tmp_path: Path) -> None:
    pack = _pack(tmp_path)
    run = _run(tmp_path, "CHF 54'638", "CHF 54'638")
    v = Verdict.model_validate(
        {
            "functionality": "costs",
            "scores": {
                "en-phone": {"works": {"score": 4}, "layout": {"score": 2}, "language": {"score": None}}
            },
        }
    )
    assert score(v) == {"en-phone": 75.0}
    costs = next(f for f in FUNCTIONALITIES if f.id == "costs")
    packet = write_packet(run, costs, truth(pack), []).read_text()
    assert "missing_not_zero" in packet and "54'638" in packet and "### 05-costs" in packet
    assert chf0("20947.72") == "20'948"


def test_real_bundle_document_checks() -> None:
    """SC-9.14: per-document checks on a real bundle use the manifest type and the KID / statement gold."""
    from pce.evaluation.qa_judge.checks import document_checks

    def fact(kind: str, field: str, value: str | None, fee_code: str | None = None) -> dict:
        return {"kind": kind, "field": field, "value": value, "fee_code": fee_code}

    bundle = {
        "files": [
            {"file": "kid-21shares-ch0454664001-en.pdf", "expected_type": "kid"},
            {"file": "sample-edwardjones-releve-fr.pdf", "expected_type": "portfolio_statement"},
            {"file": "tariff-x.pdf", "expected_type": "tariff"},
            {"file": "never-uploaded.pdf", "expected_type": "kid"},
        ]
    }
    api = {
        "documents": [
            {"filename": "kid-21shares-ch0454664001-en.pdf", "status": "extracted", "doc_type": "kid",
             "facts": [fact("product_cost", "rate", "1.6", "FUND_ONGOING")]},
            {"filename": "sample-edwardjones-releve-fr.pdf", "status": "extracted",
             "doc_type": "portfolio_statement", "facts": [fact("position", "market_value", "25219.13")]},
            {"filename": "tariff-x.pdf", "status": "failed", "doc_type": "unknown", "facts": []},
        ]
    }  # fmt: skip
    bundle["files"].append({"file": "big-annual-report.pdf", "expected_type": None})
    upload = "big-annual-report.pdf\nbig-annual-report.pdf: PDF has 339 pages; limit is 200\n"
    got = {(x.severity, x.what) for x in document_checks(api, bundle, "en-desktop", upload)}
    assert ("minor", "big-annual-report.pdf: refused at upload: PDF has 339 pages; limit is 200") in got
    assert (
        "blocker",
        "kid-21shares-ch0454664001-en.pdf: FUND_ONGOING shown as 1.6%, the KID prints 1.5%",
    ) in got
    assert ("major", "kid-21shares-ch0454664001-en.pdf: FUND_TRANSACTION not read (KID gold 0.0%)") in got
    assert not any("edwardjones" in w for _, w in got)  # holdings add up to the gold total
    assert ("blocker", "tariff-x.pdf: document not read (status failed)") in got
    assert ("major", "tariff-x.pdf: read as unknown, is tariff") in got
    assert ("blocker", "never-uploaded.pdf: uploaded but not listed among the documents") in got


def test_calibration_counts_only_landed_plants(tmp_path: Path) -> None:
    run = _run(tmp_path, "CHF 1", "CHF 1")
    rec = json.loads((run / "en-phone" / "steps.json").read_text())
    (run / "en-phone" / "steps.json").write_text(json.dumps({**rec, "planted": ["a", "b"]}))
    (run / "checks.json").write_text("[]")
    (run / "verdicts").mkdir()
    found = {"severity": "major", "config": "en-phone", "step": "05-costs", "what": "Total is wrong"}
    (run / "verdicts" / "costs.json").write_text(
        json.dumps({"functionality": "costs", "scores": {}, "findings": [{**found, "source": "judge"}]})
    )
    base = {"kind": "number", "config": "en-phone", "step": "05-costs", "find": "x", "why": "w"}
    plants = [
        Plant(id="a", seen="total", **base),
        Plant(id="b", seen="currency", **base),
        Plant(id="c", seen="total", **base),
    ]
    md = calibrate(run, plants, {"1": "real", "2": "false"})
    assert "1/2 = 50%" in md and "(text not on the screen): c" in md
    assert "| b | number | en-phone 05-costs | w | MISSED | no |" in md
