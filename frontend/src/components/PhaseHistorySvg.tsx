"use client";
import { phases, type Bucket } from "@/lib/api";
import { phaseValues, sum } from "@/lib/chartMath";
import { ms, utc } from "@/lib/format";
import { Axes, usePlot } from "./ChartFrame";
import { PhaseKey } from "./PhaseWaterfallBar";

export default function PhaseHistorySvg({ series }: { series: Bucket[] }) {
  const data = series.map(phaseValues);
  const plot = usePlot(series, data.map(sum), 180, true);
  const { xs, inner, height, max, width, ref, left } = plot;
  const gap = Math.min(inner, ...xs.slice(1).map((x, i) => x - xs[i]));
  const bar = Math.min(56, gap * 0.74);
  return (
    <section className="panel chart history">
      <div className="chart-head">
        <h2>
          Phase history <small>(ms)</small>
        </h2>
        <PhaseKey />
      </div>
      <div ref={ref} className="plot">
        {!data.some((d) => sum(d) > 0) ? (
          <div className="empty">No phase measurements in this window.</div>
        ) : (
          <svg
            viewBox={`0 0 ${width} ${height + 52}`}
            role="img"
            aria-label="Stacked hourly mean DNS, TCP, TLS and TTFB times in milliseconds"
          >
            <g transform={`translate(${left},12)`}>
              <Axes series={series} plot={plot} />
              {data.map((d, i) => (
                <g key={i}>
                  <title>
                    {[
                      utc(series[i].bucket_hour),
                      ...phases.map((key) => `${key.toUpperCase()} ${ms(series[i][`${key}_ms`])}`),
                    ].join(", ")}
                  </title>
                  {gap > 86 && sum(d) > 0 && (
                    <text
                      className="axis"
                      textAnchor="middle"
                      x={xs[i]}
                      y={height - (height * sum(d)) / max - 7}
                      fill="var(--ink)"
                    >
                      {ms(sum(d))}
                    </text>
                  )}
                  {phases.map((key, j) => (
                    <rect
                      key={key}
                      x={xs[i] - bar / 2}
                      width={bar}
                      y={height - (height * sum(d.slice(0, j + 1))) / max}
                      height={(height * d[j]) / max}
                      fill={`var(--${key})`}
                    />
                  ))}
                </g>
              ))}
            </g>
          </svg>
        )}
      </div>
      <div className="chart-foot">Hourly phase averages in UTC</div>
    </section>
  );
}
