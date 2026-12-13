"use client";

import { useEffect, useRef, useState } from "react";
import { Folder, Upload } from "lucide-react";
import { useI18n } from "@/components/locale-provider";
import { Button } from "@/components/ui/button";
import { NativeSelect } from "@/components/ui/native-select";
import { hostingRequest } from "@/lib/hosting-api";
import { BRANCH_PATTERN, MAX_ZIP_BYTES, SUBDOMAIN_PATTERN, routes, validGitUrl } from "@/lib/workspace-contract.mjs";
import { EditorDialog, Feedback, Field, Input, ListState, useCollection } from "./shared";
import { CatalogIcon } from "./workspace-controls";
import ProjectDatabaseField from "./project-database-field";

export default function ProjectWizard({ operation, onClose, onCreated }) {
  const { t } = useI18n();
  const templates = useCollection(routes.templates);
  const [step, setStep] = useState(0);
  const [technology, setTechnology] = useState("");
  const [template, setTemplate] = useState(null);
  const [source, setSource] = useState("upload");
  const [archive, setArchive] = useState(null);
  const [url, setUrl] = useState("");
  const [branch, setBranch] = useState("main");
  const [name, setName] = useState("");
  const [database, setDatabase] = useState("");
  const [platformDomain, setPlatformDomain] = useState("");
  const [domainLabel, setDomainLabel] = useState(null);
  const [errors, setErrors] = useState({});
  const [progress, setProgress] = useState(null);
  const controller = useRef(null);
  const suggestedLabel = name.toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-+/, "").slice(0, 63).replace(/-+$/, "");
  const selectedLabel = domainLabel ?? suggestedLabel;

  useEffect(() => {
    const request = new AbortController();
    hostingRequest(routes.projectDomainOptions, { signal: request.signal }).then(({ body }) => {
      if (!request.signal.aborted) setPlatformDomain(body.platform_domain || "");
    }).catch(() => {});
    return () => request.abort();
  }, []);
  const available = templates.rows.filter(row => row.deploy_config !== null);
  const technologies = new Map(available.map(row => [String(row.technology), row.technology_name]));
  const groups = new Map();
  for (const row of available) {
    if (technology && String(row.technology) !== technology) continue;
    const group = groups.get(row.category) || { name: row.category_name, rows: [] };
    group.rows.push(row);
    groups.set(row.category, group);
  }
  const fields = { ...operation.fields, ...errors };

  function save(event) {
    event.preventDefault();
    setErrors({});
    if (step === 0) {
      if (template) setStep(1);
      return;
    }
    if (step === 1) {
      const next = {};
      if (source === "upload" && (!archive || !/\.zip$/i.test(archive.name) || archive.size > MAX_ZIP_BYTES)) {
        next.source_archive = t("contract.zipError");
      }
      if (source === "git") {
        if (!validGitUrl(url)) next.git_url = t("contract.gitError");
        if (!BRANCH_PATTERN.test(branch)) next.git_branch = t("contract.branchError");
      }
      if (Object.keys(next).length) setErrors(next);
      else setStep(2);
      return;
    }
    if (!name.trim()) {
      setErrors({ name: t("contract.required") });
      return;
    }
    const fields = { name: name.trim(), technology: template.technology, template: template.id, source_type: source };
    if (template.deploy_config?.requires_database && !database) {
      setErrors({ database: t("database.choose") });
      return;
    }
    if (template.deploy_config?.requires_database) fields.database = database;
    if (platformDomain && selectedLabel) {
      if (!SUBDOMAIN_PATTERN.test(selectedLabel) || selectedLabel.length + platformDomain.length > 252) {
        setErrors({ default_subdomain: t("workspace.defaultDomainInvalid") });
        return;
      }
      fields.default_subdomain = selectedLabel;
    }
    const data = source === "git" ? { ...fields, git_url: url, git_branch: branch } : new FormData();
    if (data instanceof FormData) {
      for (const [key, value] of Object.entries(fields)) data.set(key, String(value));
      data.set("source_archive", archive);
    }
    operation.run(async () => {
      controller.current = new AbortController();
      setProgress(source === "upload" ? 0 : null);
      try {
        const { body } = await hostingRequest(routes.projects, {
          method: "POST", data, signal: controller.current.signal, onProgress: setProgress,
        });
        onCreated(body);
      } catch (error) {
        if (error.fields?.template || error.fields?.technology) setStep(0);
        else if (error.fields?.source_archive || error.fields?.git_url || error.fields?.git_branch) setStep(1);
        throw error;
      } finally {
        controller.current = null;
        setProgress(null);
      }
    });
  }

  return <EditorDialog icon={Folder} title={t("workspace.create")} description={t(`contract.step.${step}`)}
    busy={operation.busy} size="wide" onClose={onClose}>
    <form onSubmit={save} className="min-w-0 space-y-4">
      <fieldset disabled={operation.busy} className="min-w-0 space-y-4">
        {step === 0 && <ListState collection={{ ...templates, rows: available }} emptyKey="workspace.noTemplates">
          <Field label={t("catalog.technology")} error={fields.technology}>
            <NativeSelect value={technology} onChange={event => setTechnology(event.target.value)}>
              <option value="">{t("contract.all")}</option>
              {Array.from(technologies, ([id, label]) => <option key={id} value={id}>{label}</option>)}
            </NativeSelect>
          </Field>
          {fields.template && <p role="alert" className="text-sm text-destructive">{fields.template}</p>}
          <div className="space-y-4">
            {Array.from(groups, ([id, group]) => <fieldset key={id} className="min-w-0">
              <legend className="mb-2 text-sm font-medium">{group.name}</legend>
              <div className="grid gap-2 sm:grid-cols-2">
                {group.rows.map(row => <label key={row.id} className="flex min-w-0 cursor-pointer gap-2 rounded-md border p-3 text-sm has-checked:border-primary has-checked:bg-accent">
                  <input className="mt-1 shrink-0" type="radio" name="template" value={row.id}
                    checked={template?.id === row.id} onChange={() => setTemplate(row)} />
                  <CatalogIcon value={row.icon} /><span className="min-w-0 break-words">
                    <span className="block font-medium" dir="auto">{row.name}</span>
                    <span className="text-xs text-muted-foreground" dir="auto">{row.description || row.technology_name}</span>
                  </span>
                </label>)}
              </div>
            </fieldset>)}
          </div>
        </ListState>}
        {step === 1 && <>
          <Field label={t("workspace.source")}>
            <NativeSelect value={source} onChange={event => { setSource(event.target.value); setErrors({}); }}>
              <option value="upload">{t("workspace.upload")}</option>
              <option value="git">{t("workspace.git")}</option>
            </NativeSelect>
          </Field>
          {source === "upload" ? <div className="space-y-2 rounded-lg border border-dashed p-4" onDragOver={event => event.preventDefault()}
            onDrop={event => { event.preventDefault(); setArchive(event.dataTransfer.files[0] || null); }}>
            <div className="flex items-center gap-2 text-sm text-muted-foreground"><Upload className="size-4" />{t("contract.dropZip")}</div>
            <Input label={t("workspace.archive")} hint={t("workspace.archiveHint")} error={fields.source_archive}
              type="file" accept=".zip,application/zip" onChange={event => setArchive(event.target.files[0] || null)} />
            {archive && <p className="break-all text-sm" dir="auto">{archive.name}</p>}
            {!!template?.deploy_config?.required_files?.length && <p className="break-words text-sm text-muted-foreground">
              {t("catalog.requiredFiles")} <bdi>{template.deploy_config.required_files.join(", ")}</bdi>
            </p>}
          </div> : <div className="grid min-w-0 gap-4 sm:grid-cols-[2fr_1fr]">
            <Input label={t("workspace.repository")} hint={t("workspace.gitPublicHint")} error={fields.git_url} value={url}
              onChange={event => setUrl(event.target.value)} required dir="ltr" />
            <Input label={t("workspace.branch")} error={fields.git_branch} value={branch}
              onChange={event => setBranch(event.target.value)} required maxLength={100} dir="ltr" />
          </div>}
        </>}
        {step === 2 && <>
          <Input label={t("project.name")} error={fields.name} value={name}
            onChange={event => setName(event.target.value)} required maxLength={150} dir="auto" />
          {template.deploy_config?.requires_database && <ProjectDatabaseField value={database} onChange={setDatabase}
            required error={fields.database} operation={operation} />}
          {platformDomain && <div className="space-y-2">
            <Input label={t("workspace.defaultDomain")} error={fields.default_subdomain}
              value={selectedLabel} maxLength={63} dir="ltr" autoCapitalize="none" spellCheck={false}
              hint={t("workspace.defaultDomainHint")}
              onChange={event => setDomainLabel(event.target.value.trim().toLowerCase())} />
            {selectedLabel && <p className="break-all text-sm text-muted-foreground" dir="ltr">
              {selectedLabel}.{platformDomain}
            </p>}
          </div>}
          <dl className="grid gap-2 rounded-lg border p-3 text-sm">
            <div><dt className="text-muted-foreground">{t("workspace.template")}</dt><dd dir="auto">{template.name}</dd></div>
            <div><dt className="text-muted-foreground">{t("workspace.source")}</dt><dd className="break-all" dir="ltr">{source === "upload" ? archive?.name : `${url} · ${branch}`}</dd></div>
          </dl>
        </>}
      </fieldset>
      {progress !== null && <div className="space-y-2">
        <progress max="100" value={progress} aria-label={t("contract.uploadProgress")} className="w-full" />
        <Button type="button" variant="outline" size="sm" onClick={() => controller.current?.abort()}>{t("contract.cancelUpload")}</Button>
      </div>}
      <Feedback operation={operation} />
      <div className="flex justify-end gap-2 border-t pt-4">
        <Button type="button" size="sm" variant="outline" disabled={operation.busy}
          onClick={() => { if (step === 0) onClose(); else { operation.reset(); setErrors({}); setStep(step - 1); } }}>
          {t(step ? "contract.back" : "manage.cancel")}
        </Button>
        <Button size="sm" type="submit" disabled={operation.busy || (step === 0 && !template)}>
          {t(step === 2 ? "manage.create" : "contract.next")}
        </Button>
      </div>
    </form>
  </EditorDialog>;
}
