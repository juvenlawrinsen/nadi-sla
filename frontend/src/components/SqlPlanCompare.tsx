"use client";
import { useState } from "react";
import type { Benchmark, Plan } from "@/lib/api";
import { ms, number, percent, utc } from "@/lib/format";
import Icon from "./Icon";

const labels: Record<string, string> = {
  global_p95_30d: "30-day global p95",
  target_hourly_rollup_7d: "7-day hourly rollup",
  recent_failures_scan: "24-hour failure scan",
};
const technique: Record<string, string> = {
  global_p95_30d: "Precomputed 30-day snapshot",
  target_hourly_rollup_7d: "Indexed hourly materialized view",
  recent_failures_scan: "Monthly partitions, BRIN and composite index",
};

function PlanText({ plan }: { plan: string }) {
  return (
    <pre>
      {plan.split("\n").map((line, i) => {
        const match = /Seq Scan on flat/.test(line)
          ? "heap"
          : /Index Scan|Index Only Scan|Scan on mv_|never executed|Subplans Removed|Partitions pruned/i.test(
                line,
              )
            ? "optimized"
            : "";
        return (
          <span
            key={i}
            className={match}
            style={{ paddingLeft: 8 + Math.min(56, 2 * (line.length - line.trimStart().length)) }}
          >
            {line.trimStart()}
          </span>
        );
      })}
    </pre>
  );
}
function Result({
  plan,
  before,
  method,
  max,
}: {
  plan: Plan;
  before?: boolean;
  method: string;
  max: number;
}) {
  return (
    <div className={before ? "before" : "after"}>
      <div className="method">
        <h2>{before ? "Before" : "After"}</h2>
        <span>{method}</span>
      </div>
      <div className="timing num">{ms(plan.execution_time_ms, 3)}</div>
      <div className="timing-bar">
        <span style={{ width: percent((plan.execution_time_ms / max) * 100, 4) }} />
      </div>
      <dl className="readings">
        <div>
          <dt>Shared blocks hit</dt>
          <dd>{number(plan.shared_hit_blocks)}</dd>
        </div>
        <div>
          <dt>Shared blocks read</dt>
          <dd>{number(plan.shared_read_blocks)}</dd>
        </div>
      </dl>
    </div>
  );
}
export default function SqlPlanCompare({ report }: { report: Benchmark }) {
  const [active, setActive] = useState(0);
  const query = report.queries[active];
  if (!query) return <p className="empty">No benchmark results available.</p>;
  const max = Math.max(query.before.execution_time_ms, query.after.execution_time_ms);
  return (
    <>
      <div className="page-head bench-head">
        <div>
          <h1>SQL benchmarks</h1>
          <div className="meta">
            <span>
              <Icon name="database" />
              PostgreSQL{" "}
              <b className="num">
                {Math.floor(report.server_version / 10000)}.{report.server_version % 10000}
              </b>
            </span>
            <span className="num">{number(report.rows)} rows</span>
            <span className="num">{report.targets} targets</span>
          </div>
        </div>
        <div className="stamp">
          Measured <time>{utc(report.generated_at)}</time>
        </div>
      </div>
      <section className="panel comparison">
        <div className="tabs" role="group" aria-label="Benchmark query">
          {report.queries.map((q, i) => (
            <button key={q.name} aria-pressed={active === i} onClick={() => setActive(i)}>
              {labels[q.name] ?? q.name}
            </button>
          ))}
        </div>
        <div className="compare-title">
          <div>
            <h2>Execution time</h2>
            <p>
              Median of <span className="num">{report.runs}</span> warm reads
            </p>
          </div>
          <div className="speed" aria-live="polite">
            <span className="num">{number(query.speedup, 2)}×</span> speedup
          </div>
        </div>
        <div className="results">
          <Result before plan={query.before} method="Unindexed heap scan" max={max} />
          <Result
            plan={query.after}
            method={technique[query.name] ?? "Optimized query"}
            max={max}
          />
        </div>
        <div className="comparison-note">
          <span>
            <Icon name="check" />
            Identical results across <b className="num">{number(query.result_rows)}</b>{" "}
            {query.result_rows === 1 ? "row" : "rows"}
          </span>
          <span>
            View build time excluded <b className="num">({ms(report.view_build_ms, 3)})</b>
          </span>
        </div>
      </section>
      <section className="panel plans">
        <div className="plan-head">
          <h2>Query plans</h2>
          <code>EXPLAIN (ANALYZE, BUFFERS)</code>
        </div>
        <div className="results">
          {(["before", "after"] as const).map((k) => (
            <div key={k}>
              <h3>{k === "before" ? "Before" : "After"}</h3>
              <PlanText plan={query[k].plan} />
            </div>
          ))}
        </div>
      </section>
      <p className="detail-foot">
        The benchmark uses synthetic probes over 30 days. The global query reads a snapshot built
        specifically for this benchmark.
      </p>
    </>
  );
}
