import { api, can } from "@/lib/api";
import { t } from "@/lib/i18n";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { Button, Card, CardHeader, ErrorBox } from "./ui";

/** Who may open this client, when the firm limits people to their own clients (SC-11.42). Seniors only. */
export function ClientTeamCard({ pid }: { pid: number }) {
  const qc = useQueryClient();
  const allowed = can("clients.assign");
  const { data } = useQuery({ queryKey: ["team", pid], queryFn: () => api.team(pid), enabled: allowed });
  const [draft, setDraft] = useState<string[] | null>(null);
  const save = useMutation({
    mutationFn: (usernames: string[]) => api.saveTeam(pid, usernames),
    onSuccess: async () => {
      await qc.invalidateQueries();
      setDraft(null);
    },
  });
  if (!allowed || !data?.limited) return null;
  const chosen = draft ?? data.people.filter((p) => p.assigned).map((p) => p.username);
  return (
    <Card>
      <CardHeader
        title={t("Who can open this client")}
        subtitle={t("Senior reviewers and viewers always can. Everyone else needs a tick here.")}
      />
      <div className="px-5 py-4">
        {data.people.length === 0 ? (
          <p className="text-[13px] text-muted">{t("No analyst or relationship manager yet.")}</p>
        ) : (
          <fieldset className="space-y-1">
            <legend className="sr-only">{t("Who can open this client")}</legend>
            {data.people.map((p) => (
              <label
                key={p.username}
                className="flex min-h-8 cursor-pointer items-center gap-2.5 text-[13.5px] max-sm:min-h-11"
              >
                <input
                  type="checkbox"
                  className="accent-teal-600"
                  checked={chosen.includes(p.username)}
                  onChange={(e) =>
                    setDraft(
                      e.target.checked ? [...chosen, p.username] : chosen.filter((username) => username !== p.username),
                    )
                  }
                />
                <span className="min-w-0 break-words">
                  {p.name || p.username}
                  {p.name && <span className="text-muted"> · {p.username}</span>}
                </span>
              </label>
            ))}
          </fieldset>
        )}
        {chosen.length === 0 && (
          <p className="mt-2 text-[12.5px] text-amber-700">
            {t("Nobody is assigned: only senior reviewers and viewers see this client.")}
          </p>
        )}
        {draft && (
          <Button
            variant="outline"
            size="sm"
            className="mt-3"
            loading={save.isPending}
            onClick={() => save.mutate(draft)}
          >
            {t("Save access")}
          </Button>
        )}
        {save.error && <ErrorBox error={save.error} />}
      </div>
    </Card>
  );
}
