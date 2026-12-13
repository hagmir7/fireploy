"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { Folder, GitPullRequest, LayoutGrid, List, Plus } from "lucide-react";
import { useI18n } from "@/components/locale-provider";
import { Button } from "@/components/ui/button";
import { NativeSelect } from "@/components/ui/native-select";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { hostingError, hostingRequest, ownedDomainsEnabled } from "@/lib/hosting-api";
import { itemRoute, routes } from "@/lib/workspace-contract.mjs";
import { dashboardPath, dashboardProjectPath } from "@/lib/workspace-routes.mjs";
import { DomainAttachments } from "./owned-domains-panel";
import DeploymentsPanel from "./deployments-panel";
import ProjectWizard from "./project-wizard";
import ProjectDatabaseField from "./project-database-field";
import { CopyButton, StatusBadge, WorkspaceTabs } from "./workspace-controls";
import { Confirm, Feedback, Input, ListState, Panel, ResourceSearch, useCollection, useOperation } from "./shared";

function ProjectDetail({ project, user, tab, setTab, update, onBusy, busy, onRemove }) {
  const { t } = useI18n();
  const operation = useOperation(onBusy);
  const domains = useCollection(ownedDomainsEnabled && tab === "overview" ? routes.domains : null);
  const owner = project.owner ?? (user.is_staff ? null : user.id);
  const git = project.git_sync;
  const [database, setDatabase] = useState(project.database ? String(project.database) : "");

  function syncSource() {
    operation.run(async notice => {
      const path = itemRoute(routes.projects, project.uuid);
      const { body } = await hostingRequest(`${path}sync-source/`, { method: "POST" });
      update({ ...project, git_sync: body });
      if (!body.error) {
        if (project.domain && project.default_domain_status !== "active") {
          const { body: refreshed } = await hostingRequest(path);
          update(refreshed);
        }
        notice(t(body.revision === git?.revision ? "workspace.gitCurrent" : "workspace.gitUpdated"));
      }
    });
  }

  function retryDefaultDomain() {
    operation.run(async () => {
      const { body } = await hostingRequest(`${itemRoute(routes.projects, project.uuid)}retry-default-domain/`, { method: "POST" });
      update(body);
    });
  }

  function rename(event) {
    event.preventDefault();
    const name = new FormData(event.currentTarget).get("name").trim();
    operation.run(async notice => {
      const { body } = await hostingRequest(itemRoute(routes.projects, project.uuid), { method: "PATCH", data: { name } });
      update(body);
      notice(t("manage.saved"));
    });
  }

  function saveDatabase(event) {
    event.preventDefault();
    operation.run(async notice => {
      const { body } = await hostingRequest(itemRoute(routes.projects, project.uuid), {
        method: "PATCH", data: { database: database || null },
      });
      update(body);
      notice(t("manage.saved"));
    });
  }

  return <>
    <WorkspaceTabs values={["overview", "deployments", ...(ownedDomainsEnabled ? ["domains"] : []), "settings"]}
      value={tab} setValue={setTab} disabled={busy || operation.busy} />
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
    {tab === "deployments" && <DeploymentsPanel project={project.id} projectUuid={project.uuid}
      canApprove={user.is_staff} autoDeploy onBusy={onBusy} />}
    {tab === "domains" && <DomainAttachments project={project.id} onBusy={onBusy} />}
    {tab === "settings" && <div className="max-w-lg space-y-4">
      <form onSubmit={rename}><fieldset disabled={operation.busy} className="space-y-3">
        <Input label={t("project.name")} name="name" required defaultValue={project.name} maxLength={150} error={operation.fields.name} />
        <Button type="submit" size="sm">{t("manage.save")}</Button>
      </fieldset></form>
      {String(owner) === String(user.id) && <form onSubmit={saveDatabase}><fieldset disabled={operation.busy} className="space-y-3 border-t pt-3">
        <ProjectDatabaseField value={database} onChange={setDatabase} required={project.database_required}
          error={operation.fields.database} operation={operation} />
        <Button type="submit" size="sm" disabled={project.database_required && !database}>{t("database.saveProject")}</Button>
      </fieldset></form>}
      <Feedback operation={operation} />
      <div className="space-y-2 border-t pt-3">
        <p className="text-sm text-muted-foreground">{t("contract.fileWarning")}</p>
        <Button variant="destructive" size="sm" disabled={operation.busy} onClick={onRemove}>{t("manage.delete")}</Button>
      </div>
    </div>}
  </>;
}

export function ProjectPagePanel({ user, uuid, tab, onBusy, busy }) {
  const { href, t } = useI18n();
  const router = useRouter();
  const path = itemRoute(routes.projects, uuid);
  const operation = useOperation(onBusy);
  const [project, setProject] = useState(null);
  const [error, setError] = useState("");
  const [attempt, setAttempt] = useState(0);
  const [removing, setRemoving] = useState(false);
  const shownTab = tab === "domains" && !ownedDomainsEnabled ? "overview" : tab;

  useEffect(() => {
    const controller = new AbortController();
    hostingRequest(path, { signal: controller.signal }).then(({ body }) => {
      if (!controller.signal.aborted) setProject(body);
    }).catch(error => {
      if (!controller.signal.aborted) setError(hostingError(error, t));
    });
    return () => controller.abort();
  }, [path, attempt, t]);

  function remove() {
    setRemoving(false);
    operation.run(async () => {
      await hostingRequest(path, { method: "DELETE" });
      router.replace(href(dashboardPath("projects")));
    });
  }

  return <Panel title={project?.name || t("manage.projects")} description={t("workspace.description")} icon={Folder}
    actions={<Button size="sm" variant="outline" asChild>
      <Link href={href(dashboardPath("projects"))} aria-disabled={busy || undefined} tabIndex={busy ? -1 : undefined}
        onClick={event => { if (busy) event.preventDefault(); }}>{t("contract.back")}</Link>
    </Button>}>
    {error ? <div role="alert" className="space-y-2">
      <p>{error}</p>
      <Button size="sm" variant="outline" onClick={() => { setError(""); setAttempt(value => value + 1); }}>{t("common.retry")}</Button>
    </div> : project ? <ProjectDetail project={project} user={user} tab={shownTab}
      setTab={next => router.push(href(dashboardProjectPath(uuid, next)))}
      update={setProject} onBusy={onBusy} busy={busy} onRemove={() => setRemoving(true)} /> :
      <p role="status">{t("manage.loading")}</p>}
    <Feedback operation={operation} />
    {removing && <Confirm target={project.name} descriptionKey="contract.filesRemain" busy={operation.busy}
      onCancel={() => setRemoving(false)} onConfirm={remove} />}
  </Panel>;
}

export default function ProjectsPanel({ onBusy, create = false }) {
  const { href, t } = useI18n();
  const router = useRouter();
  const projects = useCollection(routes.projects);
  const operation = useOperation(onBusy);
  const [search, setSearch] = useState("");
  const [status, setStatus] = useState("");
  const [layout, setLayout] = useState("list");
  const rows = projects.rows.filter(row => (!status || row.status === status) && [row.name, row.template_name, row.technology_name]
    .some(value => value?.toLocaleLowerCase().includes(search.trim().toLocaleLowerCase())));

  return <Panel title={t("manage.projects")} description={t("workspace.description")}
    icon={Folder} collection={projects} busy={operation.busy}
    actions={<Button size="sm" disabled={operation.busy} onClick={() => {
      operation.reset();
      router.push(href("/dashboard/projects/new"));
    }}>
        <Plus aria-hidden="true" />{t("workspace.create")}
      </Button>}>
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
              <Button variant="link" size="sm" className="h-auto whitespace-normal break-all p-0" asChild>
                <Link href={href(dashboardProjectPath(row.uuid))}><bdi>{row.name}</bdi></Link>
              </Button>
              <p dir="auto" className="text-sm text-muted-foreground">{row.template_name || row.technology_name}</p>
              <StatusBadge scope="project" status={row.status} />
            </li>)}
          </ul> : <Table><TableHeader><TableRow>
            <TableHead>{t("project.name")}</TableHead><TableHead>{t("workspace.source")}</TableHead><TableHead>{t("workspace.status")}</TableHead>
          </TableRow></TableHeader><TableBody>
            {rows.map(row => <TableRow key={row.id}>
              <TableCell className="whitespace-normal">
                <Button variant="link" size="sm" className="h-auto whitespace-normal p-0" asChild>
                  <Link href={href(dashboardProjectPath(row.uuid))}><bdi className="break-all">{row.name}</bdi></Link>
                </Button>
                <p className="mt-1 break-words text-xs text-muted-foreground" dir="auto">{row.template_name || row.technology_name}</p>
              </TableCell>
              <TableCell>{t(`workspace.${row.source_type}`)}</TableCell>
              <TableCell><StatusBadge scope="project" status={row.status} /></TableCell>
            </TableRow>)}
          </TableBody></Table>}
      </ListState>
    {create ? <ProjectWizard operation={operation} onClose={() => {
      operation.reset();
      router.replace(href(dashboardPath("projects")));
    }} onCreated={project => {
      router.replace(href(dashboardProjectPath(project.uuid, project.source_type === "git" ? "overview" : "deployments")));
    }} /> : <Feedback operation={operation} />}
  </Panel>;
}
