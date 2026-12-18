import { api } from "@/lib/api";
import { ErrorPanel } from "@/components/Controls";
import SqlPlanCompare from "@/components/SqlPlanCompare";

export const metadata = { title: "SQL benchmarks" };
export default async function BenchmarkPage() {
  const result = await api.benchmarks();
  if (!result.data) return <ErrorPanel message={result.error} />;
  return <SqlPlanCompare report={result.data} />;
}
