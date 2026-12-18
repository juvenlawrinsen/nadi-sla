"use client";
import Link from "next/link";
import { useEffect, useRef, useState } from "react";
import type { Period, Target } from "@/lib/api";
import { hostname, ms, percent } from "@/lib/format";
import { BudgetBar, StatusText, WindowPicker } from "./Controls";
import PhaseWaterfallBar from "./PhaseWaterfallBar";
import Icon from "./Icon";
import SparklineSvg from "./SparklineSvg";
import UptimeTickStrip from "./UptimeTickStrip";

const categories: Record<string, string> = {
  All: "All",
  "Indonesia Public": "Indonesia public",
  "Cloud & DNS": "Cloud & DNS",
  "Developer Ecosystem": "Developer APIs",
  "Global Core": "Global core",
};
type Sort = "name" | "p95_ms" | "uptime_pct";
export default function TargetMatrix({
  targets,
  window: period,
}: {
  targets: Target[];
  window: Period;
}) {
  const [category, setCategory] = useState("All");
  const [query, setQuery] = useState("");
  const [order, setOrder] = useState<{ key: Sort; asc: boolean } | null>(null);
  const search = useRef<HTMLInputElement>(null);
  useEffect(() => {
    const focus = (event: KeyboardEvent) => {
      if (
        event.key === "/" &&
        !event.metaKey &&
        !event.ctrlKey &&
        document.activeElement !== search.current
      ) {
        event.preventDefault();
        search.current?.focus();
      }
    };
    document.addEventListener("keydown", focus);
    return () => document.removeEventListener("keydown", focus);
  }, []);
  const matches = targets.filter(
    (t) =>
      (category === "All" || t.category === category) &&
      [t.name, t.slug, hostname(t.url)]
        .join(" ")
        .toLowerCase()
        .includes(query.trim().toLowerCase()),
  );
  if (order)
    matches.sort((a, b) => {
      const x = a[order.key],
        y = b[order.key];
      if (x === null || y === null) return Number(x === null) - Number(y === null);
      return (
        (order.asc ? 1 : -1) *
        (typeof x === "string" ? x.localeCompare(String(y), "en") : x - Number(y))
      );
    });
  function sortable(key: Sort, label: string) {
    const active = order?.key === key;
    return (
      <th
        scope="col"
        className={key}
        aria-sort={active ? (order.asc ? "ascending" : "descending") : "none"}
      >
        <button onClick={() => setOrder({ key, asc: active ? !order.asc : key !== "p95_ms" })}>
          {label}
          <span className={active && !order.asc ? "reverse" : ""}>
            <Icon name={active ? "down" : "sort"} size={13} />
          </span>
        </button>
      </th>
    );
  }
  return (
    <section className="panel matrix" aria-label="Monitored services">
      <div className="matrix-tools">
        <div className="tabs categories" role="group" aria-label="Service category">
          {Object.entries(categories).map(([key, name]) => (
            <button key={key} aria-pressed={category === key} onClick={() => setCategory(key)}>
              {name}
              {key === "All" && <span className="num"> ({targets.length})</span>}
            </button>
          ))}
        </div>
        <select
          className="category-select"
          aria-label="Service category"
          value={category}
          onChange={(e) => setCategory(e.target.value)}
        >
          {Object.entries(categories).map(([key, name]) => (
            <option key={key} value={key}>
              {key === "All" ? `All services (${targets.length})` : name}
            </option>
          ))}
        </select>
        <label className="search">
          <Icon name="search" size={17} />
          <input
            type="search"
            ref={search}
            aria-label="Search services"
            value={query}
            placeholder="Search services"
            onChange={(e) => setQuery(e.target.value)}
          />
          {!query && <kbd>/</kbd>}
        </label>
        <WindowPicker value={period} />
      </div>
      <table>
        <caption className="sr-only">Services, most recent 24 sweeps, latency and uptime</caption>
        <thead>
          <tr>
            {sortable("name", "Service")}
            <th scope="col" className="sweeps">
              Status / last <span className="num">24</span> sweeps
            </th>
            <th scope="col" className="split">
              Phase split <span className="num">(ms)</span>
            </th>
            {sortable("p95_ms", "p95")}
            {sortable("uptime_pct", "Uptime / budget")}
            <th scope="col" className="trend">
              Trend
            </th>
            <th scope="col" className="arrow">
              <span className="sr-only">Details</span>
            </th>
          </tr>
        </thead>
        <tbody>
          {matches.map((t) => (
            <tr key={t.slug}>
              <td className="name">
                <Link
                  className="service-link"
                  href={`/targets/${t.slug}?window=${period}`}
                  prefetch={false}
                >
                  {t.name}
                </Link>
                <span className="host num">{hostname(t.url)}</span>
              </td>
              <td className="sweeps">
                <div className="sweep-group">
                  <StatusText status={t.status} />
                  <UptimeTickStrip ticks={t.last_24_ticks} values={t.sparkline_ms} />
                </div>
              </td>
              <td className="split">
                <div className="split-group">
                  <PhaseWaterfallBar data={t.latest_phases} />
                  <span className="num" aria-label={ms(t.total_ms)}>
                    {ms(t.total_ms).replace(" ms", "")}
                  </span>
                </div>
              </td>
              <td className="p95_ms num">
                <span className="mobile-label">p95 </span>
                {ms(t.p95_ms)}
              </td>
              <td className="uptime_pct">
                <div className="uptime">
                  <span className="mobile-label">Uptime </span>
                  <span className="num">{percent(t.uptime_pct)}</span>
                  <BudgetBar value={t.error_budget_remaining_pct} />
                </div>
              </td>
              <td className="trend">
                <SparklineSvg values={t.sparkline_ms} />
              </td>
              <td className="arrow">
                <Icon name="right" size={14} />
              </td>
            </tr>
          ))}
        </tbody>
      </table>
      {!matches.length && (
        <div className="empty" role="status">
          {targets.length ? (
            <>
              No services match these filters.{" "}
              <button
                className="text-link"
                onClick={() => {
                  setCategory("All");
                  setQuery("");
                }}
              >
                Clear filters
              </button>
            </>
          ) : (
            "No monitored services yet."
          )}
        </div>
      )}
      <footer className="table-note">
        <span aria-live="polite">
          <span className="num">
            {matches.length} / {targets.length}
          </span>{" "}
          services
        </span>
        <span>Gray ticks indicate missing sweeps.</span>
      </footer>
    </section>
  );
}
