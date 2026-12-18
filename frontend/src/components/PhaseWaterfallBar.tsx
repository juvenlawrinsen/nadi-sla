import { phases, type Phases } from "@/lib/api";
import { phaseValues, sum } from "@/lib/chartMath";
import { ms } from "@/lib/format";

export function PhaseKey({ data }: { data?: Phases }) {
  return (
    <div className="phase-key">
      {phases.map((key) => (
        <span key={key}>
          <i style={{ background: `var(--${key})` }} />
          {key.toUpperCase()}
          {data && <b className="num">{ms(data[`${key}_ms`])}</b>}
        </span>
      ))}
    </div>
  );
}

export default function PhaseWaterfallBar({ data }: { data: Phases }) {
  const values = phaseValues(data);
  const total = sum(values);
  const title = phases.map((key) => `${key.toUpperCase()} ${ms(data[`${key}_ms`])}`).join(", ");
  return (
    <div className="waterfall" role="img" aria-label={title} title={title}>
      {total > 0 &&
        phases.map((key, i) =>
          values[i] > 0 ? (
            <span key={key} style={{ flexGrow: values[i], background: `var(--${key})` }} />
          ) : null,
        )}
    </div>
  );
}
