import type { QueryClient } from "@tanstack/react-query";
import type { Corners } from "./photos";
import type {
  Analysis,
  AskAnswer,
  ClientTeam,
  DocumentPipeline,
  DocumentRow,
  ExampleInput,
  Fact,
  FirmSettings,
  FirmStats,
  InternalView,
  ManualEntryIn,
  ProposalConfig,
  ProspectRow,
  ReportSections,
  ScannedPage,
  ServerStatus,
  TableColumn,
  TableColumns,
  Taxonomy,
  UploadJob,
} from "./types";

export type Role = "analyst" | "senior" | "relationship_manager" | "viewer" | "admin";

export const ROLE_LABEL: Record<Role, string> = {
  analyst: "Analyst",
  senior: "Senior reviewer",
  relationship_manager: "Relationship manager",
  viewer: "Viewer (read-only)",
  admin: "Admin (people and access)",
};

/** The server's permission table (pce.permissions), sent with the session for the roles this person holds. */
export type Permission =
  | "data.read"
  | "data.write"
  | "data.erase"
  | "data.export"
  | "clients.all"
  | "clients.assign"
  | "internal.read"
  | "report.approve"
  | "users.manage"
  | "audit.read"
  | "settings.read"
  | "settings.edit";

/** What each role may do, in plain words (the server enforces pce.permissions). */
export const ROLE_HELP: Record<Role, string> = {
  analyst: "Prepares cost reviews and works in the CRM.",
  senior: "Like an analyst, plus internal economics and approving client reports.",
  relationship_manager: "Like an analyst, plus internal economics. Cannot approve.",
  viewer: "Sees everything except internal economics. Changes nothing.",
  admin: "Adds people, sets roles, resets passwords. Sees no client data by itself.",
};

export interface Me {
  username: string;
  display_name?: string;
  tenant: string;
  roles: Role[];
  permissions: Partial<Record<Role, Permission[]>>;
  admin: boolean;
  must_change_password?: boolean;
  mfa?: boolean;
  mfa_setup_needed?: boolean;
  recovery_codes_left?: number;
  csrf_token: string;
}

/** Must match pce.security.MFA_REQUIRED: the password was right and the account has an authenticator. */
export const MFA_REQUIRED = "authenticator code required";

export interface TeamMember {
  username: string;
  display_name: string;
  roles: Role[];
  active: boolean;
  must_change_password: boolean;
  created_at: string;
  created_by: string;
  live_sessions: number;
  last_sign_in: string | null;
  two_step: boolean;
}

// The session lives in an HttpOnly cookie the page cannot read. The CSRF token is kept in memory only
// and sent on every request; /api/auth/me hands it out again after a reload.
let csrf = "";
let allowedRoles: Role[] = ["analyst"];
let permissions: Me["permissions"] = {};
let onSignedOut: () => void = () => {};

export function setSession(me: Me | null) {
  csrf = me?.csrf_token ?? "";
  allowedRoles = me?.roles.length ? me.roles : ["analyst"];
  permissions = me?.permissions ?? {};
}

/** Called once by the app: what to do when the server says the session is gone. */
export function onUnauthorized(fn: () => void) {
  onSignedOut = fn;
}

/** Forget the session and every cached answer; the app falls back to the sign-in page. */
export function signedOut(qc: QueryClient) {
  setSession(null);
  qc.setQueryData(["me"], null);
  qc.removeQueries({ predicate: (q) => q.queryKey[0] !== "me" });
}

export function allowedRoleList(): Role[] {
  return allowedRoles;
}

export function getRole(): Role {
  try {
    const r = localStorage.getItem("pce.role") as Role | null;
    if (r && allowedRoles.includes(r)) return r;
  } catch {
    /* storage unavailable: default role */
  }
  // Same default as the server (pce.permissions.active_role).
  return (["analyst", "senior", "relationship_manager", "viewer", "admin"] as Role[]).find((r) =>
    allowedRoles.includes(r),
  ) as Role;
}

/** May the current role do this? Only hides controls: the server checks every request itself. */
export function can(p: Permission): boolean {
  return permissions[getRole()]?.includes(p) ?? false;
}

/** Screens the current role can open; the server refuses their data anyway. The rest is open to everyone. */
export function mayOpen(path: string): boolean {
  if (/^\/(crm|prospects|p)(\/|$)/.test(path)) return can("data.read");
  if (path.startsWith("/admin")) return allowedRoles.includes("admin");
  if (path.startsWith("/activity")) return !!auditRole();
  return true;
}

/** First screen of the current role: people for an administrator, clients for the others. */
export const homePath = () => (can("data.read") ? "/crm" : "/admin");

export function setRole(r: Role) {
  try {
    localStorage.setItem("pce.role", r);
  } catch {
    /* ignore */
  }
}

function headers(extra?: Record<string, string>): Record<string, string> {
  return { "X-Role": getRole(), ...(csrf ? { "X-CSRF-Token": csrf } : {}), ...extra };
}

/** fetch with the session headers; a 401 sends the app back to the sign-in page. */
export async function authFetch(path: string, init?: RequestInit): Promise<Response> {
  const res = await fetch(path, { ...init, headers: headers(init?.headers as Record<string, string>) });
  if (res.status === 401) onSignedOut();
  return res;
}

export class ApiError extends Error {
  status: number;
  constructor(status: number, message: string) {
    super(message);
    this.status = status;
  }
}

async function req<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await authFetch(path, init);
  if (!res.ok) {
    let msg = res.statusText;
    try {
      const j = await res.json();
      msg = typeof j.detail === "string" ? j.detail : JSON.stringify(j.detail);
    } catch {
      /* not json */
    }
    throw new ApiError(res.status, msg);
  }
  return res.json() as Promise<T>;
}

const json = (body: unknown, method = "POST"): RequestInit => ({
  method,
  body: JSON.stringify(body),
  headers: { "Content-Type": "application/json" },
});

export const auth = {
  me: () => req<Me>("/api/auth/me"),
  login: (username: string, password: string, code?: string) =>
    req<Me>("/api/auth/login", json({ username, password, code: code || null })),
  logout: () => req<{ ok: boolean }>("/api/auth/logout", { method: "POST" }),
  changePassword: (current: string, next: string) => req<Me>("/api/auth/password", json({ current, new: next })),
  mfaStart: () =>
    req<{ secret: string; uri: string; proof: string; qr: { size: number; path: string } }>("/api/auth/mfa"),
  /** Turning the authenticator on also returns ten single-use recovery codes, shown once (SC-11.24). */
  mfaFinish: (b: { secret: string; proof: string; code: string }) =>
    req<Me & { recovery_codes: string[] }>("/api/auth/mfa", json(b)),
  newRecoveryCodes: (code: string) => req<{ recovery_codes: string[] }>("/api/auth/mfa/recovery-codes", json({ code })),
};

/** Act in a given role for one call (pages that need a role other than the one picked in "Acting as"). */
const as = (role: Role, init: RequestInit = {}): RequestInit => ({
  ...init,
  headers: { ...(init.headers as Record<string, string>), "X-Role": role },
});

/** Team & access (admin role only, SC-11.12). Always sent as admin, whatever "Acting as" says. */
export const admin = {
  users: () => req<{ users: TeamMember[]; roles: Role[] }>("/api/admin/users", as("admin")),
  create: (b: { username: string; display_name: string; roles: Role[] }) =>
    req<TeamMember & { one_time_password: string }>("/api/admin/users", as("admin", json(b))),
  update: (username: string, b: { roles?: Role[]; active?: boolean; display_name?: string }) =>
    req<TeamMember>(`/api/admin/users/${encodeURIComponent(username)}`, as("admin", json(b, "PATCH"))),
  resetPassword: (username: string) =>
    req<{ username: string; one_time_password: string }>(
      `/api/admin/users/${encodeURIComponent(username)}/reset-password`,
      as("admin", { method: "POST" }),
    ),
  signOut: (username: string) =>
    req<{ ended: number }>(
      `/api/admin/users/${encodeURIComponent(username)}/sign-out`,
      as("admin", { method: "POST" }),
    ),
};

export interface ActivityEvent {
  id: number;
  at: string;
  user: string;
  action: string;
  prospect_id: number | null;
  /** Empty for an administrator, who does not read client data. */
  review?: string | null;
  file?: string | null;
  detail: Record<string, unknown>;
}

export interface ActivityCheck {
  ok: boolean;
  checked: number;
  unsealed_history: number;
  other_key: number;
  deleted: number;
  problems: { event_id: number; problem: string }[];
  stable_key: boolean;
}

/** Roles that may change the firm settings (server: permission "settings.edit", SC-11.17). */
const SETTINGS_ROLES: Role[] = ["senior", "admin"];

export function settingsRole(): Role | undefined {
  const cur = getRole();
  return SETTINGS_ROLES.includes(cur) ? cur : SETTINGS_ROLES.find((r) => allowedRoles.includes(r));
}

/** How strict the automatic result is for this firm. Read by every role, changed by senior or admin. */
export const firmSettings = {
  get: () => {
    const role = settingsRole();
    return req<FirmSettings>("/api/settings", role ? as(role) : undefined);
  },
  save: (b: FirmSettings) => {
    const role = settingsRole();
    return req<FirmSettings>("/api/settings", role ? as(role, json(b, "PUT")) : json(b, "PUT"));
  },
  status: () => {
    const role = settingsRole();
    return req<ServerStatus>("/api/settings/status", role ? as(role) : undefined);
  },
};

/** Roles that may read the firm's activity log (server: permissions "audit.read"), the one that sees most first. */
const AUDIT_ROLES: Role[] = ["senior", "viewer", "admin"];

export function auditRole(): Role | undefined {
  const cur = getRole();
  return AUDIT_ROLES.includes(cur) ? cur : AUDIT_ROLES.find((r) => allowedRoles.includes(r));
}

/** The firm's activity log, newest first, with the tamper check (SC-11.8). */
export function activity(q: { user?: string; action?: string; before?: number; limit?: number; export?: boolean }) {
  const params = new URLSearchParams();
  for (const [k, v] of Object.entries(q)) if (v) params.set(k, String(v));
  const role = auditRole();
  return req<{ events: ActivityEvent[]; people: string[] }>(`/api/audit?${params}`, role ? as(role) : undefined);
}

/** Reads the whole log, so the page asks for it apart from the entries. */
export function activityCheck() {
  const role = auditRole();
  return req<ActivityCheck>("/api/audit/check", role ? as(role) : undefined);
}

/** Hand a downloaded answer to the browser as a file. */
async function save(res: Response, name: string) {
  if (!res.ok) throw new ApiError(res.status, "download failed");
  saveBlob(await res.blob(), name);
}

export function saveBlob(blob: Blob, name: string) {
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = name;
  a.click();
  setTimeout(() => URL.revokeObjectURL(url), 2000);
}

export const api = {
  taxonomy: () => req<Taxonomy>("/api/taxonomy"),
  prospects: () => req<ProspectRow[]>("/api/prospects"),
  firmStats: () => req<FirmStats>("/api/firm/stats"),
  eraseProspect: (id: number, confirm: string, reason: string, eraseContact: boolean) =>
    req<Record<string, number>>(
      `/api/prospects/${id}?${new URLSearchParams({ confirm, reason, erase_contact: String(eraseContact) })}`,
      { method: "DELETE" },
    ),
  createProspect: (b: { code: string; label: string; domicile: string }) =>
    req<{ id: number }>("/api/prospects", json(b)),
  patchProspect: (id: number, b: { label?: string; domicile?: string }) =>
    req(`/api/prospects/${id}`, json(b, "PATCH")),
  seed: () => req<{ id: number; documents_added: number }>("/api/demo/seed", { method: "POST" }),
  documents: (id: number) => req<DocumentRow[]>(`/api/prospects/${id}/documents`),
  /** PDF, XLSX or photos. `scanName` stores all photos of this call as one PDF (a phone scan, SC-8.28). */
  /** One photographed page, cleaned, with its edges and what is wrong with it. Stores nothing (SC-8.59). */
  scanPage: (photo: File, edges?: Corners, turn = 0) => {
    const fd = new FormData();
    fd.append("file", photo);
    if (edges) fd.append("edges", JSON.stringify({ corners: edges }));
    fd.append("turn", String(turn));
    return req<ScannedPage>("/api/scan/page", { method: "POST", body: fd });
  },
  upload: (id: number, files: File[], scanName?: string, background = false) => {
    const fd = new FormData();
    for (const f of files) fd.append("files", f);
    if (scanName !== undefined) {
      fd.append("combine", "true");
      fd.append("cleaned", "true"); // the pages scanPage returned, kept as the person saw them
      fd.append("scan_name", scanName);
    }
    if (background) fd.append("background", "true"); // queued on the server; progress from jobs() (SC-5.15)
    return req<{
      results: { filename: string; status: string; error?: string; doc_type?: string; job_id?: number }[];
    }>(`/api/prospects/${id}/documents`, { method: "POST", body: fd });
  },
  jobs: (id: number) => req<UploadJob[]>(`/api/prospects/${id}/jobs`),
  setDocType: (docId: number, doc_type: string) => req(`/api/documents/${docId}`, json({ doc_type }, "PATCH")),
  setDocumentCurrency: (docId: number, currency: string) =>
    req<{ amounts: number }>(`/api/documents/${docId}/currency`, json({ currency }, "PUT")),
  tableColumns: (docId: number, page: number) => req<TableColumns>(`/api/documents/${docId}/pages/${page}/columns`),
  nameColumns: (docId: number, page: number, columns: Omit<TableColumn, "samples">[]) =>
    req<{ before: number; after: number; to_review: number; layout_id: number }>(
      `/api/documents/${docId}/pages/${page}/columns`,
      json({ columns }, "PUT"),
    ),
  forgetColumns: (layout: number) => req<{ ok: boolean }>(`/api/table-layouts/${layout}`, { method: "DELETE" }),
  rereadDocument: (docId: number) =>
    req<{ read: number; kept: number; extractor_version: string }>(`/api/documents/${docId}/reread`, {
      method: "POST",
    }),
  addManual: (pid: number, body: ManualEntryIn) =>
    req<{ fact_id: number; document_id: number }>(`/api/prospects/${pid}/manual`, json(body)),
  facts: (docId: number) => req<Fact[]>(`/api/documents/${docId}/facts`),
  health: () => req<{ status: string; ocr: boolean; expert: boolean; external_ai: boolean }>("/api/health"),
  ask: (pid: number, question: string) => req<AskAnswer>(`/api/prospects/${pid}/ask`, json({ question })),
  askExpert: (docId: number) =>
    req<{ status: string; model: string }>(`/api/documents/${docId}/expert`, { method: "POST" }),
  pipeline: (docId: number) => req<DocumentPipeline>(`/api/documents/${docId}/pipeline`),
  sheet: (docId: number) =>
    req<{ sheets: { name: string; rows: (string | null)[][] }[] }>(`/api/documents/${docId}/sheet`),
  review: (factId: number, b: { action: string; value?: string; currency?: string; reason?: string }) =>
    req<Fact>(`/api/facts/${factId}/review`, json(b)),
  history: (factId: number) =>
    req<{ action: string; old: string | null; new: string | null; reason: string; user: string; at: string }[]>(
      `/api/facts/${factId}/history`,
    ),
  analysis: (id: number) => req<Analysis>(`/api/prospects/${id}/analysis`),
  internal: (id: number) => req<InternalView>(`/api/prospects/${id}/internal`),
  proposal: (id: number) =>
    req<{
      config: ProposalConfig;
      example_inputs: ExampleInput[];
      history: { version: number; user: string; at: string; summary: Record<string, string> }[];
    }>(`/api/prospects/${id}/proposal`),
  saveProposal: (id: number, cfg: Partial<ProposalConfig>) =>
    req<{ version: number }>(`/api/prospects/${id}/proposal`, json(cfg, "PUT")),
  setRequest: (id: number, key: string, status: string) =>
    req(`/api/prospects/${id}/requests/${encodeURIComponent(key)}`, json({ status }, "PATCH")),
  decide: (id: number, decision: "approved" | "returned", note: string) =>
    req(`/api/prospects/${id}/approve`, json({ decision, note })),
  team: (id: number) => req<ClientTeam>(`/api/prospects/${id}/team`),
  saveTeam: (id: number, usernames: string[]) =>
    req<ClientTeam>(`/api/prospects/${id}/team`, json({ usernames }, "PUT")),
  audit: (id: number) =>
    req<{ at: string; user: string; action: string; detail: Record<string, unknown> }[]>(`/api/prospects/${id}/audit`),
  eraseDocument: (docId: number, reason: string) =>
    req<{ facts: number }>(`/api/documents/${docId}?${new URLSearchParams({ reason })}`, { method: "DELETE" }),
  exportClient: async (id: number) => save(await authFetch(`/api/prospects/${id}/export`), `client-data-${id}.zip`),
  fileUrl: (docId: number) => `/api/documents/${docId}/file`,
  fetchFile: async (docId: number) => {
    const res = await authFetch(`/api/documents/${docId}/file`);
    if (!res.ok) throw new ApiError(res.status, "file not available");
    return res.arrayBuffer();
  },
  /** One bank's request letter (SC-8.33); the server marks those requests as sent. */
  downloadLetter: async (
    id: number,
    body: { institution: string; lang: "en" | "it"; keys: string[]; items: string[] },
  ) => {
    const res = await authFetch(`/api/prospects/${id}/requests/letter.pdf`, json(body));
    await save(res, `request-letter-${body.institution.replace(/[^A-Za-z0-9]+/g, "-")}-${body.lang}.pdf`);
  },
  /** This review's own sections and note; ``sections`` null follows the firm's settings (SC-8.45). */
  saveReportOptions: (id: number, b: { sections: ReportSections | null; note: string }) =>
    req<Analysis["report"]>(`/api/prospects/${id}/report-options`, json(b, "PUT")),
  previewReport: async (id: number, lang: "en" | "it") => {
    const res = await authFetch(`/api/prospects/${id}/report.pdf?lang=${lang}&preview=true`);
    if (!res.ok) throw new ApiError(res.status, "preview not available");
    return res.arrayBuffer();
  },
  downloadReport: async (id: number, code: string, lang: "en" | "it") => {
    const res = await authFetch(`/api/prospects/${id}/report.pdf?lang=${lang}`);
    await save(res, `cost-review-${code}-${lang}.pdf`);
  },
};
