import { PageTitle } from "@/components/Shell";
import { SourceCrop } from "@/components/SourceCrop";
import { TraceDialog, type TraceTarget } from "@/components/Trace";
import { Badge, Button, Card, CardHeader, ErrorBox, Spinner } from "@/components/ui";
import { api, can } from "@/lib/api";
import { docName, placeName } from "@/lib/docName";
import { LAYER, chf, cn, num } from "@/lib/format";
import { t, tm, tn } from "@/lib/i18n";
import type { Analysis, CheckLine, CheckPlan } from "@/lib/types";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Check, CheckCircle2, ChevronRight } from "lucide-react";
import { useState } from "react";
import { Link } from "react-router-dom";

const REASON: Record<string, string> = {
  flagged: "The automatic checks could not confirm it",
  scanned: "Read from a scan or photo",
  low_confidence: "Low reading confidence",
  low_score: "Below the measured accuracy limit",
  sources_disagree: "Two documents disagree",
  no_source: "No source line found",
  large_share: "Large part of the total",
  policy: "Your firm checks every figure",
  above_amount: "Above your firm's limit",
};

const areaName = (key: string) => (key === "positions" ? t("Positions") : t(LAYER[key]?.name ?? key));

/** Check values, first screen: only the figures a person has to accept, area by area (SC-8.40). */
export default function CheckPlanPage({ pid, firstDoc }: { pid: number; firstDoc: number }) {
  const q = useQuery({ queryKey: ["analysis", pid], queryFn: () => api.analysis(pid) });
  const [area, setArea] = useState<string | null>(null);
  const [trace, setTrace] = useState<TraceTarget | null>(null);
  if (q.isLoading) return <Spinner label={t("Calculating")} />;
  if (q.error || !q.data) return <ErrorBox error={q.error ?? "no data"} />;
  const a = q.data;
  const plan = a.check_plan;
  // An area that was just finished has nothing left to filter: fall back to all of them.
  const shown = plan.to_check.some((x) => x.area === area) ? area : null;
  return (
    <div className="mx-auto w-full max-w-[1376px] space-y-4 py-6">
      <PageTitle
        title={t("Check values")}
        subtitle={t(
          "Only the figures behind the result that need a person. The others passed the automatic checks or were accepted already.",
        )}
        actions={
          <Link to={`/p/${pid}/review?doc=${firstDoc}`}>
            <Button variant="outline">{t("All values by document")}</Button>
          </Link>
        }
      />
      <Summary plan={plan} />
      <div className="grid items-start gap-4 lg:grid-cols-[minmax(0,1fr)_320px]">
        <Queue
          pid={pid}
          lines={plan.to_check.filter((x) => !shown || x.area === shown)}
          onOpen={(x) => setTrace(target(a, x))}
        />
        <div className="space-y-4">
          <Areas a={a} area={shown} onPick={(k) => setArea(k === shown ? null : k)} />
          <UnreadPages a={a} />
        </div>
      </div>
      <TraceDialog root={trace} onClose={() => setTrace(null)} />
    </div>
  );
}

function target(a: Analysis, x: CheckLine): TraceTarget {
  const atom = a.current.atoms.find((y) => y.id === x.key);
  return atom ? { kind: "atom", atom, ledger: a.current } : { kind: "source", title: x.label, evidence: x.evidence };
}

function Summary({ plan }: { plan: CheckPlan }) {
  const n = plan.to_check.length;
  const pct = plan.covered_pct;
  return (
    <Card className="px-6 py-5" data-tour="checks">
      <div className="flex flex-wrap items-baseline justify-between gap-x-6 gap-y-2">
        <h3 className={cn("text-[26px] font-semibold leading-tight", n ? "text-navy-900" : "text-teal-700")}>
          {n ? tn("{n} figure to check", "{n} figures to check", n) : t("Nothing left to check")}
        </h3>
        {plan.accuracy != null && (
          <span className="text-[13.5px] text-muted">
            {t("Expected accuracy of the figures")}{" "}
            <span className="num font-semibold text-navy-900">{t("about {pct}%", { pct: plan.accuracy })}</span>
          </span>
        )}
      </div>
      {pct != null && (
        <>
          <p className="mt-1 text-[13.5px] text-muted">
            {t(
              "{pct}% of the known cost needs no further check. {passed} figures passed the automatic checks, {confirmed} were accepted by a person.",
              { pct, passed: plan.passed, confirmed: plan.confirmed },
            )}
          </p>
          <div className="mt-3 h-2 overflow-hidden rounded-full bg-paper" aria-hidden>
            <div className="h-full bg-teal-600" style={{ width: `${pct}%` }} />
          </div>
        </>
      )}
    </Card>
  );
}

/** Pages that print rates but gave no figure: the only place where a missed fee is likely (SC-17.24). */
function UnreadPages({ a }: { a: Analysis }) {
  const docs = a.documents.filter((d) => d.unread_pages.length);
  if (!docs.length) return null;
  return (
    <Card>
      <CardHeader
        title={t("Pages to read by eye")}
        subtitle={t("They print rates, but no figure was read from them. A fee may be missing.")}
      />
      <ul className="divide-y divide-line text-[13px]">
        {docs.map((d) => (
          <li key={d.id}>
            <Link to={`/p/${a.prospect.id}/documents/${d.id}`} className="block px-5 py-2.5 hover:bg-paper">
              <span className="block font-medium text-ink">{docName(d)}</span>
              <span className="num block text-[12.5px] text-muted">
                {tn("Page {pages}", "Pages {pages}", d.unread_pages.length, { pages: d.unread_pages.join(", ") })}
              </span>
            </Link>
          </li>
        ))}
      </ul>
    </Card>
  );
}

function Areas({ a, area, onPick }: { a: Analysis; area: string | null; onPick: (k: string) => void }) {
  return (
    <Card>
      <CardHeader title={t("By area")} />
      <ul className="divide-y divide-line">
        {a.check_plan.areas.map((x) => (
          <li key={x.key}>
            <button
              type="button"
              aria-pressed={area === x.key}
              disabled={!x.to_check}
              onClick={() => onPick(x.key)}
              className={cn(
                "flex min-h-11 w-full items-center justify-between gap-3 px-5 py-2.5 text-left text-[13px] enabled:hover:bg-paper",
                area === x.key && "bg-teal-50",
              )}
            >
              <span className="min-w-0">
                <span className="block font-medium text-ink">{areaName(x.key)}</span>
                {Number(x.amount) > 0 && <span className="num block text-[12.5px] text-muted">{chf(x.amount)}</span>}
              </span>
              <span className="flex shrink-0 flex-col items-end gap-1">
                {x.to_check > 0 ? (
                  <Badge tone="amber">{t("{n} to check", { n: x.to_check })}</Badge>
                ) : (
                  x.figures > 0 && (
                    <Badge tone="teal">
                      <CheckCircle2 className="h-3 w-3" aria-hidden /> {t("Fine")}
                    </Badge>
                  )
                )}
                {x.not_determined > 0 && (
                  <Badge tone="red">
                    {x.key === "positions"
                      ? tn("{n} without a value", "{n} without a value", x.not_determined)
                      : tn("{n} cost not determined", "{n} costs not determined", x.not_determined)}
                  </Badge>
                )}
              </span>
            </button>
          </li>
        ))}
      </ul>
      {a.check_plan.areas.some((x) => x.not_determined > 0) && (
        <p className="border-t border-line px-5 py-3 text-[12.5px] text-muted">
          {t("A cost that is not determined needs a document, not a check.")}{" "}
          <Link to={`/p/${a.prospect.id}/costs`} className="font-medium text-teal-700 hover:underline">
            {t("Documents to ask for")}
          </Link>
        </p>
      )}
    </Card>
  );
}

const SHOWN = 8;

function Queue({ pid, lines, onOpen }: { pid: number; lines: CheckLine[]; onOpen: (x: CheckLine) => void }) {
  const qc = useQueryClient();
  const [open, setOpen] = useState<string | null>(null);
  const [all, setAll] = useState(false);
  const accept = useMutation({
    // One decision per value, in order: each is logged with the person's name, as on the document screen.
    mutationFn: async (x: CheckLine) => {
      for (const id of x.fact_ids) await api.review(id, { action: "accept" });
    },
    onSettled: () => {
      setOpen(null);
      return Promise.all(["analysis", "facts", "history", "audit"].map((k) => qc.invalidateQueries({ queryKey: [k] })));
    },
  });
  if (!lines.length)
    return (
      <Card className="flex flex-col items-start gap-3 px-6 py-6">
        <p className="text-[13.5px] text-ink">
          {t("Every figure behind the result passed the checks or was accepted.")}
        </p>
        <Link to={`/p/${pid}/report`}>
          <Button>{t("Open the report")}</Button>
        </Link>
      </Card>
    );
  // Said once at the top when it holds for every figure, not on each row.
  const allLarge = lines.length > 1 && lines.every((x) => x.reasons.includes("large_share"));
  const current = lines.some((x) => x.key === open) ? open : lines[0].key; // the next one opens by itself
  return (
    <Card>
      <CardHeader
        title={t("Figures to accept")}
        subtitle={
          allLarge
            ? `${t("Compare the figure with its page, then accept it.")} ${t("Every figure below is a large part of the total.")}`
            : t("Compare the figure with its page, then accept it.")
        }
      />
      {accept.error && <ErrorBox error={accept.error} />}
      <ul className="divide-y divide-line">
        {(all ? lines : lines.slice(0, SHOWN)).map((x) => (
          <Row
            key={x.key}
            x={allLarge ? { ...x, reasons: x.reasons.filter((r) => r !== "large_share") } : x}
            open={x.key === current}
            busy={accept.isPending}
            onToggle={() => setOpen(x.key)}
            onAccept={() => accept.mutate(x)}
            onOpen={() => onOpen(x)}
          />
        ))}
      </ul>
      {lines.length > SHOWN && (
        <div className="border-t border-line px-5 py-2.5">
          <Button variant="ghost" size="sm" onClick={() => setAll(!all)}>
            {all ? t("Show fewer") : t("Show all {n} figures", { n: lines.length })}
          </Button>
        </div>
      )}
    </Card>
  );
}

function Row({
  x,
  open,
  busy,
  onToggle,
  onAccept,
  onOpen,
}: { x: CheckLine; open: boolean; busy: boolean; onToggle: () => void; onAccept: () => void; onOpen: () => void }) {
  return (
    <li className={cn("px-5 py-3", open && "bg-paper")}>
      <button
        type="button"
        aria-expanded={open}
        onClick={onToggle}
        className="flex w-full items-start justify-between gap-3 text-left text-[13.5px]"
      >
        <span className="flex min-w-0 gap-2">
          <ChevronRight className={cn("mt-0.5 h-4 w-4 shrink-0 text-subtle", open && "rotate-90")} aria-hidden />
          <span className="min-w-0">
            <span className="block font-medium text-navy-900">{tm(x.label)}</span>
            <span className="block text-[12.5px] text-muted">{x.reasons.map((r) => t(REASON[r] ?? r)).join(". ")}</span>
          </span>
        </span>
        <span className="num shrink-0 font-medium text-navy-900">
          {x.amount == null ? t("Not determined") : chf(x.amount)}
        </span>
      </button>
      {open && (
        <div className="mt-3 space-y-3 pl-6 max-sm:pl-0">
          {x.scaled_days && (
            <p className="text-[12.5px] text-ink">
              {t("Printed for {days} days. {amount} is the same fee for a full year (× 365/{days}).", {
                days: x.scaled_days,
                amount: chf(x.amount ?? "0"),
              })}
            </p>
          )}
          {x.evidence.map((e) => (
            <div key={e.fact_id} className="space-y-1.5">
              <div className="flex flex-wrap items-baseline justify-between gap-2 text-[12.5px]">
                <span className="text-muted">{placeName(e)}</span>
                <span className="num font-medium text-ink">
                  {t("Read as {value}", {
                    value: e.field === "rate_pct" ? `${e.value}%` : `${e.currency ?? ""} ${num(e.value, 2)}`.trim(),
                  })}
                </span>
              </div>
              {e.page && e.bbox ? (
                <SourceCrop docId={e.document_id} page={e.page} bbox={e.bbox} />
              ) : (
                e.snippet && <p className="font-mono text-[12.5px] text-ink">{e.snippet}</p>
              )}
            </div>
          ))}
          <div className="flex flex-wrap gap-2">
            {x.fact_ids.length > 0 && (
              <Button needs="data.write" onClick={onAccept} loading={busy}>
                <Check className="h-4 w-4" /> {t("Accept")}
              </Button>
            )}
            <Button variant="outline" onClick={onOpen}>
              {t(can("data.write") ? "Correct or see the calculation" : "See the calculation")}
            </Button>
          </div>
        </div>
      )}
    </li>
  );
}
