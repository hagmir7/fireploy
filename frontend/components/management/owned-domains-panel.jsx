"use client";

import { useEffect, useRef, useState } from "react";
import { Globe2, Layers3, Plus } from "lucide-react";
import { useI18n } from "@/components/locale-provider";
import { Button } from "@/components/ui/button";
import { NativeSelect } from "@/components/ui/native-select";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { hostingError, hostingRequest } from "@/lib/hosting-api";
import { itemRoute, queryRoute, routes, validRedirect } from "@/lib/workspace-contract.mjs";
import { usePolling } from "@/lib/workspace-polling";
import {
  Confirm, EditorDialog, Feedback, Field, Input, ListState, Panel, ResourceSearch, useCollection, useOperation,
} from "./shared";
import { CopyButton, StatusBadge, WorkspaceTabs } from "./workspace-controls";
import DomainZone from "./domain-zone";

const DOMAIN_LABEL = /^[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?$/i;

export function DomainAttachments({ project, onBusy }) {
  const { t } = useI18n();
  const domains = useCollection(routes.domains);
  const operation = useOperation(onBusy);
  const [selected, setSelected] = useState("");
  function attach(domain, project) {
    operation.run(async notice => {
      await hostingRequest(itemRoute(routes.domains, domain), { method: "PATCH", data: { project } });
      setSelected("");
      domains.refresh();
      notice(t("manage.saved"));
    });
  }
  return <div className="space-y-3">
    <ListState collection={domains}>
      <ul className="divide-y">
        {domains.rows.filter(row => String(row.project) === String(project)).map(row => <li key={row.id}
          className="flex flex-wrap items-center justify-between gap-2 py-2">
          <bdi>{row.name}</bdi><Button variant="outline" size="sm" disabled={operation.busy}
            onClick={() => attach(row.id, null)}>{t("contract.detach")}</Button>
        </li>)}
      </ul>
      <form className="flex flex-wrap items-end gap-2" onSubmit={event => { event.preventDefault(); if (selected) attach(selected, project); }}>
        <Field label={t("contract.attach")}>
          <NativeSelect required value={selected} onChange={event => setSelected(event.target.value)}>
            <option value="">{t("catalog.choose")}</option>
            {domains.rows.filter(row => row.status === "active" && row.project === null)
              .map(row => <option value={row.id} key={row.id}>{row.name}</option>)}
          </NativeSelect>
        </Field>
        <Button size="sm" type="submit" disabled={operation.busy || !selected}>{t("contract.attach")}</Button>
      </form>
    </ListState>
    <Feedback operation={operation} />
  </div>;
}

function DomainSettings({ domain, onBusy }) {
  const { t } = useI18n();
  const path = `${itemRoute(routes.domains, domain.id)}config/`;
  const [state, setState] = useState({ loading: true, error: "", data: null });
  const [revision, setRevision] = useState(0);
  const [invalid, setInvalid] = useState(false);
  const operation = useOperation(onBusy);

  useEffect(() => {
    const controller = new AbortController();
    hostingRequest(path, { signal: controller.signal }).then(
      ({ body }) => { if (!controller.signal.aborted) setState({ loading: false, error: "", data: body }); },
      error => { if (!controller.signal.aborted) setState({ loading: false, error: hostingError(error, t), data: null }); },
    );
    return () => controller.abort();
  }, [path, revision, t]);

  function save(event) {
    event.preventDefault();
    const fields = new FormData(event.currentTarget);
    const data = {
      force_https: fields.has("force_https"), www_redirect: fields.get("www_redirect"),
      redirect_url: fields.get("redirect_url"), php_version: fields.get("php_version"),
    };
    setInvalid(!validRedirect(data.redirect_url));
    if (!validRedirect(data.redirect_url)) return;
    operation.run(async notice => {
      await hostingRequest(path, { method: "PATCH", data });
      notice(t("manage.saved"));
    });
  }

  return <ListState collection={{ ...state, rows: state.data ? [state.data] : [],
    refresh: () => { setState({ loading: true, error: "", data: null }); setRevision(old => old + 1); } }}>
    {state.data && <form onSubmit={save} className="max-w-xl">
      <fieldset disabled={operation.busy} className="min-w-0 space-y-4">
        <p className="text-sm text-muted-foreground">{t("contract.nextDeploy")}</p>
        <label className="flex items-center gap-2 text-sm"><input type="checkbox" name="force_https" defaultChecked={state.data.force_https} />{t("contract.forceHttps")}</label>
        <Field label={t("contract.www")} error={operation.fields.www_redirect}>
          <NativeSelect name="www_redirect" defaultValue={state.data.www_redirect}>
            {["keep", "to_www", "to_root"].map(value => <option key={value} value={value}>{t(`contract.www.${value}`)}</option>)}
          </NativeSelect>
        </Field>
        <Input label={t("contract.redirect")} error={invalid ? t("contract.redirectError") : operation.fields.redirect_url}
          name="redirect_url" dir="ltr" defaultValue={state.data.redirect_url} maxLength={500} />
        <Input label={t("contract.php")} error={operation.fields.php_version} name="php_version" dir="ltr"
          defaultValue={state.data.php_version} maxLength={10} />
        <Feedback operation={operation} />
        <Button type="submit" size="sm">{t("manage.save")}</Button>
      </fieldset>
    </form>}
  </ListState>;
}

function DomainDetail({ domain, update, onBusy }) {
  const { t } = useI18n();
  const [tab, setTab] = useState("overview");
  const [countdown, setCountdown] = useState(15);
  const [checking, setChecking] = useState(false);
  const [feedback, setFeedback] = useState({ text: "", error: false });
  const requestPending = useRef(false);
  const projects = useCollection(routes.projects);
  const operation = useOperation(onBusy);
  const path = itemRoute(routes.domains, domain.id);
  const polling = tab === "overview" && ["pending", "provisioning"].includes(domain.status);

  async function verify(signal) {
    if (requestPending.current) return;
    requestPending.current = true;
    setChecking(true);
    try {
      const { body, status } = await hostingRequest(`${path}verify/`, { method: "POST", signal });
      if (signal?.aborted) return false;
      update(body);
      setFeedback({ text: t(status === 202 ? "contract.provisioning" : "contract.domainActive"), error: false });
    } catch (error) {
      if (signal?.aborted) return false;
      const notDetected = error.status === 400 && /\bTXT\b/i.test(error.detail) && domain.verification_record;
      setFeedback({ text: notDetected ? t("contract.txtMissing") : hostingError(error, t), error: !notDetected });
    } finally {
      requestPending.current = false;
      setChecking(false);
      setCountdown(15);
    }
  }

  usePolling(polling, async signal => {
    if (checking) return;
    if (countdown <= 1) return verify(signal);
    setCountdown(value => value - 1);
  }, () => 1000);

  function attach(event) {
    event.preventDefault();
    const value = new FormData(event.currentTarget).get("project");
    operation.run(async notice => {
      const { body } = await hostingRequest(path, { method: "PATCH", data: { project: value ? Number(value) : null } });
      update(body);
      notice(t("manage.saved"));
    });
  }

  return <div className="min-w-0">
    <WorkspaceTabs value={tab} setValue={setTab} disabled={operation.busy}
      values={domain.kind === "addon" ? ["overview", "dns", "settings"] : ["overview", "settings"]} />
    {tab === "dns" ? <DomainZone domain={domain} onBusy={onBusy} /> : tab === "settings" ?
      <DomainSettings domain={domain} onBusy={onBusy} /> : <div className="space-y-4">
        <div className="flex flex-wrap items-center gap-3"><StatusBadge scope="domain" status={domain.status} />
          {domain.docroot && <code dir="ltr" className="break-all text-xs">{domain.docroot}</code>}
        </div>
        {(domain.verification_record && domain.status !== "active") && <div className="space-y-3 rounded-md border p-4">
          <h3 className="font-semibold">{t("contract.txtTitle")}</h3>
          <ol className="list-inside list-decimal space-y-1 text-sm text-muted-foreground">
            <li>{t("contract.txtStep1")}</li><li>{t("contract.txtStep2")}</li><li>{t("contract.txtStep3")}</li>
          </ol>
          {["name", "value"].map(field => <div key={field} className="flex flex-wrap items-center gap-2">
            <span className="text-sm">{t(field === "name" ? "catalog.name" : "contract.value")}</span>
            <code dir="ltr" className="max-w-full break-all rounded bg-muted px-2 py-1 text-xs">{domain.verification_record[field]}</code>
            <CopyButton text={domain.verification_record[field]} label={t(field === "name" ? "contract.copyName" : "contract.copyValue")} />
          </div>)}
        </div>}
        {domain.status !== "active" && <div className="flex flex-wrap items-center gap-3">
          <Button size="sm" disabled={checking} onClick={() => verify()}>{t(checking ? "manage.working" : "contract.verify")}</Button>
          {polling && <span className="text-sm text-muted-foreground">{t("contract.countdown", { count: countdown })}</span>}
        </div>}
        {feedback.text && <p role={feedback.error ? "alert" : "status"} className={`text-sm ${feedback.error ? "text-destructive" : "text-muted-foreground"}`}>{feedback.text}</p>}
        <form key={domain.project ?? "unattached"} onSubmit={attach} className="flex flex-wrap items-end gap-2">
          <Field label={t("contract.attach")} error={operation.fields.project}>
            <NativeSelect name="project" defaultValue={domain.project ?? ""} disabled={projects.loading || !!projects.error || operation.busy}>
              <option value="">{t("contract.noProject")}</option>
              {projects.rows.map(row => <option key={row.id} value={row.id}>{row.name}</option>)}
            </NativeSelect>
          </Field>
          <Button size="sm" variant="outline" type="submit" disabled={operation.busy || projects.loading || !!projects.error}>{t("manage.save")}</Button>
        </form>
        <Feedback operation={operation} />
      </div>}
  </div>;
}

export default function OwnedDomainsPanel({ onBusy }) {
  const { t } = useI18n();
  const [kind, setKind] = useState("");
  const [status, setStatus] = useState("");
  const [search, setSearch] = useState("");
  const [create, setCreate] = useState(null);
  const [parent, setParent] = useState("");
  const [selected, setSelected] = useState(null);
  const [deleting, setDeleting] = useState(null);
  const [localError, setLocalError] = useState("");
  const collection = useCollection(queryRoute(routes.domains, { kind, status }));
  const parentDomains = useCollection(create === "subdomain" ? queryRoute(routes.domains, { kind: "addon", status: "active" }) : null);
  const projects = useCollection(routes.projects);
  const operation = useOperation(onBusy);
  const activeParents = parentDomains.rows.filter(row => row.kind === "addon" && row.status === "active");
  const list = collection.rows.filter(row => (!kind || row.kind === kind) && (!status || row.status === status) &&
    row.name.toLowerCase().includes(search.trim().toLowerCase()));

  function save(event) {
    event.preventDefault();
    const fields = new FormData(event.currentTarget);
    let name = fields.get("name").trim().toLowerCase().replace(/\.$/, "");
    const data = { name };
    if (create === "subdomain") {
      const match = activeParents.find(row => String(row.id) === parent);
      if (!match || !DOMAIN_LABEL.test(name)) {
        setLocalError(t("contract.labelError"));
        return;
      }
      data.name = `${name}.${match.name}`;
      data.parent = match.id;
    } else if (name.length > 253 || !name.includes(".") || !name.split(".").every(label => DOMAIN_LABEL.test(label))) {
      setLocalError(t("contract.domainError"));
      return;
    }
    const project = fields.get("project");
    if (project) data.project = Number(project);
    setLocalError("");
    operation.run(async notice => {
      const { body, status } = await hostingRequest(routes.domains, { method: "POST", data });
      setCreate(null);
      setSelected(body);
      collection.refresh();
      notice(t(status === 202 ? "contract.provisioning" : "manage.saved"));
    });
  }

  function remove() {
    const row = deleting;
    setDeleting(null);
    operation.run(async notice => {
      await hostingRequest(itemRoute(routes.domains, row.id), { method: "DELETE" });
      setSelected(null);
      collection.refresh();
      notice(t("manage.deleted"));
    });
  }

  function open(row) {
    operation.run(async () => {
      const { body } = await hostingRequest(itemRoute(routes.domains, row.id));
      setSelected(body);
    });
  }

  return <Panel title={selected?.name || t("contract.tab.domains")} description={t("contract.domainsDescription")}
    icon={Globe2} collection={selected ? undefined : collection} busy={operation.busy}
    actions={selected ? <Button size="sm" variant="outline" onClick={() => { setSelected(null); collection.refresh(); }}>{t("contract.back")}</Button> :
      <><Button size="sm" disabled={operation.busy} onClick={() => { operation.reset(); setLocalError(""); setCreate("addon"); }}><Plus />{t("contract.addDomain")}</Button>
        <Button size="sm" variant="outline" disabled={operation.busy} onClick={() => { operation.reset(); setLocalError(""); setParent(""); setCreate("subdomain"); }}>{t("contract.addSubdomain")}</Button></>}>
    {selected ? <>
      <DomainDetail key={selected.id} domain={selected} update={setSelected} onBusy={onBusy} />
      <div className="mt-5 border-t pt-3"><Button size="sm" variant="destructive" disabled={operation.busy}
        onClick={() => setDeleting(selected)}>{t("manage.delete")}</Button></div>
    </> : <>
      <div className="mb-4 flex flex-wrap gap-2">
        <ResourceSearch value={search} onChange={setSearch} />
        <div className="w-36"><NativeSelect aria-label={t("contract.domainKind")} value={kind} onChange={event => setKind(event.target.value)}>
          <option value="">{t("contract.all")}</option>
          {["addon", "subdomain"].map(key => <option key={key} value={key}>{t(`contract.domain.${key}`)}</option>)}
        </NativeSelect></div>
        <div className="w-36"><NativeSelect aria-label={t("workspace.status")} value={status} onChange={event => setStatus(event.target.value)}>
          <option value="">{t("contract.all")}</option>
          {["pending", "provisioning", "active", "failed"].map(key => <option key={key} value={key}>{t(`contract.domain.${key}`)}</option>)}
        </NativeSelect></div>
      </div>
      <ListState collection={collection}>
        <Table><TableHeader><TableRow>
          <TableHead>{t("catalog.name")}</TableHead><TableHead>{t("contract.parent")}</TableHead>
          <TableHead>{t("project.name")}</TableHead><TableHead>{t("workspace.status")}</TableHead>
        </TableRow></TableHeader><TableBody>
          {list.map(row => <TableRow key={row.id}>
            <TableCell><Button variant="link" size="sm" disabled={operation.busy} onClick={() => open(row)}>
              {row.kind === "addon" ? <Globe2 /> : <Layers3 />}<bdi>{row.name}</bdi>
            </Button></TableCell>
            <TableCell dir="auto">{row.parent_name || "—"}</TableCell>
            <TableCell dir="auto">{projects.rows.find(project => project.id === row.project)?.name || "—"}</TableCell>
            <TableCell><StatusBadge scope="domain" status={row.status} /></TableCell>
          </TableRow>)}
          {!list.length && <TableRow><TableCell colSpan={4}>{t("manage.noMatches")}</TableCell></TableRow>}
        </TableBody></Table>
      </ListState>
    </>}
    {!create && <Feedback operation={operation} />}
    {create && <EditorDialog title={t(create === "addon" ? "contract.addDomain" : "contract.addSubdomain")}
      description={t("contract.domainsDescription")} busy={operation.busy} onClose={() => setCreate(null)}>
      <form onSubmit={save}><fieldset disabled={operation.busy} className="space-y-4">
        {create === "subdomain" && <Field label={t("contract.parent")} error={operation.fields.parent}>
          <NativeSelect value={parent} required onChange={event => setParent(event.target.value)}>
            <option value="">{t("catalog.choose")}</option>
            {activeParents.map(row => <option value={row.id} key={row.id}>{row.name}</option>)}
          </NativeSelect>
        </Field>}
        {parentDomains.error && create === "subdomain" && <p role="alert">{parentDomains.error}</p>}
        <Input label={t(create === "addon" ? "manage.domain" : "manage.label")} name="name" required maxLength={253}
          error={localError || operation.fields.name} dir="ltr" />
        <Field label={t("contract.attach")} error={operation.fields.project}><NativeSelect name="project">
          <option value="">{t("contract.noProject")}</option>
          {projects.rows.map(row => <option key={row.id} value={row.id}>{row.name}</option>)}
        </NativeSelect></Field>
        <Feedback operation={operation} />
        <Button size="sm" type="submit" disabled={create === "subdomain" && !activeParents.length}>{t("manage.create")}</Button>
      </fieldset></form>
    </EditorDialog>}
    {deleting && <Confirm target={deleting.name} descriptionKey="contract.filesRemain" busy={operation.busy}
      onCancel={() => setDeleting(null)} onConfirm={remove} />}
  </Panel>;
}
