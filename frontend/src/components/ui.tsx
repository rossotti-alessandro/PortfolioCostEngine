import { type Permission, can } from "@/lib/api";
import { MEASUREMENT, cn, day } from "@/lib/format";
import { t } from "@/lib/i18n";
import * as DialogPrimitive from "@radix-ui/react-dialog";
import * as TooltipPrimitive from "@radix-ui/react-tooltip";
import { type VariantProps, cva } from "class-variance-authority";
import {
  CalendarDays,
  CheckCircle2,
  ChevronDown,
  CircleHelp,
  FileSignature,
  FlaskConical,
  Gauge,
  Info,
  LayoutGrid,
  Loader2,
  MinusCircle,
  Rows3,
  X,
} from "lucide-react";
import { type ButtonHTMLAttributes, type ReactNode, useEffect, useState, useSyncExternalStore } from "react";

/* shadcn-style primitives, styled with the project tokens */

const buttonVariants = cva(
  "inline-flex items-center justify-center gap-2 rounded-[var(--radius-control)] text-sm font-medium transition-colors disabled:pointer-events-none disabled:opacity-50 whitespace-nowrap",
  {
    variants: {
      variant: {
        primary: "bg-navy-900 text-white hover:bg-navy-800",
        accent: "border border-teal-700 bg-surface text-teal-700 hover:bg-teal-50",
        outline: "border border-line-strong bg-surface text-ink hover:bg-paper",
        ghost: "text-muted hover:bg-navy-100/60 hover:text-ink",
        danger: "border border-red-700/30 bg-surface text-red-700 hover:bg-red-100",
      },
      size: {
        sm: "h-8 px-3 text-[13px]",
        md: "h-9 px-4",
        lg: "h-11 px-5 text-[15px]",
        icon: "h-8 w-8 pointer-coarse:min-w-11",
      },
    },
    defaultVariants: { variant: "primary", size: "md" },
  },
);

/** `needs`: the permission behind this action; a role without it does not see the button (SC-11.25). */
export function Button({
  needs,
  className,
  variant,
  size,
  loading,
  children,
  ...props
}: ButtonHTMLAttributes<HTMLButtonElement> &
  VariantProps<typeof buttonVariants> & { loading?: boolean; needs?: Permission }) {
  if (needs && !can(needs)) return null;
  return (
    <button
      type="button"
      className={cn(buttonVariants({ variant, size }), className)}
      {...props}
      disabled={loading || props.disabled} // a second press while it works would send the action twice
    >
      {loading && <Loader2 className="h-4 w-4 animate-spin" />}
      {children}
    </button>
  );
}

/** The browser tab, the history and a screen reader name the page (WCAG 2.4.2). */
export function useTitle(title: string) {
  useEffect(() => {
    document.title = `${title} | FeeLens`;
  }, [title]);
}

/** A box that scrolls on its own: focusable, so the keyboard can scroll it too (WCAG 2.1.1). */
export const scrollable = { tabIndex: 0 };

export function Card({
  className,
  children,
  ...p
}: { className?: string; children: ReactNode; id?: string; tabIndex?: number }) {
  return (
    <section className={cn("min-w-0 rounded-[var(--radius-card)] border border-line bg-surface", className)} {...p}>
      {children}
    </section>
  );
}

export function CardHeader({
  title,
  subtitle,
  actions,
  className,
}: { title: ReactNode; subtitle?: ReactNode; actions?: ReactNode; className?: string }) {
  return (
    <div
      className={cn(
        "flex min-h-[52px] flex-wrap items-center justify-between gap-x-4 gap-y-2 border-b border-line px-5 py-3",
        className,
      )}
    >
      <div className="flex min-w-0 items-center gap-1.5">
        <h2 className="text-[15px] font-semibold text-navy-900">{title}</h2>
        {subtitle && <InfoTip>{subtitle}</InfoTip>}
      </div>
      {actions && <div className="flex shrink-0 items-center gap-2">{actions}</div>}
    </div>
  );
}

const TONES: Record<string, string> = {
  teal: "bg-teal-50 text-teal-700 ring-teal-700/15",
  green: "bg-green-100 text-green-700 ring-green-700/20",
  navy: "bg-navy-100 text-navy-800 ring-navy-800/15",
  "navy-soft": "bg-[#eef2f8] text-navy-700 ring-navy-700/10",
  violet: "bg-violet-100 text-violet-700 ring-violet-700/15",
  amber: "bg-amber-100 text-amber-700 ring-amber-700/20",
  red: "bg-red-100 text-red-700 ring-red-700/20",
  grey: "bg-[#efeee9] text-muted ring-black/5",
};

export function Badge({
  tone = "grey",
  children,
  className,
  title,
}: { tone?: string; children: ReactNode; className?: string; title?: string }) {
  return (
    <span
      title={title}
      className={cn(
        "inline-flex items-center gap-1 rounded-[3px] px-1.5 py-0.5 text-[11.5px] font-medium ring-1 ring-inset whitespace-nowrap",
        TONES[tone],
        className,
      )}
    >
      {children}
    </span>
  );
}

const STATUS_ICON = {
  observed: CheckCircle2,
  contractual: FileSignature,
  estimated: Gauge,
  illustrative: FlaskConical,
  unknown: CircleHelp,
  na: MinusCircle,
} as const;

/** Evidence status chip: label + icon + tone (never colour alone). */
export function StatusBadge({ m }: { m: string }) {
  const s = MEASUREMENT[m] ?? { label: m, tone: "grey", help: "", icon: "na" };
  const Icon = STATUS_ICON[s.icon as keyof typeof STATUS_ICON] ?? MinusCircle;
  return (
    <Badge tone={s.tone} title={s.help && t(s.help)}>
      <Icon className="h-3 w-3" aria-hidden />
      {t(s.label)}
    </Badge>
  );
}

const MONEY = /^(−?)([A-Z]{3}) (.+)$/;

/** An amount as one unit: small currency code, tabular figure, never wrapped. Plain text passes through. */
export function Money({ value, className }: { value: ReactNode; className?: string }) {
  const m = typeof value === "string" ? MONEY.exec(value) : null;
  if (!m) return <span className={cn("money num", className)}>{value}</span>;
  return (
    <span className={cn("money num", className)}>
      <span className="mr-[0.3em] align-[0.12em] text-[0.6em] font-medium tracking-wide">{m[2]}</span>
      {m[1]}
      {m[3]}
    </span>
  );
}

/** Figures in a row of equal cards that reflow instead of squeezing (no wrapped numbers on narrow screens). */
export function StatGrid({ children, className, ...p }: { children: ReactNode; className?: string }) {
  return (
    <div className={cn("grid grid-cols-[repeat(auto-fit,minmax(220px,1fr))] gap-3", className)} {...p}>
      {children}
    </div>
  );
}

export function Kpi({
  label,
  value,
  sub,
  tone,
  help,
  onClick,
}: {
  label: string;
  value: ReactNode;
  sub?: ReactNode;
  tone?: "teal" | "amber" | "navy";
  help?: string;
  /** Opens how the number is calculated. */
  onClick?: () => void;
}) {
  const cls = cn(
    "mt-2 block text-[26px] font-semibold leading-none tracking-tight",
    tone === "teal" ? "text-teal-700" : tone === "amber" ? "text-amber-700" : "text-navy-900",
  );
  return (
    <div
      className="flex min-h-[116px] flex-col rounded-[var(--radius-card)] border border-line bg-surface px-5 py-4"
      title={help}
    >
      <div className="truncate text-[12.5px] font-medium text-muted" title={label}>
        {label}
      </div>
      {onClick ? (
        <button
          type="button"
          onClick={onClick}
          title={t("How is this calculated?")}
          className={cn(cls, "text-left decoration-dotted decoration-1 underline-offset-[6px] hover:underline")}
        >
          <Money value={value} />
        </button>
      ) : (
        <div className={cls}>
          <Money value={value} />
        </div>
      )}
      {sub && <div className="mt-auto pt-3 text-[12.5px] leading-snug text-muted">{sub}</div>}
    </div>
  );
}

/** The buttons that end a dialog: always in view while its fields scroll, stacked at full width on a phone. */
export function DialogActions({ children }: { children: ReactNode }) {
  return (
    <div className="sticky -bottom-5 sm:col-span-full -mx-5 -mb-5 mt-4 flex flex-col-reverse gap-2 border-t border-line bg-surface px-5 py-3 sm:flex-row sm:justify-end">
      {children}
    </div>
  );
}

export function Dialog({
  open,
  onOpenChange,
  title,
  description,
  children,
  wide,
}: {
  open: boolean;
  onOpenChange: (o: boolean) => void;
  title: string;
  description?: string;
  children: ReactNode;
  wide?: boolean;
}) {
  return (
    <DialogPrimitive.Root open={open} onOpenChange={onOpenChange}>
      <DialogPrimitive.Portal>
        <DialogPrimitive.Overlay className="fixed inset-0 z-40 bg-navy-950/40 backdrop-blur-[1px]" />
        <DialogPrimitive.Content
          className={cn(
            "fixed left-1/2 top-1/2 z-50 max-h-[88vh] w-[calc(100vw-32px)] -translate-x-1/2 -translate-y-1/2 overflow-auto rounded-xl border border-line bg-surface p-5 shadow-2xl",
            wide ? "max-w-4xl" : "max-w-lg",
          )}
        >
          <div className="mb-3 flex items-start justify-between gap-3">
            <div>
              <DialogPrimitive.Title className="text-base font-semibold text-navy-900">{title}</DialogPrimitive.Title>
              {description && (
                <DialogPrimitive.Description className="mt-1 text-[13px] text-muted">
                  {description}
                </DialogPrimitive.Description>
              )}
            </div>
            <DialogPrimitive.Close
              className="-mr-1 -mt-1 flex h-8 w-8 shrink-0 items-center justify-center rounded text-muted hover:bg-paper pointer-coarse:h-11 pointer-coarse:w-11"
              aria-label={t("Close")}
            >
              <X className="h-4 w-4" />
            </DialogPrimitive.Close>
          </div>
          {children}
        </DialogPrimitive.Content>
      </DialogPrimitive.Portal>
    </DialogPrimitive.Root>
  );
}

function Tip({
  content,
  children,
  open,
  onOpenChange,
}: { content: ReactNode; children: ReactNode; open?: boolean; onOpenChange?: (o: boolean) => void }) {
  return (
    <TooltipPrimitive.Provider delayDuration={150}>
      <TooltipPrimitive.Root open={open} onOpenChange={onOpenChange}>
        <TooltipPrimitive.Trigger asChild>{children}</TooltipPrimitive.Trigger>
        <TooltipPrimitive.Portal>
          <TooltipPrimitive.Content
            sideOffset={6}
            collisionPadding={16}
            className="pce-in z-50 max-w-[min(20rem,calc(100vw-2rem))] rounded-[var(--radius-control)] bg-navy-950 px-2.5 py-1.5 text-[12px] leading-snug text-white shadow-lg"
          >
            {content}
          </TooltipPrimitive.Content>
        </TooltipPrimitive.Portal>
      </TooltipPrimitive.Root>
    </TooltipPrimitive.Provider>
  );
}

export function Field({ label, hint, children }: { label: string; hint?: string; children: ReactNode }) {
  return (
    // biome-ignore lint/a11y/noLabelWithoutControl: the control is passed as children
    <label className="block">
      <span className="text-[12.5px] font-medium text-ink">{label}</span>
      <div className="mt-1">{children}</div>
      {hint && <span className="mt-1 block text-[11.5px] text-subtle">{hint}</span>}
    </label>
  );
}

export const inputCls =
  "h-9 w-full rounded-[var(--radius-control)] border border-line-strong bg-surface px-3 text-sm text-ink placeholder:text-subtle focus:border-teal-600 focus:outline-none focus:ring-2 focus:ring-teal-600/20 num pointer-coarse:h-11";

/** "8.11.2026" or "2026-11-08" as an ISO date; "" when empty, null when it is no date. */
export function isoDate(text: string): string | null {
  const s = text.trim();
  if (!s) return "";
  const m = /^(\d{1,2})[./](\d{1,2})[./](\d{4})$/.exec(s);
  const iso = m ? `${m[3]}-${m[2].padStart(2, "0")}-${m[1].padStart(2, "0")}` : s;
  const d = new Date(`${iso}T00:00:00Z`);
  return /^\d{4}-\d{2}-\d{2}$/.test(iso) && !Number.isNaN(+d) && d.toISOString().startsWith(iso) ? iso : null;
}

/** A date written dd.mm.yyyy in every browser: the native field follows the browser language and may show US order. */
export function DateInput({
  value,
  onChange,
  readOnly,
}: { value: string; onChange: (iso: string) => void; readOnly?: boolean }) {
  const shown = value ? day(value) : "";
  const [text, setText] = useState(shown);
  useEffect(() => setText(shown), [shown]);
  return (
    <span className="relative block">
      <input
        className={cn(inputCls, "pr-9")}
        inputMode="numeric"
        placeholder={t("dd.mm.yyyy")}
        value={text}
        readOnly={readOnly}
        onChange={(e) => {
          setText(e.target.value);
          const iso = isoDate(e.target.value);
          if (iso !== null) onChange(iso);
        }}
        onBlur={() => setText(shown)}
      />
      {!readOnly && (
        <>
          <CalendarDays className="pointer-events-none absolute right-2.5 top-2.5 h-4 w-4 text-subtle" aria-hidden />
          {/* the browser's calendar behind the icon; keyboard users type the date */}
          <input
            type="date"
            tabIndex={-1}
            aria-hidden
            title={t("Open the calendar")}
            className="absolute right-0 top-0 h-9 w-9 cursor-pointer opacity-0"
            value={value}
            onChange={(e) => onChange(e.target.value)}
            onClick={(e) => e.currentTarget.showPicker?.()}
          />
        </>
      )}
    </span>
  );
}

export function Empty({ icon, title, children }: { icon?: ReactNode; title: string; children?: ReactNode }) {
  return (
    <div className="flex flex-col items-center justify-center gap-2 px-6 py-12 text-center">
      {icon && <div className="text-subtle">{icon}</div>}
      <div className="text-[15px] font-semibold text-navy-900">{title}</div>
      {children && <div className="max-w-md text-[13px] text-muted">{children}</div>}
    </div>
  );
}

export function Spinner({ label }: { label?: string }) {
  return (
    <output className="flex items-center gap-2 p-8 text-sm text-muted">
      <Loader2 className="h-4 w-4 animate-spin" /> {label ?? t("Loading")}…
    </output>
  );
}

export function ErrorBox({ error }: { error: unknown }) {
  return (
    <div className="m-4 rounded-md border border-red-700/20 bg-red-100 px-4 py-3 text-sm text-red-700" role="alert">
      {error instanceof Error ? error.message : String(error)}
    </div>
  );
}

/** (i) next to a title: opens on hover and focus, and on tap, so it also works on touch screens. */
export function InfoTip({ children }: { children: ReactNode }) {
  const [open, setOpen] = useState(false);
  return (
    <Tip content={children} open={open} onOpenChange={setOpen}>
      <button
        type="button"
        aria-label={t("More information")}
        aria-expanded={open}
        onClick={(e) => {
          e.preventDefault(); // Radix closes a tooltip on click; a tap must open it instead
          setOpen(!open);
        }}
        className="relative inline-flex h-6 min-h-6 w-6 shrink-0 items-center justify-center rounded-full text-subtle after:absolute after:size-11 hover:bg-paper hover:text-navy-900 focus:outline-none focus-visible:ring-2 focus-visible:ring-teal-600/30"
      >
        <Info className="h-4 w-4" />
      </button>
    </Tip>
  );
}

/** Table or cards, remembered in this browser per screen (SC-8.39). Table is the default: it compares better.
 *  A phone always gets cards, because a table there has room for two columns only. */
export function useView(screen: string): [View, (v: View) => void] {
  const key = `feelens.view.${screen}`;
  const [view, setView] = useState<View>(() => {
    try {
      return localStorage.getItem(key) === "cards" ? "cards" : "table";
    } catch {
      return "table"; // storage unavailable: default view
    }
  });
  const phone = usePhone();
  return [
    phone ? "cards" : view,
    (v) => {
      setView(v);
      try {
        localStorage.setItem(key, v);
      } catch {
        /* not remembered */
      }
    },
  ];
}

/** True below 640 px, where a table has room for two columns only. */
export const usePhone = () => useSyncExternalStore(onPhoneChange, () => phoneQuery().matches);

const phoneQuery = () => window.matchMedia("(max-width: 639px)");
const onPhoneChange = (cb: () => void) => {
  const q = phoneQuery();
  q.addEventListener("change", cb);
  return () => q.removeEventListener("change", cb);
};

export type View = "table" | "cards";

export function ViewSwitch({ view, onChange }: { view: View; onChange: (v: View) => void }) {
  return (
    <fieldset className="hidden rounded-[var(--radius-control)] border border-line p-0.5 text-[12.5px] sm:flex">
      <legend className="sr-only">{t("View")}</legend>
      {(["table", "cards"] as const).map((v) => {
        const Icon = v === "table" ? Rows3 : LayoutGrid;
        return (
          <button
            key={v}
            type="button"
            aria-pressed={view === v}
            onClick={() => onChange(v)}
            className={cn(
              "flex min-h-8 items-center gap-1.5 rounded-[3px] px-2.5 font-medium",
              view === v ? "bg-navy-900 text-white" : "text-muted hover:text-ink",
            )}
          >
            <Icon className="h-3.5 w-3.5" aria-hidden /> {t(v === "table" ? "Table view" : "Card view")}
          </button>
        );
      })}
    </fieldset>
  );
}

/** A secondary section folded behind one line: title, a short summary, and "Show details". */
export function Fold({
  title,
  summary,
  defaultOpen = false,
  children,
}: { title: string; summary?: ReactNode; defaultOpen?: boolean; children: ReactNode }) {
  const [open, setOpen] = useState(defaultOpen);
  return (
    <section>
      <h2>
        <button
          type="button"
          aria-expanded={open}
          onClick={() => setOpen(!open)}
          className="flex w-full items-center justify-between gap-3 rounded-[var(--radius-card)] border border-line bg-surface px-5 py-3 text-left hover:bg-paper"
        >
          <span className="flex min-w-0 items-center gap-2">
            <ChevronDown className={cn("h-4 w-4 shrink-0 text-subtle transition-transform", open && "rotate-180")} />
            <span className="flex min-w-0 flex-col sm:flex-row sm:items-center sm:gap-2">
              <span className="text-[14px] font-semibold text-navy-900">{title}</span>
              {summary && <span className="text-[13px] text-muted sm:truncate">{summary}</span>}
            </span>
          </span>
          <span className="hidden shrink-0 sm:inline text-[12.5px] font-medium text-teal-700">
            {open ? t("Hide details") : t("Show details")}
          </span>
        </button>
      </h2>
      {open && <div className="mt-2">{children}</div>}
    </section>
  );
}

/** Several folds as one quiet list instead of a stack of boxes. */
export function Folds({ children }: { children: ReactNode }) {
  return (
    <div className="divide-y divide-line overflow-hidden rounded-[var(--radius-card)] border border-line bg-surface [&>section>div]:m-0 [&>section>div]:px-3 [&>section>div]:pb-3 [&>section>h2>button]:rounded-none [&>section>h2>button]:border-0">
      {children}
    </div>
  );
}

/** One sentence on top of a folded card: the fold already carries the title. */
export function FoldNote({ children, actions }: { children: ReactNode; actions?: ReactNode }) {
  return (
    <div className="flex flex-wrap items-center justify-between gap-x-4 gap-y-2 border-b border-line px-5 py-3">
      <p className="min-w-0 flex-1 basis-64 text-[13px] text-muted">{children}</p>
      {actions}
    </div>
  );
}
