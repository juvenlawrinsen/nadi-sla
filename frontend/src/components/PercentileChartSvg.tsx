"use client";
import { useState } from "react";
import { phases, type Bucket } from "@/lib/api";
import { ms, utc, valid } from "@/lib/format";
import { clamp, path, phaseValues, sum, yAt } from "@/lib/chartMath";
import { Axes, usePlot } from "./ChartFrame";

const curves = ["p99", "p95", "p50"] as const;
export default function PercentileChartSvg({ series }: { series: Bucket[] }) {
  const values = curves.map((key) => series.map((b) => b[`${key}_ms`]));
  const plot = usePlot(series, values.flat(), 218);
  const { ref, width, left, height, xs, max } = plot;
  const [index, setIndex] = useState<number | null>(null);
  const selected = index === null ? null : series[index];
  const current = selected ?? series[series.length - 1];
  const x = index === null ? 0 : xs[index];
  function inspect(svg: SVGSVGElement, pointerX: number) {
    const mouse = pointerX - svg.getBoundingClientRect().left - left;
    setIndex(xs.reduce((a, v, i) => (Math.abs(v - mouse) < Math.abs(xs[a] - mouse) ? i : a), 0));
  }
  const tooltipLeft = clamp(
    x + left + (x + left < width / 2 ? 12 : -212),
    Math.max(0, width - 202),
  );
  return (
    <section className="panel chart">
      <div className="chart-head">
        <h2>
          Response latency <small>(ms)</small>
        </h2>
        <div className="line-key">
          {[...curves].reverse().map((key) => (
            <span className={key} key={key}>
              <i />
              {key} <b className="num">{ms(current?.[`${key}_ms`] ?? null, 1)}</b>
            </span>
          ))}
          {series.some((b) => b.latency_spike) && <span className="down">Spike</span>}
        </div>
      </div>
      <div className="plot" ref={ref}>
        {!values.flat().some(valid) ? (
          <div className="empty">No latency measurements in this window.</div>
        ) : (
          <svg
            viewBox={`0 0 ${width} ${height + 52}`}
            role="slider"
            tabIndex={0}
            aria-label="Hourly latency percentiles in milliseconds. Use the arrow keys to inspect."
            aria-valuemin={1}
            aria-valuemax={series.length}
            aria-valuenow={(selected && index !== null ? index : series.length - 1) + 1}
            aria-valuetext={
              selected
                ? `${utc(selected.bucket_hour)}, p50 ${ms(selected.p50_ms)}, p95 ${ms(selected.p95_ms)}, p99 ${ms(selected.p99_ms)}`
                : undefined
            }
            onFocus={() => setIndex(series.length - 1)}
            onBlur={() => setIndex(null)}
            onKeyDown={(e) => {
              if (e.key === "Escape") {
                setIndex(null);
                return;
              }
              if (
                e.key === "Home" ||
                e.key === "End" ||
                e.key === "ArrowLeft" ||
                e.key === "ArrowRight"
              ) {
                e.preventDefault();
                setIndex(
                  e.key === "Home"
                    ? 0
                    : e.key === "End"
                      ? series.length - 1
                      : clamp(
                          (index ?? series.length - 1) + (e.key === "ArrowLeft" ? -1 : 1),
                          series.length - 1,
                        ),
                );
              }
            }}
            onPointerMove={(e) => inspect(e.currentTarget, e.clientX)}
            onClick={(e) => inspect(e.currentTarget, e.clientX)}
            onPointerLeave={(e) => {
              if (e.pointerType === "mouse") setIndex(null);
            }}
          >
            <g transform={`translate(${left},12)`}>
              <Axes plot={plot} series={series} />
              {selected && (
                <line x1={x} x2={x} y2={height} stroke="var(--muted)" strokeDasharray="4 3" />
              )}
              {curves.map((key, c) => (
                <g key={key} className={key}>
                  <path
                    stroke="currentColor"
                    strokeWidth={key === "p95" ? 2.5 : 1.8}
                    strokeDasharray={key === "p99" ? "5 3" : undefined}
                    fill="none"
                    strokeLinejoin="round"
                    d={path(values[c], plot.inner, height, 0, max, xs)}
                  />
                  {values[c].map((value, i) =>
                    valid(value) &&
                    (series.length < 25 ||
                      i === index ||
                      (!valid(values[c][i - 1]) && !valid(values[c][i + 1]))) ? (
                      <circle
                        key={i}
                        cx={xs[i]}
                        cy={yAt(value, 0, max, height)}
                        r={i === index ? 5 : 3.5}
                        fill="currentColor"
                        stroke="white"
                        strokeWidth="1"
                      />
                    ) : null,
                  )}
                </g>
              ))}
              {series.map((b, i) =>
                b.latency_spike && valid(b.p95_ms) ? (
                  <circle
                    key={i}
                    cx={xs[i]}
                    cy={yAt(b.p95_ms, 0, max, height)}
                    r="7"
                    fill="none"
                    stroke="var(--bad)"
                    strokeWidth="2"
                  >
                    <title>Latency spike</title>
                  </circle>
                ) : null,
              )}
            </g>
          </svg>
        )}
        {selected && (
          <div role="tooltip" className="crosshair" style={{ left: tooltipLeft }}>
            <strong>{utc(selected.bucket_hour)}</strong>
            {phases.map((key) => (
              <div key={key}>
                <span>{key.toUpperCase()}</span>
                {ms(selected[`${key}_ms`], 1)}
              </div>
            ))}
            <div className="sum">
              <span>Mean total</span>
              {ms(
                phases.every((key) => valid(selected[`${key}_ms`]))
                  ? sum(phaseValues(selected))
                  : null,
                1,
              )}
            </div>
            {[...curves].reverse().map((key) => (
              <div key={key}>
                <span>{key}</span>
                {ms(selected[`${key}_ms`], 1)}
              </div>
            ))}
          </div>
        )}
      </div>
      <div className="chart-foot">
        <span>Hourly percentiles in UTC</span>
        {current && (
          <span>
            {selected ? "Selected" : "Latest"} hour <time>{utc(current.bucket_hour)}</time>
          </span>
        )}
      </div>
    </section>
  );
}
