"use client";

import { useRouter } from "next/navigation";
import { useI18n } from "@/components/locale-provider";
import { languageNames, locales, localizedPath } from "@/lib/i18n/routing.mjs";

export default function LanguageSwitcher() {
  const router = useRouter();
  const { locale, t } = useI18n();
  return (
    <label className="flex items-center gap-2 text-sm text-slate-600">
      <span className="sr-only">{t("nav.language")}</span>
      <select
        aria-label={t("nav.language")}
        value={locale}
        onChange={(event) => {
          const path = window.location.pathname + window.location.search + window.location.hash;
          router.push(localizedPath(path, event.target.value));
        }}
        className="min-h-10 max-w-28 rounded-lg border border-slate-200 bg-white px-2 py-1.5 text-sm focus-visible:outline-2 focus-visible:outline-teal-600"
      >
        {locales.map((language) => <option key={language} value={language} lang={language}>{languageNames[language]}</option>)}
      </select>
    </label>
  );
}
