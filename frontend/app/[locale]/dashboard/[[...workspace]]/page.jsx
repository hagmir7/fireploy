import { notFound } from "next/navigation";
import Dashboard from "@/components/dashboard";
import { parseWorkspaceRoute } from "@/lib/workspace-routes.mjs";

export default async function DashboardPage({ params }) {
  const { workspace } = await params;
  const route = parseWorkspaceRoute(workspace);
  if (!route) notFound();
  return <Dashboard route={route} />;
}
