import { AskDocuments } from "@/components/AskDocuments";
import { ClientTeamCard } from "@/components/ClientTeam";
import { DocumentCurrency } from "@/components/DocumentCurrency";
import { ClientDataCard, DeleteDocument } from "@/components/Erasure";
import { ManualEntryDialog } from "@/components/ManualEntry";
import { ScanDialog } from "@/components/ScanDialog";
import { PageTitle } from "@/components/Shell";
import { UnreadTables } from "@/components/TableColumns";
import { Badge, Button, Card, CardHeader, Empty, Spinner, type View, ViewSwitch, useView } from "@/components/ui";
import { api, can } from "@/lib/api";
import { docName } from "@/lib/docName";
import { DOC_TYPES, assets, cn, day } from "@/lib/format";
import { t, tm, tn } from "@/lib/i18n";
import { isPhoto, shrinkPhoto } from "@/lib/photos";
import { unreadPages } from "@/lib/tableColumns";
import { isOcrEngine } from "@/lib/trail";
import type { Analysis, DocumentRow } from "@/lib/types";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  AlertTriangle,
  ArrowRight,
  Camera,
  CheckCircle2,
  ChevronRight,
  CircleDashed,
  Clock,
  FileSpreadsheet,
  FileText,
  Loader2,
  PenLine,
  ScanLine,
  UploadCloud,
  XCircle,
} from "lucide-react";
import { Fragment, useEffect, useRef, useState } from "react";
import { Link, useParams, useSearchParams } from "react-router-dom";

/** Files sent at once. The server caps real parallel work at its CPU count; more requests only queue. */
const UPLOADS_AT_ONCE = 3;

export default function DocumentsPage() {
  const pid = Number(useParams().id);
  const qc = useQueryClient();
  const docs = useQuery({ queryKey: ["documents", pid], queryFn: () => api.documents(pid) });
  const analysis = useQuery({ queryKey: ["analysis", pid], queryFn: () => api.analysis(pid) });
  const [rows, setRows] = useState<UploadRow[]>([]);
  const busy = rows.some((r) => r.state === "waiting" || r.state === "reading");
  // Bytes still on their way: the only part that needs this page open (SC-5.15).
  const sending = rows.some((r) => r.state === "waiting" && !r.job_id);
  // One request per file, up to UPLOADS_AT_ONCE at a time (the server reads them in parallel, SC-5.20):
  // each row moves on as its own document finishes, in whatever order that happens.
  const uploadAll = async (all: File[]) => {
    // Refuse what the server would refuse, at once and per file, instead of after a round trip.
    const refused = all.flatMap((f) => {
      const why = refusal(f);
      return why ? [{ filename: f.name, state: "done" as const, status: "rejected", error: why }] : [];
    });
    const files = all.filter((f) => !refusal(f));
    if (refused.length) setRows((r) => [...r, ...refused]);
    if (!files.length) return;
    const start = rows.length + refused.length;
    setRows((r) => [...r, ...files.map((f) => ({ filename: f.name, state: "waiting" as const }))]);
    let next = 0;
    const worker = async () => {
      while (next < files.length) {
        const i = next++;
        const at = start + i;
        const set = (patch: Partial<UploadRow>) =>
          setRows((r) => r.map((row, j) => (j === at ? { ...row, ...patch } : row)));
        set({ state: "reading" });
        try {
          // A photo is shrunk on the device first: much faster on mobile data, same OCR quality.
          const f = isPhoto(files[i]) ? await shrinkPhoto(files[i]).catch(() => files[i]) : files[i];
          // queued on the server: the page can close, the jobs query below moves the row on (SC-5.15)
          const res = (await api.upload(pid, [f], undefined, true)).results[0];
          set(res.job_id ? { state: "waiting", job_id: res.job_id } : { state: "done", ...res });
        } catch (e) {
          set({ state: "done", status: "rejected", error: e instanceof Error ? e.message : String(e) });
        }
        await qc.invalidateQueries({ queryKey: ["documents", pid] });
      }
    };
    await Promise.all(Array.from({ length: Math.min(UPLOADS_AT_ONCE, files.length) }, worker));
    qc.invalidateQueries({ queryKey: ["jobs", pid] });
  };
  // Background reads (SC-5.15): poll while any is queued or running; rows follow their job.
  const jobs = useQuery({
    queryKey: ["jobs", pid],
    queryFn: () => api.jobs(pid),
    refetchInterval: (q) => (q.state.data?.some((j) => j.status === "queued" || j.status === "running") ? 1500 : false),
  });
  const finished = jobs.data?.filter((j) => j.status !== "queued" && j.status !== "running").length ?? 0;
  // biome-ignore lint/correctness/useExhaustiveDependencies: refresh documents and costs when a read finishes
  useEffect(() => {
    if (finished) qc.invalidateQueries({ predicate: (q) => q.queryKey[0] !== "jobs" });
  }, [finished]);
  useEffect(() => {
    const byId = new Map((jobs.data ?? []).map((j) => [j.job_id, j]));
    // Back on the page while files are still being read: show them again.
    const active = (jobs.data ?? []).filter((j) => j.status === "queued" || j.status === "running");
    setRows((rs) => {
      const known = new Set(rs.map((r) => r.job_id));
      const added = active
        .filter((j) => !known.has(j.job_id))
        .map((j) => ({ filename: j.filename, state: "waiting" as const, job_id: j.job_id }));
      return [...rs, ...added.reverse()].map((r) => {
        const j = r.job_id ? byId.get(r.job_id) : undefined;
        if (!j || r.state === "done") return r;
        if (j.status === "queued") return r;
        if (j.status === "running") return { ...r, state: "reading" };
        const doc = docs.data?.find((d) => d.id === j.document_id);
        if (j.status === "done" && !doc) return { ...r, state: "reading" }; // the document list catches up next
        const status = j.status === "done" ? (doc?.status ?? "extracted") : j.status;
        return {
          ...r,
          state: "done",
          status,
          error: j.error ?? undefined,
          document_id: j.document_id ?? undefined,
          doc_type: doc?.doc_type,
        };
      });
    });
  }, [jobs.data, docs.data]);
  const canWrite = can("data.write");
  const dragging = useFileDrag(uploadAll, canWrite);
  const [scanning, setScanning] = useState(false);
  const [params, setParams] = useSearchParams();
  // the phone tab bar's Scan button lands here with ?scan=1: open the camera straight away
  useEffect(() => {
    if (params.get("scan") !== "1") return;
    setScanning(true);
    setParams({}, { replace: true });
  }, [params, setParams]);
  // A phone scan: all pages in one request, stored as one PDF and read in the background like any upload.
  // A failure is thrown back to the dialog, which still holds the photos.
  const saveScan = async (pages: File[], name: string) => {
    const res = (await api.upload(pid, pages, name, true)).results;
    const bad = res.find((x) => x.status === "rejected");
    if (bad) throw new Error(bad.error);
    setRows((r) => [...r, { filename: res[0].filename, state: "waiting", job_id: res[0].job_id }]);
    qc.invalidateQueries({ queryKey: ["jobs", pid] });
  };
  const [view, setView] = useView("documents");
  const [hand, setHand] = useState(false);
  const setType = useMutation({
    mutationFn: ({ id, t }: { id: number; t: string }) => api.setDocType(id, t),
    onSuccess: () => qc.invalidateQueries(),
  });
  return (
    <div>
      {dragging !== null && <DropOverlay n={dragging} />}
      <PageTitle
        title={t("Documents")}
        subtitle={t(
          "Upload everything the prospect has: statements from each bank, annual cost reports, cash statements, fee agreements and product KIDs. Files are processed on this machine only.",
        )}
        actions={
          <span className="flex flex-wrap gap-2">
            <Button needs="data.write" variant="outline" onClick={() => setHand(true)}>
              <PenLine className="h-4 w-4" /> {t("Add by hand")}
            </Button>
            {docs.data?.length ? (
              <Link to={`/p/${pid}/review`}>
                <Button variant={rows.length ? "outline" : "primary"}>{t("Check values")}</Button>
              </Link>
            ) : null}
          </span>
        }
      />
      {hand && <ManualEntryDialog pid={pid} open onOpenChange={setHand} />}
      <div className="grid grid-cols-[minmax(0,1fr)] gap-4 lg:grid-cols-[minmax(0,1fr)_300px]">
        <div className="min-w-0 space-y-4">
          {canWrite && (
            <Dropzone
              onFiles={uploadAll}
              onScan={() => setScanning(true)}
              busy={sending}
              compact={!!docs.data?.length}
              over={dragging !== null}
            />
          )}
          <ScanDialog open={scanning} onOpenChange={setScanning} onSave={saveScan} />
          {rows.length > 0 && (
            <UploadProgress rows={rows} docs={docs.data ?? []} pid={pid} busy={busy} sending={sending} />
          )}
          <Card>
            <CardHeader
              title={t("Uploaded documents")}
              subtitle={t(
                "Type, bank, jurisdiction and dates are detected automatically. Correct the type if it is wrong; the document is re-read.",
              )}
              actions={docs.data?.length ? <ViewSwitch view={view} onChange={setView} /> : undefined}
            />
            {docs.isLoading ? (
              <Spinner />
            ) : !docs.data?.length ? (
              <Empty icon={<FileText className="h-8 w-8" />} title={t("No documents yet")}>
                {t("Drop PDF, Excel or photo files above, or scan paper with the camera.")}
              </Empty>
            ) : (
              <DocList docs={docs.data} pid={pid} view={view} onType={(id, t) => setType.mutate({ id, t })} />
            )}
          </Card>
          {canWrite && docs.data?.length ? <AskDocuments pid={pid} docs={docs.data} /> : null}
        </div>
        <div className="space-y-4">
          <Checklist analysis={analysis.data} docs={docs.data ?? []} />
          <ClientTeamCard pid={pid} />
          {docs.data?.length ? <ClientDataCard pid={pid} /> : null}
        </div>
      </div>
    </div>
  );
}

type UploadRow = {
  filename: string;
  state: "waiting" | "reading" | "done";
  status?: string;
  error?: string;
  doc_type?: string;
  document_id?: number;
  job_id?: number;
};

/** Live list of the files in this upload: each row moves waiting → reading → result, then a next step. */
function UploadProgress({
  rows,
  docs,
  pid,
  busy,
  sending,
}: { rows: UploadRow[]; docs: DocumentRow[]; pid: number; busy: boolean; sending: boolean }) {
  const done = rows.filter((r) => r.state === "done").length;
  const facts = (id?: number) => docs.find((d) => d.id === id)?.fact_count;
  const toCheck = rows.filter((r) => r.status === "needs_review").length;
  return (
    <Card>
      <CardHeader
        title={sending ? t("Uploading files…") : busy ? t("Reading documents…") : t("Upload finished")}
        actions={
          <span className="num text-[12.5px] text-muted">
            {t("{done} of {n} files processed", { done, n: rows.length })}
          </span>
        }
      />
      <div className="mx-5 mb-1 h-1.5 overflow-hidden rounded-full bg-paper" aria-hidden>
        <div className="h-full bg-teal-600 transition-all" style={{ width: `${(done / rows.length) * 100}%` }} />
      </div>
      {busy && (
        <p className="mx-5 mt-2 text-[12.5px] text-muted">
          {sending
            ? t("Keep this page open until every file is uploaded.")
            : t("You can leave this page: reading continues on the server.")}
        </p>
      )}
      <ul className="divide-y divide-line text-[13px]" aria-live="polite">
        {rows.map((r, i) => (
          <li key={i} className="flex flex-wrap items-center justify-between gap-x-3 gap-y-1 px-5 py-2 sm:flex-nowrap">
            <span className="flex min-w-0 basis-full items-center gap-2 sm:basis-auto">
              {r.state === "waiting" ? (
                <Clock className="h-4 w-4 shrink-0 text-subtle" />
              ) : r.state === "reading" ? (
                <Loader2 className="h-4 w-4 shrink-0 animate-spin text-teal-700" />
              ) : r.status === "rejected" ? (
                <XCircle className="h-4 w-4 shrink-0 text-red-700" />
              ) : r.status === "needs_review" ? (
                <AlertTriangle className="h-4 w-4 shrink-0 text-amber-700" />
              ) : (
                <CheckCircle2 className="h-4 w-4 shrink-0 text-teal-700" />
              )}
              <span className="min-w-0 break-all sm:truncate">{r.filename}</span>
            </span>
            <span className="shrink-0">
              {r.state === "waiting" ? (
                <span className="text-subtle">{r.job_id ? t("Queued") : t("Uploading")}</span>
              ) : r.state === "reading" ? (
                <span className="text-teal-700">{t("Reading, classifying, extracting…")}</span>
              ) : r.status === "rejected" ? (
                <Badge tone="red">{r.error}</Badge>
              ) : r.status === "duplicate" ? (
                <Badge>{t("Already uploaded")}</Badge>
              ) : (
                <span className="flex items-center gap-2">
                  <Badge tone={r.status === "needs_review" ? "amber" : "teal"}>
                    {t(DOC_TYPES[r.doc_type ?? "unknown"])}
                  </Badge>
                  <span className="num text-muted">{t("{n} values read", { n: facts(r.document_id) ?? "…" })}</span>
                  {r.status === "needs_review" && <span className="text-amber-700">· {t("check type")}</span>}
                </span>
              )}
            </span>
          </li>
        ))}
      </ul>
      {!busy && (
        <div className="flex flex-wrap items-center justify-between gap-3 border-t border-line px-5 py-3">
          <span className="text-[12.5px] text-muted">
            {toCheck
              ? tn(
                  "{n} document needs a quick check. Next: confirm the values read, each shown on its page.",
                  "{n} documents need a quick check. Next: confirm the values read, each shown on its page.",
                  toCheck,
                )
              : t("Next: confirm the values read, each shown on its page.")}
          </span>
          <span className="flex gap-2">
            <Link to={`/p/${pid}/review`}>
              <Button>
                {t("Check values")} <ArrowRight className="h-4 w-4" />
              </Button>
            </Link>
            <Link to={`/p/${pid}/costs`}>
              <Button variant="outline">{t("See costs")}</Button>
            </Link>
          </span>
        </div>
      )}
    </Card>
  );
}

/** Full height until the first document; then one line, so the list is what the analyst sees. Files can be
 * dropped anywhere on the page (useFileDrag); this box shows where they go and offers the keyboard path. */
function Dropzone({
  onFiles,
  onScan,
  busy,
  compact,
  over,
}: { onFiles: (f: File[]) => void; onScan: () => void; busy: boolean; compact: boolean; over: boolean }) {
  const ref = useRef<HTMLInputElement>(null);
  return (
    <div
      data-tour="upload"
      className={cn(
        "relative flex items-center gap-2 rounded-[var(--radius-card)] border-2 border-dashed transition-colors",
        compact ? "flex-wrap px-5 py-3" : "flex-col justify-center px-6 py-8 text-center",
        over ? "border-teal-600 bg-teal-50" : "border-line-strong bg-surface",
      )}
    >
      <UploadCloud className={cn("shrink-0 text-teal-700", compact ? "h-5 w-5" : "h-8 w-8")} />
      <div className={cn("min-w-0", compact && "min-w-[12rem] flex-1")}>
        <div className={cn("font-semibold text-navy-900", compact ? "text-[13.5px]" : "text-[15px]")}>
          {t(compact ? "Add more documents" : "Drop documents anywhere on this page")}
        </div>
        <div className="text-[12.5px] text-muted">
          {t("PDF (digital or scanned), photos (JPEG, PNG) or XLSX · scans in EN/DE/FR/IT · max 25 MB each")}
        </div>
      </div>
      <input
        ref={ref}
        type="file"
        multiple
        accept=".pdf,.xlsx,.jpg,.jpeg,.png,.heic,.heif,image/*"
        className="sr-only"
        tabIndex={-1} // the button beside it opens it
        aria-label={t("Choose files to upload")}
        onChange={(e) => {
          const files = Array.from(e.target.files ?? []);
          if (files.length) onFiles(files);
          e.target.value = "";
        }}
      />
      <div className={cn("flex max-w-full flex-wrap justify-center gap-2", compact ? "max-sm:w-full" : "mt-2")}>
        <Button variant={compact ? "outline" : "primary"} onClick={() => ref.current?.click()} loading={busy}>
          {t("Choose files")}
        </Button>
        <Button variant="outline" onClick={onScan}>
          <Camera className="h-4 w-4" /> {t("Scan with camera")}
        </Button>
      </div>
    </div>
  );
}

const ACCEPTED = [".pdf", ".xlsx", ".jpg", ".jpeg", ".png", ".heic", ".heif"];
const MAX_MB = 25;

/** Why the server would refuse this file, or null. Same limits as the API (pce.api.ALLOWED, MAX_UPLOAD_BYTES). */
function refusal(f: File): string | null {
  if (!ACCEPTED.some((ext) => f.name.toLowerCase().endsWith(ext)))
    return t("Only PDF, XLSX or photos (JPEG, PNG) can be read");
  if (!isPhoto(f) && f.size > MAX_MB * 1024 * 1024) return t("Larger than {n} MB", { n: MAX_MB });
  return null;
}

/** Files dragged over the window: the number of files while dragging (null otherwise); dropping uploads them. */
function useFileDrag(onFiles: (f: File[]) => void, enabled: boolean): number | null {
  const [n, setN] = useState<number | null>(null);
  const cb = useRef(onFiles);
  cb.current = onFiles;
  useEffect(() => {
    if (!enabled) return;
    let depth = 0; // dragenter/leave fire for every child; count them so the overlay does not flicker
    const isFiles = (e: DragEvent) => !!e.dataTransfer?.types.includes("Files");
    const enter = (e: DragEvent) => {
      if (!isFiles(e)) return;
      e.preventDefault();
      depth += 1;
      setN(e.dataTransfer?.items.length ?? 0);
    };
    const over = (e: DragEvent) => {
      if (isFiles(e)) e.preventDefault(); // allows the drop
    };
    const leave = (e: DragEvent) => {
      if (!isFiles(e)) return;
      depth = Math.max(0, depth - 1);
      if (!depth) setN(null);
    };
    const drop = (e: DragEvent) => {
      if (!isFiles(e)) return;
      e.preventDefault();
      depth = 0;
      setN(null);
      const files = Array.from(e.dataTransfer?.files ?? []);
      if (files.length) cb.current(files);
    };
    window.addEventListener("dragenter", enter);
    window.addEventListener("dragover", over);
    window.addEventListener("dragleave", leave);
    window.addEventListener("drop", drop);
    return () => {
      window.removeEventListener("dragenter", enter);
      window.removeEventListener("dragover", over);
      window.removeEventListener("dragleave", leave);
      window.removeEventListener("drop", drop);
    };
  }, [enabled]);
  return n;
}

function DropOverlay({ n }: { n: number }) {
  return (
    <div
      aria-live="polite"
      className="pce-fade pointer-events-none fixed inset-0 z-50 flex items-center justify-center bg-teal-50/85 p-6 backdrop-blur-[2px]"
    >
      <div className="pce-in flex flex-col items-center gap-3 rounded-[var(--radius-card)] border-2 border-dashed border-teal-600 bg-surface px-10 py-8 text-center shadow-lg">
        <UploadCloud className="h-10 w-10 text-teal-700" aria-hidden />
        <div className="text-[17px] font-semibold text-navy-900">
          {n === 1
            ? t("Drop to add 1 file to this cost review")
            : n > 1
              ? t("Drop to add {n} files to this cost review", { n })
              : t("Drop to add the files to this cost review")}
        </div>
        <div className="text-[13px] text-muted">{t("PDF or XLSX, up to 25 MB each. Read on this machine only.")}</div>
      </div>
    </div>
  );
}

const SHOWN = 6;

const needsCheck = (d: DocumentRow) =>
  d.status === "needs_review" || d.without_currency > 0 || unreadPages(d).length > 0;

function DocStatus({ d }: { d: DocumentRow }) {
  return needsCheck(d) ? (
    <Badge tone="amber" className="relative whitespace-nowrap">
      <AlertTriangle className="h-3 w-3" aria-hidden />
      {t("Needs a check")}
    </Badge>
  ) : (
    <Badge tone="teal" className="relative whitespace-nowrap">
      <CheckCircle2 className="h-3 w-3" aria-hidden />
      {t("Values read")}
    </Badge>
  );
}

function DocIcon({ d }: { d: DocumentRow }) {
  return d.filename.endsWith(".xlsx") ? (
    <FileSpreadsheet className="h-4 w-4 shrink-0 text-teal-700" aria-hidden />
  ) : (
    <FileText className="h-4 w-4 shrink-0 text-navy-700" aria-hidden />
  );
}

/** Who and what the document is, its date and its state; everything else opens under it (table or cards). */
function DocList({
  docs,
  pid,
  view,
  onType,
}: { docs: DocumentRow[]; pid: number; view: View; onType: (id: number, t: string) => void }) {
  const [all, setAll] = useState(false);
  const [open, setOpen] = useState<number | null>(null);
  // Documents that need a check first, so they are never hidden behind "Show all".
  const sorted = [...docs].sort((x, y) => Number(needsCheck(y)) - Number(needsCheck(x)));
  const shown = all ? sorted : sorted.slice(0, SHOWN);
  const toggle = (d: DocumentRow) => {
    const isOpen = open === d.id;
    return {
      "aria-expanded": isOpen,
      title: d.filename,
      onClick: () => setOpen(isOpen ? null : d.id),
    };
  };
  return (
    <div>
      {view === "cards" ? (
        <ul className="divide-y divide-line sm:grid sm:grid-cols-2 sm:gap-3 sm:divide-y-0 sm:p-4 xl:grid-cols-3">
          {shown.map((d) => (
            <li
              key={d.id}
              className={cn(
                "min-w-0 sm:rounded-[var(--radius-card)] sm:border sm:border-line",
                open === d.id && "col-span-full bg-paper",
              )}
            >
              <button
                type="button"
                {...toggle(d)}
                className="flex w-full items-start gap-2.5 rounded-[var(--radius-card)] p-4 text-left hover:bg-paper"
              >
                <DocIcon d={d} />
                <span className="min-w-0 flex-1">
                  <span className="line-clamp-2 break-words text-[13.5px] font-medium leading-snug text-navy-900">
                    {docName(d)}
                  </span>
                  <span className="mt-2 flex items-center justify-between gap-2 text-[12.5px] text-muted">
                    <span className="num">{d.name.date ? day(d.name.date) : t("No date found")}</span>
                    <DocStatus d={d} />
                  </span>
                </span>
              </button>
              {open === d.id && <DocDetails d={d} pid={pid} onType={onType} />}
            </li>
          ))}
        </ul>
      ) : (
        <table className="w-full table-fixed text-[13px]">
          <thead>
            <tr className="whitespace-nowrap border-b border-line text-left text-[12.5px] font-medium text-muted">
              <th className="px-3 py-2 font-medium sm:px-5">{t("Document")}</th>
              <th className="hidden w-[112px] px-3 py-2 font-medium sm:table-cell">{t("Date")}</th>
              <th className="hidden w-[72px] px-3 py-2 text-right font-medium sm:table-cell">{t("Values")}</th>
              <th className="w-[72px] px-3 py-2 font-medium sm:w-[148px]">{t("Status")}</th>
            </tr>
          </thead>
          <tbody>
            {shown.map((d) => (
              <Fragment key={d.id}>
                <tr className={cn("border-b border-line hover:bg-paper", open === d.id && "bg-paper")}>
                  <td className="px-3 py-2 sm:px-5">
                    <button
                      type="button"
                      {...toggle(d)}
                      className="flex w-full min-w-0 items-center gap-2 text-left font-medium text-navy-900"
                    >
                      <ChevronRight
                        className={cn("h-3.5 w-3.5 shrink-0 text-subtle", open === d.id && "rotate-90")}
                        aria-hidden
                      />
                      <DocIcon d={d} />
                      <span className="min-w-0 sm:truncate">{docName(d)}</span>
                    </button>
                  </td>
                  <td className="num hidden truncate px-3 py-2 text-muted sm:table-cell">
                    {d.name.date ? day(d.name.date) : t("Not found")}
                  </td>
                  <td className="num hidden px-3 py-2 text-right sm:table-cell">{d.fact_count}</td>
                  <td className="px-3 py-2">
                    <DocStatus d={d} />
                  </td>
                </tr>
                {open === d.id && (
                  <tr className="border-b border-line bg-paper">
                    <td colSpan={4}>
                      <DocDetails d={d} pid={pid} onType={onType} />
                    </td>
                  </tr>
                )}
              </Fragment>
            ))}
          </tbody>
        </table>
      )}
      {docs.length > SHOWN && (
        <div className="border-t border-line px-5 py-2.5">
          <Button variant="ghost" size="sm" onClick={() => setAll(!all)}>
            {all ? t("Show fewer") : t("Show all {n} documents", { n: docs.length })}
          </Button>
        </div>
      )}
    </div>
  );
}

/** Read a stored file again with the current reader; values a person reviewed stay (SC-8.34). */
function ReadAgain({ d }: { d: DocumentRow }) {
  const qc = useQueryClient();
  const run = useMutation({ mutationFn: () => api.rereadDocument(d.id), onSuccess: () => qc.invalidateQueries() });
  return (
    <span className="inline-flex items-center gap-2">
      <button
        type="button"
        className="text-teal-700 hover:underline disabled:text-subtle"
        disabled={run.isPending}
        onClick={() => run.mutate()}
        title={t("Values a person checked or typed stay as they are.")}
      >
        {run.isPending ? t("Reading again…") : t("Read again")}
      </button>
      {run.data && (
        <span className="font-normal text-muted">
          {t("{n} values read, {k} kept", { n: run.data.read, k: run.data.kept })}
        </span>
      )}
      {run.error && <span className="font-normal text-red-700">{String((run.error as Error).message)}</span>}
    </span>
  );
}

function DocDetails({ d, pid, onType }: { d: DocumentRow; pid: number; onType: (id: number, t: string) => void }) {
  const period = d.profile.period_start
    ? `${day(d.profile.period_start)} → ${day(d.profile.period_end ?? "")}`
    : d.profile.as_of && day(d.profile.as_of);
  return (
    <div className="px-5 pb-3 pt-1">
      <DocumentCurrency d={d} />
      <UnreadTables d={d} />
      <dl className="grid gap-x-6 gap-y-2 pl-6 text-[12.5px] sm:grid-cols-[repeat(auto-fit,minmax(180px,1fr))]">
        <div>
          <dt className="text-subtle">{t("File")}</dt>
          <dd className="mt-0.5 break-all text-ink">{d.filename}</dd>
        </div>
        <div>
          <dt className="text-subtle">{t("Read with")}</dt>
          <dd className="mt-0.5">
            {d.profile.manual ? (
              <Badge>{t("Typed by a person")}</Badge>
            ) : d.profile.engines.some(isOcrEngine) ? (
              <Badge tone="violet">
                <ScanLine className="h-3 w-3" /> OCR
              </Badge>
            ) : d.profile.engines.includes("openpyxl") ? (
              <Badge>{t("Spreadsheet cells")}</Badge>
            ) : (
              <Badge>{t("Digital text")}</Badge>
            )}
            {!d.profile.manual && (
              <span className="num ml-2 text-muted">
                {d.profile.page_count === 1 ? t("1 page") : t("{n} pages", { n: d.profile.page_count })}
              </span>
            )}
          </dd>
        </div>
        <div>
          <dt className="text-subtle">{t("Period or date")}</dt>
          <dd className="num mt-0.5 text-ink">
            {period ?? "–"}
            {d.profile.jurisdiction && <Badge className="ml-1.5">{d.profile.jurisdiction}</Badge>}
          </dd>
        </div>
        <div>
          <dt className="text-subtle">{t("Fingerprint")}</dt>
          <dd className="mt-0.5 font-mono text-muted" title={`sha256 ${d.sha256}`}>
            {d.sha256.slice(0, 12)}
          </dd>
        </div>
        <div>
          <dt className="text-subtle">
            <label htmlFor={`type-${d.id}`}>{t("Document type")}</label>
          </dt>
          <dd className="mt-0.5">
            <select
              id={`type-${d.id}`}
              aria-label={t("Document type for {file}", { file: docName(d) })}
              className="h-8 rounded-[var(--radius-control)] border border-line-strong bg-surface px-2 text-[12.5px]"
              value={d.doc_type}
              disabled={!can("data.write")}
              onChange={(e) => onType(d.id, e.target.value)}
            >
              {Object.entries(DOC_TYPES).map(([k, v]) => (
                <option key={k} value={k}>
                  {t(v)}
                </option>
              ))}
            </select>
            {d.doc_type !== d.detected_type && <span className="ml-2 text-subtle">{t("set manually")}</span>}
          </dd>
        </div>
      </dl>
      {d.profile.warnings.map((w) => (
        <div key={w} className="ml-6 mt-2 flex items-start gap-1 text-[12px] text-amber-700">
          <AlertTriangle className="mt-0.5 h-3 w-3 shrink-0" /> {tm(w)}
        </div>
      ))}
      <div className="ml-6 mt-3 flex flex-wrap items-center gap-4 text-[12.5px] font-medium">
        <Link to={`/p/${pid}/review?doc=${d.id}`} className="text-teal-700 hover:underline">
          {t("Check its values")} →
        </Link>
        {!d.profile.manual && (
          <Link to={`/p/${pid}/documents/${d.id}`} className="text-teal-700 hover:underline">
            {t("How it was processed")} →
          </Link>
        )}
        {!d.profile.manual && can("data.write") && <ReadAgain d={d} />}
        <DeleteDocument d={d} />
      </div>
    </div>
  );
}

function Checklist({ analysis, docs }: { analysis?: Analysis; docs: DocumentRow[] }) {
  const [allFunds, setAllFunds] = useState(false);
  const has = (t: string, inst: string) =>
    docs.some((d) => d.doc_type === t && (d.profile.institution ?? "").includes(inst));
  const funds = analysis?.holdings.filter((h) => ["FUND", "ETF", "STRUCTURED"].includes(h.asset_class)) ?? [];
  const covered = funds.filter((h) =>
    docs.some((d) => (d.doc_type === "kid" || d.doc_type === "termsheet") && h.isin && d.filename.includes(h.isin)),
  );
  const kidIsins = new Set(
    docs
      .filter((d) => d.doc_type === "kid" || d.doc_type === "termsheet")
      .flatMap((d) => d.filename.match(/[A-Z]{2}[A-Z0-9]{9}\d/g) ?? []),
  );
  // missing first: the list is a to-do, and only five rows show until asked (Hick, Miller)
  const hasKid = (f: (typeof funds)[number]) => !!f.isin && kidIsins.has(f.isin);
  const fundRows = [...funds].sort((x, y) => Number(hasKid(x)) - Number(hasKid(y)));
  const shownFunds = allFunds ? fundRows : fundRows.slice(0, 5);
  return (
    <Card className="h-fit">
      <CardHeader
        title={t("What we need")}
        subtitle={t("Per bank and per product. Missing items stay visible in the cost view.")}
      />
      <div className="space-y-4 px-5 py-4 text-[13px]">
        {!analysis?.institutions.length && <p className="text-muted">{t("Upload a statement of assets to start.")}</p>}
        {analysis?.institutions.map((i) => {
          const key = i.name.split(" (")[0];
          return (
            <div key={i.name}>
              <div className="mb-1.5 flex items-center justify-between">
                <span className="font-semibold text-navy-900">{i.name}</span>
                <span className="num text-[12px] text-subtle">{assets(i.assets, !!i.valued, t("Not valued yet"))}</span>
              </div>
              <Item ok={has("portfolio_statement", key)} label={t("Statement of assets")} required />
              <Item ok={has("cost_report", key)} label={t("Annual cost report")} required />
              <Item ok={has("cash_statement", key)} label={t("Cash statement (fee debits)")} />
              <Item
                ok={analysis.checks.some(
                  (c) => c.key.startsWith("tariff:") && c.status === "pass" && c.title.startsWith(i.name),
                )}
                warn={analysis.checks.some((c) => c.title.startsWith(i.name) && c.status === "fail")}
                label={t("Fee agreement / price list (booking entity)")}
              />
            </div>
          );
        })}
        {funds.length > 0 && (
          <div>
            <div className="mb-1.5 flex items-center justify-between">
              <span className="font-semibold text-navy-900">{t("Product documents")}</span>
              <span className="text-[12px] text-subtle">
                {kidIsins.size ? funds.filter((f) => f.isin && kidIsins.has(f.isin)).length : covered.length}/
                {funds.length}
              </span>
            </div>
            {shownFunds.map((f) => (
              <Item key={f.fact_id} ok={hasKid(f)} label={`${f.name}`} sub={f.isin ?? undefined} required />
            ))}
            {fundRows.length > 5 && (
              <button
                type="button"
                onClick={() => setAllFunds(!allFunds)}
                className="mt-1 text-[12.5px] font-medium text-teal-700 hover:underline"
              >
                {allFunds ? t("Show fewer") : t("Show all {n} documents", { n: fundRows.length })}
              </button>
            )}
          </div>
        )}
      </div>
    </Card>
  );
}

function Item({
  ok,
  warn,
  label,
  sub,
  required,
}: { ok: boolean; warn?: boolean; label: string; sub?: string; required?: boolean }) {
  return (
    <div className="flex items-start gap-2 py-1">
      {ok ? (
        <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0 text-teal-700" />
      ) : warn ? (
        <XCircle className="mt-0.5 h-4 w-4 shrink-0 text-red-700" />
      ) : (
        <CircleDashed className={cn("mt-0.5 h-4 w-4 shrink-0", required ? "text-amber-700" : "text-subtle")} />
      )}
      <div className="min-w-0">
        <div className={cn(ok || required ? "text-ink" : "text-muted")}>
          {label}
          {!ok && !required && !warn && <span className="text-subtle"> · {t("optional")}</span>}
          {!ok && required && <span className="text-amber-700"> · {t("missing")}</span>}
          {warn && (
            <span className="text-red-700"> · {t("from another entity of the bank: ask for the right one")}</span>
          )}
        </div>
        {sub && <div className="font-mono text-[11px] text-subtle">{sub}</div>}
      </div>
    </div>
  );
}
