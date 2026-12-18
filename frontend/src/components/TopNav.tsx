"use client";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useEffect, useState, useTransition } from "react";
import type { Health } from "@/lib/api";
import { age, utc } from "@/lib/format";
import Icon from "./Icon";

export default function TopNav({
  health,
  initialTime,
}: {
  health: Health | null;
  initialTime: number;
}) {
  const pathname = usePathname();
  const router = useRouter();
  const [now, setNow] = useState(initialTime);
  const [pending, start] = useTransition();
  useEffect(() => {
    const clock = setInterval(() => setNow(Date.now()), 15000);
    const refresh = setInterval(() => {
      if (!document.hidden) router.refresh();
    }, 60000);
    return () => {
      clearInterval(clock);
      clearInterval(refresh);
    };
  }, [router]);
  const last = health?.last_sweep_at;
  return (
    <header className="top">
      <div className="shell top-inner">
        <Link className="brand" href="/" aria-label="Nadi home">
          <svg
            width="32"
            height="32"
            viewBox="0 0 32 32"
            fill="none"
            stroke="var(--ok)"
            strokeWidth="3.2"
            strokeLinecap="round"
            aria-hidden="true"
          >
            <path d="M3 14v5m6-10v14m6-19v24m6-18v12m6-8v4" />
          </svg>
          Nadi
        </Link>
        <nav aria-label="Main">
          {[
            ["/", "Overview"],
            ["/incidents", "Incidents"],
            ["/benchmarks", "SQL benchmarks"],
          ].map(([url, label]) => (
            <Link
              href={url}
              key={url}
              aria-current={
                pathname === url || (url === "/" && pathname.startsWith("/targets/"))
                  ? "page"
                  : undefined
              }
            >
              {label}
            </Link>
          ))}
        </nav>
        <div className="last-sweep">
          <span title={last ? utc(last) : undefined}>
            {health ? (
              last ? (
                <>
                  Last sweep <span className="num">{age(last, now)}</span>
                </>
              ) : (
                "No sweeps yet"
              )
            ) : (
              "Sweep unavailable"
            )}
          </span>
          {health && (
            <span className="target-count">
              <span className="num">{health.active_targets}</span> targets
            </span>
          )}
          <button
            type="button"
            className="icon-button"
            aria-label="Refresh data"
            title="Refresh data"
            aria-busy={pending}
            onClick={() =>
              start(() => {
                setNow(Date.now());
                router.refresh();
              })
            }
          >
            <Icon name="refresh" size={17} />
          </button>
        </div>
      </div>
    </header>
  );
}
