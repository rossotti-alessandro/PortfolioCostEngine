import { SettingsFrame } from "@/components/SettingsFrame";
import { Badge, Button, Card, Dialog, ErrorBox, Field, Spinner, inputCls } from "@/components/ui";
import { type Me, ROLE_HELP, ROLE_LABEL, type Role, type TeamMember, admin } from "@/lib/api";
import { cn, dateTime } from "@/lib/format";
import { t } from "@/lib/i18n";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Copy, KeyRound, LogOut, Plus, UserCheck, UserX } from "lucide-react";
import { useState } from "react";

const ALL: Role[] = ["analyst", "senior", "relationship_manager", "viewer", "admin"];

type Access = "reset" | "signout" | "toggle";

/** Team & access (SC-11.12): who can sign in, with which rights. Admins only; the server checks it too. */
export default function AdminPage() {
  const qc = useQueryClient();
  const me = qc.getQueryData<Me>(["me"]);
  const users = useQuery({ queryKey: ["admin", "users"], queryFn: admin.users });
  const [adding, setAdding] = useState(false);
  const [editing, setEditing] = useState<TeamMember | null>(null);
  const [secret, setSecret] = useState<{ username: string; password: string } | null>(null);
  const done = () => qc.invalidateQueries({ queryKey: ["admin"] });
  const [asking, setAsking] = useState<{ u: TeamMember; what: Access } | null>(null);
  const act = useMutation({
    mutationFn: async ({ u, what }: { u: TeamMember; what: Access }) => {
      if (what === "reset") {
        const r = await admin.resetPassword(u.username);
        setSecret({ username: u.username, password: r.one_time_password });
      } else if (what === "signout") await admin.signOut(u.username);
      else await admin.update(u.username, { active: !u.active });
    },
    onSuccess: () => {
      setAsking(null);
      done();
    },
  });

  return (
    <SettingsFrame>
      <div className="mb-5 flex flex-wrap items-end justify-between gap-3">
        <div>
          <h2 className="text-[16px] font-semibold text-navy-900">{t("Team & access")}</h2>
          <p className="mt-1 max-w-2xl text-[13.5px] text-muted">
            {t("Who can sign in and what they may do. A new role or a deactivation ends the person's open sessions.")}
          </p>
        </div>
        <Button data-tour="people" onClick={() => setAdding(true)}>
          <Plus className="h-4 w-4" /> {t("Add a person")}
        </Button>
      </div>
      <div className="space-y-4">
        <Card>
          {users.isLoading ? (
            <Spinner />
          ) : users.error ? (
            <ErrorBox error={users.error} />
          ) : !users.data?.users.length ? (
            <p className="px-5 py-4 text-[13.5px] text-muted">
              {t("No colleagues yet. Only the emergency administrator can sign in until you add the first person.")}
            </p>
          ) : (
            <ul aria-label={t("People")}>
              {users.data.users.map((u) => (
                <li
                  key={u.username}
                  className="grid grid-cols-[minmax(0,1fr)_auto] items-center gap-x-4 gap-y-2 border-b border-line px-4 py-3 last:border-0 sm:grid-cols-[minmax(0,1fr)_12rem_13rem_auto] sm:px-5"
                >
                  <div className="min-w-0">
                    <div
                      className={cn("text-[14px] font-medium", u.active ? "text-navy-900" : "text-subtle line-through")}
                    >
                      {u.display_name || u.username}
                    </div>
                    <div className="text-[12.5px] text-muted">
                      {u.username}
                      {!u.active && ` · ${t("deactivated")}`}
                      {u.active && u.must_change_password && ` · ${t("has not chosen a password yet")}`}
                    </div>
                  </div>
                  <div className="text-[12.5px] text-muted max-sm:col-span-2 max-sm:row-start-2">
                    <div className="num">
                      {u.live_sessions > 0
                        ? t("Signed in now")
                        : u.last_sign_in
                          ? t("Last sign-in {when}", { when: dateTime(u.last_sign_in) })
                          : t("Never signed in")}
                    </div>
                    <div className={cn(!u.two_step && u.active && "text-amber-700")}>
                      {u.two_step ? t("Two-step sign-in on") : t("Two-step sign-in off")}
                    </div>
                  </div>
                  <div className="flex flex-wrap gap-1 max-sm:col-span-2 max-sm:row-start-3">
                    {u.roles.map((r) => (
                      <Badge key={r} tone={r === "admin" ? "amber" : r === "viewer" ? "grey" : "teal"}>
                        {t(ROLE_LABEL[r])}
                      </Badge>
                    ))}
                  </div>
                  <Button
                    size="sm"
                    variant="outline"
                    className="max-sm:h-11"
                    aria-label={t("Manage {name}", { name: u.username })}
                    onClick={() => setEditing(u)}
                  >
                    {t("Manage")}
                  </Button>
                </li>
              ))}
            </ul>
          )}
        </Card>
        <details className="rounded-[var(--radius-card)] border border-line bg-surface px-5 py-3 text-[13px]">
          <summary className="cursor-pointer font-medium text-navy-900 pointer-coarse:py-3">
            {t("What each role may do")}
          </summary>
          <dl className="mt-2 space-y-1.5">
            {ALL.map((r) => (
              <div key={r}>
                <dt className="inline font-medium text-ink">{t(ROLE_LABEL[r])}: </dt>
                <dd className="inline text-muted">{t(ROLE_HELP[r])}</dd>
              </div>
            ))}
            <p className="pt-1 text-muted">
              {t("A client report is approved by a senior who did not upload documents or correct values in it.")}
            </p>
          </dl>
        </details>
      </div>
      {adding && (
        <PersonDialog
          onClose={() => setAdding(false)}
          onSaved={(r) => {
            if (r) setSecret(r);
            done();
          }}
        />
      )}
      {editing && (
        <PersonDialog
          person={editing}
          self={editing.username === me?.username}
          onClose={() => setEditing(null)}
          onSaved={done}
          onAccess={(what) => {
            act.reset();
            setEditing(null);
            setAsking({ u: editing, what });
          }}
        />
      )}
      {asking && (
        <ConfirmDialog
          {...asking}
          error={act.error}
          pending={act.isPending}
          onClose={() => setAsking(null)}
          onConfirm={() => act.mutate(asking)}
        />
      )}
      {secret && <SecretDialog {...secret} onClose={() => setSecret(null)} />}
    </SettingsFrame>
  );
}

function PersonDialog({
  person,
  self,
  onClose,
  onSaved,
  onAccess,
}: {
  person?: TeamMember;
  self?: boolean;
  onClose: () => void;
  onSaved: (r?: { username: string; password: string }) => void;
  onAccess?: (what: Access) => void;
}) {
  const [username, setUsername] = useState(person?.username ?? "");
  const [name, setName] = useState(person?.display_name ?? "");
  const [roles, setRoles] = useState<Role[]>(person?.roles ?? ["analyst"]);
  const m = useMutation({
    mutationFn: async () => {
      if (person) {
        await admin.update(person.username, { roles, display_name: name });
        return undefined;
      }
      const r = await admin.create({ username, display_name: name, roles });
      return { username: r.username, password: r.one_time_password };
    },
    onSuccess: (r) => {
      onSaved(r);
      onClose();
    },
  });
  return (
    <Dialog
      open
      onOpenChange={(o) => !o && onClose()}
      title={person ? person.display_name || person.username : t("Add a person")}
      description={
        person
          ? t("A role change ends the person's open sessions.")
          : t("They get a one-time password and choose their own at first sign-in.")
      }
    >
      <form
        className="space-y-3"
        onSubmit={(e) => {
          e.preventDefault();
          m.mutate();
        }}
      >
        {!person && (
          <Field label={t("Username")}>
            <input
              className={inputCls}
              value={username}
              onChange={(e) => setUsername(e.target.value.toLowerCase())}
              placeholder="m.rossi"
              autoCapitalize="none"
              required
            />
          </Field>
        )}
        <Field label={t("Full name")}>
          <input className={inputCls} value={name} onChange={(e) => setName(e.target.value)} />
        </Field>
        <fieldset>
          <legend className="mb-1 text-[13px] font-medium text-ink">{t("Roles")}</legend>
          <div className="space-y-1.5">
            {ALL.map((r) => (
              <label key={r} className="flex items-start gap-2 text-[13px]">
                <input
                  type="checkbox"
                  className="mt-0.5 accent-teal-700"
                  checked={roles.includes(r)}
                  disabled={self && r === "admin"}
                  onChange={(e) => setRoles(e.target.checked ? [...roles, r] : roles.filter((x) => x !== r))}
                />
                <span>
                  <span className="font-medium text-ink">{t(ROLE_LABEL[r])}</span>
                  <span className="block text-[12px] text-muted">{t(ROLE_HELP[r])}</span>
                </span>
              </label>
            ))}
          </div>
        </fieldset>
        {m.error && <ErrorBox error={m.error} />}
        <div className="flex justify-end gap-2 pt-1">
          <Button variant="outline" onClick={onClose}>
            {t("Cancel")}
          </Button>
          <Button type="submit" loading={m.isPending} disabled={!roles.length}>
            {person ? t("Save") : t("Add person")}
          </Button>
        </div>
      </form>
      {person && onAccess && (
        <section className="mt-4 border-t border-line pt-3" aria-label={t("Access")}>
          <h3 className="mb-2 text-[13px] font-medium text-ink">{t("Access")}</h3>
          <div className="flex flex-wrap gap-2">
            <Button size="sm" variant="outline" onClick={() => onAccess("reset")}>
              <KeyRound className="h-4 w-4" /> {t("Reset password")}
            </Button>
            {person.live_sessions > 0 && (
              <Button size="sm" variant="outline" onClick={() => onAccess("signout")}>
                <LogOut className="h-4 w-4" /> {t("Sign out everywhere")}
              </Button>
            )}
            {!self && (
              <Button size="sm" variant="outline" onClick={() => onAccess("toggle")}>
                {person.active ? <UserX className="h-4 w-4" /> : <UserCheck className="h-4 w-4" />}
                {person.active ? t("Deactivate") : t("Reactivate")}
              </Button>
            )}
          </div>
        </section>
      )}
    </Dialog>
  );
}

/** Each access action says what the person loses before it runs (SC-8.47). */
function ConfirmDialog({
  u,
  what,
  error,
  pending,
  onClose,
  onConfirm,
}: {
  u: TeamMember;
  what: Access;
  error: unknown;
  pending: boolean;
  onClose: () => void;
  onConfirm: () => void;
}) {
  const name = u.display_name || u.username;
  const [title, text, button] =
    what === "reset"
      ? [
          t("Reset the password of {name}?", { name }),
          t("They are signed out, and their authenticator app is removed. You get a one-time password to give them."),
          t("Reset password"),
        ]
      : what === "signout"
        ? [
            t("Sign {name} out everywhere?", { name }),
            t("They can sign in again with the same password."),
            t("Sign out everywhere"),
          ]
        : u.active
          ? [
              t("Deactivate {name}?", { name }),
              t("They are signed out and can no longer sign in. Their past work and log entries stay."),
              t("Deactivate"),
            ]
          : [t("Reactivate {name}?", { name }), t("They can sign in again with their old password."), t("Reactivate")];
  return (
    <Dialog open onOpenChange={(o) => !o && onClose()} title={title} description={text}>
      {!!error && <ErrorBox error={error} />}
      <div className="mt-2 flex justify-end gap-2">
        <Button variant="outline" onClick={onClose}>
          {t("Cancel")}
        </Button>
        <Button variant={what === "signout" || !u.active ? undefined : "danger"} loading={pending} onClick={onConfirm}>
          {button}
        </Button>
      </div>
    </Dialog>
  );
}

/** The one-time password, shown once. It is never stored in the page or sent anywhere else. */
function SecretDialog({ username, password, onClose }: { username: string; password: string; onClose: () => void }) {
  const [copied, setCopied] = useState(false);
  return (
    <Dialog
      open
      onOpenChange={(o) => !o && onClose()}
      title={t("One-time password for {name}", { name: username })}
      description={t("Give it to the person in private (not by email). It is shown only now.")}
    >
      <div className="flex items-center gap-2">
        <code
          className="num flex-1 rounded-[var(--radius-control)] border border-line bg-paper px-3 py-2 text-[15px]"
          data-testid="one-time-password"
        >
          {password}
        </code>
        <Button
          variant="outline"
          onClick={async () => {
            await navigator.clipboard?.writeText(password).catch(() => undefined);
            setCopied(true);
          }}
        >
          <Copy className="h-4 w-4" /> {copied ? t("Copied") : t("Copy")}
        </Button>
      </div>
      <div className="mt-4 flex justify-end">
        <Button onClick={onClose}>{t("Done")}</Button>
      </div>
    </Dialog>
  );
}
