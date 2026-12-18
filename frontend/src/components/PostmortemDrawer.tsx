"use client";
import { useEffect, useRef, useState } from "react";
import { getPostmortem } from "@/app/incidents/actions";
import { utc } from "@/lib/format";
import Icon from "./Icon";

function Preview({ text }: { text: string }) {
  const [body, table] = text.split("## Probe samples");
  return (
    <div className="prose">
      {body.split("\n").map((row, i) => {
        if (row.startsWith("# ")) return <h2 key={i}>{row.slice(2)}</h2>;
        if (row.startsWith("## ")) return <h3 key={i}>{row.slice(3)}</h3>;
        return row ? (
          <p className="num" key={i}>
            {row.replace(/^- /, "").replace(/\d{4}-\d\d-\d\dT\S+/, (stamp) => utc(stamp))}
          </p>
        ) : null;
      })}
      {table && (
        <>
          <h3>Probe samples</h3>
          <div className="samples">
            {table
              .trim()
              .split("\n")
              .map((row, i) =>
                i === 1 ? null : (
                  <div key={i} className="sample">
                    {row
                      .split("|")
                      .slice(1, -1)
                      .map((field, j) => (
                        <span key={j}>
                          {i > 1 && j === 0 ? (
                            <time dateTime={field.trim()} title={field.trim()}>
                              {utc(field.trim(), "short")} {utc(field.trim(), "time")}
                            </time>
                          ) : (
                            field.trim()
                          )}
                        </span>
                      ))}
                  </div>
                ),
              )}
          </div>
        </>
      )}
    </div>
  );
}
export default function PostmortemDrawer({ id }: { id: number }) {
  const ref = useRef<HTMLDialogElement>(null);
  const [content, setContent] = useState("");
  const [error, setError] = useState("");
  const [copy, setCopy] = useState<"idle" | "copied" | "failed">("idle");
  const [raw, setRaw] = useState(false);
  useEffect(() => {
    if (copy === "copied") {
      const timeout = setTimeout(() => setCopy("idle"), 2500);
      return () => clearTimeout(timeout);
    }
  }, [copy]);
  async function load() {
    setContent("");
    setError("");
    setCopy("idle");
    setRaw(false);
    try {
      const result = await getPostmortem(id);
      if (result.data) setContent(result.data);
      else setError(result.error ?? "Postmortem unavailable.");
    } catch {
      setError("The report could not be loaded.");
    }
  }
  async function copyMarkdown() {
    try {
      await navigator.clipboard.writeText(content);
      setCopy("copied");
    } catch {
      setRaw(true);
      setCopy("failed");
    }
  }
  return (
    <>
      <button
        className="btn"
        onClick={() => {
          ref.current?.showModal();
          void load();
        }}
      >
        <Icon name="document" />
        Inspect postmortem
      </button>
      <dialog
        ref={ref}
        className="drawer"
        aria-label="Incident postmortem"
        onClick={(e) => {
          if (e.target === ref.current) ref.current.close();
        }}
      >
        <div className="drawer-inner">
          <div className="drawer-header">
            <h2>Incident postmortem</h2>
            <button
              className="icon-button"
              aria-label="Close postmortem"
              onClick={() => ref.current?.close()}
            >
              <Icon name="close" size={20} />
            </button>
          </div>
          {error ? (
            <div role="alert">
              <p>{error}</p>
              <button className="btn" onClick={load}>
                Try again
              </button>
            </div>
          ) : !content ? (
            <p role="status">Loading postmortem…</p>
          ) : (
            <>
              <div className="drawer-actions">
                <button className="text-link" onClick={() => setRaw(!raw)}>
                  {raw ? "Show preview" : "Show markdown"}
                </button>
                <button className="btn solid" onClick={copyMarkdown}>
                  <Icon name={copy === "copied" ? "check" : "copy"} />
                  {copy === "copied" ? "Copied" : "Copy markdown"}
                </button>
              </div>
              {copy === "failed" && (
                <p role="alert">Clipboard unavailable. Select the markdown below to copy it.</p>
              )}
              {raw ? <pre>{content}</pre> : <Preview text={content} />}
            </>
          )}
        </div>
      </dialog>
    </>
  );
}
