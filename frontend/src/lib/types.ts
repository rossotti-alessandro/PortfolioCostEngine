export type Measurement =
  | "observed"
  | "contractual"
  | "public_tariff"
  | "estimated"
  | "illustrative"
  | "maximum"
  | "unknown"
  | "not_applicable";

export type Role =
  | "counted"
  | "included_in_parent"
  | "corroborating"
  | "unknown"
  | "not_applicable"
  | "not_a_paid_cost"
  | "one_off";

export interface Evidence {
  page: number | null;
  bbox: number[] | null;
  page_width: number | null;
  page_height: number | null;
  sheet: string | null;
  cell: string | null;
  snippet: string;
  engine: string;
  confidence: number;
}

export interface Fact {
  id: number;
  document_id: number;
  key: string;
  kind: string;
  field: string;
  label: string;
  value: string | null;
  value_extracted: string | null;
  currency: string | null;
  isin: string | null;
  fee_code: string | null;
  fee_label: string | null;
  measurement: string | null;
  extra: Record<string, unknown>;
  evidence: Evidence;
  status: "extracted" | "accepted" | "corrected" | "rejected" | "manual";
}

/** What the expert agent proposes for a doubtful value or a possible miss (SC-5.24). Never applied by itself. */
export interface ExpertProposal {
  action: "confirm" | "correct" | "new" | "not_a_fee" | "abstain";
  value: string | null;
  unit: string;
  currency: string | null;
  page: number | null;
  bbox: number[] | null;
  quote: string;
  reason: string;
  dropped: string;
  model: string;
}

export interface ExpertStatus {
  status: "queued" | "running" | "done" | "failed";
  done: number;
  total: number;
  model: string;
  error: string | null;
}

/** Who a document is about and what it is (SC-8.39); docName() turns it into text. `n` numbers repeats. */
export interface DocumentName {
  who: string | null;
  type: string;
  date: string | null;
  n: number;
}

export interface DocumentRow {
  id: number;
  filename: string;
  name: DocumentName;
  sha256: string;
  size: number;
  media_type: string;
  doc_type: string;
  doc_type_label: string;
  detected_type: string;
  profile: {
    expert?: ExpertStatus;
    institution: string | null;
    jurisdiction: string | null;
    language: string | null;
    as_of: string | null;
    period_start: string | null;
    period_end: string | null;
    currency: string | null;
    engines: string[];
    warnings: string[];
    page_count: number;
    manual?: boolean; // typed by a person, no file (SC-8.34)
    currency_chosen?: string | null; // by a person, for amounts that print none (SC-5.82)
    unread_tables?: number[]; // pages whose holdings table was not read (SC-5.80)
    named_tables?: number[]; // pages read with columns a person named (SC-8.62)
  };
  pages: { number: number; width: number; height: number; engine: string }[];
  status: string;
  uploaded_at: string;
  uploaded_by: string;
  fact_count: number;
  without_currency: number; // amounts in no total until a person says their currency (SC-5.82)
}

/** One input of a computed number, with where it was read (inline from the analysis payload). */
/** What the extraction's own checks said about a value (fact.extra.review, SC-5.8 / SC-5.14). */
export interface ExtractionReview {
  status: string; // accepted | needs_review
  reasons?: string[];
  engines?: string[];
  checks?: { name: string; passed: boolean; detail?: string }[];
  alternatives?: { value?: string | null; engine?: string }[];
}

export interface EvidenceRef {
  fact_id: number;
  role: "value" | "basis" | "fx_rate";
  document_id: number;
  filename: string;
  document_name: DocumentName;
  where: string;
  field: string;
  label: string;
  value: string | null;
  value_extracted: string | null;
  currency: string | null;
  status: Fact["status"];
  review: ExtractionReview | null;
  page: number | null;
  bbox: number[] | null;
  sheet: string | null;
  cell: string | null;
  snippet: string | null;
  engine: string | null;
  confidence: number | null;
}

export interface ReviewPoint {
  key: string;
  kind:
    | "not_determined"
    | "low_confidence"
    | "extraction_flag"
    | "corrected"
    | "unreviewed"
    | "list_price"
    | "rate_high"
    | "large_driver"
    | "unused_mentions"
    | "check";
  severity: "high" | "medium" | "low";
  atom_id: string | null;
  fact_ids: number[];
  amount: string | null;
  vars: Record<string, string>;
}

/** The figures behind the total that a person still has to accept, by area (SC-8.40). */
export interface CheckLine {
  key: string;
  /** Cost layer (L1..L10) or "positions". */
  area: string;
  label: string;
  amount: string | null;
  state: "confirmed" | "check" | "passed";
  reasons: string[];
  /** Values not yet handled by a person: accepting the line accepts these. */
  fact_ids: number[];
  evidence: EvidenceRef[];
  /** Days the printed fee covers, when the amount was scaled to a year. */
  scaled_days?: number;
}

export interface CheckPlan {
  figures: number;
  confirmed: number;
  passed: number;
  /** Share of the known cost that needs nobody; null without a known cost. */
  covered_pct: number | null;
  /** Measured, amount-weighted, in steps of 5; null until every machine-read figure has a measured probability. */
  accuracy: number | null;
  areas: { key: string; amount: string; figures: number; to_check: number; not_determined: number }[];
  to_check: CheckLine[];
}

export interface Atom {
  id: string;
  fee_code: string;
  fee_label: string;
  layer: string;
  label: string;
  institution: string | null;
  instrument_id: string | null;
  amount: string | null;
  bps: string | null;
  measurement: Measurement;
  incidence: string;
  recurring: boolean;
  included_in: string | null;
  corroborates: string | null;
  role: Role | null;
  rate_bps: string | null;
  basis_amount: string | null;
  evidence_fact_ids: number[];
  evidence_sources?: string[];
  evidence?: EvidenceRef[];
  formula: string;
  note: string;
  materiality: string;
  /** How far this figure can be trusted, from its source tier (SC-7.13). null for an unknown cost. */
  confidence?: FigureConfidence | null;
}

export interface FigureConfidence {
  score: number;
  band: "strong" | "supported" | "indicative" | "range_only";
  tier: string;
  source: string;
  /** "Reason: +N" lines, base score first. */
  reasons: string[];
  verified: boolean;
  conflict: boolean;
}

export interface Ledger {
  total_known: string;
  billed_known: string;
  embedded_known: string;
  one_off_known: string;
  total_bps: string | null;
  scope_aum: string | null;
  is_complete: boolean;
  verified_share: string | null;
  by_measurement: Record<string, string>;
  by_layer: Record<string, string>;
  by_institution: Record<string, string>;
  by_instrument: Record<string, string>;
  unknown: string[];
  warnings: string[];
  atoms: Atom[];
}

export interface Comparison {
  current_known: string;
  proposal_known: string;
  annual_saving: string;
  annual_saving_bps: string | null;
  bound: "point" | "at_least" | "at_most" | "indeterminate";
  /** False when there is no CHF asset base or no known current cost. The amounts are then not a claim. */
  saving_claimed?: boolean;
  migration_one_off: string;
  first_year_net: string;
  five_year_net: string;
  payback_months: string | null;
  like_for_like: boolean;
  caveats: string[];
}

export interface Check {
  key: string;
  title: string;
  status: "pass" | "warn" | "fail" | "info";
  detail: string;
  fact_ids: number[];
  sources?: string[];
  evidence?: EvidenceRef[];
}

export interface MissingRequest {
  key: string;
  priority: number;
  institution: string | null;
  title: string;
  ask_for: string;
  reason: string;
  blocks: string[];
  assets_affected: string;
  document_type: string;
  status: "open" | "sent" | "waived";
  /** When it was marked requested (SC-8.33). */
  sent_at?: string | null;
  /** Documents that answer this request but did not close the gap: the analyst should open them. */
  received?: { document_id: number; filename: string }[];
}

export interface Holding {
  fact_id: number;
  document_id: number;
  institution: string;
  isin: string | null;
  name: string;
  asset_class: string;
  asset_class_inferred: boolean;
  value: string | null;
  currency: string;
  value_ccy?: string;
  /** Fact status. ``extracted`` means a person has not checked the line. */
  status?: "extracted" | "accepted" | "corrected" | "rejected" | "manual";
  synthetic_isin: boolean;
  weight_pct: string | null;
}

/** What the firm and its custodian charge (pce.settings.Tariff): part of a proposal and of the settings. */
export interface Tariff {
  custodian: string;
  eam_tiers: [string | null, string][];
  eam_tier_method: "marginal" | "whole_base";
  vat_pct: string;
  custody_bps: string;
  custody_min: string;
  brokerage_bps: string;
  fx_bps: string;
}

/** Parts of a real client's proposal that are still the demo's example figures. */
export type ExampleInput = "prices" | "turnover" | "fx_volume";

export interface ProposalConfig extends Tariff {
  firm_name: string;
  annual_turnover_chf: string;
  fx_notional_chf: string;
  migration: Record<string, string>;
  internal: { servicing_cost: string; onboarding_cost: string; min_margin_pct: string };
  optimized_swaps: { from: string; to: string; to_name: string; to_ongoing: string; to_transaction: string }[];
}

export interface HiddenCost {
  key: string;
  fee_code: string;
  label: string;
  institution: string;
  basis: string | null;
  needs: string;
  note: string;
  status: "range" | "not_estimated";
  low: string | null;
  high: string | null;
  method: string;
}

export interface Analysis {
  engine_version: string;
  synthetic: boolean;
  prospect: { id: number; code: string; label: string; domicile: string; synthetic: boolean };
  aum: {
    total: string;
    valued?: boolean;
    cash: string;
    custody_eligible: string;
    by_institution: Record<string, string>;
  };
  institutions: {
    name: string;
    legal_name: string | null;
    jurisdiction: string | null;
    as_of: string | null;
    assets: string;
    valued?: boolean;
    documents: number[];
  }[];
  holdings: Holding[];
  current: Ledger;
  coverage: {
    institution: string;
    assets: string;
    valued?: boolean;
    jurisdiction: string | null;
    cells: Record<string, string>;
  }[];
  checks: Check[];
  review_points: ReviewPoint[];
  unused_mentions: EvidenceRef[];
  requests: MissingRequest[];
  comparison_exclusions: { fee_code: string; label: string; amount: string; reason: string }[];
  /** Implicit costs (FX margin, spreads, cash drag): beside the totals, never in them (SC-7.14). */
  hidden_costs: HiddenCost[];
  /** What the client PDF prints for this review (SC-8.45). */
  report: { sections: ReportSections; note: string; firm_name: string; own_sections: boolean };
  hidden_range: { low: string; high: string; estimated: number; not_estimated: number } | null;
  /** Confident fee amounts the reader saw but did not count: beside the total, never in it (SC-7.30). */
  possible_costs: {
    low: string;
    high: string;
    currency: string;
    items: { institution: string; fee_code: string; amount: string; fact_id: number; label: string }[];
  } | null;
  scenarios: {
    current_comparable: Ledger;
    same_holdings: { ledger: Ledger; comparison: Comparison; migration_items: Record<string, string> };
    optimized: {
      ledger: Ledger;
      comparison: Comparison;
      swaps: {
        from: string;
        from_name: string;
        to: string;
        to_name: string;
        value: string;
        from_rate_pct: string | null;
        to_rate_pct: string;
      }[];
      rebuild_trading_cost: string;
    };
  };
  proposal_inputs: ProposalConfig;
  client_domicile: string;
  /** Per-client scorecard built from this payload (SC-7.25). */
  scorecard: Scorecard;
  review: { facts: number; reviewed: number; rejected: number };
  check_plan: CheckPlan;
  snapshot_hash: string;
  /** The newest decision of a senior, with the score and cost it was taken on (SC-8.58). */
  approval: {
    decision: "approved" | "returned";
    user: string;
    role: string;
    at: string;
    note: string;
    score: number | null;
    band: string | null;
    verdict: Verdict["status"] | null;
    cost_known: string | null;
    /** An approval of exactly these figures. */
    valid: boolean;
    /** Sent back and nobody has worked on it since. */
    open: boolean;
  } | null;
  documents: { id: number; filename: string; doc_type: string; name: DocumentName; unread_pages: number[] }[];
}

export interface InternalView {
  internal: {
    annual_revenue: string;
    annual_servicing_cost: string;
    onboarding_one_off: string;
    annual_contribution: string;
    first_year_contribution: string;
    margin_pct: string | null;
    verdict: string;
    reasons: string[];
  };
  same_holdings: Comparison;
  current_complete: boolean;
  requests: MissingRequest[];
  proposal_inputs: ProposalConfig;
  synthetic: boolean;
}

/** Cost, confidence and claimed saving across the firm's own reviews (SC-8.32). Money and bps are strings. */
export interface FirmStats {
  reviews: { total: number; awaiting_upload: number; waiting_documents: number; approved: number; analysed: number };
  assets: string | null;
  cost_bps: { count: number; at_least: number; median: string | null; low: string | null; high: string | null };
  confidence: { count: number; average: number | null; bands: Record<string, number> };
  saving: { count: number; not_exact: number; bound: string | null; total: string | null };
}

/** Who may open a client; it counts only while the firm limits people to their own clients (SC-11.42). */
export interface ClientTeam {
  limited: boolean;
  people: { username: string; name: string; assigned: boolean }[];
}

export interface ProspectRow {
  id: number;
  code: string;
  label: string;
  domicile: string;
  synthetic: boolean;
  created_at: string;
  /** Nobody can work on it; only told to a senior while access is limited. */
  unassigned: boolean;
  documents: number;
  summary: {
    aum: string | null;
    current_known: string;
    current_bps: string | null;
    complete: boolean;
    open_requests: number;
    saving: string | null;
    bound: string;
    approved: boolean;
    /** Sent back by a senior, not worked on since. */
    returned: boolean;
    confidence: number | null;
    confidence_band: string | null;
    verdict: Verdict["status"];
  } | null;
}

export interface DocTypeRow {
  family: string;
  document_type: string;
  label_en: string;
  label_it: string;
  label_de: string;
  priority: string;
  extract_targets: string;
  proves: string;
  cannot_prove: string;
  typical_source: string;
  parser: boolean;
}

export interface FeeRow {
  layer: string;
  fee_code: string;
  label_en: string;
  label_it: string;
  basis: string;
  recurrence: string;
  economic_incidence: string;
  default_status: string;
  parent_or_overlap: string;
  in_default_comparison: string;
  primary_evidence: string;
}

export interface PublicSourceRow {
  source_id: string;
  issuer: string;
  document: string;
  document_type: string;
  jurisdiction: string;
  valid_from: string;
  url: string;
  page: string;
  fee_code: string;
  figure: string;
  status: string;
  note: string;
}

export interface Taxonomy {
  fee_labels: Record<string, string>;
  document_types: DocTypeRow[];
  fees: FeeRow[];
  public_sources: PublicSourceRow[];
}

export type StageStatus = "ok" | "warn" | "fail" | "skipped";
export interface PipelineStage {
  key: string;
  status: StageStatus;
  summary: string;
  vars: Record<string, string | number>;
  ms: number | null;
  details: { label: string; value: string }[];
  warnings?: string[];
  warning_vars?: Record<string, string | number>;
  looked_for?: { label: string; found: boolean }[];
  misses?: { page: number; bbox: number[]; text: string; fee_code: string }[];
  values?: {
    id: number;
    label: string;
    engine: string;
    confidence: number | null;
    value: string | null;
    currency: string | null;
    where: string;
    status: string;
  }[];
  checks?: { title: string; status: string; detail: string }[];
  atoms?: {
    label: string;
    fee_label: string;
    layer: string;
    measurement: string;
    role: string;
    amount: string | null;
    formula: string;
  }[];
}
export interface DocumentPipeline {
  document: { id: number; filename: string; doc_type: string; prospect_id: number };
  extractor_version: string;
  total_ms: number | null;
  stages: PipelineStage[];
}

/** Per-client scorecard (backend pce/scorecard.py): cost and saving copied from the engine, confidence 0-100. */
export interface Scorecard {
  confidence: {
    score: number | null;
    band: "strong" | "supported" | "indicative" | "weak" | null;
    components: { key: string; score: number | null; detail: Record<string, string | number>; inputs: string[] }[];
  };
  cost: {
    total_known: string;
    bps: string | null;
    bound: "exact" | "at_least";
    unknown_items: number;
    comparable_bps: string | null;
    proposal_bps: string | null;
    hidden_range: { low: string; high: string; estimated: number; not_estimated: number } | null;
    inputs: string[];
  };
  saving: {
    claimed: boolean;
    inputs: string[];
    reasons?: string[];
    annual_saving?: string;
    annual_saving_bps?: string;
    bound?: string;
  };
  actions: { kind: "request" | "review_point"; key: string; title: string }[];
  actions_total: number;
  verdict: Verdict;
}

/** Can the automatic result be used (SC-7.29)? Reasons are counts, worst status wins. */
export interface Verdict {
  status: "ready" | "check" | "incomplete";
  reasons: {
    code:
      | "no_positions"
      | "unvalued_positions"
      | "unknown_costs"
      | "open_requests"
      | "review_points"
      | "unchecked_figures"
      | "above_amount";
    n: number;
  }[];
}

/** A file read in the background (SC-5.15): the upload returned at once, the server reads it. */
export interface UploadJob {
  job_id: number;
  filename: string;
  status: "queued" | "running" | "done" | "duplicate" | "rejected";
  document_id: number | null;
  error: string | null;
  created_at: string;
  updated_at: string;
}

/** How strict the automatic result is for one firm (SC-11.17). */
export interface FirmSettings {
  review_policy: "strict" | "balanced" | "light";
  review_above_chf: string | null;
  possible_costs: boolean;
  client_access: "firm" | "assigned";
  four_eyes: boolean;
  tariff: Tariff | null;
  report: FirmReport;
}

/** Optional parts of the client PDF (SC-8.45). Unknown costs and the draft state are always printed. */
export interface ReportSections {
  comparison: boolean;
  chart: boolean;
  banks: boolean;
  products: boolean;
  hidden_costs: boolean;
  other_funds: boolean;
  documents_needed: boolean;
  glossary: boolean;
  sources: boolean;
}

/** The firm's client PDF: branding, wording and the sections a new review starts with. */
export interface FirmReport {
  firm_name: string;
  contact: string;
  legal_note: string;
  color: string;
  /** PNG or JPEG as a data URI. */
  logo: string | null;
  sections: ReportSections;
}

/** How the server is set up (SC-11.27): pce.system_status. */
export interface StatusItem {
  key: string;
  state: "on" | "off" | "attention";
  value: string | null;
}
export type StatusGroup = "health" | "protection" | "privacy" | "reading";
export type ServerStatus = { version: string } & Record<StatusGroup, StatusItem[]>;

/** A figure typed by a person, with where it comes from (SC-8.34). */
export interface ManualEntryIn {
  kind: "position" | "fee";
  institution: string;
  label: string;
  amount: string;
  currency: string;
  isin?: string | null;
  fee_code?: string | null;
  source: string;
}

/** A question over a cost review's documents (SC-16.5): the printed lines that answer it, with page and box. */
export interface AskCitation {
  n: number;
  document_id: number;
  filename: string;
  page: number;
  bbox: number[];
  text: string;
}

export interface AskAnswer {
  status: "answered" | "lines_only" | "not_found";
  answer: string | null;
  citations: AskCitation[];
  note: string;
  model: string | null;
  searched: number;
  not_searchable: string[];
}

/** A photographed page after cleaning (SC-8.59). `corners` as fractions of the photo; null: whole photo kept. */
export type ScanProblem = "cut_off" | "unreadable" | "dark" | "far" | "blurred";
export interface ScannedPage {
  image: string; // JPEG, base64
  corners: [number, number][] | null;
  problems: ScanProblem[];
}

/** What a column of a holdings table holds (SC-5.80). */
export type ColumnRole = "name" | "quantity" | "price" | "value" | "code" | "currency" | "ignore";
export interface TableColumn {
  left: number; // places are parts of the page, 0 to 1
  right: number;
  title: string;
  role: ColumnRole;
  samples: string[];
}
export interface TableColumns {
  page: number;
  top: number | null;
  bottom: number | null;
  columns: TableColumn[];
  needed: ColumnRole[][]; // one role of each group must be chosen
  layout: { id: number; by: string; at: string; here: boolean } | null;
}
