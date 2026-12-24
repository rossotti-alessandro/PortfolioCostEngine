/** What the client PDF contains: the section list, this review's own choice, and the PDF itself (SC-8.45). */
import { api, can } from "@/lib/api";
import { getLang, t } from "@/lib/i18n";
import type { Analysis, ReportSections } from "@/lib/types";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import * as pdfjs from "pdfjs-dist";
import workerUrl from "pdfjs-dist/build/pdf.worker.min.mjs?url";
import { useEffect, useRef, useState } from "react";
import { Button, Card, CardHeader, ErrorBox, Field, Spinner, inputCls, scrollable } from "./ui";

pdfjs.GlobalWorkerOptions.workerSrc = workerUrl;

export const SECTIONS: { key: keyof ReportSections; label: string; help?: string }[] = [
  { key: "comparison", label: "Comparison with your proposal" },
  { key: "chart", label: "Chart of the costs" },
  { key: "banks", label: "Cost at each bank", help: "Printed when the client has more than one bank." },
  { key: "products", label: "Cost of each fund and product" },
  { key: "hidden_costs", label: "Hidden costs, item by item" },
  {
    key: "other_funds",
    label: "Saving with other funds",
    help: "Needs the comparison. Printed apart from the like-for-like saving.",
  },
  { key: "documents_needed", label: "Documents to ask for" },
  { key: "glossary", label: "Words explained" },
  { key: "sources", label: "Source of every figure" },
];

export function SectionChecks({
  value,
  onChange,
  disabled,
}: { value: ReportSections; onChange: (v: ReportSections) => void; disabled?: boolean }) {
  return (
    <fieldset disabled={disabled}>
      <legend className="sr-only">{t("Sections in the PDF")}</legend>
      {SECTIONS.map((s) => {
        const off = s.key === "other_funds" && !value.comparison;
        return (
          <label key={s.key} className="flex min-h-11 cursor-pointer items-start gap-2.5 py-1.5 sm:min-h-8">
            <input
              type="checkbox"
              className="mt-0.5 h-4 w-4 accent-teal-600"
              checked={value[s.key] && !off}
              disabled={off}
              onChange={(e) => onChange({ ...value, [s.key]: e.target.checked })}
            />
            <span>
              <span className="block text-[13px] text-ink">{t(s.label)}</span>
              {s.help && <span className="block text-[12px] text-subtle">{t(s.help)}</span>}
            </span>
          </label>
        );
      })}
    </fieldset>
  );
}

/** This review's sections and note to the client. */
export function ReportOptionsCard({ a }: { a: Analysis }) {
  const qc = useQueryClient();
  const saved = { sections: a.report.sections, note: a.report.note };
  const [draft, setDraft] = useState(saved);
  const save = useMutation({
    mutationFn: (b: { sections: ReportSections | null; note: string }) => api.saveReportOptions(a.prospect.id, b),
    onSuccess: (r) => {
      setDraft({ sections: r.sections, note: r.note });
      return qc.invalidateQueries();
    },
  });
  const edit = can("data.write");
  const sectionsChanged = JSON.stringify(draft.sections) !== JSON.stringify(saved.sections);
  const changed = sectionsChanged || draft.note !== saved.note;
  // Only a changed list becomes this review's own: a note alone keeps following the firm.
  const own = sectionsChanged || a.report.own_sections ? draft.sections : null;
  return (
    <Card>
      <CardHeader title={t("What the PDF contains")} />
      <div className="space-y-3 p-4 text-[13px]">
        <SectionChecks
          value={draft.sections}
          onChange={(sections) => setDraft({ ...draft, sections })}
          disabled={!edit}
        />
        <p className="text-[12px] text-subtle">
          {t("Unknown costs, the draft state and what the figures rest on are always printed.")}
        </p>
        <Field
          label={t("Note to the client (optional)")}
          hint={t("Printed first, as you write it. FeeLens does not check it.")}
        >
          <textarea
            className={inputCls}
            rows={4}
            maxLength={1500}
            disabled={!edit}
            value={draft.note}
            onChange={(e) => setDraft({ ...draft, note: e.target.value })}
          />
        </Field>
        {a.approval?.valid && changed && (
          <p className="text-amber-700">{t("Saving cancels the approval: a senior reviewer approves again.")}</p>
        )}
        {save.error && <ErrorBox error={save.error} />}
        {edit && (
          <div className="flex flex-wrap items-center gap-2">
            <Button
              variant="outline"
              disabled={!changed}
              loading={save.isPending}
              onClick={() => save.mutate({ sections: own, note: draft.note })}
            >
              {t("Save report")}
            </Button>
            {a.report.own_sections && (
              <Button variant="ghost" onClick={() => save.mutate({ sections: null, note: draft.note })}>
                {t("Use the firm's sections")}
              </Button>
            )}
          </div>
        )}
      </div>
    </Card>
  );
}

/** The PDF the client receives, page by page, in the app's language. */
export function ReportPreview({ a }: { a: Analysis }) {
  const lang = getLang();
  const file = useQuery({
    // the snapshot covers figures, sections and note; the approval changes the printed state
    queryKey: ["report-preview", a.prospect.id, lang, a.snapshot_hash, a.approval?.valid],
    queryFn: () => api.previewReport(a.prospect.id, lang),
  });
  const [pdf, setPdf] = useState<pdfjs.PDFDocumentProxy | null>(null);
  useEffect(() => {
    if (!file.data) return;
    const task = pdfjs.getDocument({ data: file.data.slice(0), isEvalSupported: false });
    task.promise.then(setPdf).catch(() => {}); // rejected only when a newer file replaces this one
    return () => {
      task.destroy();
    };
  }, [file.data]);
  if (file.error) return <ErrorBox error={file.error} />;
  if (!pdf) return <Spinner label={t("Preparing the PDF")} />;
  return (
    <div className="max-h-[80vh] space-y-3 overflow-auto bg-paper p-3" {...scrollable} data-testid="report-preview">
      {Array.from({ length: pdf.numPages }, (_, i) => (
        <PreviewPage key={i} pdf={pdf} n={i + 1} />
      ))}
    </div>
  );
}

function PreviewPage({ pdf, n }: { pdf: pdfjs.PDFDocumentProxy; n: number }) {
  const canvas = useRef<HTMLCanvasElement>(null);
  useEffect(() => {
    let task: pdfjs.RenderTask | null = null;
    let cancelled = false;
    pdf
      .getPage(n)
      .then((p) => {
        const c = canvas.current;
        if (cancelled || !c) return;
        // drawn at twice the shown width at most, then scaled by CSS: a resize needs no second drawing
        const viewport = p.getViewport({ scale: 2 });
        c.width = viewport.width;
        c.height = viewport.height;
        task = p.render({ canvasContext: c.getContext("2d")!, viewport });
        return task.promise;
      })
      .catch(() => {}); // cancelled by the cleanup below
    return () => {
      cancelled = true;
      task?.cancel();
    };
  }, [pdf, n]);
  return (
    <canvas
      ref={canvas}
      role="img"
      aria-label={t("PDF page {n} of {total}", { n, total: pdf.numPages })}
      className="block h-auto w-full border border-line bg-white"
    />
  );
}
