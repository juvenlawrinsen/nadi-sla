import { phases, type Phases, type Value } from "./api";
import { valid } from "./format";

export function clamp(value: number, max = 100) {
  return Math.min(max, Math.max(0, Number.isFinite(value) ? value : 0));
}
export function phaseValues(data: Phases) {
  return phases.map((key) => {
    const v = data[`${key}_ms`];
    return valid(v) && v > 0 ? v : 0;
  });
}
export function sum(values: number[]) {
  return values.reduce((a, b) => a + b, 0);
}
export function ticks(values: Value[], steps = 4) {
  const max = Math.max(1, ...values.filter(valid));
  const approx = max / steps;
  const scale = Math.pow(10, Math.floor(Math.log10(approx)));
  const step = ([1, 2, 2.5, 5, 10].find((x) => x * scale >= approx) ?? 10) * scale;
  return Array.from({ length: Math.ceil(max / step) + 1 }, (_, i) => i * step);
}
export function xAt(index: number, count: number, width: number) {
  return count < 2 ? width / 2 : (index * width) / (count - 1);
}
export function yAt(value: number, min: number, max: number, height: number) {
  return max > min ? height * (1 - clamp((value - min) / (max - min), 1)) : height / 2;
}
export function path(
  values: Value[],
  width: number,
  height: number,
  min: number,
  max: number,
  xs?: number[],
) {
  return values
    .map((v, i) => {
      if (!valid(v)) return "";
      const x = xs?.[i] ?? xAt(i, values.length, width);
      return `${valid(values[i - 1]) ? "L" : "M"}${x.toFixed(2)},${yAt(v, min, max, height).toFixed(2)}`;
    })
    .join("");
}
export function timeScale(hours: string[], width: number) {
  const times = hours.map(Date.parse);
  const span = times[times.length - 1] - times[0];
  return times.map((time, i) =>
    span > 0 && Number.isFinite(time)
      ? (width * (time - times[0])) / span
      : xAt(i, hours.length, width),
  );
}
