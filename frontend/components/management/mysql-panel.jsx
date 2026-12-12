"use client";

import { useState } from "react";
import { Database, Plus, Eye, EyeOff, ShieldCheck } from "lucide-react";
import { useI18n } from "@/components/locale-provider";
import { hostingRequest } from "@/lib/hosting-api";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import { Alert, AlertDescription } from "@/components/ui/alert";
import { Table, TableHeader, TableHead, TableBody, TableRow, TableCell } from "@/components/ui/table";
import { Input, Panel, ListState, Feedback, EditorDialog, ResourceSearch, useCollection, useOperation } from "./shared";

export default function MySQLPanel({ onBusy }) {
  const { t, locale } = useI18n();
  const collection = useCollection("mysql/databases/");
  const operation = useOperation(onBusy);
  const [open, setOpen] = useState(false);
  const [credentials, setCredentials] = useState(null);
  const [visible, setVisible] = useState(false);
  const [search, setSearch] = useState("");
  const rows = collection.rows.filter(db => db.name.toLowerCase().includes(search.toLowerCase()));
  function create(event) {
    event.preventDefault();
    const data = Object.fromEntries(new FormData(event.currentTarget));
    for (const key of ["user", "password"]) if (!data[key]) delete data[key];
    operation.run(async notice => {
      setCredentials(null); setVisible(false);
      const { body } = await hostingRequest("mysql/databases/", { method: "POST", data });
      setOpen(false); setCredentials(body); collection.refresh(); notice(t("manage.saved"));
    });
  }
  function dismiss() { setCredentials(null); setVisible(false); }

  return <Panel title={t("manage.mysql")} description={t("manage.mysqlDescription")} icon={Database} collection={collection} busy={operation.busy}
    actions={<Button size="sm" disabled={operation.busy} onClick={() => { operation.reset(); setOpen(true); }}><Plus />{t("manage.create.mysql")}</Button>}>
    <div className="mb-5"><ResourceSearch value={search} onChange={setSearch} /></div>
    <ListState collection={collection} busy={operation.busy}><Table><TableHeader><TableRow><TableHead>{t("manage.databaseName")}</TableHead><TableHead className="hidden sm:table-cell">{t("manage.users")}</TableHead><TableHead className="text-end">{t("manage.size")}</TableHead></TableRow></TableHeader><TableBody>{rows.map(db => <TableRow key={db.name}><TableCell><div className="flex items-center gap-3"><span className="hidden size-9 shrink-0 items-center justify-center rounded-lg border bg-muted/40 sm:flex"><Database className="size-4 text-muted-foreground" /></span><div><p className="break-all text-[15px] font-medium" dir="ltr">{db.name}</p><p className="mt-1 text-xs text-muted-foreground sm:hidden" dir="ltr">{db.users.join(", ")}</p></div></div></TableCell><TableCell className="hidden sm:table-cell"><div className="flex flex-wrap gap-1">{db.users.map(user => <Badge key={user} variant="secondary" className="font-mono font-normal" dir="ltr">{user}</Badge>)}</div></TableCell><TableCell className="text-end font-mono text-xs text-muted-foreground"><bdi>{new Intl.NumberFormat(locale, { maximumFractionDigits: 2 }).format(db.size_bytes / 1048576)} MB</bdi></TableCell></TableRow>)}{!rows.length && <TableRow><TableCell colSpan={3} className="h-28 text-center text-muted-foreground">{t("manage.noMatches")}</TableCell></TableRow>}</TableBody></Table></ListState>
    {!open && <Feedback operation={operation} />}
    {open && <EditorDialog title={t("manage.create.mysql")} description={t("manage.mysqlDescription")} busy={operation.busy} onClose={() => setOpen(false)}><form onSubmit={create}><fieldset disabled={operation.busy} className="space-y-4"><Input label={t("manage.databaseName")} name="name" required dir="ltr" pattern="[A-Za-z0-9_]+" autoComplete="off" /><Input label={t("manage.databaseUser")} name="user" dir="ltr" pattern="[A-Za-z0-9_]+" autoComplete="off" hint={t("manage.userHint")} /><Input label={t("manage.password")} name="password" type="password" autoComplete="new-password" dir="ltr" hint={t("manage.passwordHint")} /><Feedback operation={operation} /><div className="flex justify-end gap-2 border-t pt-4"><Button type="button" variant="outline" size="sm" onClick={() => setOpen(false)}>{t("manage.cancel")}</Button><Button size="sm" type="submit">{t(operation.busy ? "manage.working" : "manage.create")}</Button></div></fieldset></form></EditorDialog>}
    {credentials && <EditorDialog title={t("manage.credentials")} description={t("manage.credentialsHint")} onClose={dismiss}><Alert className="border-teal-200 bg-teal-50"><ShieldCheck className="text-teal-700" /><AlertDescription>{t("manage.credentialsHint")}</AlertDescription></Alert><dl className="divide-y rounded-lg border px-4">{[["manage.databaseName", credentials.database], ["manage.databaseUser", credentials.user], ["manage.host", credentials.host], ["manage.port", credentials.port]].map(([label, value]) => <div key={label} className="flex flex-wrap justify-between gap-2 py-3 text-sm"><dt className="text-muted-foreground">{t(label)}</dt><dd className="break-all font-mono" dir="ltr">{value}</dd></div>)}</dl><Input label={t("manage.password")} value={credentials.password} readOnly type={visible ? "text" : "password"} dir="ltr" autoComplete="off" /><div className="flex justify-between gap-2"><Button size="sm" variant="outline" onClick={() => setVisible(!visible)}>{visible ? <EyeOff /> : <Eye />}{t(visible ? "manage.hidePassword" : "manage.showPassword")}</Button><Button size="sm" onClick={dismiss}>{t("manage.dismiss")}</Button></div></EditorDialog>}
  </Panel>;
}
