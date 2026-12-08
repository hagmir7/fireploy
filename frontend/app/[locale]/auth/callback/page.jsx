"use client";

import { Suspense, useEffect, useState } from "react";
import { useRouter, useSearchParams } from "next/navigation";
import Link from "next/link";
import { authRequest, pendingFlow } from "@/lib/auth";
import { useI18n } from "@/components/locale-provider";

function Callback() {
  const { href, t } = useI18n();
  const router = useRouter();
  const params = useSearchParams();
  const [error, setError] = useState("");
  const failed = params.has("error");
  useEffect(() => {
    const controller = new AbortController();
    async function complete() {
      try {
        const result = await authRequest("auth/session", { signal: controller.signal });
        if (controller.signal.aborted) return;
        if (failed) setError(t("callback.cancelled"));
        else if (result.meta?.is_authenticated) router.replace(href("/dashboard"));
        else if (pendingFlow(result, "verify_email")) router.replace(href("/verify-email"));
        else if (pendingFlow(result, "provider_signup")) router.replace(href("/complete-signup"));
        else setError(t("callback.existing"));
      } catch {
        if (!controller.signal.aborted) setError(t("callback.error"));
      }
    }
    complete();
    return () => controller.abort();
  }, [router, failed, href, t]);
  return <main className="mx-auto max-w-sm px-4 py-8"><h1 className="text-2xl font-bold">{t("callback.title")}</h1>{error ? <><p role="alert" className="mt-4 rounded-lg bg-red-50 p-3 text-sm leading-6 text-red-700">{error}</p><Link className="mt-4 inline-block text-sm font-semibold text-teal-700" href={href("/login")}>{t("auth.backLogin")}</Link></> : <p role="status" className="mt-3 text-slate-500">{t("callback.wait")}</p>}</main>;
}

export default function Page() {
  const { t } = useI18n();
  return <Suspense fallback={<p className="p-6 text-center">{t("callback.title")}</p>}><Callback /></Suspense>;
}
