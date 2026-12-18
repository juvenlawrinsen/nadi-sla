import { api, period } from "@/lib/api";
import { ErrorPanel } from "@/components/Controls";
import TargetMatrix from "@/components/TargetMatrix";
import TelemetryLedger from "@/components/TelemetryLedger";

export default async function Page({
  searchParams,
}: {
  searchParams: Promise<{ window?: string }>;
}) {
  const result = await api.overview(period((await searchParams).window));
  if (!result.data) return <ErrorPanel message={result.error} />;
  return (
    <>
      <TelemetryLedger overview={result.data} />
      <TargetMatrix targets={result.data.targets} window={result.data.window} />
    </>
  );
}
