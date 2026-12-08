"use client";

import Link from "next/link";
import { useState } from "react";
import { useI18n } from "@/components/locale-provider";
import ServiceIcon from "@/components/service-icon";
import { hostingServices } from "@/lib/hosting.mjs";

export default function Home() {
  const { href, t } = useI18n();
  const [selected, setSelected] = useState("static");
  const service = hostingServices.find((item) => item.id === selected);

  return (
    <>
      <main className="mx-auto max-w-5xl px-4 sm:px-6">
        <section className="grid items-center gap-7 py-8 lg:grid-cols-[1.05fr_1fr] lg:gap-10" aria-labelledby="hero-title">
          <div>
            <p className="inline-flex items-center gap-2 rounded-full border border-teal-200 bg-teal-50 px-3 py-1 text-xs font-medium text-teal-800"><span className="h-1.5 w-1.5 rounded-full bg-teal-600" />{t("hosting.badge")}</p>
            <h1 id="hero-title" className="mt-4 max-w-lg text-3xl font-bold leading-tight tracking-tight text-slate-950 sm:text-4xl">{t("home.title")}</h1>
            <p className="mt-3 max-w-md text-sm leading-6 text-slate-600">{t("home.description")}</p>
            <div className="mt-5 flex flex-wrap gap-3">
              <Link href={href("/register")} className="inline-flex min-h-10 items-center gap-3 rounded-lg bg-slate-900 px-4 py-2 font-semibold text-white transition hover:bg-slate-700">{t("hosting.start")}<span aria-hidden="true" className="rtl:rotate-180">↗</span></Link>
              <Link href={href("/#hosting")} className="inline-flex min-h-10 items-center rounded-lg border border-slate-200 bg-white px-4 py-2 font-medium text-slate-700 hover:border-teal-500">{t("hosting.explore")}</Link>
            </div>
            <div className="mt-5 flex flex-wrap gap-x-4 gap-y-2 text-xs text-slate-500">
              {["hosting.factFree", "hosting.factStacks", "hosting.factOnePlace"].map((key) => <span key={key} className="flex items-center gap-1.5"><span className="text-teal-600" aria-hidden="true">✓</span>{t(key)}</span>)}
            </div>
          </div>

          <div className="overflow-hidden rounded-2xl border border-slate-200 bg-white shadow-sm">
            <div className="flex items-center justify-between border-b border-slate-100 px-4 py-3">
              <div className="flex gap-1.5" aria-hidden="true"><span className="h-2 w-2 rounded-full bg-slate-200" /><span className="h-2 w-2 rounded-full bg-slate-200" /><span className="h-2 w-2 rounded-full bg-slate-200" /></div>
              <span className="text-xs font-medium text-slate-400" dir="ltr">fireploy.com</span>
              <span className="text-xs text-slate-500">{t("hosting.preview")}</span>
            </div>
            <div className="p-4">
              <div className="mb-4 flex items-center gap-3"><span className="flex h-10 w-10 items-center justify-center rounded-xl bg-teal-50 text-teal-700"><ServiceIcon type={selected} /></span><div><p className="font-semibold text-slate-900">{t(`service.${selected}.title`)}</p><p className="text-xs text-slate-500">{t("hosting.yourNextProject")}</p></div></div>
              <div className="grid grid-cols-2 gap-2" aria-label={t("hosting.chooseService")}>
                {hostingServices.map((item) => <button key={item.id} type="button" aria-pressed={selected === item.id} onClick={() => setSelected(item.id)} className={`flex min-h-10 items-center gap-2 rounded-lg border px-3 py-2 text-start text-xs font-medium transition ${selected === item.id ? "border-teal-500 bg-teal-50 text-teal-800" : "border-slate-200 text-slate-600 hover:border-slate-400"}`}><ServiceIcon type={item.id} className="h-4 w-4 shrink-0" />{t(`service.${item.id}.short`)}</button>)}
              </div>
              <div className="mt-3 min-h-28 rounded-xl bg-slate-950 p-4 text-white" aria-live="polite">
                <p className="text-[11px] font-semibold uppercase tracking-widest text-teal-300">{t("hosting.builtWith")}</p>
                <p className="mt-2 font-medium" dir="ltr">{service.stacks.join(" · ")}</p>
                <p className="mt-2 text-xs leading-5 text-slate-400">{t(`service.${selected}.description`)}</p>
              </div>
              <div className="mt-3 flex items-center justify-between gap-3 text-xs"><span className="text-slate-500">{t("hosting.plan")}</span><span className="font-semibold text-teal-700">{t("hosting.free")}</span></div>
            </div>
          </div>
        </section>

        <section id="hosting" className="scroll-mt-24 border-t border-slate-200 py-7" aria-labelledby="hosting-title">
          <div className="mb-4 flex flex-wrap items-end justify-between gap-3"><div><p className="text-xs font-semibold tracking-widest text-teal-700">{t("hosting.eyebrow")}</p><h2 id="hosting-title" className="mt-1 text-2xl font-bold tracking-tight">{t("hosting.title")}</h2></div><p className="max-w-xs text-sm leading-6 text-slate-500">{t("hosting.description")}</p></div>
          <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
            {hostingServices.map((item) => <article key={item.id} className="flex flex-col rounded-xl border border-slate-200 bg-white p-4"><span className="mb-3 flex h-9 w-9 items-center justify-center rounded-lg bg-slate-50 text-teal-700"><ServiceIcon type={item.id} /></span><h3 className="text-lg font-semibold">{t(`service.${item.id}.title`)}</h3><p className="mt-2 flex-1 text-sm leading-6 text-slate-500">{t(`service.${item.id}.description`)}</p><div className="mt-4 flex flex-wrap gap-1.5">{item.stacks.map((stack) => <span key={stack} className="rounded-md bg-slate-100 px-2 py-1 text-[11px] font-medium text-slate-600" dir="ltr">{stack}</span>)}</div></article>)}
          </div>
        </section>

        <section id="how-it-works" className="scroll-mt-24 border-t border-slate-200 py-7" aria-labelledby="steps-title">
          <h2 id="steps-title" className="text-2xl font-bold tracking-tight">{t("hosting.stepsTitle")}</h2>
          <div className="mt-4 grid gap-5 sm:grid-cols-3">{[1, 2, 3].map((step) => <div key={step} className="flex items-start gap-3"><span className="flex h-7 w-7 shrink-0 items-center justify-center rounded-full border border-teal-200 bg-teal-50 text-xs font-semibold text-teal-800" aria-hidden="true">0{step}</span><div><h3 className="font-semibold">{t(`hosting.step${step}Title`)}</h3><p className="mt-1 text-sm leading-6 text-slate-500">{t(`hosting.step${step}Text`)}</p></div></div>)}</div>
        </section>

        <section className="mb-7 flex flex-col justify-between gap-5 rounded-2xl bg-slate-900 p-5 text-white sm:flex-row sm:items-center sm:p-6">
          <div className="flex items-center gap-4"><span className="text-4xl font-bold tracking-tight text-teal-300" dir="ltr">$0</span><div><h2 className="text-xl font-semibold">{t("hosting.freeTitle")}</h2><p className="mt-1 text-sm text-slate-300">{t("hosting.freeDescription")}</p></div></div>
          <Link href={href("/register")} className="inline-flex min-h-10 shrink-0 items-center justify-center rounded-lg bg-white px-4 py-2 font-semibold text-slate-900 hover:bg-teal-50">{t("hosting.start")}</Link>
        </section>

        <section className="border-t border-slate-200 py-7" aria-labelledby="faq-title"><h2 id="faq-title" className="mb-3 text-2xl font-bold tracking-tight">{t("hosting.faqTitle")}</h2>{[1, 2, 3].map((item) => <details key={item} className="group border-b border-slate-200 py-3"><summary className="flex min-h-10 cursor-pointer list-none items-center justify-between gap-4 font-medium text-slate-800">{t(`hosting.faq${item}Question`)}<span className="text-lg text-teal-700 group-open:rotate-45" aria-hidden="true">+</span></summary><p className="mt-2 max-w-2xl pb-1 text-sm leading-6 text-slate-500">{t(`hosting.faq${item}Answer`)}</p></details>)}</section>
      </main>
      <footer className="border-t border-slate-200 bg-white"><div className="mx-auto flex max-w-5xl flex-wrap items-center justify-between gap-3 px-4 py-4 text-xs text-slate-500 sm:px-6"><span className="font-semibold text-slate-800" dir="ltr">Fireploy.com</span><p>{t("hosting.footer")}</p><Link className="inline-flex min-h-10 items-center hover:text-teal-700" href={href("/login")}>{t("nav.login")}</Link></div></footer>
    </>
  );
}
