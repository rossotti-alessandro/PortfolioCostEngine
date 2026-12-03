import { Fold } from "@/components/ui";
import { t, tm } from "@/lib/i18n";
import type { Scorecard as Card } from "@/lib/types";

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
    help: "{filled} of {expected} expected cost categories have evidence, {partial} partly. Each unknown one lowers the score.",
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
    label: "Positions with a value",
    help: "{valued} of {holdings} positions have a value in the base currency.",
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
