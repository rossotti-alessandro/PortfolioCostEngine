import { mayOpen, settingsRole } from "@/lib/api";
import { cn } from "@/lib/format";
import { t } from "@/lib/i18n";
import { type ReactNode, useEffect, useRef } from "react";
import { NavLink, useLocation } from "react-router-dom";

/** Short names: the row scrolls on a phone. Rules and prices are readable by every role (SC-11.27). */
const TABS: { to: string; label: string; open: () => boolean }[] = [
  { to: "/settings/rules", label: "Rules", open: () => true },
  { to: "/settings/prices", label: "Prices", open: () => true },
  { to: "/settings/report", label: "Report", open: () => !!settingsRole() },
  { to: "/admin", label: "Team", open: () => mayOpen("/admin") },
  { to: "/activity", label: "Activity", open: () => mayOpen("/activity") },
  { to: "/settings/server", label: "Server", open: () => !!settingsRole() },
  { to: "/settings/history", label: "History", open: () => !!settingsRole() },
];

/** Everything an administrator touches sits behind one menu item: settings, team and activity log (SC-8.64). */
export function SettingsFrame({ children }: { children: ReactNode }) {
  const nav = useRef<HTMLElement>(null);
  const path = useLocation().pathname;
  // biome-ignore lint/correctness/useExhaustiveDependencies: on a phone the row scrolls to the current tab
  useEffect(() => {
    nav.current?.querySelector('[aria-current="page"]')?.scrollIntoView({ block: "nearest", inline: "nearest" });
  }, [path]);
  return (
    <div className="mx-auto max-w-[1280px] px-4 py-6 sm:px-8">
      <h1 className="text-xl font-semibold text-navy-900">{t("Settings")}</h1>
      <div className="mt-4 gap-8 md:grid md:grid-cols-[150px_minmax(0,1fr)]">
        <nav
          ref={nav}
          aria-label={t("Settings sections")}
          className="no-scrollbar -mx-4 mb-4 flex gap-1 overflow-x-auto px-4 md:mx-0 md:mb-0 md:flex-col md:px-0"
        >
          {TABS.filter((x) => x.open()).map((x) => (
            <NavLink
              key={x.to}
              to={x.to}
              className={({ isActive }) =>
                cn(
                  "flex min-h-11 shrink-0 items-center rounded-[var(--radius-control)] px-2.5 text-[13.5px] font-medium md:min-h-9 md:px-3",
                  isActive ? "bg-navy-100 text-navy-900" : "text-muted hover:bg-surface hover:text-ink",
                )
              }
            >
              {t(x.label)}
            </NavLink>
          ))}
        </nav>
        <div className="min-w-0">{children}</div>
      </div>
    </div>
  );
}
