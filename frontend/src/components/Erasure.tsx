import { api, can } from "@/lib/api";
import { docName } from "@/lib/docName";
import { t } from "@/lib/i18n";
import type { DocumentRow } from "@/lib/types";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { Download, Trash2 } from "lucide-react";
import { useState } from "react";
import { Button, Card, CardHeader, Dialog, ErrorBox, Field, inputCls } from "./ui";

/** A fixed list (server: pce.erasure.Reason): the reason outlives the data, so it must not name anyone. */
const REASONS = {
  prospect_request: "The prospect asked for deletion",
  no_mandate: "No mandate followed",
  retention_expired: "Retention period ended",
  uploaded_by_mistake: "Uploaded by mistake",
} as const;
export type Reason = keyof typeof REASONS;

export function ReasonField({ value, onChange }: { value: Reason; onChange: (r: Reason) => void }) {
  return (
    <Field label={t("Reason")}>
      <select className={inputCls} value={value} onChange={(e) => onChange(e.target.value as Reason)}>
        {Object.entries(REASONS).map(([k, label]) => (
          <option key={k} value={k}>
            {t(label)}
          </option>
        ))}
      </select>
    </Field>
  );
}

/** Delete one document (SC-11.25): seniors only, cannot be undone. */
export function DeleteDocument({ d }: { d: DocumentRow }) {
  const qc = useQueryClient();
  const [open, setOpen] = useState(false);
  const [reason, setReason] = useState<Reason>("uploaded_by_mistake");
  const m = useMutation({
    mutationFn: () => api.eraseDocument(d.id, reason),
    onSuccess: () => {
      setOpen(false);
      return qc.invalidateQueries();
    },
  });
  if (!can("data.erase")) return null;
  return (
    <>
      <button type="button" className="text-red-700 hover:underline" onClick={() => setOpen(true)}>
        {t("Delete document")}
      </button>
      <Dialog
        open={open}
        onOpenChange={setOpen}
        title={t("Delete this document?")}
        description={t(
          "Deletes {file}, its file and the {n} values read from it. Costs are recalculated without it and an approval no longer counts. This cannot be undone. Backups expire on their own schedule.",
          { file: docName(d), n: d.fact_count },
        )}
      >
        <div className="space-y-3">
          <ReasonField value={reason} onChange={setReason} />
          {m.error && <ErrorBox error={m.error} />}
          <div className="flex justify-end gap-2 pt-2">
            <Button variant="outline" onClick={() => setOpen(false)}>
              {t("Cancel")}
            </Button>
            <Button variant="danger" loading={m.isPending} onClick={() => m.mutate()}>
              <Trash2 className="h-4 w-4" /> {t("Delete for good")}
            </Button>
          </div>
        </div>
      </Dialog>
    </>
  );
}

/** Everything held on this client as one ZIP, for an access request (SC-11.25). Seniors only. */
export function ClientDataCard({ pid }: { pid: number }) {
  const m = useMutation({ mutationFn: () => api.exportClient(pid) });
  if (!can("data.export")) return null;
  return (
    <Card>
      <CardHeader
        title={t("Client data")}
        subtitle={t(
          "For a client who asks what you hold: the original files, the values read and the cost result. Notes come in a separate file to check before sending.",
        )}
      />
      <div className="px-5 py-4">
        <Button variant="outline" size="sm" loading={m.isPending} onClick={() => m.mutate()}>
          <Download className="h-4 w-4" /> {t("Export client data")}
        </Button>
        {m.error && <ErrorBox error={m.error} />}
      </div>
    </Card>
  );
}
