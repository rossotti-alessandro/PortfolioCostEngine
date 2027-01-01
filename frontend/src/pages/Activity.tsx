import { SettingsFrame } from "@/components/SettingsFrame";
import { Button, Card, ErrorBox, Spinner, inputCls } from "@/components/ui";
import { ACTION, about, byDay, toCsv } from "@/lib/activity";
import { type ActivityEvent, activity, activityCheck, auditRole, saveBlob } from "@/lib/api";
import { clock, day } from "@/lib/format";
import { t } from "@/lib/i18n";
import { useInfiniteQuery, useMutation, useQuery } from "@tanstack/react-query";
import { Download, ShieldAlert, ShieldCheck } from "lucide-react";
import { useState } from "react";
import { Link } from "react-router-dom";

const KINDS: [string, string][] = [
  ["", "Everything"],
  ["auth.", "Sign-ins"],
  ["client.viewed", "Who opened a client"],
  ["crm.", "Clients"],
  ["document.", "Documents"],
  ["proposal.", "Proposals"],
  ["report.", "Client reports"],
  ["fact.", "Value checks"],
  ["user.", "People and access"],
  ["settings.", "Settings"],
];

/** Activity log (SC-11.8): who signed in, opened, downloaded or changed what, with a tamper check. */
export default function ActivityPage() {
  const [kind, setKind] = useState("");
  const [user, setUser] = useState("");
  const q = useInfiniteQuery({
    queryKey: ["activity", kind, user],
    queryFn: ({ pageParam }) => activity({ action: kind, user, before: pageParam }),
    initialPageParam: undefined as number | undefined,
    getNextPageParam: (last) => (last.events.length >= 100 ? last.events[last.events.length - 1].id : undefined),
  });
  const { data: check } = useQuery({ queryKey: ["activity-check"], queryFn: activityCheck });
  const events = q.data?.pages.flatMap((p) => p.events) ?? [];
  const people = q.data?.pages[0]?.people ?? (user ? [user] : []);
  const download = useMutation({
    mutationFn: async () => {
      const all: ActivityEvent[] = [];
      for (let before: number | undefined; ; before = all[all.length - 1].id) {
        const page = await activity({ action: kind, user, before, limit: 500, export: true });
        all.push(...page.events);
        if (page.events.length < 500) break;
      }
      saveBlob(new Blob([toCsv(all)], { type: "text/csv;charset=utf-8" }), "activity-log.csv");
    },
  });

  return (
    <SettingsFrame>
      <h2 className="text-[16px] font-semibold text-navy-900">{t("Activity log")}</h2>
      <p className="mt-1 mb-5 max-w-2xl text-[13.5px] text-muted">
        {t("Who signed in, opened, downloaded or changed what. Entries cannot be edited or deleted from the app.")}
      </p>
      <div className="space-y-4">
        {check ? <CheckBanner check={check} /> : <p className="text-[13px] text-muted">{t("Checking the log…")}</p>}
        <div className="flex flex-wrap items-end gap-3">
          <label className="text-[13px] font-medium text-ink">
            {t("Show")}
            <select className={`${inputCls} mt-1 block`} value={kind} onChange={(e) => setKind(e.target.value)}>
              {KINDS.map(([v, l]) => (
                <option key={v} value={v}>
                  {t(l)}
                </option>
              ))}
            </select>
          </label>
          <label className="text-[13px] font-medium text-ink">
            {t("Person")}
            <select className={`${inputCls} mt-1 block`} value={user} onChange={(e) => setUser(e.target.value)}>
              <option value="">{t("Everyone")}</option>
              {people.map((p) => (
                <option key={p}>{p}</option>
              ))}
            </select>
          </label>
          <Button
            variant="outline"
            className="ml-auto"
            loading={download.isPending}
            disabled={!events.length}
            onClick={() => download.mutate()}
          >
            <Download className="h-4 w-4" /> {t("Download CSV")}
          </Button>
        </div>
        {download.error && <ErrorBox error={download.error} />}
        <Card>
          {q.isLoading ? (
            <Spinner />
          ) : q.error ? (
            <ErrorBox error={q.error} />
          ) : !events.length ? (
            <p className="px-5 py-4 text-[13.5px] text-muted">{t("Nothing recorded yet.")}</p>
          ) : (
            byDay(events).map(([d, entries]) => (
              <section key={d} aria-label={d}>
                <h2 className="num border-b border-line bg-paper px-4 py-1.5 text-[12.5px] font-medium text-muted sm:px-5">
                  {d === day(new Date().toISOString()) ? t("Today") : d}
                </h2>
                <ul aria-label={t("Activity")}>
                  {entries.map((e) => (
                    <Row key={e.id} e={e} readsData={auditRole() !== "admin"} />
                  ))}
                </ul>
              </section>
            ))
          )}
        </Card>
        {q.hasNextPage && (
          <Button variant="outline" loading={q.isFetchingNextPage} onClick={() => q.fetchNextPage()}>
            {t("Show older")}
          </Button>
        )}
      </div>
    </SettingsFrame>
  );
}

function CheckBanner({ check }: { check: { ok: boolean; checked: number; deleted: number; problems: unknown[] } }) {
  if (check.ok)
    return (
      <div className="flex items-center gap-2 text-[13px] text-teal-700">
        <ShieldCheck className="h-4 w-4 shrink-0" />
        {t("Tamper check passed. Entries checked: {n}.", { n: check.checked })}
      </div>
    );
  return (
    <div
      role="alert"
      className="flex gap-2.5 rounded-[var(--radius-card)] border border-red-700/25 bg-red-100/60 px-4 py-3 text-[13px] text-red-700"
    >
      <ShieldAlert className="mt-0.5 h-4 w-4 shrink-0" />
      <div>
        <div className="font-medium">{t("The log was changed outside the app.")}</div>
        <div>
          {t("{changed} entries changed or added by hand, {deleted} missing. Tell your administrator.", {
            changed: check.problems.length,
            deleted: check.deleted,
          })}
        </div>
      </div>
    </div>
  );
}

function Row({ e, readsData }: { e: ActivityEvent; readsData: boolean }) {
  // an administrator manages people but does not read client data: no file or bank names for them
  const detail = readsData || e.action.startsWith("user.") ? about(e) : "";
  return (
    <li className="flex flex-wrap items-baseline gap-x-4 gap-y-0.5 border-b border-line px-4 py-2.5 text-[13px] last:border-0 sm:px-5">
      <time className="num w-12 shrink-0 text-muted" dateTime={e.at}>
        {clock(e.at)}
      </time>
      <span className="w-36 shrink-0 truncate font-medium text-ink">{e.user}</span>
      <span className="min-w-0 basis-full sm:flex-1 sm:basis-0">
        {t(ACTION[e.action] ?? e.action)}
        {detail && <span className="break-words text-muted"> · {detail}</span>}
        {e.prospect_id && readsData && (
          <Link
            to={`/p/${e.prospect_id}`}
            className="ml-2 whitespace-nowrap text-teal-700 underline-offset-2 hover:underline"
          >
            {e.review ?? t("Open review")}
          </Link>
        )}
      </span>
    </li>
  );
}
