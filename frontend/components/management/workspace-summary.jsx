"use client";

import { Gauge, Plus } from "lucide-react";
import { useI18n } from "@/components/locale-provider";
import { Button } from "@/components/ui/button";
import { ownedDomainsEnabled } from "@/lib/hosting-api";
import { queryRoute, routes } from "@/lib/workspace-contract.mjs";
import { ListState, Panel, useCollection } from "./shared";
import { StatusBadge } from "./workspace-controls";

export default function WorkspaceSummary({ go }) {
  const { t, locale } = useI18n();
  const projects = useCollection(routes.projects);
  const deployments = useCollection(routes.deployments);
  const domains = useCollection(ownedDomainsEnabled ? queryRoute(routes.domains, { status: "active" }) : null);
  const entries = [
    ["manage.projects", projects, "projects"],
    ...(ownedDomainsEnabled ? [["contract.activeDomains", domains, "ownedDomains"]] : []),
    ["contract.tab.deployments", deployments, "projects"],
  ];
  return <Panel title={t("manage.summary")} description={t("contract.summary")} icon={Gauge}
    actions={<Button size="sm" onClick={() => go("projects", true)}><Plus />{t("workspace.create")}</Button>}>
    <div className="mb-5 grid gap-2 sm:grid-cols-3">
      {entries.map(([label, resource, section]) => <button key={label} type="button" onClick={() => go(section)}
        className="rounded-lg border p-3 text-start hover:bg-muted">
        <span className="block text-sm text-muted-foreground">{t(label)}</span>
        <span className="mt-1 block text-xl font-semibold">{resource.loading || resource.error ? "—" :
          new Intl.NumberFormat(locale).format(resource.rows.length)}</span>
      </button>)}
    </div>
    <h3 className="mb-2 font-semibold">{t("contract.recentDeployments")}</h3>
    <ListState collection={deployments} emptyKey="contract.noDeployments">
      <ul className="divide-y">
        {deployments.rows.slice(0, 5).map(row => <li key={row.id} className="flex flex-wrap justify-between gap-2 py-2 text-sm">
          <div className="space-x-2"><bdi>{projects.rows.find(project => project.id === row.project)?.name || `#${row.project}`}</bdi>
            <time dateTime={row.date} className="text-muted-foreground">{new Date(row.date).toLocaleString(locale)}</time></div>
          <StatusBadge scope="deploy" status={row.status} />
        </li>)}
      </ul>
    </ListState>
  </Panel>;
}
