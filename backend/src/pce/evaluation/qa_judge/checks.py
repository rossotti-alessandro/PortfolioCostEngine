"""Deterministic QA checks (SC-9.13): what a script can prove about a recorded run without a judge.

They run before the language-model judge and its packets carry their result, so the judge does not have to
spot a leaked IBAN or a wrong total by eye. Each finding names the configuration and step it came from.
"""

from __future__ import annotations

import json
import re
from decimal import Decimal
from pathlib import Path

import pdfplumber
from pydantic import BaseModel

# "None" alone is a leaked Python null; "None of the documents ..." is a sentence.
RAW_TOKENS = re.compile(r"\b(undefined|NaN|None(?! of\b)|null)\b|\[object Object\]|\{\{")
ZERO_RANGE = re.compile(r"(CHF\s*)?\b0(\.00)?\s*([–-]|to|a|bis|à)\s*(CHF\s*)?0(\.00)?\b")
INTERNAL_WORDS = re.compile(r"\b(margin|margine|marge|Marge)\b", re.I)
STEP_SECONDS = 4.0  # a page step slower than this is reported (upload has its own budget)
UPLOAD_SECONDS = 120.0
# The IT dictionary in the frontend: an English string with an Italian translation that shows up verbatim in
# an Italian run is an untranslated label.
IT_ENTRY = re.compile(r'^\s*"((?:[^"\\]|\\.){12,})":\s*"((?:[^"\\]|\\.)*)",?\s*$', re.M)


class Finding(BaseModel):
    severity: str  # blocker | major | minor
    config: str
    step: str
    what: str
    source: str = "check"


def chf0(v: str | Decimal) -> str:
    """'54638.47' -> "54'638", as the dashboard rounds the headline to whole francs."""
    return f"{round(Decimal(str(v))):,}".replace(",", "'")


def pdf_text(path: Path) -> str:
    with pdfplumber.open(path) as pdf:
        return "\n".join(p.extract_text() or "" for p in pdf.pages)


def planted_pii(pack: Path) -> list[dict]:
    """Fake identifiers printed on the SYNTHETIC statements (generate.py): client outputs must hide them."""
    out = []
    for gold in sorted(pack.glob("work-*/gold.json")):
        out += [p for p in json.loads(gold.read_text())["pii"] if p["kind"] in ("iban", "account", "ahv")]
    return out


def it_untranslated(it_ts: Path) -> list[str]:
    return [en for en, it in IT_ENTRY.findall(it_ts.read_text(encoding="utf-8")) if en != it and " " in en]


def _squash(s: str) -> str:
    return re.sub(r"[\s'’.\-]", "", s).upper()


ROOT = Path(__file__).resolve().parents[5]
KID_GOLD = ROOT / "data" / "specimens" / "kid_gold" / "gold.json"
STATEMENT_GOLD = ROOT / "data" / "specimens" / "statements" / "gold.json"
READ_STATUSES = ("extracted", "needs_review", "reviewed", "approved")
KID_FEE = {"ongoing": "FUND_ONGOING", "transaction": "FUND_TRANSACTION"}


def check_run(run: Path, pack: Path, it_ts: Path) -> list[Finding]:
    """SYNTHETIC pack: totals from expected.json. Real bundle (SC-9.14): totals from what the app itself
    reported (api.json), per-document checks against the manifest type and the gold labels."""
    exp = pack / "expected.json"
    fixed = chf0(json.loads(exp.read_text())["engine"]["total_known"]) if exp.exists() else None
    pii = planted_pii(pack)
    english = it_untranslated(it_ts)
    out: list[Finding] = []
    for steps_file in sorted(run.glob("*/steps.json")):
        rec = json.loads(steps_file.read_text())
        cfg = steps_file.parent.name
        lang = rec["config"]["lang"]
        api_file = steps_file.parent / "api.json"
        api = json.loads(api_file.read_text()) if api_file.exists() else {}
        known = Decimal(api.get("total_known") or 0) if api.get("holdings") else Decimal(0)
        total = fixed or (chf0(known) if known > 0 else None)
        if (pack / "bundle.json").exists() and api:
            upload = next((s["text"] for s in rec["steps"] if s["id"].startswith("02")), "")
            out += document_checks(api, json.loads((pack / "bundle.json").read_text()), cfg, upload)

        def add(sev: str, step: str, what: str, cfg: str = cfg, out: list[Finding] = out) -> None:
            out.append(Finding(severity=sev, config=cfg, step=step, what=what))

        reported: set[str] = set()  # a failing endpoint is one finding per configuration, not one per screen
        for s in rec["steps"]:
            sid, text = s["id"], s["text"]
            if not s["ok"]:
                add("blocker", sid, f"tester could not do the step: {s['note']}")
            # "Failed to load resource" repeats a failed request, which is reported with its URL below.
            errs = [e for e in s["console_errors"] if not e.startswith("Failed to load resource")]
            if errs:
                add("major", sid, f"{len(errs)} console error(s): {errs[0][:160]}")
            for r in sorted({_path(r) for r in s["failed_requests"]} - reported):
                reported.add(r)
                add("major" if r.startswith("5") else "minor", sid, f"request failed: {r}")
            if s["side_scroll_px"] > 1:
                add("major", sid, f"page scrolls sideways by {s['side_scroll_px']} px")
            limit = UPLOAD_SECONDS if sid.startswith("02") else STEP_SECONDS
            if s["seconds"] > limit:
                add("minor", sid, f"step took {s['seconds']:.1f} s (budget {limit:.0f} s)")
            if m := RAW_TOKENS.search(text):
                add("major", sid, f"raw token on screen: '{m.group(0)}' in '{_around(text, m.start())}'")
            if m := ZERO_RANGE.search(text) if not sid.startswith("09") else None:
                add("major", sid, f"zero range shown (missing is not zero?): '{_around(text, m.start())}'")
            if lang == "it":
                left = sorted({e for e in english if e in text}, key=len, reverse=True)[:5]
                if left:
                    add(
                        "minor",
                        sid,
                        "English left in the Italian UI: " + "; ".join(f"'{e[:60]}'" for e in left),
                    )
            if sid == "05-costs" and total and total not in text:
                add("blocker", sid, f"headline total CHF {total} (engine) not on the costs page")
            if sid == "09-report":
                out += _client_checks(text, pii, cfg, sid, total)
        pdf = steps_file.parent / "report.pdf"
        if pdf.exists():
            out += _client_checks(pdf_text(pdf), pii, cfg, "12-report-pdf", total)
        elif rec.get("prospect"):
            add("blocker", "12-report-pdf", "client report PDF could not be downloaded")
    return out


def document_checks(api: dict, bundle: dict, cfg: str, upload_text: str = "") -> list[Finding]:
    """What the app read from each real document, against the manifest type and the gold labels."""
    expect = {f["file"]: f for f in bundle["files"]}
    kid_gold = {g["file"]: g for g in json.loads(KID_GOLD.read_text()) if g["status"] == "gold"}
    stmt_gold = {k: v for k, v in json.loads(STATEMENT_GOLD.read_text()).items() if not k.startswith("_")}
    out: list[Finding] = []

    def add(sev: str, name: str, what: str) -> None:
        out.append(Finding(severity=sev, config=cfg, step="03-doc", what=f"{name}: {what}"))

    seen = set()
    for d in api["documents"]:
        name, facts = d["filename"], d["facts"] if isinstance(d["facts"], list) else []
        seen.add(name)
        want = expect.get(name, {}).get("expected_type")
        if d["status"] not in READ_STATUSES:
            add("blocker", name, f"document not read (status {d['status']})")
        if want and d["doc_type"] != want:
            add("major", name, f"read as {d['doc_type']}, is {want}")
        if want and not facts:
            add("major", name, "nothing read from the document")
        if g := kid_gold.get(name):
            for key, code in KID_FEE.items():
                gold = g["rates"].get(key)
                got = [f["value"] for f in facts if f["fee_code"] == code and f["kind"] == "product_cost"]
                if gold is None:
                    continue
                if not got or got[0] is None:
                    add("major", name, f"{code} not read (KID gold {gold}%)")
                elif Decimal(got[0]) != Decimal(gold):
                    add("blocker", name, f"{code} shown as {got[0]}%, the KID prints {gold}%")
        if g := stmt_gold.get(name):
            pos = [f for f in facts if f["kind"] == "position" and f["field"] == "market_value"]
            vals = [Decimal(f["value"]) for f in pos if f["value"] is not None]
            got = sum(vals, Decimal(0))
            if abs(got - Decimal(g["holdings_total"])) > Decimal("0.01"):
                add("major", name, f"holdings add to {got:.2f}, the statement totals {g['holdings_total']} "
                    f"{g['currency']} ({len(vals)} positions read)")  # fmt: skip
    for name in sorted(set(expect) - seen):
        # Refused with its reason on the upload screen ("<file>: PDF has 339 pages", "Larger than 25 MB").
        after = upload_text.split(f"{name}\n", 1)[1].split("\n", 1)[0] if f"{name}\n" in upload_text else ""
        if after.startswith((f"{name}: ", "Larger than")):
            add("minor", name, f"refused at upload: {after.removeprefix(f'{name}: ')}")
        else:
            add("blocker", name, "uploaded but not listed among the documents")
    return out


def _client_checks(text: str, pii: list[dict], cfg: str, step: str, total: str | None) -> list[Finding]:
    out = []
    if m := ZERO_RANGE.search(text):
        out.append(
            Finding(
                severity="major",
                config=cfg,
                step=step,
                what=f"zero range shown (missing is not zero?): '{_around(text, m.start())}'",
            )
        )
    flat = _squash(text)
    for p in pii:
        if _squash(p["text"]) in flat:
            out.append(
                Finding(
                    severity="blocker",
                    config=cfg,
                    step=step,
                    what=f"client output shows the {p['kind']} printed on a statement",
                )
            )
    if step.endswith("pdf") and (m := INTERNAL_WORDS.search(text)):
        out.append(
            Finding(
                severity="major",
                config=cfg,
                step=step,
                what=f"client output mentions '{m.group(0)}': '{_around(text, m.start())}'",
            )
        )
    if total and total not in text:
        out.append(
            Finding(
                severity="major",
                config=cfg,
                step=step,
                what=f"client output does not show the dashboard total CHF {total}",
            )
        )
    return out


def _path(req: str) -> str:
    """'404 http://host/api/prospects/3/x' -> '404 /api/prospects/<id>/x': one finding per endpoint."""
    return re.sub(r"/\d+(?=/|$|\?)", "/<id>", re.sub(r"https?://[^/]+", "", req))


def _around(text: str, i: int, n: int = 50) -> str:
    return " ".join(text[max(0, i - n) : i + n].split())
