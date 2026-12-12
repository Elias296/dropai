// Shapes returned by the DropAI backend (only the fields the dashboard uses).

export type Mode = "manual" | "copilot" | "autopilot";

export interface Action {
  id: number;
  type: string;
  title: string;
  description: string;
  payload: Record<string, unknown>;
  risk: "low" | "medium" | "high";
  status: "pending" | "approved" | "rejected" | "executed" | "failed" | "blocked";
  requested_by: string;
  decided_by: string;
  simulated: boolean;
  result: Record<string, unknown>;
  created_at: string;
  decided_at: string | null;
  executed_at: string | null;
}

export interface AgentRun {
  id: number;
  agent: string;
  task: string;
  trigger: string;
  status: "running" | "success" | "error" | "blocked";
  params: Record<string, unknown>;
  output: Record<string, unknown>;
  summary: string;
  log: string[];
  llm_used: string;
  started_at: string;
  finished_at: string | null;
}

export interface Notification {
  id: number;
  level: "info" | "warning" | "critical" | "success";
  title: string;
  message: string;
  link: string;
  read: boolean;
  source: string;
  created_at: string;
}

export interface Pnl {
  period: { start: string; end: string; days: number };
  includes_simulated: boolean;
  orders: number;
  revenue_gross: number;
  vat: number;
  refunds_gross: number;
  revenue_net: number;
  costs: Record<string, number>;
  total_costs: number;
  profit: number;
  margin_pct: number | null;
  avg_order_value: number | null;
}

export interface Budget {
  budget: number;
  spent: number;
  projected: number;
  remaining: number;
  level: "ok" | "warning" | "exceeded";
}

export interface SeriesPoint {
  date: string;
  revenue: number;
  profit: number;
  orders: number;
}

export interface LlmStatus {
  provider: string;
  available: boolean;
  models: string[];
  model: string;
  message: string;
}

export interface Overview {
  mode: Mode;
  kill_switch: boolean;
  simulation_mode: boolean;
  pnl: Pnl;
  budget: Budget;
  series: SeriesPoint[];
  visitors: number;
  conversion_rate: number | null;
  rating: { avg: number | null; count: number };
  active_automations: number;
  automations_running: boolean;
  pending_actions: Action[];
  pending_count: number;
  open_issues: number;
  open_tickets: number;
  products: Record<string, number>;
  stores: number;
  agent_runs: AgentRun[];
  /** Latest successful manager briefing, independent of the recent-runs list. */
  briefing: AgentRun | null;
  notifications: Notification[];
  unread_notifications: number;
  llm: LlmStatus;
}

export interface Criterion {
  key: string;
  label: string;
  weight: number;
  score: number | null;
  confidence: string;
  source: string;
  value: string;
  rationale: string;
}

export interface Compliance {
  status: "ok" | "warning" | "blocked";
  blocks: { rule: string; matched: string[]; message: string }[];
  warnings: { rule: string; matched: string[]; message: string }[];
  disclaimer?: string;
  override_reason?: string;
}

export interface Product {
  id: number;
  title: string;
  keyword: string;
  category: string;
  description: string;
  source: string;
  source_url: string;
  image_url: string;
  images: string[];
  purchase_price: number | null;
  shipping_cost: number | null;
  shipping_days_min: number | null;
  shipping_days_max: number | null;
  market_price: number | null;
  market_price_source: string;
  target_price: number | null;
  sample_tested: boolean;
  supplier_rating: number | null;
  signals: Record<string, unknown>;
  score: number | null;
  score_coverage: number | null;
  score_breakdown: Criterion[];
  score_summary: string;
  compliance: Compliance;
  status: "candidate" | "approved" | "listed" | "rejected" | "blocked";
  notes: string;
  is_simulated: boolean;
  created_at: string;
}

export interface UnitEconomics {
  sale_price_gross: number;
  vat_rate_pct: number;
  vat: number;
  net_revenue: number;
  purchase: number;
  shipping: number;
  payment_fee: number;
  platform_fee: number;
  ad_cost: number;
  expected_return_loss: number;
  profit: number;
  margin_pct: number;
  max_ad_cost_breakeven: number;
}

export interface Offer {
  id: number;
  product_id: number;
  supplier_id: number;
  platform: string;
  title: string;
  price: number | null;
  shipping_cost: number | null;
  shipping_days_min: number | null;
  shipping_days_max: number | null;
  ship_from: string;
  stock: number | null;
  url: string;
  active: boolean;
  last_checked: string | null;
  is_simulated: boolean;
  supplier: string;
  product_title?: string;
}

export interface Store {
  id: number;
  name: string;
  slug: string;
  platform: string;
  niche: string;
  language: string;
  currency: string;
  brand: { name: string; tagline: string; palette: Record<string, string | number | boolean | Record<string, number>>; logo_svg: string; font: string };
  pages: Record<string, string | string[]>;
  faq: { q: string; a: string }[];
  legal: Record<string, string>;
  legal_reviewed: boolean;
  legal_reviewed_at: string | null;
  published: boolean;
  generated_by: string;
  is_simulated: boolean;
  product_count?: number;
}

export interface StoreProduct {
  id: number;
  store_id: number;
  product_id: number;
  slug: string;
  title: string;
  description: string;
  bullets: string[];
  price: number;
  category: string;
  seo_title: string;
  seo_description: string;
  images: string[];
  published: boolean;
  external_id: string;
  generated_by: string;
}

export interface Post {
  id: number;
  product_id: number;
  store_id: number | null;
  product_title: string;
  campaign: string;
  platform: string;
  kind: string;
  variant: string;
  angle: string;
  hook: string;
  script: { visual?: string; text_overlay?: string }[];
  caption: string;
  hashtags: string[];
  hashtag_sources: Record<string, string>;
  compliance: { status: "ok" | "review"; findings: { match: string; message: string }[] };
  media_path: string;
  media_kind: string;
  scheduled_for: string | null;
  published_at: string | null;
  status: string;
  external_id: string;
  utm_content: string;
  metrics: Record<string, number>;
  metrics_source: string;
  generated_by: string;
}

export interface Order {
  id: number;
  number: string;
  store_id: number | null;
  channel: string;
  status: string;
  payment_status: string;
  country: string;
  subtotal: number;
  shipping_charged: number;
  total: number;
  vat_rate: number;
  payment_fee: number;
  platform_fee: number;
  supplier_cost: number;
  supplier_shipping_cost: number;
  refunded_amount: number;
  shipping_address: Record<string, string>;
  supplier_order_id: string;
  tracking_number: string;
  carrier: string;
  tracking_status: string;
  delivery_days_min: number | null;
  delivery_days_max: number | null;
  confirmation_sent: boolean;
  utm: Record<string, string>;
  is_simulated: boolean;
  created_at: string;
  customer_name?: string;
  customer_email?: string;
}

export interface Customer {
  id: number;
  name: string;
  email: string;
  country: string;
  language: string;
  marketing_consent: boolean;
  is_simulated: boolean;
  orders: number;
  revenue: number;
  created_at: string;
}

export interface Ticket {
  id: number;
  customer_email: string;
  customer_name: string;
  subject: string;
  message: string;
  channel: string;
  order_number: string;
  intent: string;
  sentiment: string;
  language: string;
  draft_reply: string;
  facts_used: Record<string, unknown>;
  escalation_reason: string;
  status: string;
  generated_by: string;
  is_simulated: boolean;
  created_at: string;
}

export interface IntegrationCred {
  name: string;
  label: string;
  secret: boolean;
  set: boolean;
  preview: string;
}

export interface Integration {
  key: string;
  name: string;
  category: string;
  purpose: string;
  implementation: "live_tested" | "code_complete_untested" | "not_available";
  status: "live" | "configured" | "needs_key" | "not_available";
  creds: IntegrationCred[];
  docs_url: string;
  notes: string;
  cost: string;
  testable: boolean;
  last_test_ok: boolean | null;
  last_test_message: string;
}

export interface TaskParam {
  name: string;
  label: string;
  type: "string" | "number" | "bool" | "store" | "product" | "select" | string;
  default: unknown;
  required: boolean;
  options?: string[];
}

export interface AgentTask {
  key: string;
  label: string;
  description: string;
  schedulable: boolean;
  params: TaskParam[];
}

export interface Agent {
  key: string;
  name: string;
  role: string;
  data_access: string[];
  icon: string;
  tasks: AgentTask[];
  last_run: AgentRun | null;
  runs_total: number;
}

export interface Automation {
  id: number;
  key: string;
  name: string;
  description: string;
  agent: string;
  task: string;
  params: Record<string, unknown>;
  interval_minutes: number;
  enabled: boolean;
  last_run_at: string | null;
  last_status: string;
}

export interface Settings {
  mode: Mode;
  kill_switch: boolean;
  simulation_mode: boolean;
  operator: { is_adult: boolean | null; guardian_consent: boolean; business_registered: boolean; legal_review_ack: boolean };
  business: { name: string; legal_name: string; address: string; email: string; phone: string; vat_id: string; country: string; kleinunternehmer: boolean };
  fees: { payment_pct: number; payment_fixed: number; platform_pct: number; ad_cost_per_order: number; return_rate_pct: number };
  vat: Record<string, number>;
  budget: { monthly_eur: number; warn_at_pct: number };
  fixed_costs_monthly: Record<string, number>;
  thresholds: Record<string, number>;
  pricing: { markup_factor: number; charm_ending: number; shipping_charged: number };
  markets: string[];
  languages: string[];
  llm: { provider: string; base_url: string; model: string; openai_base_url: string; openai_model: string; temperature: number; timeout: number };
  autopilot_allowlist: string[];
}

export interface SettingsResponse {
  settings: Settings;
  live_mode_blockers: string[];
  action_types?: { type: string; risk: string; label: string }[];
}

// ------------------------------------------------------------------ German labels
export const PRODUCT_STATUS: Record<string, string> = {
  candidate: "Kandidat",
  approved: "Freigegeben",
  listed: "Im Shop",
  rejected: "Abgelehnt",
  blocked: "Gesperrt",
};

export const ORDER_STATUS: Record<string, string> = {
  new: "Neu",
  forwarded: "Beim Lieferanten",
  shipped: "Versendet",
  delivered: "Zugestellt",
  cancelled: "Storniert",
  refunded: "Erstattet",
  returned: "Retoure",
};

export const PAYMENT_STATUS: Record<string, string> = {
  paid: "Bezahlt",
  pending: "Offen",
  simulated: "Simuliert",
  refunded: "Erstattet",
  partially_refunded: "Teilerstattet",
  failed: "Fehlgeschlagen",
};

export const ACTION_STATUS: Record<string, string> = {
  pending: "Wartet auf Freigabe",
  approved: "Freigegeben",
  rejected: "Abgelehnt",
  executed: "Ausgeführt",
  failed: "Fehlgeschlagen",
  blocked: "Blockiert",
};

export const RISK: Record<string, string> = { low: "gering", medium: "mittel", high: "hoch" };

export const POST_STATUS: Record<string, string> = {
  draft: "Entwurf",
  awaiting_approval: "Wartet auf Freigabe",
  scheduled: "Geplant",
  published: "Veröffentlicht",
  exported: "Exportiert",
  failed: "Fehlgeschlagen",
  rejected: "Abgelehnt",
};

export const TICKET_STATUS: Record<string, string> = {
  new: "Neu",
  open: "Offen",
  draft_ready: "Entwurf bereit",
  escalated: "Eskaliert",
  awaiting_approval: "Wartet auf Freigabe",
  answered: "Beantwortet",
  closed: "Erledigt",
};

export const INTEGRATION_STATUS: Record<string, string> = {
  live: "Aktiv (ohne Schlüssel)",
  configured: "Schlüssel hinterlegt",
  needs_key: "Schlüssel fehlt",
  not_available: "Nicht möglich",
};

export const IMPLEMENTATION: Record<string, string> = {
  live_tested: "Live getestet",
  code_complete_untested: "Code fertig, ungetestet",
  not_available: "Kein offizieller Zugang",
};

export const COST_LABELS: Record<string, string> = {
  purchase: "Einkauf",
  shipping: "Versand (Lieferant)",
  payment_fees: "Zahlungsgebühren",
  platform_fees: "Plattformgebühren",
  refunds_net: "Erstattungen (netto)",
  return_shipping: "Rücksendekosten",
  expense_ads: "Werbung",
  expense_hosting: "Hosting",
  expense_ai: "KI/APIs",
  expense_tools: "Tools",
  expense_samples: "Muster",
  expense_fees: "Sonstige Gebühren",
  expense_tax: "Steuern/Abgaben",
  expense_other: "Sonstiges",
  fixed_hosting: "Fixkosten Hosting",
  fixed_ai: "Fixkosten KI",
  fixed_tools: "Fixkosten Tools",
};

export const RETURN_STATUS: Record<string, string> = {
  requested: "Angefragt",
  approved: "Genehmigt",
  received: "Ware erhalten",
  refunded: "Erstattet",
  rejected: "Abgelehnt",
};
