"use client";

import { Fragment, useState } from "react";
import { Lock, Pencil, Plus, Trash2 } from "lucide-react";
import { useI18n } from "@/components/locale-provider";
import { Button } from "@/components/ui/button";
import { NativeSelect } from "@/components/ui/native-select";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { Textarea } from "@/components/ui/textarea";
import { hostingRequest } from "@/lib/hosting-api";
import { DNS_TYPES, itemRoute, queryRoute, relativeDnsName, routes, validateDns } from "@/lib/workspace-contract.mjs";
import { Confirm, EditorDialog, Feedback, Field, Input, ListState, ResourceSearch, useCollection, useOperation } from "./shared";
import { CopyButton } from "./workspace-controls";

const defaults = { type: "A", name: "@", value: "", ttl: 14400, priority: "" };

export default function DomainZone({ domain, onBusy }) {
  const { t } = useI18n();
  const path = `${itemRoute(routes.domains, domain.id)}zone/`;
  const collection = useCollection(domain.status === "active" ? path : null);
  const operation = useOperation(onBusy);
  const [search, setSearch] = useState("");
  const [filter, setFilter] = useState("");
  const [editor, setEditor] = useState(null);
  const [draft, setDraft] = useState(defaults);
  const [removing, setRemoving] = useState(null);
  const [invalid, setInvalid] = useState("");
  const [expanded, setExpanded] = useState(null);
  if (domain.status !== "active") return <p className="text-sm text-muted-foreground">{t("contract.activateFirst")}</p>;
  const rows = collection.rows.filter(row => (!filter || filter === row.type) &&
    [row.name, relativeDnsName(row.name, domain.name), row.value].some(value => value.toLowerCase().includes(search.trim().toLowerCase())));

  function edit(row) {
    operation.reset();
    setInvalid("");
    setEditor({ row });
    setDraft(row ? { ...row, name: relativeDnsName(row.name, domain.name), priority: row.priority ?? "" } : defaults);
  }

  async function mutate(notice, request) {
    try {
      await request();
      notice(t("manage.saved"));
    } catch (error) {
      if (error.status !== 404) throw error;
      notice(t("contract.zoneChanged"));
    }
    setEditor(null);
    collection.refresh();
  }

  function save(event) {
    event.preventDefault();
    const record = { ...draft, name: draft.name.trim(), value: draft.type === "TXT" ? draft.value : draft.value.trim() };
    const field = validateDns(record);
    setInvalid(field);
    if (field) return;
    const data = { type: record.type, name: record.name, value: record.value, ttl: Number(record.ttl) };
    if (record.type === "MX") data.priority = Number(record.priority);
    const original = editor.row;
    if (original) {
      data.expect_type = original.type;
      data.expect_name = original.name;
    }
    operation.run(notice => mutate(notice, () => hostingRequest(original ? itemRoute(path, original.line) : path, {
      method: original ? "PATCH" : "POST", data,
    })));
  }

  function remove() {
    const row = removing;
    setRemoving(null);
    operation.run(notice => mutate(notice, () => hostingRequest(queryRoute(itemRoute(path, row.line), {
      type: row.type, name: row.name,
    }), { method: "DELETE" })));
  }

  const error = field => invalid === field ? t(`contract.dnsError.${field}`) : operation.fields[field];
  const change = key => event => setDraft(old => ({ ...old, [key]: event.target.value }));
  const recordForm = <form onSubmit={save}><fieldset disabled={operation.busy} className="min-w-0 space-y-4">
        <div className="grid gap-3 sm:grid-cols-2">
          <Field label={t("manage.type")} error={error("type")}><NativeSelect value={draft.type} onChange={change("type")}>
            {DNS_TYPES.map(type => <option key={type}>{type}</option>)}
          </NativeSelect></Field>
          <Input label={t("catalog.name")} error={error("name")} hint={t("contract.dnsNameHint")} value={draft.name} onChange={change("name")} required dir="ltr" />
        </div>
        <Field label={t("contract.value")} hint={t(`contract.dnsHint.${draft.type}`)} error={error("value")}>
          <Textarea required className="field-sizing-fixed min-h-20 break-all font-mono" dir="ltr" value={draft.value} onChange={change("value")} />
        </Field>
        <div className="grid gap-3 sm:grid-cols-2">
          <Input label="TTL" error={error("ttl")} hint={t("contract.ttlHint")} type="number" min={300} max={86400}
            required value={draft.ttl} onChange={change("ttl")} />
          {draft.type === "MX" && <Input label={t("contract.priority")} error={error("priority")} type="number" min={0} max={65535}
            required value={draft.priority} onChange={change("priority")} />}
        </div>
        <Feedback operation={operation} />
        <div className="flex justify-end gap-2">
          <Button size="sm" variant="outline" type="button" onClick={() => setEditor(null)}>{t("manage.cancel")}</Button>
          <Button size="sm" type="submit">{t("manage.save")}</Button>
        </div>
      </fieldset></form>;

  return <div className="min-w-0 space-y-3">
    <div className="flex flex-wrap items-center gap-2">
      <ResourceSearch value={search} onChange={setSearch} records />
      <div className="w-32"><NativeSelect aria-label={t("manage.type")} value={filter} onChange={event => setFilter(event.target.value)}>
        <option value="">{t("contract.all")}</option>
        {Array.from(new Set([...DNS_TYPES, ...collection.rows.map(row => row.type)])).map(type => <option key={type}>{type}</option>)}
      </NativeSelect></div>
      <Button size="sm" variant="outline" disabled={operation.busy || collection.loading} onClick={collection.refresh}>{t("contract.refreshZone")}</Button>
      <Button size="sm" disabled={operation.busy} onClick={() => edit(null)}><Plus />{t("manage.createRecord")}</Button>
    </div>
    <ListState collection={collection}>
      <Table><TableHeader><TableRow>
        <TableHead>{t("manage.type")}</TableHead><TableHead>{t("catalog.name")}</TableHead>
        <TableHead>{t("contract.value")}</TableHead><TableHead>TTL</TableHead><TableHead className="text-end">{t("manage.actions")}</TableHead>
      </TableRow></TableHeader><TableBody>
        {rows.map(row => <Fragment key={row.line}><TableRow>
          <TableCell>{row.type}</TableCell>
          <TableCell><bdi>{relativeDnsName(row.name, domain.name)}</bdi></TableCell>
          <TableCell className="min-w-40 max-w-64 whitespace-normal">
            <p dir="ltr" className={`break-all font-mono text-xs ${expanded === row.line ? "" : "line-clamp-2"}`}>{row.value}</p>
            {row.type === "TXT" && <div className="mt-1 flex flex-wrap gap-1">
              <Button size="sm" variant="ghost" aria-expanded={expanded === row.line}
                onClick={() => setExpanded(expanded === row.line ? null : row.line)}>{t(expanded === row.line ? "contract.collapse" : "contract.expand")}</Button>
              <CopyButton text={row.value} />
            </div>}
          </TableCell>
          <TableCell>{row.ttl}</TableCell>
          <TableCell><div className="flex justify-end gap-1">
            {row.editable ? <>
              <Button size="icon-sm" variant="ghost" aria-label={t("manage.editRecord")} disabled={operation.busy} onClick={() => edit(row)}><Pencil /></Button>
              <Button size="icon-sm" variant="ghost" aria-label={t("manage.delete")} disabled={operation.busy} onClick={() => setRemoving(row)}><Trash2 /></Button>
            </> : <span title={t("contract.readOnly")}><Lock className="size-4" aria-label={t("contract.readOnly")} /></span>}
          </div></TableCell>
        </TableRow>
          {editor?.row?.line === row.line && <TableRow>
            <TableCell colSpan={5} className="whitespace-normal bg-muted/30 p-3">{recordForm}</TableCell>
          </TableRow>}
        </Fragment>)}
        {!rows.length && <TableRow><TableCell colSpan={5}>{t("manage.noMatches")}</TableCell></TableRow>}
      </TableBody></Table>
    </ListState>
    {!editor && <Feedback operation={operation} />}
    {editor && !editor.row && <EditorDialog title={t("manage.createRecord")}
      description={domain.name} size="drawer" busy={operation.busy} onClose={() => setEditor(null)}>
      {recordForm}

    </EditorDialog>}
    {removing && <Confirm target={removing.name} busy={operation.busy} onCancel={() => setRemoving(null)} onConfirm={remove} />}
  </div>;
}
