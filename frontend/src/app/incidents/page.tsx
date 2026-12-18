import { api } from "@/lib/api";
import { ErrorPanel } from "@/components/Controls";
import IncidentLedger from "@/components/IncidentLedger";

export const metadata = { title: "Incidents" };
export default async function IncidentsPage() {
  const result = await api.incidents();
  if (!result.data) return <ErrorPanel message={result.error} />;
  return <IncidentLedger items={result.data.items} now={Date.now()} />;
}
