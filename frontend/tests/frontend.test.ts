import { describe, expect, it } from "vitest";
import { age, description, duration, ms, number, percent, utc } from "../src/lib/format";
import { clamp, path, phaseValues, sum, ticks, timeScale, xAt, yAt } from "../src/lib/chartMath";
import type { Entry } from "../src/lib/api";

describe("display values", () => {
  it("keeps meaningful zero measurements", () => {
    expect(ms(0)).toBe("0 ms");
    expect(percent(0)).toBe("0.00%");
    expect(ms(0.032, 3)).toBe("0.032 ms");
    expect(number(250000)).toBe("250,000");
    expect(percent(99.987)).toBe("99.99%");
  });
  it.each([null, NaN, Infinity])("handles missing or invalid input %s", (v) => {
    expect(ms(v)).toBe("—");
    expect(percent(v)).toBe("—");
    expect(duration(v)).toBe("—");
  });
  it("formats MTTR and open durations", () => {
    expect(duration(0)).toBe("0s");
    expect(duration(122)).toBe("2m 2s");
    expect(duration(3601)).toBe("1h 0m");
    expect(duration(90001)).toBe("1d 1h");
  });
  it("uses UTC and the supplied clock", () => {
    const input = "2026-01-01T00:05:00+07:00";
    expect(utc(input)).toBe("31 Dec 17:05 UTC");
    expect(age(input, Date.parse(input) + 301000)).toBe("5m ago");
    expect(age(null, 0)).toBe("No sweeps yet");
    expect(utc("invalid")).toBe("—");
  });
  it("does not divide by zero when reporting a spike", () => {
    const entry = {
      type: "anomaly",
      baseline_median_ms: 0,
      observed_ms: 40,
      dominant_phase: "dns",
    } as Entry;
    expect(description(entry)).toBe("Latency 40 ms, driven by DNS");
  });
});
describe("SVG scaling", () => {
  it("renders empty series safely", () => {
    expect(path([], 100, 20, 0, 0)).toBe("");
    expect(timeScale([], 100)).toEqual([]);
    expect(ticks([])[0]).toBe(0);
    expect(ticks([null, null]).every(Number.isFinite)).toBe(true);
  });
  it("centers single and constant measurements", () => {
    expect(xAt(0, 1, 90)).toBe(45);
    expect(yAt(30, 30, 30, 20)).toBe(10);
    expect(path([5], 100, 20, 5, 5)).toBe("M50.00,10.00");
  });
  it("breaks the trace across missing values", () => {
    expect(path([0, null, 1, 2], 90, 20, 0, 2)).toBe("M0.00,20.00M60.00,10.00L90.00,0.00");
    expect(path([null, NaN], 90, 20, 0, 2)).toBe("");
  });
  it("spaces unequal times proportionally", () => {
    expect(timeScale(["2026-01-01", "2026-01-02", "2026-01-05"], 100)).toEqual([0, 25, 100]);
    expect(timeScale(["invalid"], 100)).toEqual([50]);
  });
  it("contains the maximum and clips outliers", () => {
    expect(ticks([12, 188, null])).toEqual([0, 50, 100, 150, 200]);
    expect(clamp(NaN)).toBe(0);
    expect(clamp(105)).toBe(100);
    expect(yAt(120, 0, 100, 60)).toBe(0);
  });
  it("preserves DNS, TCP, TLS, TTFB order with incomplete measurements", () => {
    const data = phaseValues({ dns_ms: 1, tcp_ms: 2, tls_ms: null, ttfb_ms: 5 });
    expect(data).toEqual([1, 2, 0, 5]);
    expect(sum(data)).toBe(8);
  });
});
