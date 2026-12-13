"use client";

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { authRequest } from "@/lib/auth";
import { useI18n } from "@/components/locale-provider";
import HostingWorkspace from "@/components/hosting-workspace";

export default function Dashboard({ route }) {
  const { href, t } = useI18n();
  const router = useRouter();
  const [user, setUser] = useState(null);
  const [error, setError] = useState("");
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

  return (
    <main className="min-w-0 px-3 py-3 text-[15px] sm:px-4 lg:ps-[calc(14rem+1rem)] lg:pe-4">
      <header className="flex items-center justify-between gap-3">
        <h1 className="min-w-0 flex-1 text-lg font-semibold tracking-tight sm:text-xl">{t("dashboard.title")}</h1>
      </header>
      {error && <div role="alert" className="mt-4 rounded-lg bg-red-50 p-3 text-red-700">{error}<button className="ms-3 underline" onClick={() => { setError(""); setAttempt((value) => value + 1); }}>{t("common.retry")}</button></div>}
      {!user ? <p className="mt-4 text-slate-500">{t("dashboard.loading")}</p> : <HostingWorkspace key={user.id} user={user} route={route} />}

    </main>
  );
}
