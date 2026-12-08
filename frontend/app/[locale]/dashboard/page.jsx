"use client";

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import Link from "next/link";
import { authError, authRequest } from "@/lib/auth";
import { useI18n } from "@/components/locale-provider";
import ProjectWorkspace from "@/components/project-workspace";

export default function Dashboard() {
  const { href, t } = useI18n();
  const router = useRouter();
  const [user, setUser] = useState(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [attempt, setAttempt] = useState(0);

  useEffect(() => {
    const controller = new AbortController();
    async function load() {
      try {
        const result = await authRequest("auth/session", { signal: controller.signal });
        if (!result.meta?.is_authenticated) {
          router.replace(href("/login"));
          return;
        }
        const response = await fetch("/api/auth/profile", { credentials: "same-origin", cache: "no-store", signal: controller.signal });
        if (!response.ok) throw new Error(t("dashboard.sessionError"));
        const profile = await response.json();
        if (!controller.signal.aborted) setUser(profile);
      } catch (error) {
        if (!controller.signal.aborted) setError(error.message);
      }
    }
    load();
    return () => controller.abort();
  }, [router, attempt, href, t]);

  async function logout() {
    setBusy(true);
    setError("");
    try {
      const result = await authRequest("auth/session", { method: "DELETE" });
      if (result.status === 401 || result.status < 300) router.replace(href("/login"));
      else setError(authError(result, t));
    } catch {
      setError(t("dashboard.logoutError"));
    } finally {
      setBusy(false);
    }
  }

  return (
    <main className="mx-auto max-w-5xl px-4 py-7 sm:px-6">
      <p className="text-xs font-semibold tracking-widest text-teal-700">{t("dashboard.label")}</p>
      <div className="mt-2 flex flex-wrap items-start justify-between gap-3"><div><h1 className="text-2xl font-bold tracking-tight sm:text-3xl">{t("dashboard.title")}</h1><p className="mt-2 max-w-xl text-sm leading-6 text-slate-500">{t("dashboard.description")}</p></div>{user && <button onClick={logout} disabled={busy} className="min-h-10 rounded-lg border border-slate-200 bg-white px-3 py-2 text-xs font-medium text-slate-600 hover:border-slate-400 disabled:opacity-50">{t(busy ? "dashboard.signingOut" : "dashboard.logout")}</button>}</div>
      {error && <div role="alert" className="mt-4 rounded-lg bg-red-50 p-3 text-red-700">{error}<button className="ms-3 underline" onClick={() => { setError(""); setAttempt((value) => value + 1); }}>{t("common.retry")}</button></div>}
      {!user ? <p className="mt-4 text-slate-500">{t("dashboard.loading")}</p> : (
        <><div className="mt-4 flex flex-wrap items-center justify-between gap-2 border-b border-slate-200 pb-3 text-xs text-slate-500"><span><span className="me-2 inline-block h-1.5 w-1.5 rounded-full bg-teal-500" aria-hidden="true" /><bdi>{user.email}</bdi></span><Link className="font-medium text-teal-700 hover:underline" href={href("/")}>{t("dashboard.home")}</Link></div><ProjectWorkspace key={user.id} user={user} /></>
      )}
    </main>
  );
}
