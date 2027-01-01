---
description: Frontend conventions. Page anatomy, components, CTAs, laws of UX, numbers, client vs analyst surfaces.
paths:
  - "frontend/**"
---

# Frontend rules

Decision records: [0001 stack](../../docs/adr/0001-stack.md), [0002 design system](../../docs/adr/0002-design-system.md).
Tokens, house components, patterns to avoid and the laws of UX: [docs/design/DESIGN_SYSTEM.md](../../docs/design/DESIGN_SYSTEM.md).
UX input: `docs/research/UX_RECOMMENDATIONS.md`. Skills for UI work: `frontend-design` (look),
`design-critique` (screenshot review), `ux-copy` (labels, empty and error states), `accessibility-review`.

The product is a professional tool for a Swiss wealth manager: think private-bank annual report plus a
CRM/ERP work queue. Calm, precise, quiet. The user must understand the answer in five seconds and be
able to reach the source page of any number in two clicks.

## 1. Page anatomy (every screen, in this order)

1. **Title row**: page title (unique, says what the page is), at most one primary action on the right.
2. **Answer**: the one figure or status the user came for, with its context in one plain sentence.
   Emphasis (size, weight, colour) is spent here and nowhere else.
3. **Work**: what needs the user now (to-do list, missing documents, values to check), ranked, short
   (5 rows then "Show all N").
4. **Breakdown**: tables and charts that explain the answer.
5. **Detail**: everything else folded (`Fold`, row expansion, side panel, `InfoTip`).

Nothing above the answer except navigation. A section with nothing to show is not rendered (no
"0 items" cards), except the empty state of the page itself.

## 2. Progressive disclosure (three levels, never more)

| Level | Shows | Opens with |
|---|---|---|
| 1 Answer | total, % and bps, coverage, count of undetermined costs | always visible |
| 2 Breakdown | layers, ledger lines, review points, documents | visible, short, "Show all" |
| 3 Evidence | formula, inputs, source crop, decision trail, full page | click on the number (side panel) |

Explanations of jargon (TER, OCF, retrocession, bps) live in `InfoTip` next to the label, one sentence.
Never repeat the same fact on one screen (one undetermined cost is listed once, linked from elsewhere).

## 3. Components: which one, when

| Need | Use | Not |
|---|---|---|
| A figure with a label | `Kpi` in a `StatGrid`, or the answer card | a big number in a coloured box |
| A list of records | table (`td.num` for figures), sticky header, row click = open; `ViewSwitch` offers cards as a second view, and a phone always gets cards | cards as the only view on a desktop |
| A document | `docName()` ("Bank Alpha: Price schedule"); the file name only in details and tooltips | the uploaded file name |
| A status | `StatusBadge` / evidence chip with icon and text | a coloured dot alone |
| Optional detail | `Fold`, several in one `Folds` list, row expansion, side panel | a modal, a stack of boxed cards |
| A blocking confirmation (delete, send) | `Dialog` with the verb on the button | `window.confirm` |
| A short explanation | `InfoTip` | a paragraph above the table |
| A choice among 2 to 4 views | segmented control (Chart / Table) | tabs that hide the answer |
| Nothing yet | `Empty` with one sentence and the one action that fixes it | a blank card |
| Waiting | `Spinner` with what is happening, `aria-live` | a skeleton that hides real state |
| Failure | `ErrorBox`: what failed and what to do | "Something went wrong" |

Reuse the house components in `src/components/ui.tsx` before writing markup; a new component needs a
second user before it moves into `ui.tsx`.

## 4. Calls to action

- One filled primary button per screen (the next step of the flow). In a cost review it is the header's `NextStep`. Secondary is outlined, tertiary is a
  text link. Two filled buttons on one screen is a bug.
- Labels are verb + object in sentence case: "Upload documents", "Copy request letter", "Export report".
  Never "Submit", "OK", "Click here", never an arrow or emoji appended.
- The same action keeps the same word everywhere (button "Approve" → toast "Approved").
- Destructive actions are red, confirmed in a `Dialog` that names what is lost.
- No inert controls: a visible button does something real or is not rendered. A disabled button says
  why in a tooltip.
- Targets ≥ 32 px high on desktop and ≥ 44 px on touch (Fitts).

## 5. Numbers and evidence

- Right-aligned, `tabular-nums`, Swiss grouping (`1'234.50`) through the one shared formatter. Currency
  code on every total. Percent with bps on cost screens.
- Every number on a cost screen opens its evidence (page + highlight, or sheet + cell) in the side panel.
- Unknown is "Not determined" with the document that would resolve it, never 0, never a dash, never a
  range "0 – 0".
- Money arrives from the API as strings. The frontend formats; it never re-computes totals.
- Status is never colour alone: every evidence chip has text and an icon.

## 6. Copy

- Plain language, sentence case everywhere (headings, buttons, table headers). No ALL CAPS labels.
- Say what the user can do, not how the system works ("Not determined yet" not "null atom").
- One idea per sentence; sentences under 20 words; numbers in figures.
- Errors say what happened and what to do, without apology. Empty states invite the one next action.
- i18n from day one: every string through `t()`; Italian and English shipped, German next.

## 7. Laws of UX (how each one applies here)

Hick (fewer choices) · Miller (chunks of 5 to 7) · Fitts (big near targets) · Jakob (behave like the
tools users know) · Tesler (the system absorbs complexity) · Doherty (respond under 400 ms) · Von
Restorff (one thing stands out) · Serial position (first and last items remembered) · Proximity and
common region (group by space, not boxes) · Peak-end (finish on a clear result) · Aesthetic-usability ·
Goal gradient (show progress). The concrete FeeLens rule for each is in DESIGN_SYSTEM.md § 10.

## 8. CRM / ERP patterns

- Lists are tables: sortable headers, filters above, count of results, row click opens the record,
  bulk actions appear only when rows are selected.
- A record page: header (name, stage, owner, key figure), next action, then activity timeline.
- Work queues open on "Needs you", keyboard j/k move, a accept, e edit, r reject.
- Every change is logged (who, when, old → new) and visible from the record.
- The CRM is the home page.

## 9. Responsive and accessibility

- No page scrolls sideways at 390, 820, 1280 or 1440 px (`tests/e2e/responsive.spec.ts`). Wide tables
  scroll inside their card.
- Keyboard path works; focus ring 2 px accent; `aria-live` for job progress; text resizes to 200%.
- Every chart has a table twin. Contrast AA for every text pair.

## 10. Surfaces

- The client report route never fetches internal-margin endpoints. Analyst workspace and client report
  are separate layouts. Synthetic data shows the SYNTHETIC mark.

## 11. Review checklist (paste in every UI PR)

- [ ] Answer first; emphasis only on the key figure; one primary button
- [ ] No fact repeated on the screen; detail behind fold, (i) or the side panel
- [ ] Every number opens its evidence; unknowns say "Not determined" + the document
- [ ] Sentence case, no ALL CAPS labels, verb-first CTAs, EN and IT strings
- [ ] No item from DESIGN_SYSTEM.md § 9 (patterns to avoid)
- [ ] Phone 390 px and tablet 820 px screenshots checked; e2e green (the full gate runs it)
- [ ] QA checks (`docs/research/QA_JUDGE.md`) show no new major finding on the pages touched, EN and IT
