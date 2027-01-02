import { Button, Dialog, DialogActions, ErrorBox, Spinner } from "@/components/ui";
import { api, can } from "@/lib/api";
import { cn, day } from "@/lib/format";
import { t } from "@/lib/i18n";
import { giveRole, missingRoles, unreadPages } from "@/lib/tableColumns";
import type { ColumnRole, DocumentRow, TableColumns } from "@/lib/types";
/**
 * A holdings table the app could not read (SC-8.62): a person says once what each column holds, the document
 * is read again, and later statements with the same titles are read the same way.
 */
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { AlertTriangle } from "lucide-react";
import type * as pdfjs from "pdfjs-dist";
import { useEffect, useRef, useState } from "react";
import { drawPage, usePdf } from "./EvidenceViewer";

const ROLES: [ColumnRole, string][] = [
  ["name", "Name of the holding"],
  ["code", "ISIN or other code"],
  ["quantity", "Quantity"],
  ["price", "Price"],
  ["value", "Market value"],
  ["currency", "Currency"],
  ["ignore", "Not needed"],
];
const MARGIN = 0.03; // of the page height, shown above and below the table

/** The line on a document's row; nothing when every table was read by the app itself. */
export function UnreadTables({ d }: { d: DocumentRow }) {
  const [pages, setPages] = useState<number[] | null>(null);
  const named = d.profile.named_tables ?? [];
  const unread = unreadPages(d);
  const line = (list: number[], text: string, action: string, amber?: boolean) =>
    list.length > 0 && (
      <div
        className={cn(
          "mb-3 ml-6 mt-2 flex flex-wrap items-center gap-x-3 gap-y-2 text-[12.5px]",
          amber ? "text-amber-700" : "text-muted",
        )}
      >
        <span className="flex items-center gap-2">
          {amber && <AlertTriangle className="h-3 w-3 shrink-0" aria-hidden />}
          {t(text, { pages: list.join(", ") })}
        </span>
        {can("data.write") && (
          <Button size="sm" variant="outline" onClick={() => setPages(list)}>
            {t(action)}
          </Button>
        )}
      </div>
    );
  return (
    <>
      {line(
        unread,
        "Some holdings wait for your check: confirm what each column holds (page {pages}).",
        "Show the columns",
        true,
      )}
      {line(named, "Table read with the columns a person named (page {pages}).", "Change the columns")}
      <Dialog
        open={!!pages}
        onOpenChange={(o) => !o && setPages(null)}
        title={t("What does each column hold?")}
        description={t("The document is read again, and later statements with the same titles are read the same way.")}
        wide
      >
        {pages && <ColumnsForm docId={d.id} pages={pages} onDone={() => setPages(null)} />}
      </Dialog>
    </>
  );
}

function ColumnsForm({ docId, pages, onDone }: { docId: number; pages: number[]; onDone: () => void }) {
  const qc = useQueryClient();
  const [page, setPage] = useState(pages[0]);
  const [roles, setRoles] = useState<ColumnRole[] | null>(null); // null: as the app proposes
  const [active, setActive] = useState<number | null>(null);
  const table = useQuery({ queryKey: ["columns", docId, page], queryFn: () => api.tableColumns(docId, page) });
  const cols = table.data?.columns ?? [];
  const chosen = roles ?? cols.map((c) => c.role);
  const refresh = () => qc.invalidateQueries({ predicate: (q) => q.queryKey[0] !== "file" });
  const read = useMutation({
    mutationFn: () =>
      api.nameColumns(
        docId,
        page,
        cols.map(({ left, right, title }, i) => ({ left, right, title, role: chosen[i] })),
      ),
    onSuccess: refresh,
  });
  const forget = useMutation({
    mutationFn: async (layout: number) => {
      await api.forgetColumns(layout);
      await api.rereadDocument(docId);
    },
    onSuccess: () => {
      refresh();
      onDone();
    },
  });

  if (read.data) {
    const { before, after, to_review } = read.data;
    return (
      <>
        <p className="text-sm text-ink" aria-live="polite">
          {t("Holdings read in this document: {after} (before: {before}).", { after, before })}{" "}
          {to_review > 0 && t("To check: {n}.", { n: to_review })}
        </p>
        {cols.every((c) => !c.title) && (
          <p className="mt-1 text-[13px] text-muted">
            {t("The table prints no titles, so the columns are used for this document only.")}
          </p>
        )}
        <DialogActions>
          <Button
            variant="ghost"
            loading={forget.isPending}
            onClick={() => read.data && forget.mutate(read.data.layout_id)}
          >
            {t("Undo")}
          </Button>
          <Button onClick={onDone}>{t("Done")}</Button>
        </DialogActions>
        {forget.error && <ErrorBox error={forget.error} />}
      </>
    );
  }

  const missing = missingRoles(chosen, table.data?.needed ?? []);
  const layout = table.data?.layout;
  return (
    <>
      {pages.length > 1 && (
        <label className="mb-3 flex items-center gap-2 text-[13px] text-muted">
          {t("Page")}
          <select
            className="h-9 rounded-[var(--radius-control)] border border-line-strong bg-surface px-2 text-ink"
            value={page}
            onChange={(e) => {
              setPage(Number(e.target.value));
              setRoles(null);
              setActive(null);
            }}
          >
            {pages.map((n) => (
              <option key={n}>{n}</option>
            ))}
          </select>
        </label>
      )}
      {table.isPending && <Spinner label={t("Looking for the columns")} />}
      {table.error && <ErrorBox error={table.error} />}
      {table.data && !cols.length && <p className="text-sm text-muted">{t("No table was found on this page.")}</p>}
      {table.data && cols.length > 0 && (
        <>
          <TablePicture docId={docId} table={table.data} roles={chosen} active={active} />
          <ol className="mt-4 divide-y divide-line">
            {cols.map((c, i) => (
              <li key={c.left} className="flex flex-wrap items-center gap-x-3 gap-y-1.5 py-2">
                <label htmlFor={`column-${i}`} className="min-w-0 flex-1 basis-52 text-[13px]">
                  <span className="font-medium text-ink">
                    {i + 1}. {c.title || t("No title")}
                  </span>
                  <span className="block truncate text-[12.5px] text-muted">{c.samples.join(" · ")}</span>
                </label>
                <select
                  id={`column-${i}`}
                  className="h-11 w-full rounded-[var(--radius-control)] border border-line-strong bg-surface px-2 text-sm text-ink sm:h-9 sm:w-52"
                  value={chosen[i]}
                  onFocus={() => setActive(i)}
                  onBlur={() => setActive(null)}
                  onChange={(e) => setRoles(giveRole(chosen, i, e.target.value as ColumnRole))}
                >
                  {ROLES.map(([r, label]) => (
                    <option key={r} value={r}>
                      {t(label)}
                    </option>
                  ))}
                </select>
              </li>
            ))}
          </ol>
          {layout && (
            <p className="mt-3 text-[12.5px] text-muted">
              {t("Named by {who} on {date}.", { who: layout.by, date: day(layout.at.slice(0, 10)) })}
            </p>
          )}
          {(read.error || forget.error) && <ErrorBox error={read.error ?? forget.error} />}
          <DialogActions>
            {missing && (
              <span className="self-center text-[13px] text-muted sm:mr-auto" aria-live="polite">
                {t("Choose the market value, and the name or the code.")}
              </span>
            )}
            {layout && (
              <Button
                variant="ghost"
                loading={forget.isPending}
                disabled={read.isPending}
                onClick={() => forget.mutate(layout.id)}
              >
                {t("Forget these columns")}
              </Button>
            )}
            <Button onClick={() => read.mutate()} loading={read.isPending} disabled={missing || forget.isPending}>
              {t("Read the table")}
            </Button>
          </DialogActions>
        </>
      )}
    </>
  );
}

/** The table as printed, with its columns outlined and numbered as in the list below it. */
function TablePicture({
  docId,
  table,
  roles,
  active,
}: { docId: number; table: TableColumns; roles: ColumnRole[]; active: number | null }) {
  const pdf = usePdf(docId);
  const wrap = useRef<HTMLDivElement>(null);
  const canvas = useRef<HTMLCanvasElement>(null);
  const [height, setHeight] = useState(0);
  const top = Math.max((table.top ?? 0) - MARGIN * 2, 0); // the titles stand above the first row
  const bottom = Math.min((table.bottom ?? 1) + MARGIN, 1);

  useEffect(() => {
    if (!pdf) return;
    let cancelled = false;
    let task: pdfjs.RenderTask | undefined;
    pdf.getPage(table.page).then((p) => {
      if (cancelled || !wrap.current || !canvas.current) return;
      const scale = wrap.current.clientWidth / p.getViewport({ scale: 1 }).width;
      const vp = p.getViewport({ scale });
      setHeight(vp.height);
      task = drawPage(p, canvas.current, vp);
      task.promise.catch(() => {}); // cancelled when the page changes
    });
    return () => {
      cancelled = true;
      task?.cancel();
    };
  }, [pdf, table.page]);

  return (
    <div className="max-h-[38vh] overflow-y-auto rounded-[var(--radius-control)] border border-line">
      <div
        ref={wrap}
        role="img"
        aria-label={t("The table on page {n}", { n: table.page })}
        className="relative overflow-hidden bg-surface"
        style={{ height: height ? height * (bottom - top) : 160 }}
      >
        {!height && <Spinner label={t("Opening the page")} />}
        <canvas ref={canvas} className="absolute left-0" style={{ top: -height * top }} />
        {height > 0 &&
          table.columns.map((c, i) => (
            <div
              key={c.left}
              className={cn(
                "absolute inset-y-0 border-x",
                active === i
                  ? "border-teal-700 bg-teal-600/25"
                  : roles[i] === "ignore"
                    ? "border-line-strong bg-paper/60"
                    : "border-teal-600 bg-teal-600/10",
              )}
              style={{ left: `${c.left * 100}%`, width: `${(c.right - c.left) * 100}%` }}
            >
              <span className="absolute left-0 top-0 rounded-br bg-navy-900 px-1 text-[11px] leading-4 text-white">
                {i + 1}
              </span>
            </div>
          ))}
      </div>
    </div>
  );
}
