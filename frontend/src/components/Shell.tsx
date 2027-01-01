import { SentBackBanner } from "@/components/ScoreReview";
import {
  type Me,
  ROLE_LABEL,
  type Role,
  allowedRoleList,
  api,
  auth,
  can,
  getRole,
  homePath,
  mayOpen,
  setRole,
  settingsRole,
  signedOut,
} from "@/lib/api";
import { PRODUCT } from "@/lib/brand";
import { chf, cn } from "@/lib/format";
import { setLang, t, useLang } from "@/lib/i18n";
import { nextStep } from "@/lib/nextStep";
import type { Analysis } from "@/lib/types";
import { crm } from "@/pages/crm/api";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import {
  BookOpen,
  Camera,
  Check,
  ChevronRight,
  ChevronsUpDown,
  Compass,
  FolderOpen,
  KeyRound,
  Lock,
  LogOut,
  Menu,
  ScrollText,
  ShieldAlert,
  ShieldCheck,
  SlidersHorizontal,
  UserCog,
  Users,
  X,
} from "lucide-react";
import { type CSSProperties, type ReactNode, useEffect, useRef, useState } from "react";
import { Link, NavLink, Outlet, useLocation, useNavigate, useParams } from "react-router-dom";
import { InstallApp } from "./InstallApp";
import { PageLoading } from "./LazyPage";
import { Tour } from "./Tour";
import { Badge, Button, Empty, InfoTip, useTitle } from "./ui";

/** Logo and name; a link home inside the app, plain on the sign-in page (no router there). */
export function Brand({ link = true }: { link?: boolean }) {
  const inner = (
    <>
      <img src="/favicon.svg" alt="" className="h-7 w-7" />
      <div className="leading-tight">
        <div className="text-[15px] font-semibold tracking-tight text-navy-900">{PRODUCT.name}</div>
        <div className="text-[11px] text-subtle">{t(PRODUCT.tagline)}</div>
      </div>
    </>
  );
  const cls = cn("flex items-center gap-2.5", link && "px-2");
  return link ? (
    <Link to="/" className={cls}>
      {inner}
    </Link>
  ) : (
    <div className={cls}>{inner}</div>
  );
}

export function LangSwitch() {
  const lang = useLang();
  return (
    <fieldset
      className="flex rounded-[var(--radius-control)] border border-line bg-surface p-0.5 text-[12px]"
      aria-label={t("Language")}
    >
      {(["en", "it"] as const).map((l) => (
        <button
          key={l}
          type="button"
          aria-pressed={lang === l}
          onClick={() => setLang(l)}
          className={cn(
            "flex-1 rounded-[3px] px-2 py-1 font-medium",
            lang === l ? "bg-navy-900 text-white" : "text-muted hover:text-ink",
          )}
        >
          {l === "en" ? "English" : "Italiano"}
        </button>
      ))}
    </fieldset>
  );
}

function RoleSwitch() {
  const qc = useQueryClient();
  const [role, setR] = useState<Role>(getRole());
  const nav = useNavigate();
  const { pathname, search } = useLocation();
  const roles = allowedRoleList();
  if (roles.length < 2) return null; // nothing to switch: the account holds one role
  return (
    <label className="block text-[11.5px] text-subtle">
      {t("Acting as")}
      <select
        aria-label={t("Acting as")}
        value={role}
        onChange={(e) => {
          const r = e.target.value as Role;
          setRole(r);
          setR(r);
          qc.invalidateQueries();
          nav(mayOpen(pathname) ? pathname + search : "/", { replace: true }); // the menu follows the role
        }}
        className="mt-1 h-8 w-full rounded-[var(--radius-control)] border border-line-strong bg-surface px-2 text-[13px] text-ink focus:outline-none focus:ring-2 focus:ring-teal-600/20"
      >
        {roles.map((r) => (
          <option key={r} value={r}>
            {t(ROLE_LABEL[r])}
          </option>
        ))}
      </select>
    </label>
  );
}

/** Language, demo role and sign-out in one menu, so the sidebar keeps only places to go. */
function AccountMenu({ onTour }: { onTour: () => void }) {
  const qc = useQueryClient();
  const lang = useLang();
  const me = qc.getQueryData<Me>(["me"]);
  return (
    <details className="group relative">
      <summary
        data-tour="account"
        aria-label={`${t("Account menu")}: ${me?.username ?? "…"} ${lang.toUpperCase()} · ${t(ROLE_LABEL[getRole()])}`}
        className="flex cursor-pointer list-none items-center gap-2 rounded-[var(--radius-control)] px-2 py-1.5 hover:bg-paper"
      >
        <span
          aria-hidden
          data-initial={(me?.username ?? "?").slice(0, 1)}
          className="flex h-7 w-7 shrink-0 items-center justify-center rounded-full bg-navy-900 text-[12px] font-semibold uppercase text-white before:content-[attr(data-initial)]"
        />
        <span className="min-w-0 flex-1 leading-tight">
          <span className="block truncate text-[13px] font-medium text-ink">{me?.username ?? "…"}</span>{" "}
          <span className="block truncate text-[11.5px] text-subtle">
            {lang.toUpperCase()} · {t(ROLE_LABEL[getRole()]).split(" (")[0]}
          </span>
        </span>
        <ChevronsUpDown className="h-3.5 w-3.5 shrink-0 text-subtle" aria-hidden />
      </summary>
      <div className="pce-in absolute left-0 top-full z-30 mt-1 w-full md:bottom-full md:top-auto md:mb-1 md:mt-0 space-y-3 rounded-[var(--radius-card)] border border-line bg-surface p-3 shadow-lg">
        <LangSwitch />
        <RoleSwitch />
        <button
          type="button"
          onClick={onTour}
          className="flex min-h-9 w-full items-center gap-1.5 pointer-coarse:min-h-11 rounded-[var(--radius-control)] px-1.5 text-[12.5px] font-medium text-muted hover:bg-paper hover:text-ink"
        >
          <Compass className="h-3.5 w-3.5" /> {t("Take the tour")}
        </button>
        <InstallApp />
        {me && !me.mfa && !me.admin && (
          <Link
            to="/account/two-step"
            className="flex min-h-9 w-full items-center gap-1.5 pointer-coarse:min-h-11 rounded-[var(--radius-control)] px-1.5 text-[12.5px] font-medium text-muted hover:bg-paper hover:text-ink"
          >
            <KeyRound className="h-3.5 w-3.5" /> {t("Turn on two-step sign-in")}
          </Link>
        )}
        {me?.mfa && !me.admin && (
          <Link
            to="/account/recovery-codes"
            className="flex min-h-9 w-full items-center gap-1.5 pointer-coarse:min-h-11 rounded-[var(--radius-control)] px-1.5 text-[12.5px] font-medium text-muted hover:bg-paper hover:text-ink"
          >
            <KeyRound className="h-3.5 w-3.5" /> {t("New recovery codes")}
            {me.recovery_codes_left !== undefined && me.recovery_codes_left < 3 && (
              <span className="ml-auto text-amber-700">{t("{n} left", { n: me.recovery_codes_left })}</span>
            )}
          </Link>
        )}
        <button
          type="button"
          onClick={async () => {
            await auth.logout().catch(() => undefined);
            signedOut(qc);
          }}
          className="flex min-h-9 w-full items-center gap-1.5 pointer-coarse:min-h-11 rounded-[var(--radius-control)] px-1.5 text-[12.5px] font-medium text-muted hover:bg-paper hover:text-ink"
        >
          <LogOut className="h-3.5 w-3.5" /> {t("Sign out")}
        </button>
      </div>
    </details>
  );
}

const STEPS = [
  { to: "documents", label: "Documents" },
  { to: "review", label: "Check values" },
  { to: "costs", label: "Costs" },
  { to: "compare", label: "Compare" },
  { to: "report", label: "Report" },
];

const navCls = ({ isActive }: { isActive: boolean }) =>
  cn(
    "flex items-center gap-2.5 rounded-[var(--radius-control)] px-2.5 py-1.5 text-[13.5px] font-medium",
    isActive ? "bg-navy-100 text-navy-900" : "text-muted hover:bg-paper hover:text-ink",
  );

/** The five steps of a review across the top of the workspace: done ticks and what is left to check. */
function StepBar({ pid }: { pid: number }) {
  const { data } = useQuery({ queryKey: ["analysis", pid], queryFn: () => api.analysis(pid) });
  const { data: docs } = useQuery({ queryKey: ["documents", pid], queryFn: () => api.documents(pid) });
  const toCheck = data?.check_plan.to_check.length ?? 0;
  const done: Record<string, boolean> = {
    documents: !!docs?.length && !!data && !data.requests.some((r) => r.status === "open"),
    review: !!data && data.check_plan.figures > 0 && toCheck === 0,
    costs: !!data?.institutions.length && data.current.is_complete, // nothing uploaded is not "complete"
    compare: false,
    report: !!data?.approval?.valid,
  };
  const ref = useRef<HTMLElement>(null);
  const path = useLocation().pathname;
  // On a narrow screen the row scrolls; bring the current step into view after each navigation.
  // biome-ignore lint/correctness/useExhaustiveDependencies: re-run on navigation only
  useEffect(() => {
    ref.current?.querySelector('[aria-current="page"]')?.scrollIntoView({ block: "nearest", inline: "center" });
  }, [path, toCheck]); // the count badge arrives later and moves the tabs
  return (
    <nav
      ref={ref}
      aria-label={t("Review workflow")}
      className="no-scrollbar relative -mb-px flex items-end gap-1 overflow-x-auto overscroll-x-contain"
    >
      {STEPS.map((s, i) => (
        <NavLink
          key={s.to}
          to={`/p/${pid}/${s.to}`}
          className={({ isActive }) =>
            cn(
              "flex shrink-0 items-center gap-2 border-b-2 px-3 pb-2.5 pt-1 text-[13.5px] font-medium",
              isActive ? "border-navy-900 text-navy-900" : "border-transparent text-muted hover:text-ink",
            )
          }
        >
          {({ isActive }) => (
            <>
              <span
                className={cn(
                  "flex h-5 w-5 shrink-0 items-center justify-center rounded-full text-[11px]",
                  done[s.to]
                    ? "bg-teal-700 text-white"
                    : isActive
                      ? "bg-navy-900 text-white"
                      : "bg-surface text-muted ring-1 ring-line-strong",
                )}
              >
                {done[s.to] ? <Check className="h-3 w-3" aria-label={t("done")} /> : i + 1}
              </span>
              {t(s.label)}
              {s.to === "review" && toCheck > 0 && (
                <span
                  title={t("{n} values not yet checked by a person", { n: toCheck })}
                  className="num rounded-[3px] bg-amber-50 px-1.5 text-[11.5px] font-semibold text-amber-700 ring-1 ring-inset ring-amber-700/20"
                >
                  {toCheck}
                </span>
              )}
            </>
          )}
        </NavLink>
      ))}
      {can("internal.read") && (
        <NavLink
          to={`/p/${pid}/internal`}
          className={({ isActive }) =>
            cn(
              "ml-auto flex shrink-0 items-center gap-1.5 border-b-2 px-3 pb-2.5 pt-1 text-[12.5px] font-medium",
              isActive ? "border-navy-900 text-navy-900" : "border-transparent text-subtle hover:text-ink",
            )
          }
        >
          <Lock className="h-3.5 w-3.5" aria-hidden />
          <span className="sm:hidden">{t("Internal")}</span>
          <span className="max-sm:hidden">{t("Internal economics")}</span>
        </NavLink>
      )}
    </nav>
  );
}

const NAV_KEY = "feelens.nav";

/** Wide windows start open. Only an explicit "closed" hides the column; the phone drawer is not stored. */
function sidebarStoredOpen(): boolean {
  try {
    return localStorage.getItem(NAV_KEY) !== "closed";
  } catch {
    return true;
  }
}

function storeSidebar(open: boolean) {
  try {
    localStorage.setItem(NAV_KEY, open ? "open" : "closed");
  } catch {
    // private mode: the choice lasts for this page only
  }
}

/** Menu control shared by the phone bar and the wide-window bar. The name follows what the next click does. */
function NavToggle({ open, onClick }: { open: boolean; onClick: () => void }) {
  return (
    <button
      type="button"
      aria-label={t(open ? "Close menu" : "Open menu")}
      aria-expanded={open}
      aria-controls="app-nav"
      data-tour="menu"
      onClick={onClick}
      className="flex h-10 w-10 shrink-0 items-center justify-center rounded-[var(--radius-control)] text-navy-900 hover:bg-paper"
    >
      <Menu className="h-5 w-5" aria-hidden />
    </button>
  );
}

/** Phone tab bar (Jakob's law: the pattern phone users know). Places a thumb reaches, plus Scan, the one
 * phone-only job; Menu opens the drawer with the rest (account, language, admin). */
function BottomNav({ path, drawer, onMenu }: { path: string; drawer: boolean; onMenu: () => void }) {
  const pid = path.match(/^\/p\/(\d+)/)?.[1];
  // inside a review the camera opens on its Documents page; elsewhere the user first picks the review
  const scanTo = pid ? `/p/${pid}/documents?scan=1` : "/prospects?scan=1";
  const tab = (active: boolean) =>
    cn(
      "flex min-h-[52px] flex-1 flex-col items-center justify-center gap-0.5 text-[11px] font-medium",
      active ? "text-navy-900" : "text-muted",
    );
  return (
    <nav
      aria-label={t("Phone tabs")}
      className="no-print fixed inset-x-0 bottom-0 z-30 flex border-t border-line bg-surface/95 pb-[env(safe-area-inset-bottom)] backdrop-blur md:hidden"
    >
      {!can("data.read") && (
        <>
          <Link to="/admin" className={tab(path === "/admin")} aria-current={path === "/admin" ? "page" : undefined}>
            <UserCog className="h-5 w-5" aria-hidden />
            {t("Team")}
          </Link>
          <Link
            to="/activity"
            className={tab(path === "/activity")}
            aria-current={path === "/activity" ? "page" : undefined}
          >
            <ScrollText className="h-5 w-5" aria-hidden />
            {t("Activity")}
          </Link>
        </>
      )}
      {can("data.read") && (
        <>
          <Link
            to="/crm"
            className={tab(path.startsWith("/crm"))}
            aria-current={path.startsWith("/crm") ? "page" : undefined}
          >
            <Users className="h-5 w-5" aria-hidden />
            {t("Clients")}
          </Link>
          <Link
            to="/prospects"
            className={tab(path === "/prospects" || !!pid)}
            aria-current={path === "/prospects" ? "page" : undefined}
          >
            <FolderOpen className="h-5 w-5" aria-hidden />
            {t("Reviews")}
          </Link>
        </>
      )}
      {can("data.write") && (
        <Link to={scanTo} className={tab(false)}>
          <span className="flex h-9 w-9 items-center justify-center rounded-full bg-navy-900 text-white">
            <Camera className="h-[18px] w-[18px]" aria-hidden />
          </span>
          <span className="sr-only">{t("Scan a document")}</span>
        </Link>
      )}
      <Link to="/catalogue" className={tab(path.startsWith("/catalogue"))}>
        <BookOpen className="h-5 w-5" aria-hidden />
        {t("Library")}
      </Link>
      <button
        type="button"
        aria-label={t(drawer ? "Close menu" : "Open menu")}
        aria-expanded={drawer}
        aria-controls="app-nav"
        data-tour="menu"
        onClick={onMenu}
        className={tab(drawer)}
      >
        <Menu className="h-5 w-5" aria-hidden />
        <span aria-hidden>{t("Menu")}</span>
      </button>
    </nav>
  );
}

/** Says "Local only" only when the server's switch for outside AI is off (SC-11.27). */
function PrivacyLine() {
  const { data } = useQuery({ queryKey: ["health"], queryFn: api.health, staleTime: 60_000 });
  if (!data) return null;
  const external = data.external_ai;
  return (
    <div
      className={cn("flex items-center gap-1.5 px-2.5 text-[11.5px]", external ? "text-amber-700" : "text-teal-700")}
    >
      {external ? (
        <ShieldAlert className="h-3.5 w-3.5 shrink-0" aria-hidden />
      ) : (
        <ShieldCheck className="h-3.5 w-3.5 shrink-0" aria-hidden />
      )}
      {t(external ? "External AI allowed" : "Local only")}
      <InfoTip>
        {t(
          external
            ? "On: document content may be sent to an outside AI service."
            : "Processed on this server. No document content is sent to external AI.",
        )}
      </InfoTip>
    </div>
  );
}

/** The tab title of each place outside a review. */
const PLACES = [
  ["/crm", "Clients & pipeline"],
  ["/prospects", "Cost reviews"],
  ["/catalogue", "Library"],
  ["/how-it-works", "How it works"],
  ["/admin", "Team & access"],
  ["/activity", "Activity log"],
  ["/settings", "Settings"],
  ["/account", "Two-step sign-in"],
] as const;

/** Left navigation (240px) per DESIGN_SYSTEM.md §3. Wide windows collapse it from the workspace bar; below md it is a drawer. */
export function AppShell() {
  const path = useLocation().pathname;
  const place = PLACES.find(([p]) => path.startsWith(p))?.[1];
  useTitle(place ? t(place) : document.title.split(" | ")[0]); // a review names itself (ProspectLayout)
  const [drawer, setDrawer] = useState(false);
  const [sidebar, setSidebar] = useState(sidebarStoredOpen);
  // biome-ignore lint/correctness/useExhaustiveDependencies: close the phone drawer whenever the route changes
  useEffect(() => setDrawer(false), [path]);
  useEffect(() => {
    if (!drawer) return;
    document.getElementById("app-nav")?.querySelector<HTMLElement>("a, button")?.focus();
    const esc = (e: KeyboardEvent) => e.key === "Escape" && setDrawer(false);
    window.addEventListener("keydown", esc);
    return () => window.removeEventListener("keydown", esc);
  }, [drawer]);
  const [tour, setTour] = useState(0); // counts starts from the account menu
  function startTour() {
    setDrawer(false);
    setTour((n) => n + 1);
  }
  function toggleSidebar() {
    const next = !sidebar;
    setSidebar(next);
    storeSidebar(next);
  }
  return (
    <div
      className="flex min-h-full flex-col md:flex-row"
      // the full-bleed review fills the viewport below the wide-window bar, which shows only when the menu is closed
      style={{ "--bar": sidebar ? "0px" : "3.5rem" } as CSSProperties}
      // a row that scrolls sideways shows the tab that has the focus (the browser stops at a few visible pixels)
      onFocus={(e) =>
        e.target.closest(".no-scrollbar") && e.target.scrollIntoView({ block: "nearest", inline: "nearest" })
      }
    >
      <a
        href="#main"
        className="sr-only z-50 rounded-[var(--radius-control)] bg-navy-900 px-3 py-2 text-[13px] font-medium text-white focus:not-sr-only focus:fixed focus:left-3 focus:top-3"
      >
        {t("Skip to content")}
      </a>
      <header className="no-print sticky top-0 z-30 flex h-12 items-center border-b border-line bg-surface/95 px-2 backdrop-blur md:hidden">
        <Brand />
      </header>
      <Tour start={tour} />
      <BottomNav path={path} drawer={drawer} onMenu={() => setDrawer((v) => !v)} />
      {drawer && (
        <button
          type="button"
          tabIndex={-1}
          aria-label={t("Close menu")}
          onClick={() => setDrawer(false)}
          className="pce-fade fixed inset-0 z-40 bg-navy-900/30 md:hidden"
        />
      )}
      {/* full-height column on wide windows, so the sidebar's surface does not stop at the first screen */}
      <div
        className={cn(
          "contents md:block md:w-[240px] md:shrink-0 md:border-r md:border-line md:bg-surface",
          !sidebar && "md:hidden",
        )}
      >
        <aside
          id="app-nav"
          className={cn(
            "no-print fixed inset-y-0 left-0 z-50 flex w-[280px] max-w-[85vw] shrink-0 flex-col overflow-y-auto overscroll-contain border-r border-line bg-surface px-3 pb-[calc(1rem+env(safe-area-inset-bottom))] pt-4 transition-[transform,visibility] duration-200 md:sticky md:top-0 md:z-auto md:h-screen md:w-[240px] md:translate-x-0 md:border-r-0 md:shadow-none md:transition-none",
            // hidden, not only moved out: the keyboard must not reach a closed menu
            drawer ? "translate-x-0 shadow-xl" : "invisible -translate-x-full md:visible",
            !sidebar && "md:hidden",
          )}
        >
          <div className="flex items-center justify-between">
            <Brand />
            <span className="hidden md:block">
              <NavToggle open={sidebar} onClick={toggleSidebar} />
            </span>
            <button
              type="button"
              aria-label={t("Close menu")}
              onClick={() => setDrawer(false)}
              className="flex h-9 w-9 items-center justify-center rounded-[var(--radius-control)] text-muted hover:bg-paper md:hidden"
            >
              <X className="h-5 w-5" aria-hidden />
            </button>
          </div>
          <nav aria-label={t("Main")} className="mt-6 space-y-0.5">
            {can("data.read") && (
              <>
                <NavLink to="/crm" className={navCls}>
                  <Users className="h-4 w-4" /> {t("Clients & pipeline")}
                </NavLink>
                <NavLink to="/prospects" end className={navCls}>
                  <FolderOpen className="h-4 w-4" /> {t("Cost reviews")}
                </NavLink>
              </>
            )}
            <NavLink
              to="/catalogue"
              className={() => navCls({ isActive: path.startsWith("/catalogue") || path.startsWith("/how-it-works") })}
            >
              <BookOpen className="h-4 w-4" /> {t("Library")}
            </NavLink>
            {mayOpen("/admin") && (
              <NavLink to="/admin" className={navCls}>
                <UserCog className="h-4 w-4" /> {t("Team & access")}
              </NavLink>
            )}
            {mayOpen("/activity") && (
              <NavLink to="/activity" className={navCls}>
                <ScrollText className="h-4 w-4" /> {t("Activity log")}
              </NavLink>
            )}
            {settingsRole() && (
              <NavLink to="/settings" className={navCls}>
                <SlidersHorizontal className="h-4 w-4" /> {t("Settings")}
              </NavLink>
            )}
          </nav>
          <div className="mt-6 space-y-2 md:mt-auto">
            <PrivacyLine />
            <AccountMenu onTour={startTour} />
          </div>
        </aside>
      </div>
      <div className="flex min-w-0 flex-1 flex-col">
        {!sidebar && (
          <header className="no-print sticky top-0 z-30 hidden h-14 items-center gap-2 border-b border-line bg-surface/95 px-3 backdrop-blur md:flex">
            <NavToggle open={sidebar} onClick={toggleSidebar} />
            <Brand />
          </header>
        )}
        <PageLoading />
        <main
          id="main"
          tabIndex={-1}
          className="min-w-0 flex-1 pb-[calc(56px+env(safe-area-inset-bottom))] focus:outline-none md:pb-0"
        >
          {mayOpen(path) ? <Outlet /> : <NotYourRole />}
        </main>
      </div>
    </div>
  );
}

/** An old link or another role: say so once instead of a page of refused requests. */
function NotYourRole() {
  return (
    <Empty icon={<Lock className="h-6 w-6" />} title={t("Your role does not include this page")}>
      <p>{t("Ask your administrator if you need it, or change role in the account menu.")}</p>
      <Link to={homePath()} className="mt-3 inline-block font-medium text-teal-700 underline-offset-2 hover:underline">
        {t("Go to {page}", { page: t(can("data.read") ? "Clients & pipeline" : "Team & access") })}
      </Link>
    </Empty>
  );
}

/** The same button on every step: the first open job of this review, until you are on its page (SC-8.63). */
function NextStep({ a }: { a: Analysis }) {
  const pid = a.prospect.id;
  const nav = useNavigate();
  const path = useLocation().pathname;
  const proposal = useQuery({ queryKey: ["proposal", pid], queryFn: () => api.proposal(pid) });
  if (!proposal.data) return null;
  const next = nextStep(a, {
    examples: a.report.sections.comparison && proposal.data.example_inputs.length > 0,
    canApprove: can("report.approve"),
  });
  if (path === `/p/${pid}/${next.step}`) return null;
  return (
    <Button needs="data.write" onClick={() => nav(`/p/${pid}/${next.step}`)}>
      {next.label}
    </Button>
  );
}

export function ProspectLayout() {
  const pid = Number(useParams().id);
  const loc = useLocation();
  const review = loc.pathname.endsWith("/review") && /[?&](doc|fact)=/.test(loc.search);
  const { data } = useQuery({ queryKey: ["analysis", pid], queryFn: () => api.analysis(pid) });
  const step = STEPS.find((s) => loc.pathname.includes(`/${s.to}`))?.label ?? "Internal economics";
  useTitle(`${t(step)}${data ? `, ${data.prospect.code}` : ""}`);
  const contact = useQuery({ queryKey: ["crm-by-prospect", pid], queryFn: () => crm.byProspect(pid), retry: false });
  // Check values is full-bleed (DESIGN_SYSTEM §3): the source page is the work surface.
  // The wide-window menu bar (h-14, only when the menu is closed) sets --bar, so the review fills the rest.
  const frame = review ? "max-w-none px-3 sm:px-4" : "max-w-[1440px] px-4 sm:px-8";
  return (
    <div className={cn(review && "xl:flex xl:h-[calc(100dvh-var(--bar,0px))] xl:flex-col")}>
      {data?.synthetic && (
        <div className="no-print shrink-0 border-b border-amber-700/20 bg-amber-50 px-4 py-1 text-center text-[12.5px] text-amber-700">
          {t("SYNTHETIC demo data. Banks, client, ISINs and amounts are invented.")}
        </div>
      )}
      <div className="no-print shrink-0 border-b border-line bg-surface">
        <div className={cn("mx-auto flex flex-wrap items-center justify-between gap-3 pb-2 pt-3.5", frame)}>
          <div className="min-w-0">
            <div className="flex items-center gap-1.5 text-[12px] text-subtle">
              {contact.data ? (
                <>
                  <Link to="/crm" className="hover:text-ink">
                    {t("Clients & pipeline")}
                  </Link>
                  <ChevronRight className="h-3 w-3" />
                  <Link to={`/crm/c/${contact.data.contact_id}`} className="hover:text-ink">
                    {contact.data.name}
                  </Link>
                </>
              ) : (
                <Link to="/prospects" className="hover:text-ink">
                  {t("Cost reviews")}
                </Link>
              )}
              <ChevronRight className="h-3 w-3" />
              <span>{data?.prospect.code ?? "…"}</span>
            </div>
            <h1 className="mt-0.5 truncate text-xl font-semibold text-navy-900">
              {data?.prospect.label ?? t("Loading…")}
            </h1>
          </div>
          {data && (
            <div className="flex flex-wrap items-center gap-x-4 gap-y-2 text-[13px] text-muted">
              {data.aum.valued === false || data.holdings.length === 0 ? (
                <Badge tone="amber">
                  {t(
                    data.documents.some((d) => d.doc_type === "portfolio_statement")
                      ? "No holding valued in CHF yet"
                      : "No statement of assets yet",
                  )}
                </Badge>
              ) : (
                <span>
                  {t("Assets")} <span className="num font-medium text-ink">{chf(data.aum.total)}</span>
                </span>
              )}
              {data.holdings.length > 0 && <NextStep a={data} />}
            </div>
          )}
        </div>
        <div className={cn("mx-auto", review ? "px-1 sm:px-2" : "max-w-[1440px] px-2 sm:px-6")}>
          <StepBar pid={pid} />
        </div>
      </div>
      <div
        className={cn(
          "mx-auto",
          review
            ? "flex min-h-0 flex-1 flex-col px-3 py-3 sm:px-4 xl:overflow-hidden"
            : "max-w-[1440px] px-4 py-6 sm:px-8",
        )}
      >
        {data && <SentBackBanner a={data} />}
        <Outlet />
      </div>
    </div>
  );
}

export function Page({ children }: { children: ReactNode }) {
  return <div className="mx-auto max-w-[1440px] px-4 py-6 sm:px-8">{children}</div>;
}

export function PageTitle({ title, subtitle, actions }: { title: string; subtitle?: ReactNode; actions?: ReactNode }) {
  return (
    <div className="mb-5 flex flex-wrap items-end justify-between gap-3">
      <div className="flex items-center gap-1.5">
        <h2 className="text-lg font-semibold text-navy-900">{title}</h2>
        {subtitle && <InfoTip>{subtitle}</InfoTip>}
      </div>
      {actions && <div className="flex items-center gap-2">{actions}</div>}
    </div>
  );
}
