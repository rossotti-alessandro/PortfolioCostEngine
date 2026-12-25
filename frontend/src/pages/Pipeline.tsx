import { PdfEvidence } from "@/components/EvidenceViewer";
import { PageTitle } from "@/components/Shell";
import { Badge, Button, Card, ErrorBox, InfoTip, Spinner } from "@/components/ui";
import { api } from "@/lib/api";
import { docName } from "@/lib/docName";
import { DOC_TYPES, LAYER, chf, cn, num } from "@/lib/format";
import { t, tm, tn } from "@/lib/i18n";
import { isOcrEngine } from "@/lib/trail";
import type { DocumentPipeline, PipelineStage, StageStatus } from "@/lib/types";
import { useQuery } from "@tanstack/react-query";
import { AlertTriangle, CheckCircle2, ChevronDown, CircleDashed, XCircle } from "lucide-react";
import { type ReactNode, useState } from "react";
import { Link, useParams } from "react-router-dom";

/** Title and a plain-language "what happens here" for each stage, in pipeline order. */
const STAGES: Record<string, { title: string; help: string }> = {
  upload: {
    title: "Upload and fingerprint",
    help: "The file is checked (type, size, no macros) and stored on this server. Its digital fingerprint proves later that the figures come from this exact file.",
  },
  read: {
    title: "Reading the text",
    help: "Digital PDFs are read directly, with the position of every word. Scanned pages are read with text recognition (OCR) on this server; those values always need a check by a person.",
  },
  classify: {
    title: "Recognising the document",
    help: "Keywords decide what the document is (statement, cost report, price list, KID…), who issued it, its currency and its dates. You can correct the type on the Documents page.",
  },
  extract: {
    title: "Finding the values",
    help: "Holdings, totals, fees and product costs are read with the page and the exact box where each value is printed. Nothing is invented: a value that is not printed is not extracted.",
  },
  review: {
    title: "Human review",
    help: "An analyst accepts, corrects or rejects each value against the original. Corrections keep their history.",
  },
  validate: {
    title: "Cross-checks",
    help: "Values are checked against each other: holdings add up to the printed total, fees match the price list of the booking bank, cash debits match the cost report.",
  },
  categorize: {
    title: "Cost layers",
    help: "Each cost is placed in its layer (service, custody, trading, funds…). A cost that is already inside another one, such as a management fee inside the fund's ongoing charges, is shown but counted only once.",
  },
  result: {
    title: "Effect on the total",
    help: "What this document adds to the known annual cost. Missing costs stay visible as not determined, never zero.",
  },
};

const STATUS: Record<StageStatus, { label: string; tone: string; Icon: typeof CheckCircle2 }> = {
  ok: { label: "Done", tone: "teal", Icon: CheckCircle2 },
  warn: { label: "Needs a check", tone: "amber", Icon: AlertTriangle },
  fail: { label: "Problem", tone: "red", Icon: XCircle },
  skipped: { label: "Not applicable", tone: "grey", Icon: CircleDashed },
};

const ROLE: Record<string, string> = {
  counted: "Counted in the total",
  included_in_parent: "Already inside another cost: counted once",
  corroborating: "Confirms another figure: not added again",
  not_a_paid_cost: "Information only: not a cost paid",
  unknown: "Amount not determined: not zero",
  one_off: "Paid once: not in the annual total",
};

const REVIEW: Record<string, string> = {
  extracted: "Waiting",
  accepted: "Accepted",
  corrected: "Corrected",
  rejected: "Rejected",
  manual: "Added by hand",
};

/** Steps a person must look at; the finished ones stay behind one button. */
const needsLook = (s: PipelineStage) => s.status === "warn" || s.status === "fail";

export default function PipelinePage() {
  const [showAll, setAll] = useState(false);
  const { id, did } = useParams();
  const q = useQuery({ queryKey: ["pipeline", Number(did)], queryFn: () => api.pipeline(Number(did)) });
  const docs = useQuery({ queryKey: ["documents", Number(id)], queryFn: () => api.documents(Number(id)) });
  if (q.isLoading) return <Spinner />;
  if (q.error || !q.data) return <ErrorBox error={q.error} />;
  const p = q.data;
  const all = showAll || !p.stages.some(needsLook) || p.stages.every(needsLook);
  const named = docs.data?.find((d) => d.id === p.document.id) ?? p.document;
  return (
    <div>
      <PageTitle
        title={t("How this document was processed")}
        subtitle={t("Every step from upload to the cost figure. Open a step for details.")}
        actions={
          <>
            <Link to={`/p/${id}/review?doc=${p.document.id}`}>
              <Button>{t("Check its values")}</Button>
            </Link>
            <Link to={`/p/${id}/documents`}>
              <Button variant="outline">{t("All documents")}</Button>
            </Link>
          </>
        }
      />
      <div className="mb-4 flex flex-wrap items-center gap-2 text-[13px] text-muted">
        <span className="break-words font-semibold text-navy-900">{docName(named)}</span>
        {docName(named) !== p.document.filename && <span className="break-all">{p.document.filename}</span>}
      </div>
      <ol className="space-y-3">
        {p.stages.map((s, i) =>
          all || needsLook(s) ? <StageCard key={s.key} n={all ? i + 1 : undefined} s={s} doc={p.document} /> : null,
        )}
      </ol>
      {!all && (
        <Button variant="outline" className="mt-3" onClick={() => setAll(true)}>
          {tn("Show {n} finished step", "Show {n} finished steps", p.stages.filter((s) => !needsLook(s)).length)}
        </Button>
      )}
    </div>
  );
}

type Doc = DocumentPipeline["document"];

function StageCard({ n, s, doc }: { n?: number; s: PipelineStage; doc: Doc }) {
  const meta = STAGES[s.key] ?? { title: s.key, help: "" };
  const st = STATUS[s.status];
  const vars = s.key === "classify" ? { ...s.vars, type: t(DOC_TYPES[String(s.vars.type)] ?? "") } : s.vars;
  const [open, setOpen] = useState(false);
  const hasMore = s.details.length || s.values?.length || s.checks?.length || s.atoms?.length || s.misses?.length;
  return (
    <li>
      <Card className="px-5 py-4" id={`stage-${s.key}`}>
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div className="flex min-w-0 items-start gap-3">
            {/* no number while finished steps are hidden: "2, 5" would look like missing content */}
            <span className="num mt-0.5 flex h-6 w-6 shrink-0 items-center justify-center rounded-full bg-navy-100 text-[12px] font-semibold text-navy-800">
              {n ?? <st.Icon className="h-3.5 w-3.5" aria-hidden />}
            </span>
            <div className="min-w-0">
              <div className="flex items-center gap-1.5">
                <h3 className="text-[14.5px] font-semibold text-navy-900">{t(meta.title)}</h3>
                {meta.help && <InfoTip>{t(meta.help)}</InfoTip>}
              </div>
              <p className="mt-0.5 text-[13.5px] text-ink">{t(s.summary, vars)}</p>
              {s.looked_for && s.looked_for.length > 0 && (
                <div className="mt-2 flex flex-wrap items-center gap-1.5 text-[12px]">
                  <span className="text-muted">{t("Looked for")}:</span>
                  {s.looked_for.map((l) => (
                    <Badge key={l.label} tone={l.found ? "teal" : "grey"}>
                      {l.found ? (
                        <CheckCircle2 className="h-3 w-3" aria-hidden />
                      ) : (
                        <CircleDashed className="h-3 w-3" aria-hidden />
                      )}
                      {t(l.label)}
                      <span className="sr-only">{l.found ? t("found") : t("not found")}</span>
                    </Badge>
                  ))}
                </div>
              )}
            </div>
          </div>
          <div className="flex shrink-0 items-center gap-2 max-sm:w-full max-sm:pl-9">
            <Badge tone={st.tone}>
              <st.Icon className="h-3 w-3" aria-hidden />
              {t(st.label)}
            </Badge>
          </div>
        </div>
        {s.warnings?.map((w) => (
          <div key={w} className="ml-9 mt-2 flex items-start gap-1.5 text-[12.5px] text-amber-700">
            <AlertTriangle className="mt-0.5 h-3.5 w-3.5 shrink-0" aria-hidden /> {tm(t(w, s.warning_vars))}
          </div>
        ))}
        {hasMore ? (
          <div className="ml-9 mt-2">
            <button
              type="button"
              aria-expanded={open}
              onClick={() => setOpen(!open)}
              className="flex items-center gap-1 text-[12.5px] font-medium text-teal-700 hover:underline"
            >
              <ChevronDown className={cn("h-3.5 w-3.5 transition-transform", open && "rotate-180")} aria-hidden />
              {open ? t("Hide details") : t("Show details")}
            </button>
            {open && (
              <div className="mt-2 rounded-md bg-paper px-3 py-2.5">
                <StageDetails s={s} doc={doc} />
              </div>
            )}
          </div>
        ) : null}
      </Card>
    </li>
  );
}

function StageDetails({ s, doc }: { s: PipelineStage; doc: Doc }) {
  const [active, setActive] = useState<{ id: number; page: number } | null>(null);
  const isPdf = doc.filename.toLowerCase().endsWith(".pdf");
  const facts = useQuery({
    queryKey: ["facts", doc.id],
    queryFn: () => api.facts(doc.id),
    enabled: !!s.values && isPdf,
  });
  return (
    <div className="space-y-3 text-[12.5px]">
      {s.details.length > 0 && (
        <dl className="grid grid-cols-[minmax(0,180px)_1fr] gap-x-4 gap-y-1">
          {s.details.map((d) => (
            <div key={d.label} className="contents">
              <dt className="text-muted">{pageLabel(d.label)}</dt>
              <dd className="break-all font-mono text-[12px] text-ink">{d.value}</dd>
            </div>
          ))}
        </dl>
      )}
      {s.values && isPdf && facts.data && facts.data.length > 0 && (
        <div>
          <div className="mb-1.5 font-semibold text-navy-900">{t("Found on the page")}</div>
          <p className="mb-2 text-muted">
            {t("Each box is a value read from the file. Click a box or a row to match them.")}
          </p>
          <PdfEvidence
            docId={doc.id}
            facts={facts.data}
            activeId={active?.id ?? null}
            page={active?.page}
            onSelect={(f) => setActive({ id: f.id, page: f.evidence.page ?? 1 })}
            compact
          />
        </div>
      )}
      {s.values && s.values.length > 0 && (
        <Table head={[t("Value"), t("Where"), t("Read by"), t("Review"), t("Amount")]}>
          {s.values.map((v) => (
            <tr key={v.id} className={cn("border-t border-line", active?.id === v.id && "bg-teal-50")}>
              <td className="py-1 pr-3">
                <button
                  type="button"
                  className="text-left hover:underline"
                  onClick={() => setActive({ id: v.id, page: Number(v.where.slice(2)) || 1 })}
                >
                  {v.label}
                </button>
              </td>
              <td className="py-1 pr-3 font-mono text-[11.5px] text-subtle">{v.where}</td>
              <td className="py-1 pr-3 text-muted">
                {isOcrEngine(v.engine) ? "OCR" : v.engine === "openpyxl" ? t("cell") : t("text")}
                {v.confidence !== null && v.confidence < 1 && ` · ${Math.round(v.confidence * 100)}%`}
              </td>
              <td className="py-1 pr-3 text-muted">{t(REVIEW[v.status] ?? v.status)}</td>
              <td className="num py-1 text-right whitespace-nowrap">
                {v.value === null ? "–" : num(v.value, 2)} {v.currency ?? ""}
              </td>
            </tr>
          ))}
        </Table>
      )}
      {s.misses && s.misses.length > 0 && (
        <div>
          <div className="mb-1 font-semibold text-navy-900">{t("Cost lines not read")}</div>
          <p className="mb-1.5 text-muted">
            {t(
              "These lines name a fee and print a rate or amount, but no value was taken from them. Check whether they apply.",
            )}
          </p>
          <ul className="space-y-1">
            {s.misses.map((m) => (
              <li key={`${m.page}-${m.bbox.join()}`} className="flex gap-3">
                <span className="font-mono text-[11.5px] text-subtle">p.{m.page}</span>
                <span className="text-ink">{m.text}</span>
              </li>
            ))}
          </ul>
        </div>
      )}
      {s.checks?.map((c) => (
        <div key={c.title} className="flex items-start gap-2">
          {c.status === "pass" ? (
            <CheckCircle2 className="mt-0.5 h-3.5 w-3.5 shrink-0 text-teal-700" aria-label={t("Passed")} />
          ) : c.status === "fail" ? (
            <XCircle className="mt-0.5 h-3.5 w-3.5 shrink-0 text-red-700" aria-label={t("Problem")} />
          ) : (
            <AlertTriangle className="mt-0.5 h-3.5 w-3.5 shrink-0 text-amber-700" aria-label={t("Needs a check")} />
          )}
          <div>
            <div className="text-ink">{tm(c.title)}</div>
            <div className="text-muted">{tm(c.detail)}</div>
          </div>
        </div>
      ))}
      {s.atoms && s.atoms.length > 0 && (
        <Table head={[t("Cost"), t("Layer"), t("How it counts"), t("Per year")]}>
          {s.atoms.map((a) => (
            <tr key={`${a.label}-${a.fee_label}`} className="border-t border-line align-top">
              <td className="py-1 pr-3">
                <div>{a.fee_label}</div>
                <div className="text-[11.5px] text-subtle">{tm(a.formula ?? "")}</div>
              </td>
              <td className="py-1 pr-3">{t(LAYER[a.layer]?.short ?? a.layer)}</td>
              <td className="py-1 pr-3">{t(ROLE[a.role] ?? a.role)}</td>
              <td className="num py-1 text-right">{a.amount === null ? t("unknown") : chf(a.amount)}</td>
            </tr>
          ))}
        </Table>
      )}
    </div>
  );
}

/** Backend sends "Page 3": translate the word, keep the number. */
function pageLabel(label: string): string {
  const m = /^Page (\d+)$/.exec(label);
  return m ? t("Page {n}", { n: m[1] }) : t(label);
}

function Table({ head, children }: { head: string[]; children: ReactNode }) {
  return (
    <div className="overflow-x-auto">
      <table className="w-full">
        <thead>
          <tr className="text-left text-[12.5px] font-medium text-muted">
            {head.map((h, i) => (
              <th
                key={h}
                className={i === head.length - 1 ? "pb-1 pr-3 text-right font-medium" : "pb-1 pr-3 font-medium"}
              >
                {h}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>{children}</tbody>
      </table>
    </div>
  );
}
