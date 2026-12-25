import { api, can } from "@/lib/api";
import { chf, dateTime } from "@/lib/format";
import { t } from "@/lib/i18n";
import type { Analysis } from "@/lib/types";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { CheckCircle2, ShieldCheck, Undo2 } from "lucide-react";
import { useState } from "react";
import { VerdictBadge, confidenceLine } from "./Scorecard";
import { Badge, Button, Card, CardHeader, ErrorBox, inputCls } from "./ui";

/** On every page of a client that a senior sent back, until someone works on it (SC-8.58). */
export function SentBackBanner({ a }: { a: Analysis }) {
  if (!a.approval?.open) return null;
  return (
    <output className="mb-4 flex items-start gap-3 rounded-[var(--radius-card)] border border-amber-700/30 bg-amber-50 px-5 py-3 text-[13.5px]">
      <Undo2 className="mt-0.5 h-4 w-4 shrink-0 text-amber-700" aria-hidden />
      <span className="min-w-0 break-words">
        <span className="font-semibold text-amber-700">{t("Sent back by {user}", { user: a.approval.user })}</span>
        <span className="block text-ink">{a.approval.note}</span>
      </span>
    </output>
  );
}

/** The senior's decision on the score and the figures: approve, or send back with a reason (SC-8.58). */
export function ScoreReviewCard({ a }: { a: Analysis }) {
  const qc = useQueryClient();
  const [note, setNote] = useState("");
  const decide = useMutation({
    mutationFn: (decision: "approved" | "returned") => api.decide(a.prospect.id, decision, note.trim()),
    onSuccess: async () => {
      await qc.invalidateQueries();
      setNote("");
    },
  });
  const d = a.approval;
  const { confidence, verdict } = a.scorecard;
  const ready = verdict.status === "ready";
  const empty = !note.trim();
  return (
    <Card>
      <CardHeader title={t("Approval")} />
      <div className="space-y-3 p-4 text-[13px]">
        <div className="flex flex-wrap items-center gap-2">
          <VerdictBadge status={verdict.status} />
          <span>{confidenceLine(confidence.score, confidence.band)}</span>
        </div>
        {d?.valid ? (
          <div className="flex items-start gap-2 text-green-700">
            <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0" aria-hidden />
            <span>
              {t("Approved by {user}. Any later change to documents, reviews or inputs invalidates the approval.", {
                user: d.user,
              })}
            </span>
          </div>
        ) : d?.decision === "returned" ? (
          <div className="space-y-1.5">
            <Badge tone="amber">
              {t(d.open ? "Sent back by {user}" : "Worked on since it was sent back", { user: d.user })}
            </Badge>
            {!d.open && <p className="break-words">{d.note}</p>}
          </div>
        ) : d ? (
          <Badge tone="amber">{t("Earlier approval no longer valid: figures changed")}</Badge>
        ) : (
          <p className="text-muted">{t("A senior reviewer approves the exact figures shown.")}</p>
        )}
        {d && (
          <p className="num text-[12px] text-subtle">
            {dateTime(d.at)}
            {d.score != null && ` · ${confidenceLine(d.score, d.band)}`}
            {d.cost_known != null && ` · ${t("Known annual cost")} ${chf(d.cost_known)}`}
          </p>
        )}
        {can("report.approve") ? (
          <>
            <label className="block">
              <span className="mb-1 block text-[12.5px] text-muted">
                {ready || d?.valid
                  ? t("Reason (needed to send back)")
                  : t("Reason (needed: this result still has open points)")}
              </span>
              <textarea
                className={`${inputCls} h-auto min-h-16 py-2`}
                rows={2}
                maxLength={1000}
                value={note}
                onChange={(e) => setNote(e.target.value)}
              />
            </label>
            {!d?.valid && (
              <Button
                variant={a.check_plan.to_check.length ? "outline" : "primary"} // figures to check come first
                className="w-full"
                onClick={() => decide.mutate("approved")}
                loading={decide.isPending && decide.variables === "approved"}
                disabled={decide.isPending || (empty && !ready)}
              >
                <ShieldCheck className="h-4 w-4" /> {t("Approve for client use")}
              </Button>
            )}
            <Button
              variant="outline"
              className="w-full"
              onClick={() => decide.mutate("returned")}
              loading={decide.isPending && decide.variables === "returned"}
              disabled={decide.isPending || empty}
            >
              <Undo2 className="h-4 w-4" /> {t("Send back to the analyst")}
            </Button>
            {decide.error && <ErrorBox error={decide.error} />}
          </>
        ) : (
          !d?.valid && <p className="text-[12.5px] text-subtle">{t("Ask a senior reviewer to approve.")}</p>
        )}
      </div>
    </Card>
  );
}
