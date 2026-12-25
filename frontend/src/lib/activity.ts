/** The activity log in plain words, on screen and as CSV (SC-8.47). */
import { type ActivityEvent, ROLE_LABEL, type Role } from "@/lib/api";
import { dateTime, day } from "@/lib/format";
import { t } from "@/lib/i18n";

/** Every action the server writes; activity.test.ts fails when one is missing. */
export const ACTION: Record<string, string> = {
  "auth.login": "Signed in",
  "auth.login_failed": "Failed sign-in",
  "auth.logout": "Signed out",
  "auth.password_changed": "Changed their password",
  "auth.mfa_enabled": "Turned on two-step sign-in",
  "auth.mfa_failed": "Wrong authenticator code",
  "auth.mfa_recovery_used": "Signed in with a recovery code",
  "auth.mfa_recovery_codes_renewed": "Made new recovery codes",
  "document.viewed": "Opened a document",
  "report.downloaded": "Downloaded a client report",
  "report.previewed": "Previewed a client report",
  "report.options": "Changed what a client report contains",
  "report.approved": "Approved a client report",
  "report.returned": "Sent a client review back",
  "user.created": "Added a person",
  "user.updated": "Changed a person's roles or access",
  "user.password_reset": "Reset a password",
  "user.signed_out": "Signed a person out everywhere",
  "audit.viewed": "Opened the activity log",
  "audit.exported": "Downloaded the activity log",
  "settings.changed": "Changed the firm's settings",
  "document.uploaded": "Uploaded a document",
  "document.reread": "Read a document again",
  "document.currency_set": "Chose the currency of a document",
  "document.columns_confirmed": "Named the columns of a holdings table",
  "document.columns_forgotten": "Made the app forget the columns of a holdings table",
  "document.expert_requested": "Asked for a second reading by AI",
  "documents.asked": "Asked the documents a question",
  "upload.virus_found": "Blocked an infected file",
  "document.reclassified": "Changed a document's type",
  "prospect.created": "Started a cost review",
  "prospect.updated": "Edited a cost review",
  "prospect.erased": "Erased a cost review",
  "document.erased": "Deleted a document",
  "client.viewed": "Opened a client",
  "client.assigned": "Changed who can open a client",
  "client.exported": "Exported a client's data",
  "internal.viewed": "Opened internal economics",
  "proposal.saved": "Saved a proposal",
  "request.status": "Updated a document request",
  "request.letter": "Made a request letter",
  "fact.added_by_hand": "Added a figure by hand",
  "fact.accept": "Confirmed a value",
  "fact.correct": "Corrected a value",
  "fact.reset": "Reset a value check",
  "fact.reject": "Rejected a value",
  "crm.contact.created": "Added a contact",
  "crm.contact.viewed": "Opened a contact",
  "crm.contact.updated": "Edited a contact",
  "crm.stage.moved": "Moved a contact to another stage",
  "crm.activity.added": "Added a note, call, meeting or email",
  "crm.cost_review.linked": "Linked a cost review to a contact",
};

/** Contact fields as the contact form names them. */
export const CONTACT_FIELD: Record<string, string> = {
  name: "Name",
  kind: "Type",
  email: "Email",
  phone: "Phone",
  domicile: "Domicile",
  source: "Source",
  owner: "Owner",
  estimated_aum: "Estimated assets",
  currency: "Currency",
  current_banks: "Current banks",
  next_action: "Next action",
  next_action_due: "Due",
  notes: "Notes",
};

const REQUEST: Record<string, string> = { open: "Open", sent: "Sent", waived: "Not needed" };

/** What the action was about, for a person: a name or a state. File hashes and internal ids are left out. */
export function about(e: ActivityEvent): string {
  const d = e.detail ?? {};
  const text = (v: unknown) => (typeof v === "string" ? v : "");
  if (e.action.startsWith("user.")) {
    const after = d.after as { roles?: Role[]; active?: boolean } | undefined;
    const roles = after?.roles ?? (d.roles as Role[] | undefined) ?? [];
    return [
      text(d.username),
      after?.active === false ? t("deactivated") : roles.map((r) => t(ROLE_LABEL[r])).join(", "),
    ]
      .filter(Boolean)
      .join(" · ");
  }
  if (e.action === "client.assigned") {
    const names = (v: unknown, sign: string) => (Array.isArray(v) ? v.map((n) => `${sign}${n}`) : []);
    return [...names(d.added, "+ "), ...names(d.removed, "− ")].join(", ");
  }
  if (e.action === "crm.contact.updated" && Array.isArray(d.fields))
    return d.fields.map((f) => t(CONTACT_FIELD[f] ?? f)).join(", ");
  if (e.action === "request.status") return t(REQUEST[text(d.status)] ?? "");
  const name = e.file || text(d.filename) || text(d.code) || text(d.institution);
  return name === e.review ? "" : name; // the link beside it already names the review
}

/** Entries under their day, newest first, in the reader's own time zone. */
export function byDay(events: ActivityEvent[]): [string, ActivityEvent[]][] {
  const days = new Map<string, ActivityEvent[]>();
  for (const e of events) days.set(day(e.at), [...(days.get(day(e.at)) ?? []), e]);
  return [...days];
}

/** A cell a spreadsheet cannot run as a formula. */
function cell(v: string): string {
  const safe = /^[=+\-@\t\r]/.test(v) ? `'${v}` : v;
  return `"${safe.replaceAll('"', '""')}"`;
}

/** CSV for Excel: semicolons and a byte-order mark, as Swiss and Italian versions expect. */
export function toCsv(events: ActivityEvent[]): string {
  const rows = events.map((e) => [dateTime(e.at), e.user, t(ACTION[e.action] ?? e.action), about(e), e.review ?? ""]);
  const head = [t("Time"), t("Person"), t("Action"), t("About"), t("Cost review")];
  return `\uFEFF${[head, ...rows].map((r) => r.map(cell).join(";")).join("\r\n")}`;
}
