import Link from "next/link";
import type { Overview } from "@/lib/api";
import { ms, number, percent } from "@/lib/format";
import PhaseWaterfallBar, { PhaseKey } from "./PhaseWaterfallBar";

export default function TelemetryLedger({ overview }: { overview: Overview }) {
  const { summary: s, phase_medians, window } = overview;
  return (
    <section className="telemetry">
      <div>
        <h1>
          {!s.total_probes ? (
            "Awaiting service measurements"
          ) : s.operational_targets === s.active_targets ? (
            <>
              All <span className="num">{s.active_targets}</span> services operational
            </>
          ) : (
            <>
              <span className="num">{s.operational_targets}</span> of{" "}
              <span className="num">{s.active_targets}</span> services operational
            </>
          )}
        </h1>
        <dl className="ledger">
          <div>
            <dt>Global p95</dt>
            <dd>{ms(s.p95_ms)}</dd>
          </div>
          <div>
            <dt>
              Uptime <span className="num">({window})</span>
            </dt>
            <dd>{percent(s.uptime_pct)}</dd>
          </div>
          <div>
            <dt>Open incidents</dt>
            <dd>
              <Link href="/incidents" className={s.open_incidents ? "down" : ""}>
                {s.open_incidents}
                <span className="sr-only"> open incidents</span>
              </Link>
            </dd>
          </div>
          <div>
            <dt>Probes</dt>
            <dd>{number(s.total_probes)}</dd>
          </div>
        </dl>
      </div>
      <div className="global-phases">
        <h2>
          Network phase median <span className="num">({window})</span>
        </h2>
        <PhaseWaterfallBar data={phase_medians} />
        <PhaseKey data={phase_medians} />
      </div>
    </section>
  );
}
