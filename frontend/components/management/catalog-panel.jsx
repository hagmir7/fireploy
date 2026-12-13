"use client";

import { useState } from "react";
import { Boxes, FolderTree, LayoutTemplate, Pencil, Plus, Trash2 } from "lucide-react";
import { useI18n } from "@/components/locale-provider";
import { Button } from "@/components/ui/button";
import { NativeSelect } from "@/components/ui/native-select";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { Textarea } from "@/components/ui/textarea";
import { hostingRequest } from "@/lib/hosting-api";
import { itemRoute, routes } from "@/lib/workspace-contract.mjs";
import { CatalogIcon } from "./workspace-controls";
import {
  Confirm, EditorDialog, Feedback, Field, Input, ListState, Panel, ResourceSearch,
  useCollection, useOperation,
} from "./shared";

const resources = {
  templates: { path: routes.templates, icon: LayoutTemplate },
  categories: { path: routes.categories, icon: FolderTree },
  technologies: { path: routes.technologies, icon: Boxes },
};

function TemplateFields({ row, categories, technologies, errors }) {
  const { t } = useI18n();
  return (
    <>
      <div className="grid min-w-0 gap-4 sm:grid-cols-2">
        {[
          ["category", categories.rows],
          ["technology", technologies.rows],
        ].map(([field, options]) => (
          <Field key={field} label={t(`catalog.${field}`)} error={errors[field]}>
            <NativeSelect name={field} required defaultValue={row?.[field] ?? ""}>
              <option value="" disabled>{t("catalog.choose")}</option>
              {options.map(option => <option key={option.id} value={option.id}>{option.name}</option>)}
            </NativeSelect>
          </Field>
        ))}
      </div>
      <Input label={t("manage.docroot")} hint={t("catalog.rootHint")} name="document_root" error={errors["deploy_config.document_root"]}
        defaultValue={row?.deploy_config?.document_root} maxLength={255} dir="ltr" />
      <Field label={t("catalog.requiredFiles")} hint={t("catalog.requiredHint")} error={errors["deploy_config.required_files"]}>
        <Textarea name="required_files" dir="ltr" rows={3} defaultValue={row?.deploy_config?.required_files?.join("\n")} />
      </Field>
      <label className="flex items-center gap-2 text-sm">
        <input type="checkbox" name="requires_database" defaultChecked={row?.deploy_config?.requires_database} />
        {t("database.required")}
      </label>
    </>
  );
}

function CatalogEditor({ kind, editor, operation, base, refresh, onClose }) {
  const { t } = useI18n();
  const { row } = editor;
  const isTemplate = kind === "templates";
  const categories = useCollection(isTemplate ? routes.categories : null);
  const technologies = useCollection(isTemplate ? routes.technologies : null);
  const dependencies = [categories, technologies];
  const blocked = isTemplate && dependencies.some(collection =>
    collection.loading || collection.error || !collection.rows.length
  );

  function save(event) {
    event.preventDefault();
    if (blocked) return;
    const form = new FormData(event.currentTarget);
    const data = {
      name: form.get("name").trim(),
      description: form.get("description").trim(),
    };
    if (kind !== "technologies") data.icon = form.get("icon").trim();
    if (isTemplate) {
      data.category = Number(form.get("category"));
      data.technology = Number(form.get("technology"));
      data.deploy_config = {
        document_root: form.get("document_root").trim(),
        required_files: form.get("required_files").split("\n").map(value => value.trim()).filter(Boolean),
        requires_database: form.has("requires_database"),
      };
    }

    operation.run(async notice => {
      await hostingRequest(row ? itemRoute(base, row.id) : base, {
        method: row ? "PATCH" : "POST", data,
      });
      notice(t("manage.saved"));
      onClose();
      refresh();
    });
  }

  return (
    <EditorDialog title={t(row ? "manage.edit" : `catalog.create.${kind}`)}
      description={row?.name || t(`catalog.description.${kind}`)}
      busy={operation.busy} onClose={onClose} size={isTemplate ? "wide" : "default"}>
      <form onSubmit={save}>
        <fieldset disabled={operation.busy} className="min-w-0 space-y-4">
          <Input label={t("catalog.name")} name="name" required maxLength={100} defaultValue={row?.name} dir="auto" error={operation.fields.name} />
          <Field label={t("catalog.description")} error={operation.fields.description}>
            <Textarea name="description" dir="auto" defaultValue={row?.description} />
          </Field>
          {kind !== "technologies" && <Input label={t("catalog.icon")} name="icon"
            maxLength={255} defaultValue={row?.icon} dir="ltr" error={operation.fields.icon} />}
          {isTemplate && !blocked && <TemplateFields row={row} categories={categories} technologies={technologies} errors={operation.fields} />}
          {isTemplate && blocked && (
            <div className="space-y-2 text-sm text-muted-foreground">
              {dependencies.some(collection => collection.error) ? (
                <>
                  <p role="alert">{dependencies.find(collection => collection.error).error}</p>
                  <Button type="button" variant="outline" size="sm" onClick={() => {
                    categories.refresh();
                    technologies.refresh();
                  }}>{t("common.retry")}</Button>
                </>
              ) : <p role="status">{t(dependencies.some(collection => collection.loading)
                ? "manage.loading" : "catalog.dependencies")}</p>}
            </div>
          )}
          <Feedback operation={operation} />
          <div className="flex justify-end gap-2 border-t pt-4">
            <Button type="button" variant="outline" size="sm" onClick={onClose}>{t("manage.cancel")}</Button>
            <Button type="submit" size="sm" disabled={blocked}>
              {t(operation.busy ? "manage.working" : row ? "manage.save" : "manage.create")}
            </Button>
          </div>
        </fieldset>
      </form>
    </EditorDialog>
  );
}

export default function CatalogPanel({ kind, onBusy }) {
  const { t } = useI18n();
  const { path: base, icon } = resources[kind];
  const collection = useCollection(base);
  const operation = useOperation(onBusy);
  const [search, setSearch] = useState("");
  const [editor, setEditor] = useState(null);
  const [deleting, setDeleting] = useState(null);
  const rows = collection.rows.filter(row => [row.name, row.description, row.category_name, row.technology_name]
    .some(value => value?.toLocaleLowerCase().includes(search.trim().toLocaleLowerCase())));

  function edit(row) {
    operation.reset();
    setEditor({ row });
  }

  function remove() {
    const { id } = deleting;
    setDeleting(null);
    operation.run(async notice => {
      await hostingRequest(itemRoute(base, id), { method: "DELETE" });
      notice(t("manage.deleted"));
      collection.refresh();
    });
  }

  return (
    <Panel title={t(`manage.${kind}`)} description={t(`catalog.description.${kind}`)}
      icon={icon} collection={collection} busy={operation.busy}
      actions={<Button size="sm" disabled={operation.busy} onClick={() => edit(null)}>
        <Plus aria-hidden="true" />{t(`catalog.create.${kind}`)}
      </Button>}>
      <div className="mb-4"><ResourceSearch value={search} onChange={setSearch} /></div>
      <ListState collection={collection} busy={operation.busy}>
        <Table>
          <TableHeader><TableRow>
            <TableHead>{t("catalog.name")}</TableHead>
            {kind === "templates" && <TableHead>{t("catalog.category")}</TableHead>}
            <TableHead className="text-end">{t("manage.actions")}</TableHead>
          </TableRow></TableHeader>
          <TableBody>
            {rows.map(row => <TableRow key={row.id}>
              <TableCell className="min-w-0 whitespace-normal">
                <div className="flex items-center gap-2"><CatalogIcon value={row.icon} />
                  <p className="break-words text-[15px] font-medium" dir="auto">{row.name}</p>
                </div>
                {(row.technology_name || row.description) && <p dir="auto" className="line-clamp-2 text-xs text-muted-foreground">
                  {row.technology_name || row.description}
                </p>}
              </TableCell>
              {kind === "templates" && <TableCell className="whitespace-normal" dir="auto">{row.category_name}</TableCell>}
              <TableCell className="text-end"><div className="flex justify-end gap-1">
                <Button variant="ghost" size="icon-sm" aria-label={t("manage.edit")} className="size-10 sm:size-8"
                  disabled={operation.busy} onClick={() => edit(row)}>
                  <Pencil aria-hidden="true" />
                </Button>
                <Button variant="ghost" size="icon-sm" aria-label={t("manage.delete")} disabled={operation.busy}
                  className="size-10 text-destructive hover:text-destructive sm:size-8" onClick={() => setDeleting(row)}>
                  <Trash2 aria-hidden="true" />
                </Button>
              </div></TableCell>
            </TableRow>)}
            {!rows.length && <TableRow><TableCell colSpan={kind === "templates" ? 3 : 2}
              className="h-24 text-center text-muted-foreground">{t("manage.noMatches")}</TableCell></TableRow>}
          </TableBody>
        </Table>
      </ListState>
      {!editor && <Feedback operation={operation} />}
      {editor && <CatalogEditor kind={kind} editor={editor} operation={operation} base={base}
        refresh={collection.refresh} onClose={() => setEditor(null)} />}
      {deleting && <Confirm target={deleting.name} descriptionKey="catalog.confirmDelete"
        busy={operation.busy} onCancel={() => setDeleting(null)} onConfirm={remove} />}
    </Panel>
  );
}
