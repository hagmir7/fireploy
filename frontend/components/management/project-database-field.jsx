"use client";

import { useState } from "react";
import { Database } from "lucide-react";
import { useI18n } from "@/components/locale-provider";
import { Button } from "@/components/ui/button";
import { NativeSelect } from "@/components/ui/native-select";
import { hostingRequest } from "@/lib/hosting-api";
import { routes } from "@/lib/workspace-contract.mjs";
import { Feedback, Field, Input, Panel, useCollection, useOperation } from "./shared";

export default function ProjectDatabaseField({ value, onChange, required, error, operation, standalone = false }) {
  const { t } = useI18n();
  const databases = useCollection(routes.workspaceDatabases);
  const [kind, setKind] = useState("");
  const [draft, setDraft] = useState({});
  const [created, setCreated] = useState([]);
  const rows = [...databases.rows, ...created.filter(row => !databases.rows.some(item => item.id === row.id))];

  function changeKind(next) {
    setDraft({});
    setKind(next);
    operation.reset();
  }

  function saveDatabase() {
    operation.run(async () => {
      const { body } = await hostingRequest(routes.workspaceDatabases, { method: "POST", data: { ...draft, kind } });
      setCreated(rows => [...rows, body]);
      setDraft({});
      setKind("");
      onChange?.(String(body.id));
      databases.refresh();
    });
  }

  return <div className="space-y-3">
    {standalone ? <ul className="divide-y rounded-lg border">
      {rows.map(row => <li key={row.id} className="space-y-1 p-3">
        <p className="font-medium"><bdi>{row.label}</bdi></p>
        <p className="break-all text-sm text-muted-foreground" dir="ltr">{row.name} · {row.host}:{row.port}</p>
      </li>)}
      {!rows.length && !databases.error && <li className="p-3 text-sm text-muted-foreground">
        {t(databases.loading ? "manage.loading" : "database.empty")}
      </li>}
    </ul> : <Field label={t("database.select")} error={error}>
      <NativeSelect value={value} onChange={event => onChange(event.target.value)}>
        <option value="">{t(required ? "database.choose" : "database.none")}</option>
        {rows.map(row => <option key={row.id} value={row.id}>{row.label}</option>)}
      </NativeSelect>
    </Field>}
    {databases.error && <div className="flex flex-wrap items-center gap-2">
      <p role="alert" className="text-sm text-destructive">{databases.error}</p>
      <Button type="button" size="sm" variant="outline" onClick={databases.refresh}>{t("common.retry")}</Button>
    </div>}
    <div className="flex flex-wrap gap-2">
      <Button type="button" size="sm" variant="outline" disabled={operation.busy} onClick={() => changeKind("managed")}>
        {t("database.create")}
      </Button>
      <Button type="button" size="sm" variant="outline" disabled={operation.busy} onClick={() => changeKind("external")}>
        {t("database.connect")}
      </Button>
    </div>
    {kind && <div className="space-y-3 rounded-lg border p-3">
      <div className="grid gap-3 sm:grid-cols-2">
        <Input label={t("database.label")} value={draft.label || ""} maxLength={100} error={operation.fields.label}
          onChange={event => setDraft(current => ({ ...current, label: event.target.value }))} />
        {kind === "external" && [
          ["host", "text", 253], ["port", "text", 5], ["name", "text", 64],
          ["username", "text", 128], ["password", "password", 255],
        ].map(([field, type, maxLength]) => <Input key={field} label={t(`database.${field}`)}
          type={type} dir="ltr" value={draft[field] ?? (field === "port" ? "3306" : "")}
          error={operation.fields[field]} maxLength={maxLength}
          onChange={event => setDraft(current => ({ ...current, [field]: event.target.value }))} />)}
      </div>
      <div className="flex gap-2">
        <Button type="button" size="sm" disabled={operation.busy || !draft.label?.trim()} onClick={saveDatabase}>{t("manage.save")}</Button>
        <Button type="button" size="sm" variant="outline" disabled={operation.busy} onClick={() => changeKind("")}>{t("manage.cancel")}</Button>
      </div>
    </div>}
  </div>;
}

export function UserDatabasesPanel({ onBusy }) {
  const { t } = useI18n();
  const operation = useOperation(onBusy);
  return <Panel title={t("manage.myDatabases")} icon={Database} busy={operation.busy}>
    <ProjectDatabaseField standalone operation={operation} />
    <Feedback operation={operation} />
  </Panel>;
}
