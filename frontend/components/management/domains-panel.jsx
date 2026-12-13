"use client";

import { useState } from "react";
import { Globe2, Plus, Pencil, Trash2 } from "lucide-react";
import { useI18n } from "@/components/locale-provider";
import { hostingRequest } from "@/lib/hosting-api";
import { routes } from "@/lib/workspace-contract.mjs";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import { Table, TableHeader, TableHead, TableBody, TableRow, TableCell } from "@/components/ui/table";
import { Input, Panel, ListState, Feedback, Confirm, EditorDialog, ResourceSearch, useCollection, useOperation } from "./shared";

export default function DomainsPanel({ subdomains = false, onBusy }) {
  const { t } = useI18n();
  const resource = subdomains ? "subdomains" : "domains";
  const base = subdomains ? "subdomains" : routes.cpanelDomains;
  const listPath = subdomains ? `${base}/` : base;
  const collection = useCollection(listPath);
  const operation = useOperation(onBusy);
  const [editor, setEditor] = useState(null);
  const [deleting, setDeleting] = useState(null);
  const [search, setSearch] = useState("");
  const nameOf = row => subdomains ? row.fqdn : row.domain;
  const rows = collection.rows.filter(row => `${nameOf(row)} ${row.docroot}`.toLowerCase().includes(search.toLowerCase()));
  const refresh = () => { setEditor(null); collection.refresh(); };

  function save(event) {
    event.preventDefault();
    const fields = Object.fromEntries(new FormData(event.currentTarget));
    for (const key of Object.keys(fields)) if (!fields[key].trim()) delete fields[key];
    operation.run(async notice => {
      const path = editor.row ? `${base}/${encodeURIComponent(nameOf(editor.row))}/docroot${subdomains ? "/" : ""}` : listPath;
      const { status } = await hostingRequest(path, { method: editor.row ? "PATCH" : "POST", data: fields });
      notice(t(status === 202 ? "manage.submitted" : "manage.saved"));
      setEditor(null); collection.refresh();
    });
  }

  function remove() {
    const row = deleting; setDeleting(null);
    operation.run(async notice => {
      await hostingRequest(`${base}/${encodeURIComponent(row.domain)}`, { method: "DELETE" });
      notice(t("manage.deleted")); refresh();
    });
  }

  return <Panel title={t(`manage.${resource}`)} description={t(`manage.${resource}Description`)} icon={Globe2} collection={{ ...collection, refresh }} busy={operation.busy}
    actions={<Button size="sm" disabled={operation.busy} onClick={() => { operation.reset(); setEditor({ row: null }); }}><Plus aria-hidden="true" />{t(`manage.create.${resource}`)}</Button>}>
    <div className="mb-5"><ResourceSearch value={search} onChange={setSearch} /></div>
    <ListState collection={collection} busy={operation.busy}>
      <Table><TableHeader><TableRow><TableHead>{t("manage.domain")}</TableHead><TableHead className="hidden md:table-cell">{t("manage.docroot")}</TableHead><TableHead className="text-end">{t("manage.actions")}</TableHead></TableRow></TableHeader><TableBody>
        {rows.map(row => <TableRow key={nameOf(row)}><TableCell><div className="flex items-center gap-3"><span className="hidden size-9 shrink-0 items-center justify-center rounded-lg border bg-muted/40 sm:flex"><Globe2 className="size-4 text-muted-foreground" /></span><div className="min-w-0"><p className="break-all text-[15px] font-medium" dir="ltr">{nameOf(row)}</p><p className="mt-1 break-all text-xs text-muted-foreground md:hidden" dir="ltr">{row.docroot}</p>{subdomains && <Badge variant="secondary" className="mt-1 text-[10px]">{row.rootdomain}</Badge>}</div></div></TableCell><TableCell className="hidden max-w-72 break-all font-mono text-[13px] text-muted-foreground md:table-cell" dir="ltr">{row.docroot}</TableCell><TableCell className="text-end"><div className="flex flex-wrap justify-end gap-1"><Button size="sm" variant="ghost" disabled={operation.busy} onClick={() => { operation.reset(); setEditor({ row }); }}><Pencil aria-hidden="true" /><span className="hidden sm:inline">{t("manage.editRoot")}</span><span className="sr-only sm:hidden">{t("manage.editRoot")}</span></Button>{!subdomains && <Button size="sm" variant="ghost" className="text-destructive hover:text-destructive" disabled={operation.busy} onClick={() => setDeleting(row)}><Trash2 aria-hidden="true" /><span className="sr-only">{t("manage.delete")}</span></Button>}</div></TableCell></TableRow>)}
        {!rows.length && <TableRow><TableCell colSpan={3} className="h-28 text-center text-muted-foreground">{t("manage.noMatches")}</TableCell></TableRow>}
      </TableBody></Table>
    </ListState>
    {!editor && <Feedback operation={operation} />}
    {editor && <EditorDialog title={t(editor.row ? "manage.editRoot" : `manage.create.${resource}`)} description={editor.row ? nameOf(editor.row) : t(`manage.${resource}Description`)} busy={operation.busy} onClose={() => setEditor(null)}>
      <form onSubmit={save}><fieldset disabled={operation.busy} className="space-y-4">
        {!editor.row && (subdomains ? <><Input label={t("manage.label")} name="label" required dir="ltr" maxLength={63} placeholder="blog" /><Input label={t("manage.rootdomain")} name="rootdomain" dir="ltr" placeholder="example.com" hint={t("manage.rootHint")} /></> : <Input label={t("manage.domain")} name="domain" required dir="ltr" placeholder="example.com" />)}
        <Input label={t("manage.docroot")} name="docroot" required={!!editor.row} defaultValue={editor.row?.docroot || ""} dir="ltr" placeholder="public_html/site" hint={t("manage.docrootHint")} />
        <Feedback operation={operation} />
        <div className="flex justify-end gap-2 border-t pt-4"><Button type="button" size="sm" variant="outline" onClick={() => setEditor(null)}>{t("manage.cancel")}</Button><Button type="submit" size="sm">{t(operation.busy ? "manage.working" : editor.row ? "manage.save" : "manage.create")}</Button></div>
      </fieldset></form>
    </EditorDialog>}
    {deleting && <Confirm target={deleting.domain} busy={operation.busy} onCancel={() => setDeleting(null)} onConfirm={remove} />}
  </Panel>;
}
