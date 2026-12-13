"use client";

import { useState } from "react";
import { Folder, GitPullRequest, LayoutGrid, List, Plus } from "lucide-react";
import { useI18n } from "@/components/locale-provider";
import { Button } from "@/components/ui/button";
import { NativeSelect } from "@/components/ui/native-select";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { hostingRequest, ownedDomainsEnabled } from "@/lib/hosting-api";
import { itemRoute, routes } from "@/lib/workspace-contract.mjs";
import { DomainAttachments } from "./owned-domains-panel";
import DeploymentsPanel from "./deployments-panel";
import ProjectWizard from "./project-wizard";
import { CopyButton, StatusBadge, WorkspaceTabs } from "./workspace-controls";
import { Confirm, Feedback, Input, ListState, Panel, ResourceSearch, useCollection, useOperation } from "./shared";

function ProjectDetail({ project, user, initialTab, update, onBusy, onRemove }) {
  const { t } = useI18n();
  const [tab, setTab] = useState(initialTab);
  const operation = useOperation(onBusy);
  const domains = useCollection(ownedDomainsEnabled && tab === "overview" ? routes.domains : null);
  const owner = project.owner ?? (user.is_staff ? null : user.id);
  const git = project.git_sync;

  function syncSource() {
    operation.run(async notice => {
      const { body } = await hostingRequest(`${itemRoute(routes.projects, project.id)}sync-source/`, { method: "POST" });
      update({ ...project, git_sync: body });
      if (!body.error) {
        notice(t(body.revision === git?.revision ? "workspace.gitCurrent" : "workspace.gitUpdated"));
      }
    });
  }

  function retryDefaultDomain() {
    operation.run(async () => {
      const { body } = await hostingRequest(`${itemRoute(routes.projects, project.id)}retry-default-domain/`, { method: "POST" });
      update(body);
    });
  }

  function rename(event) {
    event.preventDefault();
    const name = new FormData(event.currentTarget).get("name").trim();
    operation.run(async notice => {
      const { body } = await hostingRequest(itemRoute(routes.projects, project.id), { method: "PATCH", data: { name } });
      update(body);
      notice(t("manage.saved"));
    });
  }

  return <>
    <WorkspaceTabs values={["overview", "deployments", ...(ownedDomainsEnabled ? ["domains"] : []), "settings"]}
      value={tab} setValue={setTab} disabled={operation.busy} />
    {tab === "overview" && <><dl className="grid gap-4 text-sm sm:grid-cols-2">
      <div><dt className="mb-1 text-muted-foreground">{t("workspace.status")}</dt><dd><StatusBadge scope="project" status={project.status} /></dd></div>
      <div><dt className="mb-1 text-muted-foreground">{t("workspace.template")}</dt><dd dir="auto">{project.template_name || project.technology_name}</dd></div>
      <div><dt className="mb-1 text-muted-foreground">{t("workspace.source")}</dt><dd className="break-all">
        {t(`workspace.${project.source_type}`)}{project.source_type === "git" && <div dir="ltr">{project.git_url} · {project.git_branch}</div>}
      </dd></div>
      {project.slug && owner !== null && <div>
        <dt className="mb-1 text-muted-foreground">{t("contract.serverPath")}</dt>
        <dd><code className="break-all" dir="ltr">www/users/{owner}/{project.slug}</code></dd>
      </div>}
      <div><dt className="mb-1 text-muted-foreground">{t("contract.tab.domains")}</dt><dd>
        <ul>{domains.rows.filter(row => String(row.project) === String(project.id)).map(row => <li key={row.id}><bdi>{row.name}</bdi></li>)}</ul>
        {!project.default_domain_status && !ownedDomainsEnabled && (project.domain || "—")}
      </dd></div>
      {project.default_domain_status && <div>
        <dt className="mb-1 text-muted-foreground">{t("workspace.defaultDomain")}</dt>
        <dd className="space-y-2">
          <bdi className="break-all">{project.domain}</bdi>
          <code className="block break-all" dir="ltr">{project.docroot}</code>
          {project.default_domain_status !== "active" && <>
            <p className="text-muted-foreground">{t("workspace.defaultDomainPending")}</p>
            <Button type="button" size="sm" variant="outline" disabled={operation.busy} onClick={retryDefaultDomain}>
              {t("common.retry")}
            </Button>
          </>}
        </dd>
      </div>}
    </dl>
    {project.source_type === "git" && <section className="mt-5 space-y-3 border-t pt-4">
      <div className="flex flex-wrap items-center gap-3">
        <Button size="sm" variant="outline" disabled={operation.busy} onClick={syncSource}>
          <GitPullRequest aria-hidden="true" />
          {t(git?.revision ? "workspace.gitPull" : "workspace.gitClone")}
        </Button>
        {git?.revision && <span className="text-sm text-muted-foreground">
          {t("workspace.gitCommit")} <code dir="ltr" title={git.revision}>{git.revision.slice(0, 8)}</code>
        </span>}
      </div>
      {git?.checkout && <dl className="text-sm">
        <dt className="mb-1 text-muted-foreground">{t("workspace.gitCheckout")}</dt>
        <dd className="flex flex-wrap items-center gap-2">
          <code className="break-all" dir="ltr">{git.checkout}</code>
          <CopyButton text={git.checkout} label={t("workspace.copyGitCheckout")} />
        </dd>
      </dl>}
      <p className="text-sm text-muted-foreground">{t("workspace.gitSyncHint")}</p>
      {git?.error && <p role="alert" className="text-sm text-destructive">{t(`workspace.gitSyncError.${git.error}`)}</p>}
    </section>}
    <Feedback operation={operation} /></>}
    {tab === "deployments" && <DeploymentsPanel project={project.id} autoDeploy={initialTab === "deployments"} onBusy={onBusy} />}
    {tab === "domains" && <DomainAttachments project={project.id} onBusy={onBusy} />}
    {tab === "settings" && <div className="max-w-lg space-y-4">
      <form onSubmit={rename}><fieldset disabled={operation.busy} className="space-y-3">
        <Input label={t("project.name")} name="name" required defaultValue={project.name} maxLength={150} error={operation.fields.name} />
        <Button type="submit" size="sm">{t("manage.save")}</Button>
      </fieldset></form>
      <Feedback operation={operation} />
      <div className="space-y-2 border-t pt-3">
        <p className="text-sm text-muted-foreground">{t("contract.fileWarning")}</p>
        <Button variant="destructive" size="sm" disabled={operation.busy} onClick={onRemove}>{t("manage.delete")}</Button>
      </div>
    </div>}
  </>;
}

export default function ProjectsPanel({ user, onBusy, initialCreate = false }) {
  const { t } = useI18n();
  const projects = useCollection(routes.projects);
  const operation = useOperation(onBusy);
  const [wizard, setWizard] = useState(initialCreate);
  const [selected, setSelected] = useState(null);
  const [fromWizard, setFromWizard] = useState(false);
  const [removing, setRemoving] = useState(false);
  const [search, setSearch] = useState("");
  const [status, setStatus] = useState("");
  const [layout, setLayout] = useState("list");
  const rows = projects.rows.filter(row => (!status || row.status === status) && [row.name, row.template_name, row.technology_name]
    .some(value => value?.toLocaleLowerCase().includes(search.trim().toLocaleLowerCase())));

  function open(row) {
    operation.run(async () => {
      const { body } = await hostingRequest(itemRoute(routes.projects, row.id));
      setFromWizard(false);
      setSelected(body);
    });
  }

  function remove() {
    setRemoving(false);
    operation.run(async notice => {
      await hostingRequest(itemRoute(routes.projects, selected.id), { method: "DELETE" });
      notice(t("manage.deleted"));
      setSelected(null);
      projects.refresh();
    });
  }

  return <Panel title={selected?.name || t("manage.projects")} description={t("workspace.description")}
    icon={Folder} collection={selected ? undefined : projects} busy={operation.busy}
    actions={selected ? <Button size="sm" variant="outline" disabled={operation.busy}
      onClick={() => { setSelected(null); projects.refresh(); }}>{t("contract.back")}</Button> :
      <Button size="sm" disabled={operation.busy} onClick={() => { operation.reset(); setWizard(true); }}>
        <Plus aria-hidden="true" />{t("workspace.create")}
      </Button>}>
    {selected ? <ProjectDetail key={selected.id} project={selected} user={user} initialTab={fromWizard ? "deployments" : "overview"}
      update={setSelected} onBusy={onBusy} onRemove={() => setRemoving(true)} /> : <>
      <div className="mb-4 flex flex-wrap items-center gap-2">
        <ResourceSearch value={search} onChange={setSearch} />
        <div className="w-36"><NativeSelect aria-label={t("workspace.status")} value={status} onChange={event => setStatus(event.target.value)}>
          <option value="">{t("contract.all")}</option>
          {["draft", "active", "archived"].map(value => <option key={value} value={value}>{t(`workspace.status.${value}`)}</option>)}
        </NativeSelect></div>
        <div className="flex gap-1">
          {[[List, "list"], [LayoutGrid, "cards"]].map(([Icon, key]) => <Button key={key} size="icon-sm"
            aria-label={t(`contract.layout.${key}`)} aria-pressed={key === layout}
            variant={key === layout ? "secondary" : "ghost"} onClick={() => setLayout(key)}><Icon /></Button>)}
        </div>
      </div>
      <ListState collection={projects} busy={operation.busy} emptyKey="workspace.empty">
        {!rows.length ? <p className="border-t py-6 text-center text-sm text-muted-foreground">{t("manage.noMatches")}</p> :
          layout === "cards" ? <ul className="grid gap-3 sm:grid-cols-2 xl:grid-cols-3">
            {rows.map(row => <li key={row.id} className="min-w-0 space-y-2 rounded-md border p-3">
              <Button variant="link" size="sm" className="h-auto whitespace-normal break-all p-0"
                disabled={operation.busy} onClick={() => open(row)}><bdi>{row.name}</bdi></Button>
              <p dir="auto" className="text-sm text-muted-foreground">{row.template_name || row.technology_name}</p>
              <StatusBadge scope="project" status={row.status} />
            </li>)}
          </ul> : <Table><TableHeader><TableRow>
            <TableHead>{t("project.name")}</TableHead><TableHead>{t("workspace.source")}</TableHead><TableHead>{t("workspace.status")}</TableHead>
          </TableRow></TableHeader><TableBody>
            {rows.map(row => <TableRow key={row.id}>
              <TableCell className="whitespace-normal">
                <Button variant="link" size="sm" disabled={operation.busy} className="h-auto whitespace-normal p-0"
                  onClick={() => open(row)}><bdi className="break-all">{row.name}</bdi></Button>
                <p className="mt-1 break-words text-xs text-muted-foreground" dir="auto">{row.template_name || row.technology_name}</p>
              </TableCell>
              <TableCell>{t(`workspace.${row.source_type}`)}</TableCell>
              <TableCell><StatusBadge scope="project" status={row.status} /></TableCell>
            </TableRow>)}
          </TableBody></Table>}
      </ListState>
    </>}
    {wizard ? <ProjectWizard operation={operation} onClose={() => setWizard(false)} onCreated={project => {
      setWizard(false); setFromWizard(project.source_type !== "git"); setSelected(project);
    }} /> : <Feedback operation={operation} />}
    {removing && <Confirm target={selected.name} descriptionKey="contract.filesRemain" busy={operation.busy}
      onCancel={() => setRemoving(false)} onConfirm={remove} />}
  </Panel>;
}
