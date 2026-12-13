"use client";

import Link from "next/link";
import { useEffect, useState, Suspense } from "react";
import { useRouter, useSearchParams } from "next/navigation";
import { authError, authOptions, authRequest, pendingFlow, startSocialLogin } from "@/lib/auth";
import { useI18n } from "@/components/locale-provider";

const fieldClass = "mt-1.5 min-h-10 w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-base text-slate-900 outline-none focus:border-teal-600 focus:ring-2 focus:ring-teal-100 sm:text-sm";
const buttonClass = "min-h-10 w-full rounded-lg bg-slate-900 px-4 py-2 text-sm font-semibold text-white transition hover:bg-slate-700 focus-visible:outline-2 focus-visible:outline-offset-4 focus-visible:outline-teal-600 disabled:cursor-wait disabled:opacity-50";

function AuthForm({ mode }) {
  const { href, t } = useI18n();
  const router = useRouter();
  const params = useSearchParams();
  const key = params.get("key") || "";
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [message, setMessage] = useState("");
  const [done, setDone] = useState(false);
  const [providers, setProviders] = useState({});
  const [title, description, label] = ["title", "description", "button"].map((key) => t(`auth.${mode}.${key}`));
  const social = mode === "login" || mode === "register";
  const needsEmail = ["login", "register", "forgot-password", "complete-signup"].includes(mode);
  const needsPassword = ["login", "register", "reset-password"].includes(mode);
  const confirmPassword = ["register", "reset-password"].includes(mode);

  useEffect(() => {
    let active = true;
    authOptions().then((options) => { if (active) setProviders(options.providers); }).catch(() => {});
    return () => { active = false; };
  }, []);

  useEffect(() => {
    if (!social) return;
    const controller = new AbortController();
    authRequest("auth/session", { signal: controller.signal }).then((session) => {
      if (!controller.signal.aborted && session.meta?.is_authenticated) {
        router.replace(href("/dashboard"));
      }
    }).catch(() => {});
    return () => controller.abort();
  }, [social, router, href]);

  async function submit(event) {
    event.preventDefault();
    const values = new FormData(event.currentTarget);
    const password = values.get("password");
    setError("");
    setMessage("");
    if (confirmPassword && password !== values.get("confirmPassword")) {
      setError(t("auth.mismatch"));
      return;
    }
    setBusy(true);
    try {
      let path, data;
      const email = values.get("email");
      if (mode === "login") { path = "auth/login"; data = { email, password }; }
      if (mode === "register") { path = "auth/signup"; data = { email, password }; }
      if (mode === "forgot-password") { path = "auth/password/request"; data = { email }; }
      if (mode === "reset-password") { path = "auth/password/reset"; data = { key, password }; }
      if (mode === "verify-email") { path = "auth/email/verify"; data = { key }; }
      if (mode === "complete-signup") { path = "auth/provider/signup"; data = { email }; }
      let result = await authRequest(path, { method: "POST", data });
      if (social && result.status === 409 && !result.meta?.is_authenticated) {
        const session = await authRequest("auth/session");
        if (session.meta?.is_authenticated) result = session;
      }
      if (result.meta?.is_authenticated) {
        router.replace(href("/dashboard"));
        return;
      }
      if (pendingFlow(result, "verify_email")) {
        router.replace(href("/verify-email"));
        return;
      }
      const completed = result.status < 300 || (result.status === 401 && !result.errors?.length);
      if (completed && mode === "forgot-password") {
        setMessage(t("auth.resetSent"));
        setDone(true);
      } else if (completed && mode === "reset-password") {
        setMessage(t("auth.passwordUpdated"));
        setDone(true);
      } else if (completed && mode === "verify-email") {
        setMessage(t("auth.emailVerified"));
        setDone(true);
      } else {
        setError(authError(result, t));
      }
    } catch {
      setError(t("common.connection"));
    } finally {
      setBusy(false);
    }
  }

  async function socialLogin(provider) {
    setBusy(true);
    setError("");
    try {
      await startSocialLogin(provider, href("/auth/callback"));
    } catch (error) {
      setError(t(error.message === "provider_unavailable" ? "auth.unavailable" : "common.connection"));
      setBusy(false);
    }
  }

  const missingKey = ["verify-email", "reset-password"].includes(mode) && !key;
  return (
    <main className="mx-auto grid max-w-4xl gap-6 px-4 py-6 sm:px-6 lg:grid-cols-2 lg:gap-10 lg:py-8">
      <aside className="hidden rounded-2xl bg-slate-900 p-6 text-white lg:flex lg:flex-col lg:justify-between">
        <span className="text-xs font-semibold tracking-widest text-teal-300">{t("auth.chapter")}</span>
        <div className="py-8">
          <div className="mb-5 flex h-10 w-10 items-center justify-center rounded-xl bg-teal-400 text-xl font-bold text-slate-900">F</div>
          <h2 className="text-3xl font-semibold leading-tight tracking-tight">{t("auth.spark")}<br />{t("auth.possibility")}</h2>
          <p className="mt-4 max-w-xs text-sm leading-6 text-slate-300">{t("auth.welcome")}</p>
        </div>
        <p className="text-xs text-slate-400">{t("auth.tagline")}</p>
      </aside>

      <section className="w-full max-w-sm justify-self-center py-2">
        <p className="mb-2 text-xs font-semibold tracking-widest text-teal-700">{t("auth.account")}</p>
        <h1 className="text-2xl font-bold tracking-tight sm:text-3xl">{title}</h1>
        <p className="mt-2 text-sm leading-6 text-slate-600">{description}</p>

        {social && (
          <>
            <div className="mt-5 grid grid-cols-2 gap-2">
              {[['google', 'Google'], ['github', 'GitHub']].map(([provider, name]) => (
                <button key={provider} type="button" disabled={busy || !providers[provider]} onClick={() => socialLogin(provider)} className="min-h-10 rounded-lg border border-slate-300 bg-white px-2 py-2 text-xs font-semibold transition hover:border-teal-600 hover:bg-teal-50 focus-visible:outline-2 focus-visible:outline-offset-4 focus-visible:outline-teal-600 disabled:cursor-not-allowed disabled:opacity-40">
                  {t("auth.continue", { provider: name })}
                </button>
              ))}
            </div>
            {(!providers.google || !providers.github) && <p className="mt-2 text-xs text-slate-500">{t("auth.someUnavailable")}</p>}
            <div className="my-4 flex items-center gap-3 text-xs text-slate-400"><span className="h-px flex-1 bg-slate-200" />{t("auth.orEmail")}<span className="h-px flex-1 bg-slate-200" /></div>
          </>
        )}

        <div aria-live="polite">
          {error && <p role="alert" className="my-3 rounded-lg border border-red-200 bg-red-50 p-3 text-sm leading-6 text-red-700">{error}</p>}
          {message && <p role="status" className="my-3 rounded-lg border border-teal-200 bg-teal-50 p-3 text-sm leading-6 text-teal-800">{message}</p>}
        </div>

        {missingKey ? (
          <div className="mt-4 rounded-lg border border-slate-200 bg-white p-3 text-sm leading-6 text-slate-600">
            {t(mode === "verify-email" ? "auth.openVerification" : "auth.openReset")}
          </div>
        ) : !done && (
          <form method="post" onSubmit={submit} className="mt-4 space-y-3">
            {needsEmail && <label className="block text-sm font-medium">{t("auth.email")}<input className={fieldClass} dir="ltr" type="email" name="email" autoComplete="email" placeholder="you@example.com" maxLength={254} required disabled={busy} /></label>}
            {needsPassword && (
              <label className="block text-sm font-medium">{t(mode === "reset-password" ? "auth.newPassword" : "auth.password")}
                <input className={fieldClass} type="password" name="password" autoComplete={mode === "login" ? "current-password" : "new-password"} minLength={mode === "login" ? undefined : 8} required disabled={busy} />
              </label>
            )}
            {confirmPassword && <label className="block text-sm font-medium">{t("auth.confirmPassword")}<input className={fieldClass} type="password" name="confirmPassword" autoComplete="new-password" minLength={8} required disabled={busy} /></label>}
            {confirmPassword && <p className="text-xs leading-5 text-slate-500">{t("auth.passwordHint")}</p>}
            {mode === "login" && <div className="text-end"><Link className="text-sm font-medium text-teal-700 hover:underline" href={href("/forgot-password")}>{t("auth.forgot")}</Link></div>}
            <button type="submit" className={buttonClass} disabled={busy}>{busy ? t("common.wait") : label}</button>
          </form>
        )}

        <p className="mt-4 text-center text-sm text-slate-600">
          {mode === "login" ? <>{t("auth.newHere")} <Link className="font-semibold text-teal-700 hover:underline" href={href("/register")}>{t("auth.create")}</Link></>
            : mode === "register" ? <>{t("auth.haveAccount")} <Link className="font-semibold text-teal-700 hover:underline" href={href("/login")}>{t("nav.login")}</Link></>
              : <Link className="font-semibold text-teal-700 hover:underline" href={href(mode === "reset-password" && missingKey ? "/forgot-password" : "/login")}>{t(mode === "reset-password" && missingKey ? "auth.newReset" : "auth.backLogin")}</Link>}
        </p>
      </section>
    </main>
  );
}

export default function AuthPage({ mode }) {
  const { t } = useI18n();
  return <Suspense fallback={<p className="p-6 text-center text-slate-500">{t("common.loading")}</p>}><AuthForm mode={mode} /></Suspense>;
}
