"use client";

import { useState } from "react";
import { Network, Plus, Pencil, Trash2, Download, RefreshCw, LockKeyhole } from "lucide-react";
import { useI18n } from "@/components/locale-provider";
import { hostingRequest } from "@/lib/hosting-api";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import { Textarea } from "@/components/ui/textarea";
import { NativeSelect, NativeSelectOption } from "@/components/ui/native-select";
import { Alert, AlertDescription } from "@/components/ui/alert";
import { Table, TableHeader, TableHead, TableBody, TableRow, TableCell } from "@/components/ui/table";
import { Field, Input, Panel, ListState, Feedback, Confirm, EditorDialog, ResourceSearch, useCollection, useOperation } from "./shared";

const types = ["A", "AAAA", "CNAME", "MX", "TXT", "SRV", "CAA", "NS"];
const snapshot = record => Object.fromEntries(["zone", "line_index", "name", "type", "ttl", "data"].map(key => [key, record[key]]));

function Records({ zone, onBusy }) {
  const { t } = useI18n();
  const path = `zones/${encodeURIComponent(zone)}/`;
  const collection = useCollection(`${path}records/`);
  const operation = useOperation(onBusy);
  const [editor, setEditor] = useState(null);
  const [deleting, setDeleting] = useState(null);
  const [filter, setFilter] = useState("");
  const [search, setSearch] = useState("");
  const [type, setType] = useState("A");
  const rows = collection.rows.filter(r => (!filter || r.type === filter) && `${r.name} ${r.value}`.toLowerCase().includes(search.toLowerCase()));
  const refresh = () => { setEditor(null); collection.refresh(); };
  function openEditor(record = null) { operation.reset(); setType(record?.type || "A"); setEditor({ record }); }

  function save(event) {
    event.preventDefault();
    const values = Object.fromEntries(new FormData(event.currentTarget));
    const data = { name: values.name, ttl: Number(values.ttl), data: values.data };
    if (editor.record) data.record = snapshot(editor.record);
    else data.type = type;
    operation.run(async notice => {
      await hostingRequest(editor.record ? `${path}records/${editor.record.line_index}/` : `${path}records/`, { method: editor.record ? "PATCH" : "POST", data });
      notice(t("manage.saved")); setEditor(null); collection.refresh();
    });
  }
  function remove() {
    const record = deleting; setDeleting(null);
    operation.run(async notice => {
      await hostingRequest(`${path}records/${record.line_index}/`, { method: "DELETE", data: { record: snapshot(record) } });
      notice(t("manage.deleted")); refresh();
    });
  }
  function exportZone() {
    operation.run(async () => {
      const { body } = await hostingRequest(`${path}export/`, { text: true });
      const url = URL.createObjectURL(new Blob([body], { type: "text/plain" }));
      const link = document.createElement("a"); link.href = url; link.download = `${zone}.zone`; link.click();
      setTimeout(() => URL.revokeObjectURL(url), 1000);
    });
  }
  return <div className="mt-5 space-y-5 border-t pt-5"><div className="flex flex-wrap items-center gap-2"><ResourceSearch value={search} onChange={setSearch} records /><div className="w-36"><NativeSelect aria-label={t("manage.type")} value={filter} onChange={event => setFilter(event.target.value)}><NativeSelectOption value="">{t("manage.allTypes")}</NativeSelectOption>{[...types, "SOA"].map(type => <NativeSelectOption key={type}>{type}</NativeSelectOption>)}</NativeSelect></div><div className="ms-auto flex gap-2"><Button size="sm" variant="outline" disabled={operation.busy || collection.loading} onClick={refresh}><RefreshCw /><span className="sr-only">{t("manage.refresh")}</span></Button><Button size="sm" variant="outline" disabled={operation.busy || collection.loading || !!collection.error} onClick={exportZone}><Download /><span className="hidden sm:inline">{t("manage.export")}</span><span className="sr-only sm:hidden">{t("manage.export")}</span></Button><Button size="sm" disabled={operation.busy || collection.loading || !!collection.error} onClick={() => openEditor()}><Plus />{t("manage.createRecord")}</Button></div></div>
    <ListState collection={collection} busy={operation.busy}><Table><TableHeader><TableRow><TableHead>{t("manage.recordName")}</TableHead><TableHead>{t("manage.type")}</TableHead><TableHead className="hidden max-w-80 md:table-cell">{t("manage.value")}</TableHead><TableHead className="hidden sm:table-cell">TTL</TableHead><TableHead className="text-end">{t("manage.actions")}</TableHead></TableRow></TableHeader><TableBody>{rows.map(record => <TableRow key={record.line_index}><TableCell className="max-w-56"><p className="break-all text-[15px] font-medium" dir="ltr">{record.label}</p><p className="mt-1 line-clamp-2 break-all font-mono text-xs text-muted-foreground md:hidden" dir="ltr">{record.value}</p></TableCell><TableCell><Badge variant={record.type === "SOA" ? "outline" : "secondary"}>{record.type}</Badge></TableCell><TableCell className="hidden max-w-80 break-all font-mono text-[13px] text-muted-foreground md:table-cell" dir="ltr"><p className="line-clamp-2 leading-5">{record.value}</p></TableCell><TableCell className="hidden font-mono text-xs text-muted-foreground sm:table-cell">{record.ttl}</TableCell><TableCell><div className="flex justify-end gap-1">{types.includes(record.type) ? <><Button size="icon-sm" variant="ghost" disabled={operation.busy} onClick={() => openEditor(record)}><Pencil /><span className="sr-only">{t("manage.edit")}</span></Button>{!(record.type === "NS" && record.label === "@") && <Button size="icon-sm" variant="ghost" disabled={operation.busy} className="text-destructive hover:text-destructive" onClick={() => setDeleting(record)}><Trash2 /><span className="sr-only">{t("manage.delete")}</span></Button>}</> : <LockKeyhole className="mx-2 size-4 text-muted-foreground" aria-label={t("manage.protected")} />}</div></TableCell></TableRow>)}{!rows.length && <TableRow><TableCell colSpan={5} className="h-28 text-center text-muted-foreground">{t("manage.noMatches")}</TableCell></TableRow>}</TableBody></Table></ListState>
    <Alert className="border-dashed bg-muted/20"><Network /><AlertDescription className="text-xs leading-6">{t("manage.dnsHint")}</AlertDescription></Alert>
    {!editor && <Feedback operation={operation} />}
    {editor && (
      <EditorDialog
        title={t(editor.record ? "manage.editRecord" : "manage.createRecord")}
        description={zone}
        size="wide"
        icon={Network}
        busy={operation.busy}
        onClose={() => setEditor(null)}
      >
        <form onSubmit={save} className="min-w-0">
          <fieldset disabled={operation.busy} className="min-w-0 space-y-5">
            <div className="grid min-w-0 gap-4 sm:grid-cols-[minmax(0,1fr)_120px]">
              <Input label={t("manage.recordName")} name="name" defaultValue={editor.record?.label || "@"} required dir="ltr" spellCheck={false} autoCapitalize="none" autoComplete="off" />
              <Field label={t("manage.type")}>
                <NativeSelect value={type} disabled={!!editor.record} onChange={event => setType(event.target.value)}>
                  {types.map(type => <NativeSelectOption key={type}>{type}</NativeSelectOption>)}
                </NativeSelect>
              </Field>
            </div>
            <Field label={t("manage.value")} hint={t(type === "TXT" ? "manage.txtEditorHint" : `manage.dataHint.${type}`)}>
              <Textarea
                name="data"
                defaultValue={editor.record ? editor.record.data.join(editor.record.type === "TXT" ? "" : " ") : ""}
                required
                dir="ltr"
                rows={type === "TXT" ? 6 : 3}
                wrap="soft"
                spellCheck={false}
                autoCapitalize="none"
                autoCorrect="off"
                className={`field-sizing-fixed min-w-0 w-full max-w-full resize-y whitespace-pre-wrap break-all [overflow-wrap:anywhere] font-mono text-base leading-6 sm:text-sm ${type === "TXT" ? "min-h-40" : "min-h-24"} max-h-64`}
              />
            </Field>
            <div className="grid min-w-0 items-center gap-3 rounded-lg border bg-muted/20 p-3 sm:grid-cols-[140px_minmax(0,1fr)]">
              <Input label={t("manage.ttl")} name="ttl" type="number" inputMode="numeric" defaultValue={editor.record?.ttl || 300} required min={1} max={2147483647} dir="ltr" />
              <p className="text-[13px] leading-5 text-muted-foreground">{t("manage.ttlHint")}</p>
            </div>
            <Feedback operation={operation} />
            <div className="flex flex-wrap justify-end gap-2 border-t pt-4">
              <Button type="button" variant="outline" size="sm" onClick={() => setEditor(null)}>{t("manage.cancel")}</Button>
              <Button type="submit" size="sm">{t(operation.busy ? "manage.working" : editor.record ? "manage.save" : "manage.create")}</Button>
            </div>
          </fieldset>
        </form>
      </EditorDialog>
    )}
    {deleting && <Confirm target={`${deleting.label} (${deleting.type})`} busy={operation.busy} onCancel={() => setDeleting(null)} onConfirm={remove} />}
  </div>;
}

export default function ZonesPanel({ onBusy }) {
  const { t } = useI18n();
  const collection = useCollection("zones/");
  const [zone, setZone] = useState("");
  const [busy, setBusy] = useState(false);
  function working(value) { setBusy(value); onBusy(value); }
  return <Panel title={t("manage.zones")} description={t("manage.zonesDescription")} icon={Network} collection={collection} busy={busy}><ListState collection={collection} busy={busy}><div className="max-w-sm"><Field label={t("manage.zone")}><NativeSelect dir="ltr" value={zone} disabled={busy} onChange={event => setZone(event.target.value)}><NativeSelectOption value="">{t("manage.chooseZone")}</NativeSelectOption>{collection.rows.map(value => <NativeSelectOption key={value}>{value}</NativeSelectOption>)}</NativeSelect></Field></div>{zone && <Records key={zone} zone={zone} onBusy={working} />}</ListState></Panel>;
}
