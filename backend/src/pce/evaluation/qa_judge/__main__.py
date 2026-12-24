"""QA judge (SC-9.13): score a recorded tester run like a careful human tester would.

    uv run python -m pce.evaluation.qa_judge ../artifacts/qa/run --pack ../var/fullrun \
        [--judge none|agent|anthropic]

1. Deterministic checks (checks.py): steps that failed, console and server errors, sideways scroll, raw
   tokens, zero ranges, English left in Italian, headline total vs the engine, identifiers and margin in
   the client report and PDF.
2. One packet per functionality (rubric.py) in ``<run>/packets/``: the rubric, the ground truth, the check
   findings, and per configuration the screenshots and the visible text.
3. Verdicts: ``--judge anthropic`` sends each packet's screenshots to the Claude Messages API (needs
   ``ANTHROPIC_API_KEY``; SYNTHETIC pack only, through ``pce.egress``); ``--judge agent`` leaves the packets
   for a Claude Code session, which writes ``<run>/verdicts/<id>.json``; ``none`` stops after the checks.
4. ``report.md``: score per functionality and configuration, every finding ranked, pass/fail.

Privacy (ADR 0004): only the SC-16.3 pack (SYNTHETIC statements + public KIDs) may be judged by a hosted
model. Screen text is not sent to the API (it holds the fake identifiers the PII guard would block anyway);
the model sees screenshots, the rubric and the ground-truth figures.
"""

from __future__ import annotations

import argparse
import base64
import json
import os
import re
from fnmatch import fnmatch
from pathlib import Path

from pydantic import BaseModel, Field

from ... import egress
from .checks import Finding, check_run, chf0, pdf_text
from .rubric import COMMON, FUNCTIONALITIES, SCORE_HELP, Functionality

API = "https://api.anthropic.com/v1/messages"
MODEL = os.environ.get("PCE_QA_JUDGE_MODEL", "claude-opus-5-6")
PASS = 75.0  # functionality score (0-100) needed to pass, with no blocker
MAX_PX = 7800  # the API refuses images taller than 8000 px


class Score(BaseModel):
    score: int | None = Field(None, ge=0, le=4)
    evidence: str = ""


class Verdict(BaseModel):
    functionality: str
    scores: dict[str, dict[str, Score]]  # config -> criterion -> score
    findings: list[Finding] = []


def truth(pack: Path) -> dict:
    if (pack / "bundle.json").exists():  # SC-9.14: real public documents, no hand-checked totals
        b = json.loads((pack / "bundle.json").read_text())
        return {
            "bundle": b["name"],
            "files": [{k: f[k] for k in ("file", "issuer", "category", "expected_type")} for f in b["files"]],
            "rule": "Real public documents. No expected total: judge whether each document's type, bank and "
            "values are shown with their source, nothing is invented, and missing costs are not zero.",
        }
    e = json.loads((pack / "expected.json").read_text())
    eng = e["engine"]
    return {
        "headline_total_chf": chf0(eng["total_known"]),
        "total_known_chf": eng["total_known"],
        "bank_fees_billed_chf": eng["billed_known"],
        "fund_costs_embedded_chf": eng["embedded_known"],
        "total_bps": eng["total_bps"],
        "assets_in_scope_chf": eng["scope_aum"],
        "fees_printed_on_statements_chf": e["fees_printed"],
        "fees_printed_cover": e.get("fee_period"),
        "fees_full_year_chf": e.get("fees_full_year"),
        "fund_ongoing_charges_hand_checked_chf": e["fund_ocf"],
        "banks": [
            {k: b[k] for k in ("bank", "condition", "total_assets", "positions", "kids")} for b in e["banks"]
        ],
        "positions_note": "positions leaves out one cash account per bank; the app counts it",
        "files_uploaded": len(e["files"]),
        "known_gap": "A KID missing from the pack means that fund's cost must show as not determined.",
    }


def configs(run: Path) -> list[Path]:
    return sorted(p.parent for p in run.glob("*/steps.json"))


def criteria(f: Functionality) -> tuple[tuple[str, str], ...]:
    return COMMON + f.criteria


def write_packet(run: Path, f: Functionality, gt: dict, findings: list[Finding]) -> Path:
    lines = [
        f"# QA judge packet: {f.title} (`{f.id}`)",
        "",
        "You are a senior QA tester for FeeLens, a tool a Swiss wealth manager uses to show a prospect "
        "the all-in annual cost of their portfolio. Judge the screens below as a careful human tester "
        "would. "
        + (
            "The documents are real public documents (price lists, KIDs, sample statements, cost reports)."
            if "bundle" in gt
            else "All data is SYNTHETIC (fictitious banks and client) plus public fund KIDs."
        ),
        "",
        "## Criteria",
        SCORE_HELP,
        "",
        *[f"- `{cid}`: {txt}" for cid, txt in criteria(f)],
        "",
        "## Ground truth (engine offline on the same files, hand-checked sums)",
        "```json",
        json.dumps(gt, indent=1),
        "```",
        "",
        "## Findings of the deterministic checks (already proven; confirm, do not repeat)",
        *([f"- {x.severity} [{x.config} {x.step}] {x.what}" for x in findings if _mine(f, x)] or ["- none"]),
        "",
        "## Answer",
        "Write JSON only: "
        '{"functionality": "' + f.id + '", "scores": {"<config>": {"<criterion>": {"score": 0-4|null, '
        '"evidence": "what you saw"}}}, "findings": [{"severity": "blocker|major|minor", '
        '"config": "<config>", "step": "<step id>", '
        '"what": "the problem and the fix a developer should make", "source": "judge"}]}',
        "",
    ]
    for cdir in configs(run):
        rec = json.loads((cdir / "steps.json").read_text())
        lines += [f"## Configuration `{cdir.name}` ({rec['config']['width']} px wide)", ""]
        for s in rec["steps"]:
            if has_step(f, s["id"]):
                lines += [
                    f"### {s['id']} — {s['url']} ({state(s)}, {s['seconds']} s)",
                    f"Screenshot: `{(cdir / s['screenshot']).resolve()}`",
                    "",
                    "Visible text:",
                    "```",
                    s["text"][:15000],
                    "```",
                    "",
                ]
        if f.report_pdf and (cdir / "report.pdf").exists():
            pages = pdf_pages(cdir / "report.pdf")
            lines += [
                "### 12-report-pdf — the PDF the client receives",
                *[f"Page image: `{p}`" for p in pages],
            ]
            lines += ["", "Text:", "```", pdf_text(cdir / "report.pdf")[:6000], "```", ""]
    out = run / "packets" / f"{f.id}.md"
    out.parent.mkdir(exist_ok=True)
    out.write_text("\n".join(lines), encoding="utf-8")
    return out


def pdf_pages(pdf: Path) -> list[Path]:
    """Each page of the client PDF as a PNG next to it, so the judge sees the layout, not only the text."""
    import pypdfium2

    doc, out = pypdfium2.PdfDocument(pdf), []
    for i, page in enumerate(doc, 1):
        png = pdf.with_name(f"report-p{i}.png")
        page.render(scale=1.5).to_pil().save(png)
        out.append(png.resolve())
    doc.close()
    return out


def state(s: dict) -> str:
    return "done" if s["ok"] else "FAILED: " + s["note"]


def has_step(f: Functionality, sid: str) -> bool:
    return any(fnmatch(sid, pat) for pat in f.steps)


def _mine(f: Functionality, x: Finding) -> bool:
    return has_step(f, x.step) or (f.report_pdf and x.step == "12-report-pdf")


def judge_anthropic(run: Path, f: Functionality, gt: dict, findings: list[Finding]) -> Verdict:
    """One Messages API call per functionality: screenshots + rubric + ground truth, no screen text."""
    key = os.environ.get("ANTHROPIC_API_KEY")
    if not key:
        raise SystemExit("--judge anthropic needs ANTHROPIC_API_KEY")
    content: list[dict] = []
    for cdir in configs(run):
        for s in json.loads((cdir / "steps.json").read_text())["steps"]:
            if has_step(f, s["id"]) and (cdir / s["screenshot"]).exists():
                content.append(
                    {"type": "text", "text": f"Configuration {cdir.name}, step {s['id']} ({s['url']}):"}
                )
                content.append(_image(cdir / s["screenshot"]))
        for png in sorted(cdir.glob("report-p*.png")) if f.report_pdf else []:
            content.append({"type": "text", "text": f"Configuration {cdir.name}, client PDF {png.stem}:"})
            content.append(_image(png))
    packet = (run / "packets" / f"{f.id}.md").read_text()
    head = packet.split("## Configuration")[0]  # rubric, ground truth, check findings; no screen text
    content.append({"type": "text", "text": head})
    with egress.client(extra_hosts=frozenset({"api.anthropic.com"}), timeout=300) as http:
        r = http.post(
            API,
            headers={"x-api-key": key, "anthropic-version": "2023-06-01"},
            json={"model": MODEL, "max_tokens": 8000, "messages": [{"role": "user", "content": content}]},
        )
    r.raise_for_status()
    text = "".join(b.get("text", "") for b in r.json()["content"])
    return Verdict.model_validate_json(_json_block(text))


def _image(path: Path) -> dict:
    from PIL import Image

    img = Image.open(path)
    if img.height > MAX_PX:
        img = img.crop((0, 0, img.width, MAX_PX))
    tmp = path.with_suffix(".judge.png")
    img.save(tmp)
    data = base64.b64encode(tmp.read_bytes()).decode()
    return {"type": "image", "source": {"type": "base64", "media_type": "image/png", "data": data}}


def _json_block(text: str) -> str:
    m = re.search(r"\{.*\}", text, re.S)
    if not m:
        raise ValueError("judge answered without JSON")
    return m.group(0)


def score(v: Verdict) -> dict[str, float | None]:
    """0-100 per configuration: mean of the scored criteria."""
    out: dict[str, float | None] = {}
    for cfg, crit in v.scores.items():
        vals = [c.score for c in crit.values() if c.score is not None]
        out[cfg] = round(100 * sum(vals) / (4 * len(vals)), 1) if vals else None
    return out


SEV = {"blocker": 0, "major": 1, "minor": 2}


def report(run: Path, checks: list[Finding], verdicts: dict[str, Verdict]) -> str:
    cfgs = [c.name for c in configs(run)]
    rows, all_findings, failed = [], list(checks), []
    for f in FUNCTIONALITIES:
        v = verdicts.get(f.id)
        sc = score(v) if v else {}
        if v:
            all_findings += v.findings
        mine = [x for x in all_findings if _mine(f, x)]
        blockers = sum(x.severity == "blocker" for x in mine)
        vals = [s for s in sc.values() if s is not None]
        mean = round(sum(vals) / len(vals), 1) if vals else None
        ok = blockers == 0 and (mean is None or mean >= PASS)
        if not ok:
            failed.append(f.id)
        cells = " | ".join("-" if sc.get(c) is None else f"{sc[c]:.0f}" for c in cfgs)
        verdict = ("PASS" if ok else "FAIL") + ("" if v else " (checks only)")
        rows.append(f"| {f.title} | {cells} | {'-' if mean is None else mean} | {blockers} | {verdict} |")
    seen, ranked = set(), []
    for x in sorted(all_findings, key=lambda x: (SEV.get(x.severity, 3), x.step, x.config)):
        k = (x.severity, x.step, x.config, x.what)
        if k not in seen:
            seen.add(k)
            ranked.append(
                f"| {x.severity} | {x.config} | {x.step} | {x.source} | {x.what.replace('|', '/')} |"
            )
    return "\n".join(
        [
            "# QA judge report",
            "",
            f"Run: `{run}`. Judge: {MODEL if verdicts else 'none (checks only)'}. Pass = no blocker and "
            f"score >= {PASS:.0f} (criteria 0-4 scaled to 100).",
            "",
            f"**Overall: {'PASS' if not failed else 'FAIL (' + ', '.join(failed) + ')'}**",
            "",
            "| Functionality | " + " | ".join(cfgs) + " | Mean | Blockers | Verdict |",
            "|---|" + "---|" * len(cfgs) + "---|---|---|",
            *rows,
            "",
            f"## Findings ({len(ranked)})",
            "",
            "| Severity | Config | Step | Source | What |",
            "|---|---|---|---|---|",
            *ranked,
            "",
        ]
    )


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("run", type=Path)
    ap.add_argument("--pack", type=Path, default=Path("../var/fullrun"))
    ap.add_argument("--it", type=Path, default=Path("../frontend/src/lib/it.ts"))
    ap.add_argument("--judge", choices=["none", "agent", "anthropic"], default="agent")
    a = ap.parse_args()
    if not configs(a.run):
        raise SystemExit(
            f"no tester run in {a.run}: PCE_QA=1 pnpm exec playwright test tests/e2e/qa-tester.spec.ts"
        )
    findings = check_run(a.run, a.pack, a.it)
    (a.run / "checks.json").write_text(json.dumps([x.model_dump() for x in findings], indent=1))
    gt = truth(a.pack)
    for f in FUNCTIONALITIES:
        write_packet(a.run, f, gt, findings)
    vdir = a.run / "verdicts"
    vdir.mkdir(exist_ok=True)
    if a.judge == "anthropic":
        for f in FUNCTIONALITIES:
            v = judge_anthropic(a.run, f, gt, findings)
            (vdir / f"{f.id}.json").write_text(v.model_dump_json(indent=1))
    verdicts = (
        {p.stem: Verdict.model_validate_json(p.read_text()) for p in sorted(vdir.glob("*.json"))}
        if a.judge != "none"
        else {}
    )
    md = report(a.run, findings, verdicts)
    (a.run / "report.md").write_text(md, encoding="utf-8")
    print(md)
    if a.judge == "agent" and len(verdicts) < len(FUNCTIONALITIES):
        print(
            f"\n{len(FUNCTIONALITIES) - len(verdicts)} packet(s) in {a.run / 'packets'} wait for a judge; "
            "write verdicts/<id>.json and run again."
        )


if __name__ == "__main__":
    main()
