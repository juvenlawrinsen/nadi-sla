"use client";
import { useState } from "react";
import Link from "next/link";
import type { Entry } from "@/lib/api";
import { clamp } from "@/lib/chartMath";
import { description, duration, number, utc, valid } from "@/lib/format";
import Icon from "./Icon";
import PostmortemDrawer from "./PostmortemDrawer";

const filters = ["All", "Outages", "Latency anomalies", "TLS warnings"] as const;
function typeOf(e: Entry) {
  return e.type === "incident"
    ? filters[1]
    : e.anomaly_type === "tls_expiry"
      ? filters[3]
      : filters[2];
}

function Timeline({ items, now }: { items: Entry[]; now: number }) {
  const start = now - 86400000;
  const position = (time: number) => clamp(((time - start) / 86400000) * 100);
  const events = items.filter((i) =>
    i.type === "incident"
      ? i.status === "open" || Date.parse(i.resolved_at ?? "") >= start
      : Date.parse(i.timestamp) >= start,
  );
  return (
    <section className="timeline">
      <div className="flex justify-between gap-3 items-baseline">
        <h2>Last 24 hours</h2>
        <span className="muted text-sm">UTC</span>
      </div>
      <div
        className="track"
        role="img"
        aria-label={`${events.length} events over the last 24 hours`}
      >
        {Array.from({ length: 25 }, (_, i) => (
          <i key={i} style={{ left: `${(i / 24) * 100}%` }} />
        ))}
        {events.map((e) => {
          const left = position(Date.parse(e.timestamp)),
            end = e.resolved_at ? position(Date.parse(e.resolved_at)) : 100;
          return (
            <span
              key={e.type + e.id}
              className={e.type === "incident" ? "outage" : "anomaly"}
              title={`${e.name}, ${utc(e.timestamp)}`}
              style={{ left: `${left}%`, width: e.type === "incident" ? `${end - left}%` : "3px" }}
            />
          );
        })}
      </div>
      <div className="track-labels num">
        {[0, 6, 12, 18, 24].map((i) => (
          <span key={i}>
            {i === 24 ? "Now" : utc(new Date(start + i * 3600000).toISOString(), "time")}
          </span>
        ))}
      </div>
    </section>
  );
}

export default function IncidentLedger({ items, now }: { items: Entry[]; now: number }) {
  const [type, setType] = useState<(typeof filters)[number]>("All");
  const [status, setStatus] = useState("all");
  const filtered = items.filter(
    (e) => (type === "All" || typeOf(e) === type) && (status === "all" || e.status === status),
  );
  const open = items.filter((e) => e.status === "open");
  const resolved = items.filter((e) => e.status === "resolved" && valid(e.duration_seconds));
  const mttr = resolved.length
    ? resolved.reduce((sum, e) => sum + (e.duration_seconds ?? 0), 0) / resolved.length
    : null;
  const anomalies = items.filter((e) => e.type === "anomaly");
  return (
    <>
      <div className="incident-top">
        <div>
          <h1>Incidents and anomalies</h1>
          <dl className="ledger">
            <div>
              <dt>Open</dt>
              <dd className={open.length ? "down" : ""}>{open.length}</dd>
            </div>
            <div>
              <dt>Resolved</dt>
              <dd>{resolved.length}</dd>
            </div>
            <div>
              <dt>Anomalies</dt>
              <dd>{anomalies.length}</dd>
            </div>
            <div>
              <dt title="Mean time to recovery">MTTR</dt>
              <dd>{duration(mttr)}</dd>
            </div>
          </dl>
        </div>
        <Timeline items={items} now={now} />
      </div>
      <section className="panel incidents">
        <div className="matrix-tools">
          <div className="tabs" role="group" aria-label="Event type">
            {filters.map((f) => (
              <button
                key={f}
                aria-pressed={type === f}
                onClick={() => {
                  setType(f);
                  setStatus("all");
                }}
              >
                {f}
              </button>
            ))}
          </div>
          {(type === "All" || type === "Outages") && (
            <select
              value={status}
              aria-label="Incident status"
              onChange={(e) => setStatus(e.target.value)}
            >
              <option value="all">All statuses</option>
              <option value="open">Open</option>
              <option value="resolved">Resolved</option>
            </select>
          )}
        </div>
        {filtered.length ? (
          <div className="events">
            <div className="event-head">
              <span>Started (UTC)</span>
              <span>Event</span>
              <span>Status</span>
              <span>Duration</span>
            </div>
            {filtered.map((e) => (
              <article key={e.type + e.id} className="event">
                <time dateTime={e.timestamp}>
                  {utc(e.timestamp, "date")}
                  <span>{utc(e.timestamp, "time")} UTC</span>
                </time>
                <div className="event-info">
                  <div className="flex gap-2 items-center">
                    <span className={e.type === "incident" ? "down" : "degraded"}>
                      <Icon name={e.type === "incident" ? "alert" : "signal"} size={19} />
                    </span>
                    <h2>
                      <Link href={`/targets/${e.slug}`}>{e.name}</Link>{" "}
                      {e.type === "incident"
                        ? "outage"
                        : e.anomaly_type === "tls_expiry"
                          ? "TLS warning"
                          : "latency spike"}
                    </h2>
                  </div>
                  <p>{description(e)}</p>
                </div>
                <div className="event-state">
                  {e.status ? (
                    <span className={`state ${e.status === "open" ? "down" : "up"}`}>
                      <i />
                      {e.status === "open" ? "Open" : "Resolved"}
                    </span>
                  ) : (
                    "—"
                  )}
                </div>
                <span className="event-time num">
                  {e.type === "incident"
                    ? duration(
                        e.duration_seconds ?? Math.max(0, (now - Date.parse(e.timestamp)) / 1000),
                      )
                    : "—"}
                </span>
                {e.type === "incident" && <PostmortemDrawer id={e.id} />}
              </article>
            ))}
          </div>
        ) : (
          <div className="empty" role="status">
            No events match this selection.
          </div>
        )}
        <footer className="table-note">
          <span aria-live="polite">
            <b className="num">{number(filtered.length)}</b>{" "}
            {filtered.length === 1 ? "event" : "events"}
          </span>
          <span>
            {items.length === 200 ? "Showing the latest 200 events." : "Times shown in UTC"}
          </span>
        </footer>
      </section>
    </>
  );
}
