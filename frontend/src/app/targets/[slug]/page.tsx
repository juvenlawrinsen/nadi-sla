import Link from "next/link";
import { api, period } from "@/lib/api";
import { description, hostname, ms, number, percent, utc, valid } from "@/lib/format";
import { BudgetBar, ErrorPanel, StatusText, WindowPicker } from "@/components/Controls";
import Icon from "@/components/Icon";
import PercentileChartSvg from "@/components/PercentileChartSvg";
import PhaseHistorySvg from "@/components/PhaseHistorySvg";

export const metadata = { title: "Target diagnostics" };
export default async function TargetPage({
  params,
  searchParams,
}: {
  params: Promise<{ slug: string }>;
  searchParams: Promise<{ window?: string }>;
}) {
  const { slug } = await params;
  const result = await api.target(slug, period((await searchParams).window));
  if (!result.data) return <ErrorPanel message={result.error} />;
  const { target: t, series, window, incidents, anomalies } = result.data;
  const sla = t.sla;
  const days = t.tls_days_remaining;
  const events = [...incidents, ...anomalies]
    .sort((a, b) => Date.parse(b.timestamp) - Date.parse(a.timestamp))
    .slice(0, 5);
  const minutes = (n: number | null) => (valid(n) ? `${number(n, 2)} min` : "—");
  return (
    <>
      <div className="breadcrumb">
        <Link href={`/?window=${window}`}>Overview</Link>
        <span>/</span>
        {t.name}
      </div>
      <div className="page-head target-head">
        <div>
          <div className="title-row">
            <h1>{t.name}</h1>
            <StatusText status={t.status} />
          </div>
          <div className="meta">
            <span className="num">{hostname(t.url)}</span>
            <span>{t.category}</span>
            <span className={valid(days) && days <= 14 ? "degraded" : ""}>
              <Icon name="lock" size={14} />
              <span>
                {valid(days) ? (
                  <>
                    TLS{" "}
                    {days < 0 ? (
                      "expired"
                    ) : (
                      <>
                        valid <b className="num">{days}</b> days
                      </>
                    )}
                    {t.tls_issuer ? `, ${t.tls_issuer}` : ""}
                  </>
                ) : (
                  "No TLS data"
                )}
              </span>
            </span>
          </div>
        </div>
        <WindowPicker value={window} />
      </div>
      <PercentileChartSvg series={series} />
      <div className="diagnostics">
        <PhaseHistorySvg series={series} />
        <section className="panel budget">
          <h2>Error budget</h2>
          <div className="budget-value">
            <span className="num">{percent(sla.error_budget_remaining_pct)}</span> remaining
          </div>
          <BudgetBar value={sla.error_budget_remaining_pct} />
          <dl className="readings">
            <div>
              <dt>Uptime / SLO</dt>
              <dd>
                {percent(t.uptime_pct)} / {percent(sla.slo_target, 3)}
              </dd>
            </div>
            <div>
              <dt>Total budget</dt>
              <dd>{minutes(sla.error_budget_minutes)}</dd>
            </div>
            <div>
              <dt>Used</dt>
              <dd>{minutes(sla.error_budget_used_minutes)}</dd>
            </div>
            <div>
              <dt>Remaining</dt>
              <dd>{minutes(sla.error_budget_remaining_minutes)}</dd>
            </div>
            <div>
              <dt>Burn rate</dt>
              <dd>{valid(sla.burn_rate) ? `${number(sla.burn_rate, 2)}×` : "—"}</dd>
            </div>
          </dl>
        </section>
      </div>
      <section className="panel activity">
        <div className="flex justify-between items-center gap-2 flex-wrap">
          <h2>Recent incidents and anomalies</h2>
          <Link className="text-link" href="/incidents">
            View incidents
          </Link>
        </div>
        {events.length ? (
          events.map((e) => (
            <div className="activity-row" key={e.type + e.id}>
              <time>{utc(e.timestamp)}</time>
              <span>{description(e)}</span>
            </div>
          ))
        ) : (
          <p>No incidents or anomalies in this window.</p>
        )}
      </section>
      <p className="detail-foot">
        Latest response <span className="num">{ms(t.total_ms)}</span>
        {t.status_code && <span className="num"> / HTTP {t.status_code}</span>}
      </p>
    </>
  );
}
