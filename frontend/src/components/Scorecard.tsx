import { Badge, Fold } from "@/components/ui";
import { cn } from "@/lib/format";
import { t, tm, tn } from "@/lib/i18n";
import type { Scorecard as Card, Verdict } from "@/lib/types";
import { AlertTriangle, CheckCircle2, CircleDashed } from "lucide-react";

const VERDICT = {
  ready: { label: "Ready", tone: "teal", icon: CheckCircle2, color: "text-teal-700" },
  check: { label: "Check", tone: "amber", icon: AlertTriangle, color: "text-amber-700" },
  incomplete: { label: "Incomplete", tone: "red", icon: CircleDashed, color: "text-red-700" },
} as const;

const REASON: Record<Verdict["reasons"][number]["code"], [string, string]> = {
  no_positions: [
    "No holdings read yet: upload a statement of assets.",
    "No holdings read yet: upload a statement of assets.",
  ],
  unvalued_positions: ["{n} holding has no value.", "{n} holdings have no value."],
  unknown_costs: ["{n} cost is not determined.", "{n} costs are not determined."],
  open_requests: ["{n} document to ask for.", "{n} documents to ask for."],
  review_points: ["{n} important point to review.", "{n} important points to review."],
  unchecked_figures: ["{n} figure not yet confirmed by a person.", "{n} figures not yet confirmed by a person."],
  above_amount: [
    "{n} figure above your firm's limit not yet confirmed.",
    "{n} figures above your firm's limit not yet confirmed.",
  ],
};

function headline(v: Verdict): string {
  if (v.status === "ready") return t("Ready: nothing open. A person still approves the report.");
  if (v.status === "check") {
    const n = v.reasons
      .filter((r) => ["review_points", "unchecked_figures", "above_amount"].includes(r.code))
      .reduce((sum, r) => sum + r.n, 0);
    return tn("Check {n} point before using these figures", "Check {n} points before using these figures", n);
  }
  return t("Incomplete: the cost shown is a lower bound");
}

/** Short status for lists: Ready, Check, Incomplete. */
export function VerdictBadge({ status }: { status: Verdict["status"] }) {
  return <Badge tone={VERDICT[status].tone}>{t(VERDICT[status].label)}</Badge>;
}

/** One line on top of an analysis: can the automatic result be used, and why not (SC-7.29). */
export function VerdictLine({ v }: { v: Verdict }) {
  const meta = VERDICT[v.status];
  const Icon = meta.icon;
  return (
    <output
      data-tour="score"
      className="flex items-start gap-3 rounded-[var(--radius-card)] border border-line bg-surface px-5 py-3"
    >
      <Icon className={cn("mt-0.5 h-5 w-5 shrink-0", meta.color)} aria-hidden />
      <div className="min-w-0">
        <div className={cn("text-[14px] font-semibold", meta.color)}>{headline(v)}</div>
        {v.reasons.length > 0 && (
          <div className="mt-0.5 text-[13px] text-muted">
            {v.reasons.map((r) => tn(REASON[r.code][0], REASON[r.code][1], r.n)).join(" ")}
          </div>
        )}
      </div>
    </output>
  );
}

export const BAND_LABEL: Record<string, string> = {
  strong: "Strong",
  supported: "Supported",
  indicative: "Indicative",
  weak: "Weak",
  range_only: "Range only",
};

const PART: Record<string, { label: string; help: string }> = {
  coverage: {
    label: "Cost categories evidenced",
    help: "{filled} of {expected} expected cost categories have evidence, {partial} partly. Each one not determined lowers the score.",
  },
  evidence: {
    label: "Cost charged or contractual",
    help: "Share of the known cost read from charges or the client's own contract, not estimated from a KID or price list.",
  },
  checked: {
    label: "Values checked by a person",
    help: "{reviewed} of {facts} values read from the documents were confirmed by a person.",
  },
  valued: {
    label: "Holdings with a value",
    help: "{valued} of {holdings} holdings have a value in the base currency.",
  },
};

/** One line: "Confidence 55 of 100 · Indicative". */
export function confidenceLine(score: number | null, band: string | null): string {
  if (score == null) return t("Confidence not available yet");
  return t("Confidence {score} of 100 · {band}", { score, band: t(BAND_LABEL[band ?? ""] ?? "") });
}

/** How far the cost figures can be trusted, what that is made of, and what would raise it (SC-7.25). */
export function ScorecardFold({ s }: { s: Card }) {
  const c = s.confidence;
  return (
    <Fold title={t("Data confidence")} summary={confidenceLine(c.score, c.band)}>
      <div className="rounded-[var(--radius-card)] border border-line bg-surface px-5 py-4">
        <p className="text-[13px] text-muted">
          {t("The average of the four parts below. It says how sure the cost figure is, not whether the cost is high.")}
        </p>
        <ul className="mt-3 space-y-3">
          {c.components.map((p) => {
            const meta = PART[p.key];
            return (
              <li key={p.key}>
                <div className="flex items-baseline justify-between gap-3 text-[13.5px]">
                  <span className="text-navy-900">{t(meta?.label ?? p.key)}</span>
                  <span className="num font-medium text-navy-900">{p.score == null ? "–" : `${p.score}%`}</span>
                </div>
                <div className="mt-1 h-1.5 rounded-full bg-paper" aria-hidden>
                  <div className="h-1.5 rounded-full bg-teal-600" style={{ width: `${p.score ?? 0}%` }} />
                </div>
                {meta && (
                  <div className="mt-1 text-[12.5px] text-subtle">
                    {t(meta.help, p.detail as Record<string, string | number>)}
                  </div>
                )}
              </li>
            );
          })}
        </ul>
        {s.actions.length > 0 && (
          <div className="mt-4 border-t border-line pt-3">
            <div className="text-[13px] font-medium text-navy-900">{t("What would raise it")}</div>
            <ol className="mt-1.5 list-decimal space-y-1 pl-5 text-[13px] text-muted">
              {s.actions.map((x) => (
                <li key={x.key}>{tm(x.title)}</li>
              ))}
            </ol>
            {s.actions_total > s.actions.length && (
              <div className="mt-1 text-[12.5px] text-subtle">
                {t("and {n} more in the lists below", { n: s.actions_total - s.actions.length })}
              </div>
            )}
          </div>
        )}
      </div>
    </Fold>
  );
}
