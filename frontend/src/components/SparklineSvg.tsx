import type { Value } from "@/lib/api";
import { path, xAt, yAt } from "@/lib/chartMath";
import { ms, valid } from "@/lib/format";

export default function SparklineSvg({ values }: { values: Value[] }) {
  const points = values.slice(-24);
  const available = points.filter(valid);
  if (!available.length)
    return (
      <span className="num muted" aria-label="No latency samples">
        —
      </span>
    );
  const low = Math.min(...available),
    high = Math.max(...available);
  const scale = Math.max(high - low, high * 0.15, 1);
  const min = (low + high - scale) / 2,
    max = min + scale;
  const d = path(points, 92, 22, min, max);
  const title = `Latency, oldest first: ${points.map((v) => ms(v)).join(", ")}`;
  return (
    <svg className="spark" role="img" aria-label={title} viewBox="-3 -3 98 28" fill="none">
      <title>{title}</title>
      <path d="M0 22H92" stroke="var(--line)" strokeDasharray="2 3" />
      <path d={d} stroke="currentColor" strokeWidth="1.6" strokeLinejoin="round" />
      {points.map((v, i) =>
        valid(v) &&
        (points.length <= 5 ||
          i === points.length - 1 ||
          (!valid(points[i - 1]) && !valid(points[i + 1]))) ? (
          <circle
            key={i}
            cx={xAt(i, points.length, 92)}
            cy={yAt(v, min, max, 22)}
            r={i === points.length - 1 ? 2.6 : 1.7}
            fill="currentColor"
          />
        ) : null,
      )}
    </svg>
  );
}
