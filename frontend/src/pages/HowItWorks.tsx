import { Page, PageTitle } from "@/components/Shell";
import { Button, Card, CardHeader, Fold } from "@/components/ui";
import { cn } from "@/lib/format";
import { t } from "@/lib/i18n";
import { Link } from "react-router-dom";

const STEPS = [
  {
    n: 1,
    t: "Upload",
    d: "Statements, cost reports, price lists, product documents. PDF, scans, photos or Excel, stored on your server.",
  },
  {
    n: 2,
    t: "Read",
    d: "Digital PDFs, scans and Excel in Italian, German, French and English. Every value keeps its page and position.",
  },
  {
    n: 3,
    t: "Classify",
    d: "Document type, bank, booking country, language, date. The analyst can correct the type; the file is re-read.",
  },
  {
    n: 4,
    t: "Review",
    d: "Analyst accepts, corrects (with reason) or rejects each value next to the highlighted source. Every change is logged.",
  },
  {
    n: 5,
    t: "Reconcile",
    d: "Cross-checks between documents (below). Mismatches become warnings or document requests.",
  },
  {
    n: 6,
    t: "Classify costs",
    d: "Each fee goes to one of ten cost groups, with the strength of its evidence. What is not determined stays not determined.",
  },
  {
    n: 7,
    t: "Compare",
    d: "Same assets, same volume, same VAT. When costs are missing, the saving reads “at least” or “at most”.",
  },
  {
    n: 8,
    t: "Approve & report",
    d: "A senior reviewer approves the exact figures; any later change asks for a new approval. The client PDF never shows your margin.",
  },
];

const CHECKS = [
  ["Holdings add up", "Sum of holdings = statement total, per bank.", "Statement of assets"],
  ["Same valuation date", "All bank statements share one valuation date; a difference is flagged.", "Statements"],
  [
    "No double counting",
    "A fund's management fee sits inside its ongoing charge: counted once (1.08%, not 1.83%).",
    "KID",
  ],
  [
    "Same charge, two sources",
    "Quarterly cash debits × 4 = annual cost report line: linked, counted once.",
    "Cash statement + cost report",
  ],
  [
    "Price list applies",
    "Price list's booking country and dates must match the account (a Luxembourg price list is rejected for a Swiss account).",
    "Price list",
  ],
  [
    "Contract vs charged",
    "Fee recomputed from the price list and the assets vs the fee actually debited.",
    "Price list + cost report",
  ],
  ["Product costs", "KID rate × holding value vs the bank's own ex-post product cost figure.", "KIDs + cost report"],
  [
    "Missing is not zero",
    "A cost that applies but has no document is shown as not determined and creates a request.",
    "All",
  ],
];

const STATUSES = [
  ["Observed", "Charged and documented (statement, cost report)", "Counted"],
  ["Contractual", "From the client's own fee agreement or price list", "Counted"],
  ["Public price list", "From a published price list", "Counted, flagged as weak"],
  ["Estimated", "Rate from a dated disclosure × value (e.g. KID)", "Counted"],
  ["Illustrative / maximum", "Manufacturer example or 'up to' ceiling", "Never counted"],
  ["Not determined", "Applies but no evidence yet", "Never zero; makes totals 'at least'"],
];

/** Workflow and reconciliation explained in one page (also used in the executive deck). */
export default function HowItWorksPage() {
  return (
    <Page>
      <PageTitle
        title={t("How it works")}
        subtitle={t(
          "From a pile of bank documents to a verified, like-for-like cost comparison. No source, no verified figure. Missing is never zero.",
        )}
        actions={
          <Link to="/catalogue">
            <Button variant="outline">{t("Library")}</Button>
          </Link>
        }
      />
      <Card className="mb-4">
        <CardHeader title={t("Workflow")} />
        <ol className="grid gap-px overflow-hidden bg-line p-px sm:grid-cols-2 xl:grid-cols-4">
          {STEPS.map((s) => (
            <li key={s.n} className="bg-surface p-4">
              <div className="flex items-center gap-2">
                <span className="flex h-6 w-6 items-center justify-center rounded-full bg-navy-900 text-[12px] font-semibold text-white">
                  {s.n}
                </span>
                <span className="font-semibold text-navy-900">{t(s.t)}</span>
              </div>
              <p className="mt-1.5 text-[12.5px] leading-relaxed text-muted">{t(s.d)}</p>
            </li>
          ))}
        </ol>
        <div className="border-t border-line px-5 py-3 text-[12.5px] text-muted">
          {t(
            "People decide at steps 4 and 8. Every number on every screen links back to its page and rectangle in the original document.",
          )}
        </div>
      </Card>
      <div className="space-y-3">
        <Fold title={t("Reconciliation checks")} summary={t("Run automatically on every change.")}>
          <Rows rows={CHECKS} heads={["Rule", "What it does", "Documents used"]} />
        </Fold>
        <Fold title={t("Evidence status of every cost")} summary={t("What counts in the total, and what never does.")}>
          <Rows rows={STATUSES} heads={["Status", "Meaning", "In the total"]} />
        </Fold>
      </div>
    </Page>
  );
}

const COLS = "sm:grid sm:grid-cols-[1fr_1.8fr_1fr] sm:gap-4";

/** Three columns on a computer; on a phone each row reads top to bottom. */
function Rows({ rows, heads }: { rows: string[][]; heads: [string, string, string] }) {
  return (
    <Card>
      <div
        aria-hidden
        className={cn("hidden border-b border-line bg-paper px-5 py-2 text-[12px] font-medium text-muted", COLS)}
      >
        {heads.map((h) => (
          <span key={h}>{t(h)}</span>
        ))}
      </div>
      <ul className="divide-y divide-line text-[13px]">
        {rows.map(([name, text, note]) => (
          <li key={name} className={cn("px-5 py-2.5", COLS)}>
            <div className="font-medium text-ink">{t(name)}</div>
            <div className="text-muted">{t(text)}</div>
            <div className="text-[12.5px] text-muted">
              <span className="sm:sr-only">{t(heads[2])}: </span>
              {t(note)}
            </div>
          </li>
        ))}
      </ul>
    </Card>
  );
}
