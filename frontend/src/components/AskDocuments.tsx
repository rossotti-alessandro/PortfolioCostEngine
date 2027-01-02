/** Ask the documents (SC-16.5): a question about this cost review gets the printed lines that answer it,
 *  each with its file, page and the box on the page. A written answer is shown only when every number in it
 *  is printed on a cited line; otherwise the lines alone. "Not in the documents" is an answer too. */

import { SourceCrop } from "@/components/SourceCrop";
import { Button, Card, CardHeader, ErrorBox, inputCls } from "@/components/ui";
import { api } from "@/lib/api";
import { docName } from "@/lib/docName";
import { day } from "@/lib/format";
import { t, tm } from "@/lib/i18n";
import type { AskCitation, DocumentRow } from "@/lib/types";
import { useMutation } from "@tanstack/react-query";
import { MessageSquareText } from "lucide-react";
import { type FormEvent, useState } from "react";

export function AskDocuments({ pid, docs }: { pid: number; docs: DocumentRow[] }) {
  const [q, setQ] = useState("");
  const ask = useMutation({ mutationFn: (question: string) => api.ask(pid, question) });
  const submit = (e: FormEvent) => {
    e.preventDefault();
    if (q.trim().length >= 3) ask.mutate(q.trim());
  };
  const a = ask.data;
  const nameOf = (filename: string) => docName(docs.find((d) => d.filename === filename) ?? { filename });
  return (
    <Card>
      <CardHeader
        title={t("Ask the documents")}
        subtitle={t(
          "Searches the uploaded PDFs on this machine and shows the lines that answer, with their page. It never computes a number.",
        )}
      />
      <form onSubmit={submit} className="flex flex-wrap gap-2 px-5 py-4">
        <label htmlFor="ask-docs" className="sr-only">
          {t("Question")}
        </label>
        <input
          id="ask-docs"
          className={`${inputCls} min-w-0 sm:flex-1`}
          value={q}
          onChange={(e) => setQ(e.target.value)}
          maxLength={500}
          placeholder={t("e.g. Custody fee?")}
        />
        <Button
          type="submit"
          variant="outline"
          className="max-sm:w-full"
          loading={ask.isPending}
          disabled={q.trim().length < 3}
        >
          <MessageSquareText className="h-4 w-4" /> {t("Ask")}
        </Button>
      </form>
      {ask.error ? (
        <div className="px-5 pb-4">
          <ErrorBox error={ask.error} />
        </div>
      ) : null}
      {a && (
        <div className="space-y-3 border-t border-line px-5 py-4 text-[13px]" aria-live="polite">
          {a.status === "not_found" ? (
            <p className="text-navy-900">{t("Not found in these documents.")}</p>
          ) : a.answer ? (
            <p className="text-navy-900">{a.answer}</p>
          ) : (
            <p className="text-muted">{t("These lines may answer it. Check them on the page.")}</p>
          )}
          {a.note && <p className="text-[12px] text-muted">{tm(a.note)}</p>}
          {a.citations.length > 0 && (
            <ol className="space-y-2">
              {a.citations.map((c) => (
                <Line
                  key={`${c.document_id}-${c.page}-${c.n}`}
                  c={c}
                  cited={!!a.answer}
                  file={nameOf(c.filename)}
                  of={docs.find((d) => d.id === c.document_id)?.profile}
                />
              ))}
            </ol>
          )}
          {a.not_searchable.length > 0 && (
            <p className="text-[12px] text-muted">
              {t("Not searched (not a PDF): {files}", { files: a.not_searchable.map(nameOf).join(", ") })}
            </p>
          )}
        </div>
      )}
    </Card>
  );
}

/** The document's currency and period: a statement prints them once at the top, not beside each amount (SC-21.6). */
export function basis(p?: Pick<DocumentRow["profile"], "currency" | "period_start" | "period_end">): string {
  return [
    p?.currency && t("Document currency: {currency}", { currency: p.currency }),
    p?.period_start &&
      p.period_end &&
      t("document period: {from} → {to}", { from: day(p.period_start), to: day(p.period_end) }),
  ]
    .filter(Boolean)
    .join(" · ");
}

function Line({ c, cited, file, of }: { c: AskCitation; cited: boolean; file: string; of?: DocumentRow["profile"] }) {
  const [open, setOpen] = useState(false);
  const about = basis(of);
  return (
    <li className="rounded-[var(--radius-control)] border border-line px-3 py-2">
      <div className="flex flex-wrap items-baseline justify-between gap-2">
        <span className="min-w-0 font-mono text-[12px] text-navy-900 [overflow-wrap:anywhere]">
          {cited && `[${c.n}] `}
          {c.text}
        </span>
        <button
          type="button"
          className="min-w-0 text-left text-[12px] text-teal-700 [overflow-wrap:anywhere] hover:underline"
          onClick={() => setOpen((o) => !o)}
        >
          {t("{file}, page {page}", { file, page: c.page })}
        </button>
      </div>
      {about && <p className="mt-1 text-[12px] text-muted">{about}</p>}
      {open && (
        <div className="mt-2">
          <SourceCrop docId={c.document_id} page={c.page} bbox={c.bbox} />
        </div>
      )}
    </li>
  );
}
