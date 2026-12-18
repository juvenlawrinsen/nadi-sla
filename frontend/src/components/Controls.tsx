"use client";
import { useRouter } from "next/navigation";
import { useTransition } from "react";
import { windows, type Period, type Status } from "@/lib/api";
import { clamp } from "@/lib/chartMath";
import { percent, valid } from "@/lib/format";
import Icon from "./Icon";

export function WindowPicker({ value }: { value: Period }) {
  const router = useRouter();
  const [busy, start] = useTransition();
  return (
    <div className="segments" aria-label="Time window" role="group" aria-busy={busy}>
      {windows.map((w) => (
        <button
          type="button"
          key={w}
          className="num"
          aria-pressed={w === value}
          onClick={() => start(() => router.replace(`?window=${w}`, { scroll: false }))}
        >
          {w}
        </button>
      ))}
    </div>
  );
}
export function StatusText({ status }: { status: Status }) {
  return (
    <span className={`state ${status}`}>
      <i />
      {status[0].toUpperCase() + status.slice(1)}
    </span>
  );
}
export function BudgetBar({ value }: { value: number | null }) {
  return (
    <span
      className="budget-bar"
      role="img"
      title={`Error budget remaining: ${percent(value)}`}
      aria-label={`Error budget remaining: ${percent(value)}`}
    >
      {valid(value) && (
        <span
          style={{
            width: `${clamp(value)}%`,
            background: value < 20 ? "var(--warn)" : "var(--ok)",
          }}
        />
      )}
    </span>
  );
}
export function ErrorPanel({ message }: { message: string }) {
  const router = useRouter();
  const [busy, start] = useTransition();
  return (
    <section className="panel message" role="alert">
      <h1>Data unavailable</h1>
      <p>{message}</p>
      <button className="btn" disabled={busy} onClick={() => start(() => router.refresh())}>
        <Icon name="refresh" />
        {busy ? "Retrying" : "Try again"}
      </button>
    </section>
  );
}
