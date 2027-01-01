# Design system

Decision: [ADR 0002](../adr/0002-design-system.md). Implementation: `frontend/src/styles/tokens.css`
(CSS variables, mapped to Tailwind v4 with `@theme`), `frontend/src/components/ui/` (shadcn/ui),
`frontend/src/components/` (house components). UX flow: `docs/research/UX_RECOMMENDATIONS.md`.

Character: a Swiss private bank's annual report, not a fintech app. Calm surfaces, strong type, precise
numbers, colour only where it carries meaning.

## 1. Colour tokens

| Token | Light value | Use |
|---|---|---|
| `--color-bg` | `#F4F6F8` | app background (cool neutral; the warm cream was a generated-UI default, § 9) |
| `--color-surface` | `#FFFFFF` | cards, tables, panels |
| `--color-surface-muted` | `#ECEFF3` | table headers, sidebars, disabled |
| `--color-border` | `#DCE1E7` | hairlines (1px) |
| `--color-text` | `#14202E` | primary text |
| `--color-text-muted` | `#5B6676` | labels, captions |
| `--color-primary` | `#0F2A4A` | navy: primary buttons, active nav, headings accents |
| `--color-primary-fg` | `#FFFFFF` | text on primary |
| `--color-accent` | `#0F766E` | teal: links, focus ring, selected rows, Safe Capital scenario series |
| `--color-accent-soft` | `#E3F2F0` | selected background, highlight fill (25% opacity in viewer) |
| `--color-warning` | `#A84C07` | amber: estimated, needs review, partial coverage |
| `--color-warning-soft` | `#FDF3E2` | warning background |
| `--color-danger` | `#B42318` | red: unknown material cost, blocked, destructive |
| `--color-danger-soft` | `#FDECEA` | danger background |
| `--color-success` | `#1E7A46` | observed and reconciled |
| `--color-success-soft` | `#E7F4EC` | success background |

Contrast: every text/background pair above meets WCAG 2.2 AA (≥ 4.5:1 for body text). Verify any new pair.

### Evidence status (fixed mapping, never colour alone)

| Status | Label (en / it) | Icon (lucide) | Colour |
|---|---|---|---|
| observed | Observed / Rilevato | `check-circle-2` | success |
| contractual | Contractual / Contrattuale | `file-signature` | primary |
| estimated | Estimated / Stimato | `gauge` | warning |
| illustrative | Illustrative / Illustrativo | `flask-conical` | text-muted |
| unknown | Not determined / Non determinato | `circle-help` | danger |
| not_applicable | Not applicable / Non applicabile | `minus-circle` | text-muted |

### Chart palette (cost layers, in this order)

Service/advisory `#0F2A4A` · Custody `#2F5D8A` · Trading/FX `#6B8FB3` · Product (TER/OCF) `#0F766E` ·
Product transaction costs `#5FA8A0` · Implicit/spreads `#B7C9D9` · Wrapper/insurance `#8C6D46` ·
Taxes and duties `#A3A3A3` · Unknown: hatched pattern with label, no fake length.

## 2. Typography

- UI: **Inter** (self-hosted), `font-feature-settings: "tnum" 1, "cv11" 1` on numeric cells.
- Code/ids/ISIN: **IBM Plex Mono**.
- Scale (rem): 0.75 caption · 0.875 body-sm/table · 1 body · 1.125 lead · 1.5 h3 · 1.875 h2 · 2.25 h1 · 3 hero figure.
- Weights: 400 body, 500 labels/table headers, 600 headings, 700 hero figures only.

## 3. Space, shape, elevation

- Spacing: 4 px base (`1 = 4px`). Page padding 24/32, card padding 20, table cell 8×12, compact 6×10.
- Radius: square look. 4 px controls (`--radius-control`: buttons, inputs, selects), 6 px cards
  (`--radius-card`), 3 px badges and chips; full circles only for dots and step numbers. Elevation:
  hairline borders, no card shadows; one shadow level for popovers/dialogs only.
- Layout: left nav 240 px (collapsible to 64), content max-width 1440, review screen full-bleed split 55/45.
- Wide windows: the menu button sits in the sidebar header; the 56 px top bar appears only while the sidebar
  is closed. The sidebar column runs the full page height.
- Responsive: below 768 px a bottom tab bar (Clients, Scan, Library, Menu; 52 px targets, safe-area
  padding) replaces the top menu button; Menu opens the left drawer (closes on navigation, Escape, tap
  outside). Scan opens the camera on the open review's Documents page (`?scan=1`), or first asks which
  review on the Cost reviews list. The top bar holds only the brand (48 px); the step bar scrolls sideways and keeps the current step in view. No page
  scrolls sideways at 390, 820, 1280 or 1440 px (`tests/e2e/responsive.spec.ts`). Wide tables scroll inside
  their card; cards never grow wider than their column (`min-w-0`) and card headers wrap their actions. On a
  phone, chart columns that duplicate a number hide, and secondary columns move under the row's name.
- Info (i): opens on hover, focus and tap (`InfoTip`), closes on a second tap or a tap outside.
- Guided tour: steps in `lib/tour.ts`, each pointing at one element by `data-tour`. Keep the attribute when you
  move or rename that element; `tests/e2e/tour.spec.ts` fails when a step no longer finds it.
- Drag and drop: files dragged over the Documents page show a full-page drop overlay with the file count;
  files the API would refuse (type, 25 MB) are refused in the browser with the reason. Board cards show a grip,
  dim while dragged, and the target column gets a dashed teal outline; every move is announced. Every drag has
  a click path ("Choose files", "Move to…") for keyboard and touch.
- Motion: only to show what changed (menu opens, row expands, panel appears): `pce-in` 140 ms fade and 4 px
  slide, `pce-fade` for scrims. `prefers-reduced-motion` turns all of it off. "Skip to content" is the first
  tab stop.

## 4. Numbers

- One formatter for the whole app: `formatMoney(value: string | null, ccy, locale)`.
  Default `de-CH` grouping: `CHF 1'234'567.50`. `null` → "Not determined" (never 0, never "-").
- Percent with 2 decimals plus bps on cost screens: `1.08% (108 bps)`.
- Right-aligned, tabular numerals, currency code always visible on totals.
- Negative savings shown with a minus sign and danger colour, never hidden.
- A figure is one unit and never wraps (`.money`, `td.num`). In a figure card the currency code is small and
  muted before the figure (`Money` in `components/ui.tsx`).
- Figure cards (`Kpi`): sentence-case label on one line, figure 26 px semibold, one line of context at the
  bottom, equal height in a row. Rows of cards use `StatGrid` (auto-fit, min 220 px) so they reflow to
  fewer columns instead of squeezing the figure.

## 5. House components

| Component | Purpose / rule it enforces |
|---|---|
| `Money`, `Bps` | the formatter above; `null` renders the Unknown chip |
| `StatusChip` | evidence status with icon + label + colour from § 1 |
| `EvidenceLink` | wraps any number; click opens `SourceViewer` at page + bbox or sheet + cell |
| `SourceViewer` | PDF.js page + highlight rectangle (accent-soft fill, accent 2px border), zoom, page nav; sheet grid for XLSX |
| `EvidencePanel` | right side panel opened by any number (`components/Trace.tsx`), non-modal: the page stays usable and another click replaces the content. Formula → inputs → `SourceCrop` → `DecisionTrail` |
| `SourceCrop` | the cited row cropped from the page at readable size, context dimmed, one box with the value tag; "Show full page" opens `SourceViewer` in focus mode (only the cited box until "Show all values") |
| `DecisionTrail` | read (text, OCR or cell, engine, confidence) → automatic checks (fact review: readers, checks, reasons) → person (accept / correct old → new / reject, who, when) → used in. A step with no data says so; never an invented check (`lib/trail.ts`) |
| `CoverageMeter` | "82% of expected cost categories evidenced"; mandatory next to every headline total |
| `GapCard` | an unknown cost + the document that would resolve it + "Add to request letter" |
| `CostWaterfall` | stacked/waterfall by layer with unknown hatched; table twin toggle |
| `ScenarioCompare` | current vs same-holdings vs changed-holdings, with comparability badge |
| `StepBar` | Documents → Check values → Costs → Compare → Report across the top of the prospect header (`components/Shell.tsx`), always visible; done tick per step, count of values still to check; Internal economics as a lock link at the right end |
| `NextStep` | the one filled button of a review, in its header on every step and on the client record: the first open job (`lib/nextStep.ts`); hidden on the page where that job is done. Pages add no second filled button for it |
| `Folds` | secondary sections as one list of closed rows, each with its count; not a stack of boxed cards |
| `AccountMenu` | bottom of the sidebar: user, language and demo role; opens language switch, role picker and sign-out. The sidebar itself holds only places: Clients, Library, Settings (team and activity log inside) |
| `CrmHeader` | title "Clients", four views of the same clients (Board, List, Cost reviews, Funnel) and the one "New client" button: name and tax domicile, the rest under "More details", then straight to the documents |
| `SettingsFrame` | section list for everything an administrator touches: rules, prices, report, team, activity, server, history; a section shows only to a role that may open it |
| `ReviewTable` | Check values queue (`pages/Review.tsx`): Needs you · Confirmed by checks · Checked by a person · All, opening on Needs you; "Why you" in words (`whyYou` in `lib/trail.ts`: extraction flags, scanned page, confidence below 90%); zoomed source row; keyboard j/k move, a accept, e correct, r reject |
| `DemoWatermark` | "SYNTHETIC DEMO" on every page and export when the dataset is synthetic |

## 6. Screens (analyst workspace and client report)

1. **Clients**: what needs you today, one line on the open pipeline, the board. The client record: stage as one select in the header, the cost review with its next step, next action, history. Counts and rates live on Funnel only.
2. **Intake**: alias, base currency, domicile, consent; drop zone; live classification; required-documents checklist. CTA "Analyse", secondary "Request missing documents". Documents list: one line per file (File, Type, Bank or issuer, Date, Values, Status, link to how it was processed; below 1360 px type and bank sit under the file name, on phones the date hides and status is its icon), documents needing a check first, 6 shown then "Show all"; read-with, fingerprint, warnings and the type selector open under the row. The drop zone shrinks to one line once documents exist.
3. **Review**: split screen, low-confidence first, reconciliation banner at top.
4. **Costs**: answer card first (known annual cost, "at least" when incomplete, one sentence with % and bps of assets and the count of undetermined costs; debited, inside products and "known costs read from documents" (share of the known amount, with the count of undetermined costs under it) and the verdict beside it), then one table "Cost by layer": a bar, rate and CHF per layer, opening to its lines; then `Folds`: documents to ask for (open when that is the next step), points to review, confidence, checks, coverage, holdings. Each undetermined cost is listed once, as the document that would resolve it.
5. **Compare**: saving first, layers today against the proposal, what the saving leaves out (always visible), then `Folds`: assumptions, proposal lines, inputs (open while example prices remain).
6. **Internal** (analyst-only route, separate layout): contribution margin, decision gates.
7. **Report**: "Ready to send?" checklist first (values still needing a person, documents to ask for, undetermined costs listed not zeroed, senior approval; each links to where it is resolved; it informs, never blocks), then client-safe one-pager + appendix, PDF export, approved figures only, DemoWatermark when synthetic. PDF options and the log are folded. The audit trail is a decision log: consecutive events with the same action and user collapse into one row with a count.

## 7. Calls to action

One primary button per screen (navy, filled, `Button` default), secondary outlined (`outline`, or `accent`
= teal outline for a positive secondary such as "Load synthetic demo"), tertiary text (`ghost`). Verb-first labels
("Analyse documents", "Approve figures", "Export report"). Destructive actions red and confirmed. No
disabled-without-reason buttons: show why in a tooltip.

## 8. Accessibility checklist (per PR touching UI)

Keyboard path works · focus visible (2 px accent ring) · status not colour-only · chart has table twin ·
contrast checked · `aria-live` for job progress · screen titles unique · text resizes to 200% without loss.

## 9. Patterns to avoid (they read as generated or templated)

Each item has a reason; an exception needs the reason it does not apply. Source: the `frontend-design`
skill's list of generated-UI tells, checked against this product (2026-12-02).

| Avoid | Why | Do instead |
|---|---|---|
| ALL CAPS tracked labels above sections, panels and table headers | template chrome; harder to read | sentence-case label, 500 weight, muted colour |
| Meta strings glued with middle dots on every line (`A · B · C`) | reads as generated; hides which part matters | one label + value pairs, or a small table; keep dots only for 2 short facts |
| "Eyebrow" lines like `PRIORITY 2 · CHF 79'995 AFFECTED` | shouts; repeats what the row says | badge for the priority, figure in the figure column |
| A grid of identical cards for a list of records | wastes space, breaks scanning and sorting | a table |
| Every row prefixed with the same words ("Flagged at extraction: …") | noise; the eye stops reading | group under one heading, keep the row specific |
| A range that is not a range (`CHF 0 – CHF 0`) | looks like a bug, implies a measured zero | "Not estimated yet" + count |
| Large blocks of red or amber text | alarm fatigue; emphasis must go to the key figure | one coloured word or badge, the sentence in body colour |
| Gradient washes, soft shadows on every card, rounded pills everywhere | SaaS-kit look | hairlines, square 4/6 px radius, shadow only on popovers |
| Fade-and-slide on every section, hover lift on cards | decoration, not feedback | motion only to show what changed |
| Arrows or emoji appended to buttons and links | template habit | verb + object |
| Truncating the one name the user needs (`… Fund (L.`) | loses the identity of the record | wrap to two lines, truncate secondary text only |
| Empty chrome (a desktop top bar holding only a menu icon) | costs height, adds nothing | top bar only where it holds navigation (phone) |

## 10. Laws of UX applied to FeeLens

| Law | FeeLens rule |
|---|---|
| Hick's law | One primary action per screen; at most 5 to-do rows before "Show all"; filters folded until used |
| Miller's law | Chunk long lists into groups of 5 to 7 (cost layers, review points by kind) |
| Fitts's law | Primary action top right of its section; targets ≥ 32 px desktop, ≥ 44 px touch |
| Jakob's law | Tables, side panels and keyboard shortcuts behave like the CRM/ERP and spreadsheet tools analysts use |
| Tesler's law | The system carries the complexity: inclusion graph, FX, double-count rules happen in the engine, the UI states the result |
| Doherty threshold | Feedback under 400 ms: optimistic row state, `aria-live` progress for long jobs, never a frozen button |
| Von Restorff effect | Only the answer figure is large and bold; colour reserved for status and the one alert |
| Serial position | Most important row first (largest cost, highest priority), totals last |
| Proximity / common region | Group with spacing and one hairline; do not box every row |
| Peak-end rule | Each flow ends on a clear result: report ready, PDF exported, with what was checked |
| Aesthetic-usability | Consistent alignment, tabular figures and a quiet palette make numbers trusted; polish is part of accuracy |
| Goal gradient / Zeigarnik | Step bar with ticks and "N values to check" shows how close the review is to done |

## 11. One word for each thing (SC-8.61)

Same word on every screen, in the client PDF and in the letters. `src/lib/i18n.test.ts` refuses the old words.

| English | Italian | Not |
|---|---|---|
| holding | posizione | position, titolo |
| price list | tariffario | tariff, schedule, listino |
| fee agreement | accordo sulle commissioni | accordo commissionale |
| statement of assets | estratto patrimoniale | portfolio statement |
| cash statement | estratto conto | account statement |
| cost report | rendiconto dei costi | ex-post report |
| client report | rapporto per il cliente | report |
| not determined | non determinato | unknown, missing amount |
| rate | percentuale; "Commissione (bps)" as a column | aliquota |
| to check / checked by a person | da verificare / verificato da una persona | validate |
| automatic check | controllo automatico | validation |
| send back for corrections | rinviare per correzioni, "Da correggere" | rimandare (also means postpone) |
| delete / remove | eliminare (data) / rimuovere (from a list) | erase |
| reject | respingere | scartare |
| AI | IA | AI in Italian |

Full sentences, "tu" in the app, "voi" in letters to a bank. A button says what it does; an error says what to do next.

## 12. Phone (SC-8.61)

- On a touch screen every control is ≥ 44 px and every field is 16 px, set once in `src/index.css`.
- WCAG 2.2 AA on every page, desktop and phone: `tests/e2e/a11y.spec.ts` (axe-core), also keyboard focus and 320 px.
- Installable from the browser (`public/manifest.json`, "Install the app" in the account menu). No service worker:
  nothing about a client is kept on the phone.
