import { Badge, Card, CardHeader, ErrorBox, Fold, Spinner } from "@/components/ui";
import { firmSettings } from "@/lib/api";
import { dateTime } from "@/lib/format";
import { t, tn } from "@/lib/i18n";
import type { StatusGroup, StatusItem } from "@/lib/types";
import { useQuery } from "@tanstack/react-query";
import { AlertTriangle, Check, Minus } from "lucide-react";

const GROUPS: { key: StatusGroup; title: string }[] = [
  { key: "health", title: "Running now" },
  { key: "protection", title: "Protection" },
  { key: "privacy", title: "What leaves this server" },
];

/** Label, then what it means for the firm. Keys come from pce.system_status. */
export const TEXT: Record<string, [string, string]> = {
  database: ["Database", "Client files and results are saved."],
  reading_queue: ["Reading queue", "No document has been waiting for more than 30 minutes."],
  disk: ["Free disk space", "At least 1 GB is free."],
  ocr: ["Scan reading", "Scanned documents can be read."],
  response_time: ["Response time", "95 of 100 answers were at least this fast since the last restart."],
  errors_24h: ["Errors in the last 24 hours", "Failed requests and documents that could not be read."],
  reading_time: ["Time to read a document", "From upload to values, the middle one of the last 50 files."],
  last_backup: ["Last backup", "Written and checked on this server."],
  two_step_required: ["Two-step sign-in for everyone", "Each person needs a code from their phone to sign in."],
  idle_sign_out: ["Automatic sign-out", "Time without activity before a person is signed out."],
  virus_scan: ["Virus scan of uploads", "Every uploaded file is scanned before it is read."],
  error_alerts: ["Error alerts", "A message goes to your support chat when something fails."],
  retention: [
    "Deletion of old reviews",
    "Reviews of prospects who did not become clients are deleted after this time without activity.",
  ],
  external_ai: ["External AI", "Off: no document content leaves this server."],
  isin_lookup: ["Public security registers", "Only the ISIN is sent, never quantities, values or names."],
  fx_lookup: ["Official exchange rates", "Only the currency and the date are sent."],
  scan_reader: ["Reader for scans", "The program that reads scanned pages and photos."],
  scan_languages: ["Languages for scans", "Languages the scan reader knows."],
  table_model: ["Table model", "Finds rows and columns in complex tables."],
  layout_model: ["Page layout model", "Finds titles, tables and text blocks."],
  linker: ["Label model", "Connects each figure to its description."],
  column_model: ["Column model", "Says which column of a holdings table is which."],
  trust_score: ["Probability score", "Estimates how likely each figure is right."],
  vision_model: ["Page image model", "Looks at the page picture as a second opinion."],
  meaning_search: ["Search by meaning", "Finds the right line even when the words differ."],
};

/** The same rows when they need attention: a protection that is off is never described as working (SC-11.40). */
export const ATTENTION: Record<string, string> = {
  database: "The database does not answer. Results may not be saved.",
  reading_queue: "A document has been waiting for more than 30 minutes.",
  disk: "Less than 1 GB is free.",
  ocr: "Scanned documents cannot be read.",
  response_time: "Pages take longer than 3 seconds. The server may be too small or too busy.",
  errors_24h: "Something failed. Details are in the error log on the server.",
  last_backup: "No good backup in the last 36 hours.",
  two_step_required: "A password alone is enough, unless a person turned on their own second step.",
  virus_scan: "Uploaded files are not scanned for viruses yet.",
  error_alerts: "No message is sent when something fails.",
  retention: "Old reviews stay until a person deletes them.",
  external_ai: "On: document content may be sent to an outside AI service.",
  scan_languages: "No language is installed for scans.",
};

const VALUE: Record<string, string> = { rapidocr: "RapidOCR", "tesseract-ocr": "Tesseract" };

const LANGUAGE: Record<string, string> = { eng: "English", ita: "Italian", deu: "German", fra: "French" };

function shown(i: StatusItem): string | null {
  if (!i.value) return null;
  if (i.key === "scan_languages")
    return i.value
      .split(", ")
      .map((l) => t(LANGUAGE[l] ?? l))
      .join(", ");
  if (i.key === "response_time" || i.key === "reading_time") return t("{n} s", { n: i.value });
  if (i.key === "last_backup") return dateTime(i.value);
  if (i.key === "idle_sign_out") return t("{n} minutes", { n: i.value });
  if (i.key === "retention") return t("{n} days", { n: i.value });
  return VALUE[i.value] ?? i.value;
}

function State({ i, health }: { i: StatusItem; health: boolean }) {
  if (i.state === "attention")
    return (
      <Badge tone="amber">
        <AlertTriangle className="h-3 w-3" aria-hidden />
        {shown(i) ?? t(health ? "Problem" : i.key === "external_ai" ? "On" : "Not set up")}
      </Badge>
    );
  const value = shown(i);
  if (value) return <span className="num text-[13px] font-medium text-ink">{value}</span>;
  if (i.key === "reading_time") return <span className="text-[13px] text-muted">{t("No data yet")}</span>;
  return i.state === "on" ? (
    <Badge tone="green">
      <Check className="h-3 w-3" aria-hidden />
      {t(health ? "OK" : "On")}
    </Badge>
  ) : (
    <Badge>
      <Minus className="h-3 w-3" aria-hidden />
      {t("Off")}
    </Badge>
  );
}

/** How this server is set up, read-only: whoever runs the server changes it (SC-11.27). */
export default function ServerSection() {
  const { data, error, isLoading } = useQuery({ queryKey: ["settings", "status"], queryFn: firmSettings.status });
  if (isLoading) return <Spinner />;
  if (error || !data) return <ErrorBox error={error} />;
  const open = [...GROUPS.flatMap((g) => data[g.key]), ...data.reading].filter((i) => i.state === "attention");
  const reading = (
    <Card>
      <Items items={data.reading} />
    </Card>
  );
  return (
    <>
      <p className="text-[14px] font-medium text-navy-900">
        {open.length
          ? tn(
              "{n} point to settle before real client documents",
              "{n} points to settle before real client documents",
              open.length,
            )
          : t("Everything is set up.")}
      </p>
      <p className="text-[13px] text-muted">
        {t("Whoever runs the server changes these. You cannot change them here.")}
      </p>
      {open.length > 0 && (
        <ul className="flex flex-wrap gap-x-4 gap-y-1 text-[13px]">
          {open.map((i) => (
            <li key={i.key}>
              <a
                href={`#${i.key}`}
                className="text-teal-700 underline underline-offset-2 max-sm:inline-block max-sm:py-2"
              >
                {t(TEXT[i.key]?.[0] ?? i.key)}
              </a>
            </li>
          ))}
        </ul>
      )}
      {GROUPS.map((g) => (
        <Card key={g.key}>
          <CardHeader title={t(g.title)} />
          <Items items={data[g.key]} health={g.key === "health"} />
        </Card>
      ))}
      {data.reading.some((i) => i.state === "attention") ? (
        reading // open, so the link above reaches the row
      ) : (
        <Fold title={t("How documents are read")} summary={t("Technical details")}>
          {reading}
        </Fold>
      )}
      <p className="text-[12.5px] text-muted">FeeLens {data.version}</p>
    </>
  );
}

function Items({ items, health = false }: { items: StatusItem[]; health?: boolean }) {
  return (
    <ul>
      {items.map((i) => {
        const [label, help] = TEXT[i.key] ?? [i.key, ""];
        return (
          <li
            key={i.key}
            id={i.key}
            className="scroll-mt-20 target:bg-amber-100/50 flex items-center justify-between gap-4 border-b border-line px-5 py-2.5 last:border-0"
          >
            <div className="min-w-0">
              <div className="text-[13.5px] font-medium text-ink">{t(label)}</div>
              <div className="text-[12.5px] text-muted">{t((i.state === "attention" && ATTENTION[i.key]) || help)}</div>
            </div>
            <div className="max-w-[45%] shrink-0 text-right">
              <State i={i} health={health} />
            </div>
          </li>
        );
      })}
    </ul>
  );
}
