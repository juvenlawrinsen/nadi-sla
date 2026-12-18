export const windows = ["24h", "7d", "30d"] as const;
export type Period = (typeof windows)[number];
export function period(value?: string): Period {
  return windows.find((w) => w === value) ?? "24h";
}
export type Value = number | null;
export const phases = ["dns", "tcp", "tls", "ttfb"] as const;
export type Phases = Record<`${(typeof phases)[number]}_ms`, Value>;
export type Percentiles = Record<"p50_ms" | "p95_ms" | "p99_ms", Value>;
export type Status = "up" | "degraded" | "down" | "unknown";
export type Health = { active_targets: number; last_sweep_at: string | null };
export type Summary = Health &
  Percentiles & {
    operational_targets: number;
    total_probes: number;
    uptime_pct: Value;
    open_incidents: number;
    mttr_seconds: Value;
  };
export type SLA = {
  slo_target: number;
  error_budget_minutes: number;
  error_budget_used_minutes: Value;
  error_budget_remaining_minutes: Value;
  error_budget_remaining_pct: Value;
  burn_rate: Value;
};
export type Target = Percentiles & {
  slug: string;
  name: string;
  category: string;
  url: string;
  region_label: string;
  status: Status;
  checked_at: string | null;
  status_code: Value;
  error_type: string | null;
  total_ms: Value;
  latest_phases: Phases;
  tls_days_remaining: Value;
  tls_issuer: string | null;
  last_24_ticks: Status[];
  sparkline_ms: Value[];
  uptime_pct: Value;
  error_budget_remaining_pct: Value;
  sla: SLA;
  total_probes: number;
};
export type Overview = {
  window: Period;
  summary: Summary;
  phase_medians: Phases;
  targets: Target[];
};
export type Bucket = Phases &
  Percentiles & {
    bucket_hour: string;
    total_probes: number;
    up_probes: number;
    latency_spike: boolean;
  };
export type Entry = {
  id: number;
  type: "incident" | "anomaly";
  name: string;
  slug: string;
  timestamp: string;
  status: "open" | "resolved" | null;
  resolved_at: string | null;
  duration_seconds: Value;
  failure_count: Value;
  dominant_error_type: string | null;
  anomaly_type: string | null;
  dominant_phase: string | null;
  observed_ms: Value;
  baseline_median_ms: Value;
  modified_z_score: Value;
  details: { days_remaining?: number; issuer?: string; baseline?: string } | null;
};
export type Diagnostics = {
  window: Period;
  target: Target;
  series: Bucket[];
  incidents: Entry[];
  anomalies: Entry[];
};
export type Plan = {
  execution_time_ms: number;
  shared_hit_blocks: number;
  shared_read_blocks: number;
  plan: string;
};
export type Comparison = {
  name: string;
  before: Plan;
  after: Plan;
  speedup: number;
  result_rows: number;
};
export type Benchmark = {
  generated_at: string;
  server_version: number;
  rows: number;
  targets: number;
  runs: number;
  view_build_ms: number;
  queries: Comparison[];
};
type Result<T> = { data: T; error: null } | { data: null; error: string };
const base = (process.env.NEXT_PUBLIC_API_BASE_URL || "http://127.0.0.1:8000").replace(/\/$/, "");

async function get<T>(path: string, markdown = false): Promise<Result<T>> {
  try {
    const request = () =>
      fetch(`${base}/api/${path}`, {
        cache: "no-store",
        signal: AbortSignal.timeout(15000),
      });
    // An idle database connection can return 503 on the first read after wake-up.
    let response = await request();
    if (response.status === 503) {
      await response.body?.cancel();
      response = await request();
    }
    if (response.status === 404) {
      return { data: null, error: "This record could not be found." };
    }
    if (!response.ok) throw new Error("Service unavailable");
    const data: T = markdown ? ((await response.text()) as T) : await response.json();
    return { data, error: null };
  } catch {
    return {
      data: null,
      error: "Nadi could not reach the monitoring service. Check the connection and try again.",
    };
  }
}

export const api = {
  health: () => get<Health>("health"),
  overview: (window: Period) => get<Overview>(`overview?window=${window}`),
  target: (slug: string, window: Period) =>
    get<Diagnostics>(`targets/${encodeURIComponent(slug)}?window=${window}`),
  incidents: () => get<{ items: Entry[] }>("incidents?limit=200"),
  postmortem: (id: number) => get<string>(`incidents/${id}/postmortem`, true),
  benchmarks: () => get<Benchmark>("benchmarks"),
};
