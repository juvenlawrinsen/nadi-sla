"use client";
import { useEffect, useRef, useState } from "react";
import { ticks, timeScale, yAt } from "@/lib/chartMath";
import type { Bucket, Value } from "@/lib/api";
import { number, utc } from "@/lib/format";

export function usePlot(series: Bucket[], values: Value[], height: number, stacked = false) {
  const ref = useRef<HTMLDivElement>(null);
  const [width, setWidth] = useState(680);
  useEffect(() => {
    const el = ref.current;
    if (!el) return;
    const observer = new ResizeObserver(([measurement]) => {
      if (measurement.contentRect.width > 0) setWidth(Math.floor(measurement.contentRect.width));
    });
    observer.observe(el);
    return () => observer.disconnect();
  }, []);
  const ys = ticks(values);
  const max = ys[ys.length - 1];
  const left = max >= 1000 ? 58 : 45;
  const inner = Math.max(1, width - left - 12);
  const spacing = stacked ? inner / Math.max(1, series.length) / 2 : Math.min(32, inner / 7);
  const xs = timeScale(
    series.map((b) => b.bucket_hour),
    inner - spacing * 2,
  ).map((x) => x + spacing);
  return { ref, width, left, inner, height, xs, ys, max };
}

export function Axes({ plot, series }: { plot: ReturnType<typeof usePlot>; series: Bucket[] }) {
  const { xs, ys, max, inner, height } = plot;
  const days = new Set(series.map((b) => b.bucket_hour.slice(0, 10))).size;
  const step = days > 1 ? 94 : 58;
  let last = -Infinity;
  return (
    <g className="axis">
      {ys.map((v) => (
        <g key={v} transform={`translate(0,${yAt(v, 0, max, height)})`}>
          <text textAnchor="end" x={-10} y={4}>
            {number(v, Number.isInteger(v) ? 0 : 2)}
          </text>
          <line x1={0} x2={inner} stroke="var(--line)" strokeDasharray={v ? "3 3" : undefined} />
        </g>
      ))}
      {series.map((b, i) => {
        const x = xs[i];
        if (i !== series.length - 1 && (x - last < step || xs[xs.length - 1] - x < step))
          return null;
        last = x;
        return (
          <text
            key={b.bucket_hour}
            x={x}
            y={height + 25}
            textAnchor={x < step / 2 ? "start" : x > inner - step / 2 ? "end" : "middle"}
          >
            {days > 1
              ? `${utc(b.bucket_hour, "short")} ${utc(b.bucket_hour, "time")}`
              : utc(b.bucket_hour, "time")}
          </text>
        );
      })}
    </g>
  );
}
