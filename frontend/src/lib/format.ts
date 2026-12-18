import type { Entry, Value } from "./api";

export const missing = "—";
export function valid(value: Value | undefined): value is number {
  return typeof value === "number" && Number.isFinite(value);
}
export function number(value: Value, digits = 0) {
  return valid(value)
    ? value.toLocaleString("en-US", {
        minimumFractionDigits: digits,
        maximumFractionDigits: digits,
      })
    : missing;
}
export function ms(value: Value, digits = 0) {
  return valid(value) ? `${number(value, digits)} ms` : missing;
}
export function percent(value: Value, digits = 2) {
  return valid(value) ? `${number(value, digits)}%` : missing;
}
export function duration(seconds: Value) {
  if (!valid(seconds) || seconds < 0) return missing;
  const s = Math.floor(seconds);
  if (s < 60) return `${s}s`;
  const m = Math.floor(s / 60);
  const h = Math.floor(m / 60);
  if (m < 60) return `${m}m ${s % 60}s`;
  if (h < 24) return `${h}h ${m % 60}m`;
  return `${Math.floor(h / 24)}d ${h % 24}h`;
}
export function age(timestamp: string | null, now: number) {
  if (!timestamp) return "No sweeps yet";
  const minutes = Math.floor((now - Date.parse(timestamp)) / 60000);
  if (!Number.isFinite(minutes)) return missing;
  if (minutes < 1) return "just now";
  if (minutes < 60) return `${minutes}m ago`;
  if (minutes < 1440) return `${Math.floor(minutes / 60)}h ago`;
  return `${Math.floor(minutes / 1440)}d ago`;
}
export function utc(timestamp: string, style: "date" | "time" | "short" | "full" = "full") {
  const d = new Date(timestamp);
  if (!Number.isFinite(d.getTime())) return missing;
  const date = d.toLocaleDateString("en-GB", { day: "2-digit", month: "short", timeZone: "UTC" });
  const clock = d.toISOString().slice(11, 16);
  if (style === "time") return clock;
  if (style === "short") return date;
  if (style === "date") return `${date} ${d.getUTCFullYear()}`;
  return `${date} ${clock} UTC`;
}
export function hostname(url: string) {
  try {
    return new URL(url).hostname;
  } catch {
    return missing;
  }
}
const errors: Record<string, string> = {
  http_4xx: "HTTP 4xx response",
  http_5xx: "HTTP 5xx response",
  dns_error: "DNS lookup failed",
  tcp_timeout: "TCP timeout",
  tcp_refused: "TCP connection refused",
  tls_error: "TLS handshake failed",
  ssrf_blocked: "Address blocked",
};
export function description(e: Entry) {
  if (e.type === "incident") {
    const reason = errors[e.dominant_error_type ?? ""] ?? "Unsuccessful request";
    return `${reason} across ${number(e.failure_count)} failed probes`;
  }
  if (e.anomaly_type === "tls_expiry") {
    const days = e.details?.days_remaining;
    if (!valid(days)) return "TLS certificate nearing expiry";
    if (days < 0) return "TLS certificate expired";
    return `TLS certificate expires in ${days} ${days === 1 ? "day" : "days"}`;
  }
  const phase = e.dominant_phase?.toUpperCase();
  const ratio =
    e.baseline_median_ms && valid(e.observed_ms) ? e.observed_ms / e.baseline_median_ms : null;
  return `Latency ${ms(e.observed_ms)}${ratio ? ` (${number(ratio, 1)}× baseline)` : ""}${phase ? `, driven by ${phase}` : ""}`;
}
