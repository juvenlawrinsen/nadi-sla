"use client";
import { useState } from "react";
import type { Status, Value } from "@/lib/api";
import { ms } from "@/lib/format";

export default function UptimeTickStrip({ ticks, values }: { ticks: Status[]; values: Value[] }) {
  const [hover, setHover] = useState<number | null>(null);
  const count = Math.min(ticks.length, 24);
  const missing = 24 - count;
  const offset = hover === null ? 0 : 23 - hover;
  const label =
    hover !== null && hover < missing
      ? "No measurement"
      : count === 0
        ? "No sweeps yet"
        : `${offset === 0 ? "Latest" : offset === 1 ? "Previous" : `${offset} sweeps ago`}: ${ticks[ticks.length - 1 - offset]} / ${ms(values[values.length - 1 - offset])}`;
  return (
    <div
      className="tick-strip"
      tabIndex={0}
      role="group"
      aria-label={`${count} recorded sweeps. Use arrow keys to inspect. ${ticks.slice(-24).join(", ")}`}
      onFocus={() => setHover(23)}
      onBlur={() => setHover(null)}
      onPointerLeave={() => setHover(null)}
      onKeyDown={(e) => {
        if (e.key === "Escape") setHover(null);
        if (["ArrowLeft", "ArrowRight"].includes(e.key)) {
          e.preventDefault();
          setHover(Math.max(0, Math.min(23, (hover ?? 23) + (e.key === "ArrowLeft" ? -1 : 1))));
        }
      }}
    >
      {Array.from({ length: 24 }, (_, i) => (
        <i
          key={i}
          aria-hidden="true"
          onPointerEnter={() => setHover(i)}
          onPointerDown={() => setHover(i)}
          className={`${i < missing ? "blank" : ticks[ticks.length - 24 + i]} ${i === hover ? "inspected" : ""}`}
        />
      ))}
      {hover !== null && (
        <span className="tick-tip" role="tooltip" aria-live="polite">
          {label}
        </span>
      )}
    </div>
  );
}
