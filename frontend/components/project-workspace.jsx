"use client";

import { useState } from "react";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { NativeSelect } from "@/components/ui/native-select";
import { useI18n } from "@/components/locale-provider";
import ServiceIcon from "@/components/service-icon";
import { hostingServices, validDraft } from "@/lib/hosting.mjs";

function readDrafts(key) {
  try {
    const value = JSON.parse(localStorage.getItem(key) || "[]");
    return Array.isArray(value) ? value.filter(validDraft) : [];
  } catch {
    return [];
  }
}

export default function ProjectWorkspace({ user }) {
  const { t, locale } = useI18n();
  const storageKey = `fireploy:project-drafts:${user.id}`;
  // The parent mounts this component after the authenticated profile loads.
  const [drafts, setDrafts] = useState(() => readDrafts(storageKey));
  const [serviceId, setServiceId] = useState("static");
  const [stack, setStack] = useState(hostingServices[0].stacks[0]);
  const [name, setName] = useState("");
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const service = hostingServices.find((item) => item.id === serviceId);

  function persist(next) {
    try {
      localStorage.setItem(storageKey, JSON.stringify(next));
      setDrafts(next);
      return true;
    } catch {
      setError(t("project.storageError"));
      return false;
    }
  }

  function save(event) {
    event.preventDefault();
    setError("");
    setNotice("");
    const draft = { id: crypto.randomUUID(), name: name.trim(), service: serviceId, stack };
    if (!validDraft(draft)) { setError(t("project.nameError")); return; }
    if (drafts.some((item) => item.name === draft.name)) { setError(t("project.duplicate")); return; }
    if (persist([draft, ...drafts])) {
      setName("");
      setNotice(t("project.saved", { name: draft.name }));
    }
  }

  function remove(id) {
    setError("");
    setNotice("");
    persist(drafts.filter((item) => item.id !== id));
  }

  return (
    <>
      <div className="mt-3 grid grid-cols-3 gap-2 sm:gap-3">
        {[['project.total', new Intl.NumberFormat(locale).format(drafts.length)], ['hosting.plan', t('hosting.free')], ['project.services', new Intl.NumberFormat(locale).format(hostingServices.length)]].map(([key, value]) => <div key={key} className="flex flex-col justify-between rounded-xl border border-slate-200 bg-white px-3 py-3 sm:px-4"><p className="text-[11px] leading-5 text-slate-500 sm:text-xs">{t(key)}</p><p className="mt-1 text-base font-semibold text-slate-900 sm:text-lg">{value}</p></div>)}
      </div>

      <div className="mt-3 grid gap-4 lg:grid-cols-[1.1fr_1fr]">
        <Card id="new-project" className="gap-0 scroll-mt-24 rounded-xl border border-slate-200 bg-white p-3" aria-labelledby="project-title">
          <h2 id="project-title" className="text-lg font-semibold">{t("project.title")}</h2>
          <p className="mt-1 text-sm leading-6 text-slate-500">{t("project.description")}</p>
          <div className="mt-4 grid grid-cols-2 gap-2" aria-label={t("hosting.chooseService")}>
            {hostingServices.map((item) => <Button variant="outline" size="sm" key={item.id} type="button" aria-pressed={serviceId === item.id} onClick={() => { setServiceId(item.id); setStack(item.stacks[0]); }} className={`flex min-h-10 items-center gap-2 rounded-lg border px-3 py-2 text-start text-xs font-medium transition ${serviceId === item.id ? 'border-teal-500 bg-teal-50 text-teal-800' : 'border-slate-200 text-slate-600 hover:border-slate-400'}`}><ServiceIcon type={item.id} className="h-4 w-4 shrink-0" />{t(`service.${item.id}.short`)}</Button>)}
          </div>
          <form onSubmit={save} className="mt-4 space-y-3">
            <label className="block text-sm font-medium">{t("project.name")}<Input value={name} onChange={(event) => setName(event.target.value.toLowerCase())} name="projectName" maxLength={48} autoComplete="off" spellCheck={false} dir="ltr" required placeholder="my-first-project" className="mt-1.5 min-h-10 w-full rounded-lg border border-slate-300 px-3 py-2 text-base outline-none focus:border-teal-600 focus:ring-2 focus:ring-teal-100 sm:text-sm" /></label>
            <div><label htmlFor="project-stack" className="block text-sm font-medium">{t("project.stack")}</label><NativeSelect id="project-stack" name="stack" value={stack} onChange={(event) => setStack(event.target.value)} className="mt-1.5 min-h-10 w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-base focus:border-teal-600 sm:text-sm">{service.stacks.map((value) => <option key={value} value={value}>{value}</option>)}</NativeSelect></div>
            <p className="text-xs leading-5 text-slate-500">{t("project.nameHint")}</p>
            {error && <p role="alert" className="rounded-lg bg-red-50 p-3 text-xs leading-5 text-red-700">{error}</p>}
            {notice && <p role="status" className="rounded-lg bg-teal-50 p-3 text-xs leading-5 text-teal-800">{notice}</p>}
            <Button variant="outline" size="sm" type="submit" className="inline-flex min-h-10 items-center justify-center rounded-md bg-slate-900 px-3 py-2 text-xs font-medium sm:min-h-8 sm:py-1.5 text-white hover:bg-slate-700">{t("project.save")}</Button>
          </form>
        </Card>

        <Card className="gap-0 rounded-xl border border-slate-200 bg-white p-3" aria-labelledby="drafts-title">
          <div className="flex items-center justify-between gap-3"><h2 id="drafts-title" className="text-lg font-semibold">{t("project.drafts")}</h2><span className="rounded-md bg-slate-100 px-2 py-1 text-[11px] text-slate-500">{t("project.onDevice")}</span></div>
          <p className="mt-2 rounded-lg border border-dashed border-slate-200 bg-slate-50 px-3 py-2 text-xs leading-5 text-slate-500">{t("project.availability")}</p>
          {drafts.length ? <ul className="mt-4 space-y-2">{drafts.map((draft) => <li key={draft.id} className="flex items-center gap-3 rounded-lg border border-slate-200 p-3"><span className="text-teal-700"><ServiceIcon type={draft.service} /></span><div className="min-w-0 flex-1"><h3 className="truncate font-semibold" dir="auto">{draft.name}</h3><p className="mt-0.5 truncate text-xs text-slate-500" dir="ltr">{draft.stack}</p></div><span className="rounded-md bg-amber-50 px-2 py-1 text-[11px] font-medium text-amber-800">{t("project.draft")}</span><Button variant="outline" size="sm" type="button" aria-label={t("project.remove", { name: draft.name })} onClick={() => remove(draft.id)} className="flex h-10 w-10 shrink-0 items-center justify-center rounded-lg text-lg text-slate-400 hover:bg-red-50 hover:text-red-700">×</Button></li>)}</ul> : <div className="flex min-h-56 flex-col items-center justify-center px-3 py-6 text-center"><span className="flex h-12 w-12 items-center justify-center rounded-xl bg-teal-50 text-teal-700"><ServiceIcon type="static" className="h-6 w-6" /></span><h3 className="mt-3 font-semibold">{t("project.emptyTitle")}</h3><p className="mt-2 max-w-xs text-sm leading-6 text-slate-500">{t("project.emptyText")}</p></div>}
        </Card>
      </div>
    </>
  );
}
