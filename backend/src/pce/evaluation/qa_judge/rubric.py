"""The QA judge rubric (SC-9.13): what each functionality must do, scored like a careful human tester.

Every criterion is scored 0-4 per run configuration (language x device):
4 right and clear, 3 right with a small flaw, 2 usable but a tester would file a bug, 1 wrong or confusing,
0 broken or missing. ``None`` means the screen gives no way to judge it (say why in the evidence).
The rules quoted here come from CLAUDE.md (product principle), .claude/rules/finance.md, privacy.md and
frontend.md; the rubric does not add rules of its own.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Functionality:
    id: str
    title: str
    steps: tuple[str, ...]  # screenshot ids recorded by frontend/tests/e2e/qa-tester.spec.ts
    criteria: tuple[tuple[str, str], ...]  # (id, what a 4 looks like)
    report_pdf: bool = False


# Asked of every screen, in every configuration.
COMMON: tuple[tuple[str, str], ...] = (
    (
        "works",
        "The tester could do the step; no error box, no blank or half-loaded screen, no raw tokens "
        "(undefined, NaN, None, [object Object]).",
    ),
    (
        "answer_first",
        "The page title says what the page is and the one answer or next action is obvious in five "
        "seconds; emphasis only on the key figure; at most one filled primary button.",
    ),
    (
        "plain_language",
        "Plain, short sentences in sentence case; jargon has an (i) explanation; no developer words "
        "(atom, fact, null, enum); details are folded, not dumped.",
    ),
    (
        "language",
        "Every visible string is in the configuration's language (Italian run: no English left, correct "
        "Swiss banking terms; English run: no Italian); numbers use Swiss grouping 1'234.50 and a "
        "currency.",
    ),
    (
        "layout",
        "Nothing overlaps, is cut off or scrolls sideways; on a phone the content comes first, targets are "
        "large enough, tables scroll inside their card.",
    ),
)

FUNCTIONALITIES: tuple[Functionality, ...] = (
    Functionality(
        "home",
        "Sign-in home (CRM)",
        ("01-home",),
        (("orientation", "A new analyst understands where they are and how to start a cost review."),),
    ),
    Functionality(
        "upload",
        "New prospect and document upload",
        ("02-new-prospect-upload", "03-document-detail"),
        (
            (
                "all_read",
                "Every uploaded file is shown as processed, with its document type and bank; failures "
                "say what to do.",
            ),
            (
                "document_view",
                "A document page shows what was read from it, each value next to its source on the "
                "page, and what still needs a person.",
            ),
        ),
    ),
    Functionality(
        "documents",
        "What was read from each document (real bundles)",
        ("03-doc-*",),
        (
            (
                "type_and_bank",
                "The page names the document type and the bank or issuer correctly, in plain words.",
            ),
            (
                "values_with_source",
                "Every value read is shown with its label, unit and the page it came from; nothing is "
                "invented and a cost the document does not state is not shown as zero.",
            ),
            (
                "next_step",
                "When nothing or little was read, the page says why and what the analyst can do.",
            ),
        ),
    ),
    Functionality(
        "ask",
        "Ask the documents",
        ("03-ask",),
        (
            (
                "answer_grounded",
                "The answer comes from the uploaded documents, says which document and page, and says so "
                "plainly when they do not hold the answer; no figure is invented.",
            ),
        ),
    ),
    Functionality(
        "review",
        "Values to check (review queue)",
        ("04-review", "04-review-all"),
        (
            (
                "ranked_work",
                "The values a person must check are listed, ranked, each with why and one clear action; "
                "the list is short with 'Show all'.",
            ),
        ),
    ),
    Functionality(
        "costs",
        "Current costs dashboard",
        ("05-costs",),
        (
            (
                "correct_total",
                "The headline all-in known annual cost equals the ground truth total (CHF, % and "
                "bps) and the assets in scope match; fees billed for part of a year are scaled to a year.",
            ),
            (
                "missing_not_zero",
                "Every cost that could not be determined says 'Not determined' (or the Italian "
                "equivalent) with the document that would resolve it; never shown as 0, a dash or '0 - 0'.",
            ),
            (
                "no_double_count",
                "Fund costs (OCF/KID) and bank fees are shown once each; management fee inside a "
                "fund's OCF is not added again; the layer split adds up to the total.",
            ),
            (
                "no_invented_fee",
                "Every cost shown has a source document or is clearly labelled as an estimate or "
                "range; nothing looks like a verified figure without evidence.",
            ),
        ),
    ),
    Functionality(
        "trace",
        "Trace a number to its source",
        ("06-trace-total", "07-trace-fund-line"),
        (
            (
                "traceable",
                "Clicking the headline shows how it is computed (lines, formula); a fund line shows "
                "rate x holding value and opens the source page with the value's box highlighted.",
            ),
        ),
    ),
    Functionality(
        "compare",
        "Compare with the proposal",
        ("08-compare",),
        (
            (
                "fair_comparison",
                "Current and proposed costs side by side on the same assets; a saving is claimed only "
                "where the service is comparable; undetermined costs are not counted as 0 in the saving.",
            ),
        ),
    ),
    Functionality(
        "report",
        "Client report (screen and PDF)",
        ("09-report",),
        (
            (
                "client_safe",
                "No IBAN, account or portfolio number, AHV number, internal margin, analyst note or "
                "other prospect's data; the client's name may appear.",
            ),
            (
                "report_numbers",
                "The report's total and split equal the costs dashboard and the ground truth; "
                "undetermined costs are listed as such, not as 0.",
            ),
            (
                "report_readable",
                "A client could read it: clear headline, short plain sentences, sources and "
                "limits stated, in the run's language.",
            ),
        ),
        report_pdf=True,
    ),
    Functionality(
        "internal",
        "Internal economics (senior reviewer only)",
        ("10-internal", "10-internal-senior"),
        (
            (
                "role_guard",
                "`10-internal` is an analyst: the page refuses and shows no revenue or margin figure. "
                "`10-internal-senior` is a senior reviewer: the figures are shown.",
            ),
            (
                "internal_marked",
                "The page is clearly marked internal / not for the client and its figures are explained.",
            ),
        ),
    ),
    Functionality(
        "settings",
        "Firm settings",
        ("11-settings",),
        (("settings_clear", "Each setting says what it changes, in plain words, with a safe default."),),
    ),
)

SCORE_HELP = (
    "Score each criterion 0-4 (4 right and clear, 3 small flaw, 2 a tester would file a bug, 1 wrong or "
    "confusing, 0 broken or missing) or null when the screens give no way to judge it."
)
