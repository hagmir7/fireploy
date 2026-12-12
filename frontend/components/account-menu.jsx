"use client";

import Link from "next/link";
import { useEffect, useRef, useState, useTransition } from "react";
import { useRouter } from "next/navigation";
import { Check, ChevronDown, KeyRound, Languages, Loader2, LogOut, Settings2, UserRound } from "lucide-react";
import { useI18n } from "@/components/locale-provider";
import { authError, authRequest } from "@/lib/auth";
import { languageNames, locales, localizedPath } from "@/lib/i18n/routing.mjs";
import { Button } from "@/components/ui/button";
import { Avatar, AvatarFallback } from "@/components/ui/avatar";
import { DropdownMenu, DropdownMenuContent, DropdownMenuGroup, DropdownMenuItem, DropdownMenuLabel, DropdownMenuSeparator, DropdownMenuTrigger } from "@/components/ui/dropdown-menu";
import { EditorDialog, Input } from "@/components/management/shared";

export default function AccountMenu() {
  const { t, locale, href } = useI18n();
  const router = useRouter();
  const trigger = useRef(null);
  const nextDialog = useRef(null);
  const [open, setOpen] = useState(false);
  const [modal, setModal] = useState(null);
  const [profile, setProfile] = useState({ user: null, status: "loading" });
  const [attempt, setAttempt] = useState(0);
  const [selected, setSelected] = useState(locale);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [changing, startTransition] = useTransition();

  useEffect(() => {
    const controller = new AbortController();
    async function load() {
      try {
        const response = await fetch("/api/auth/profile", { credentials: "same-origin", cache: "no-store", signal: controller.signal });
        if (!response.ok) throw new Error("profile");
        const user = await response.json();
        if (!controller.signal.aborted) setProfile({ user, status: "ready" });
      } catch {
        if (!controller.signal.aborted) setProfile({ user: null, status: "error" });
      }
    }
    load();
    return () => controller.abort();
  }, [attempt]);

  function openDialog(kind) {
    nextDialog.current = kind;
    setSelected(locale); setError(""); setOpen(false); setModal(kind);
  }
  function closeDialog() {
    setModal(null); nextDialog.current = null;
    requestAnimationFrame(() => trigger.current?.focus());
  }
  function changeLanguage() {
    const path = window.location.pathname + window.location.search + window.location.hash;
    setModal(null); nextDialog.current = null;
    startTransition(() => router.push(localizedPath(path, selected)));
  }
  async function logout() {
    setOpen(false); setBusy(true); setError("");
    try {
      const result = await authRequest("auth/session", { method: "DELETE" });
      if (result.status === 401 || result.status < 300) router.replace(href("/login"));
      else { setError(authError(result, t)); setOpen(true); }
    } catch { setError(t("dashboard.logoutError")); setOpen(true); }
    finally { setBusy(false); }
  }

  return <>
    <DropdownMenu dir={locale === "ar" ? "rtl" : "ltr"} open={open} onOpenChange={setOpen}>
      <DropdownMenuTrigger asChild><Button ref={trigger} variant="outline" disabled={busy || changing} aria-label={t(busy ? "dashboard.signingOut" : "account.menuLabel")} className="h-10 gap-2 rounded-full sm:h-10 px-1.5 pe-2.5 shadow-xs"><Avatar className="size-7"><AvatarFallback className="bg-teal-50 text-xs font-semibold text-teal-800">{busy || changing ? <Loader2 className="size-4 animate-spin" /> : profile.user?.email ? profile.user.email.slice(0, 1).toUpperCase() : <UserRound className="size-4" />}</AvatarFallback></Avatar><ChevronDown className="size-3.5 text-muted-foreground" aria-hidden="true" /></Button></DropdownMenuTrigger>
      <DropdownMenuContent align="end" sideOffset={8} className="w-64 max-w-[calc(100vw-2rem)] rounded-xl p-1.5" onCloseAutoFocus={event => { if (nextDialog.current) event.preventDefault(); }}>
        <DropdownMenuLabel className="px-2 py-2"><p className="text-sm font-semibold">{t("account.account")}</p><p className="mt-1 truncate text-xs font-normal text-muted-foreground" dir="auto">{profile.user?.email || t(profile.status === "error" ? "dashboard.sessionError" : "dashboard.loading")}</p></DropdownMenuLabel>
        <DropdownMenuSeparator />
        <DropdownMenuGroup>
          <DropdownMenuItem disabled={!profile.user} onSelect={() => openDialog("settings")} className="min-h-10 gap-2.5 rounded-md sm:min-h-9"><Settings2 />{t("account.settings")}</DropdownMenuItem>
          <DropdownMenuItem onSelect={() => openDialog("language")} className="min-h-10 gap-2.5 rounded-md sm:min-h-9"><Languages />{t("nav.language")}<span className="ms-auto text-xs text-muted-foreground" lang={locale}>{languageNames[locale]}</span></DropdownMenuItem>
          {profile.status === "error" && <DropdownMenuItem onSelect={() => { setProfile({ user: null, status: "loading" }); setAttempt(value => value + 1); }} className="min-h-10 sm:min-h-9">{t("common.retry")}</DropdownMenuItem>}
        </DropdownMenuGroup>
        <DropdownMenuSeparator />
        <DropdownMenuItem variant="destructive" disabled={busy} onSelect={logout} className="min-h-10 gap-2.5 rounded-md sm:min-h-9"><LogOut />{t("dashboard.logout")}</DropdownMenuItem>
        {error && <p role="alert" className="m-1 rounded-md bg-red-50 p-2 text-xs leading-5 text-red-700">{error}</p>}
      </DropdownMenuContent>
    </DropdownMenu>

    {modal === "settings" && <EditorDialog title={t("account.settings")} description={t("account.settingsDescription")} icon={Settings2} onClose={closeDialog}>
      <Input label={t("auth.email")} value={profile.user?.email || ""} readOnly dir="ltr" hint={t("account.emailHint")} />
      <div className="flex items-center justify-between gap-3 rounded-lg border p-3"><div className="flex items-center gap-2 text-sm"><Languages className="size-4 text-muted-foreground" />{t("nav.language")}</div><Button size="sm" variant="outline" onClick={() => openDialog("language")} lang={locale}>{languageNames[locale]}</Button></div>
      <section className="rounded-lg border bg-muted/20 p-3"><div className="flex items-center gap-2 text-sm font-medium"><KeyRound className="size-4 text-muted-foreground" />{t("auth.password")}</div><p className="mt-2 text-[13px] leading-5 text-muted-foreground">{t("account.securityDescription")}</p><Button size="sm" variant="outline" className="mt-3" asChild><Link href={href("/forgot-password")}>{t("account.resetPassword")}</Link></Button></section>
    </EditorDialog>}

    {modal === "language" && <EditorDialog title={t("nav.language")} description={t("account.languageDescription")} icon={Languages} busy={changing} onClose={closeDialog}>
      <div className="grid grid-cols-2 gap-2" role="group" aria-label={t("nav.language")}>{locales.map(language => <Button key={language} type="button" variant="outline" aria-label={languageNames[language]} aria-pressed={selected === language} onClick={() => setSelected(language)} className={`h-auto min-h-16 justify-between gap-2 whitespace-normal px-3 py-3 text-start ${selected === language ? "border-primary bg-accent text-accent-foreground" : ""}`}><span><span className="block text-sm font-medium" lang={language} dir={language === "ar" ? "rtl" : "ltr"}>{languageNames[language]}</span><span className="mt-1 block text-[10px] uppercase tracking-wider text-muted-foreground">{language}</span></span>{selected === language && <Check className="size-4 shrink-0 text-primary" aria-hidden="true" />}</Button>)}</div>
      <div className="flex justify-end gap-2 border-t pt-4"><Button size="sm" variant="outline" onClick={closeDialog}>{t("manage.cancel")}</Button><Button size="sm" disabled={selected === locale || changing} onClick={changeLanguage}>{t("account.applyLanguage")}</Button></div>
    </EditorDialog>}
  </>;
}
