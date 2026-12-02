---
id: SC-8.30
title: UI rules for patterns, CTAs, laws of UX and no generic look
status: "Done"
assignee: []
owner: "Make FeeLens UI professional and simple"
model: "claude-opus-5-5"
progress: 100
branch: "claude/project-thread-0hnd90"
pr: "https://github.com/rossotti-alessandro/PortfolioCostEngine/pull/97"
created_date: "2026-12-02 20:40"
updated_date: "2026-12-02 20:33"
labels:
  - ui
  - docs
dependencies: []
parent_task_id: SC-8
priority: P1
paths_owned:
  - ".claude/rules/frontend.md"
  - "docs/design/DESIGN_SYSTEM.md"
  - "docs/research/UX_RECOMMENDATIONS.md"
  - ".agents/skills/**"
  - ".claude/skills/**"
  - "skills-lock.json"
  - "CLAUDE.md"
spec_ref: docs/design/DESIGN_SYSTEM.md
rule_refs:
  - ".claude/rules/frontend.md"
---

> **One-liner**: The UI rules say how every screen is built (page anatomy, component choice, CTA hierarchy, progressive disclosure, laws of UX, CRM/ERP patterns, what reads as generated), and agents get vetted design skills to apply them.

## Description

### Context

Ale (2026-12-02) asked whether the project has proper rules for UI, UX, components, CTAs and laws of UX,
whether the screens look professional (CRM/ERP grade, not "AI slop"), and asked for front-end design
plugins. `.claude/rules/frontend.md` (25 lines) covers numbers, status chips and evidence links but not
page anatomy, component selection, CTA hierarchy per screen, empty/loading/error states, progressive
disclosure or the laws of UX. `DESIGN_SYSTEM.md` has tokens and house components but no list of patterns
to avoid. Agents have no design skill in `.agents/skills/`.

### User Flow Impact

None directly; later UI stories follow one written standard and a review checklist.

### Performance / Efficiency Impact

No runtime impact (docs and skills only).

### Proposed Approach

1. `.claude/rules/frontend.md`: page anatomy, disclosure levels (answer, breakdown, evidence), CTA
   hierarchy, component choice table, states, copy, laws of UX applied to this product, CRM/ERP table
   patterns, "reads as generated" list, PR review checklist.
2. `DESIGN_SYSTEM.md`: § 9 patterns to avoid and § 10 laws of UX with the concrete FeeLens rule each one
   produces; keep tokens.
3. Vendor vetted Apache-2.0 design skills into `.agents/skills/` (symlinked in `.claude/skills/`) and pin
   them in `skills-lock.json`: Anthropic `frontend-design`, and `design-critique`, `ux-copy`,
   `accessibility-review` from Anthropic knowledge-work-plugins. Name them in CLAUDE.md agent working style.

### Risks & Follow-ups

- The visual fixes that follow from the new rules are SC-8.31.

## Acceptance Criteria

- [x] #1 frontend.md covers page anatomy, disclosure, CTA hierarchy, component choice, states, laws of UX and a review checklist
- [x] #2 DESIGN_SYSTEM.md lists patterns to avoid with the reason for each
- [x] #3 design skills vendored with licence and pinned in skills-lock.json; CLAUDE.md names when to use them
- [x] #4 `./scripts/local-gate.sh` prints GATE PASSED

## Implementation Notes

Skills vendored verbatim from anthropics/claude-plugins-official@57af107 (frontend-design) and
anthropics/knowledge-work-plugins@7c79abd (design-critique, ux-copy, accessibility-review), Apache-2.0,
LICENSE.txt beside each; `computedHash` in skills-lock.json is the SHA-256 of the vendored SKILL.md.
The Claude.ai plugin directory also lists "UI/UX Behaves" (community); not vendored, no licence on file.

## Outcome

- **Status**: completed
- frontend.md: page anatomy, three disclosure levels, component choice, CTAs, numbers, copy, laws of UX,
  CRM/ERP patterns, responsive, review checklist. DESIGN_SYSTEM.md § 9 patterns to avoid, § 10 laws of UX.
- Four design skills vendored and pinned; CLAUDE.md says when to use them.

## Branch & Commits

| Branch | Hash | Date | Description |
| ------ | ---- | ---- | ----------- |
| claude/project-thread-0hnd90 | 721d17c | 2026-12-02 | UI rules, patterns to avoid, laws of UX, design skills |

## Issues Encountered
