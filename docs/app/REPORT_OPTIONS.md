# Client report options (SC-8.45)

Code: `pce/report_options.py` (options, bank and product rows), `pce/report.py` (PDF).

| Option | Default | Prints |
|---|---|---|
| `comparison` | on | The proposal beside today's costs. Off: today's all-in cost only, no saving. |
| `chart` | on | Yearly cost per layer as bars; the table below repeats every figure. |
| `banks` | on | Assets, known cost and bps at each bank, when there is more than one. |
| `products` | on | Yearly cost inside each fund and structured product. |
| `hidden_costs` | on | Each hidden cost with its range, or the document that would settle it. |
| `other_funds` | off | The proposal with replaced funds. Never merged with the like-for-like saving. |
| `documents_needed` | on | What to ask the client for. |
| `glossary` | on | Six terms in plain words. |
| `sources` | on | Appendix: every figure with its document and page. |

**Always printed, not an option:** undetermined costs, draft or approved state, what the figures rest on,
the standard notice, the SYNTHETIC mark. No option changes a figure.

**Who sets what**

- Firm (Settings, Client report; senior or admin): name, logo, colour, contact, extra notice, default sections.
- Review (Report page; anyone who can edit the review): its own sections and a note to the client.

**Approval** covers the figures, the sections and the note. Approving freezes the sections, so a later firm
default does not reach an approved report; changing sections or note cancels the approval. Firm branding and
the extra notice are outside the approval: only senior or admin change them, and the activity log keeps it.

An amount that is only partly known reads "at least"; one not known at all reads "unknown", never CHF 0.
