"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { usePathname } from "next/navigation";
import { authRequest } from "@/lib/auth";
import { useI18n } from "@/components/locale-provider";
import LanguageSwitcher from "@/components/language-switcher";

export default function Navigation() {
  const pathname = usePathname();
  const { href, t } = useI18n();
  const [user, setUser] = useState(null);
  useEffect(() => {
    const controller = new AbortController();
    authRequest("auth/session", { signal: controller.signal }).then((result) => {
      if (!controller.signal.aborted) setUser(result.meta?.is_authenticated ? result.data.user : null);
    }).catch(() => {});
    return () => controller.abort();
  }, [pathname]);

  return (
    <header className="sticky top-0 z-30 border-b border-slate-200 bg-white/95 backdrop-blur">
      <nav aria-label={t("nav.label")} className="mx-auto flex max-w-5xl flex-wrap items-center justify-between gap-3 px-4 py-3 sm:px-6">
        <div className="flex items-center gap-6"><Link className="inline-flex min-h-10 items-center gap-2 text-base font-bold tracking-tight text-slate-900" href={href("/")} dir="ltr"><span className="flex h-7 w-7 items-center justify-center rounded-lg bg-teal-500 text-xs font-bold text-slate-950" aria-hidden="true">F</span>fireploy<span className="-ms-2 text-teal-600">.</span></Link><div className="hidden items-center gap-5 text-xs font-medium text-slate-500 lg:flex"><Link href={href("/#hosting")} className="inline-flex min-h-10 items-center hover:text-teal-700">{t("hosting.navServices")}</Link><Link href={href("/#how-it-works")} className="inline-flex min-h-10 items-center hover:text-teal-700">{t("hosting.navHow")}</Link></div></div>
        <div className="flex flex-wrap items-center gap-2 text-sm font-medium sm:gap-4">
          <LanguageSwitcher />
          {user ? <Link href={href("/dashboard")} className="inline-flex min-h-10 items-center rounded-lg bg-slate-900 px-3 py-2 text-white hover:bg-slate-700">{t("nav.account")}</Link> : <><Link href={href("/login")} className="inline-flex min-h-10 items-center text-slate-600 hover:text-teal-700">{t("nav.login")}</Link><Link href={href("/register")} className="inline-flex min-h-10 items-center rounded-lg bg-slate-900 px-3 py-2 text-white hover:bg-slate-700">{t("nav.start")}</Link></>}
        </div>
      </nav>
    </header>
  );
}
