"use client";

import { createContext, useContext, useMemo } from "react";
import { localizedPath } from "@/lib/i18n/routing.mjs";

const LocaleContext = createContext(null);

export function LocaleProvider({ locale, messages, children }) {
  const value = useMemo(() => ({
    locale,
    href: (path) => localizedPath(path, locale),
    t: (key, values = {}) => (messages[key] || key).replace(/\{(\w+)\}/g, (match, name) => String(values[name] ?? match)),
  }), [locale, messages]);
  return <LocaleContext.Provider value={value}>{children}</LocaleContext.Provider>;
}

export function useI18n() {
  const context = useContext(LocaleContext);
  if (!context) throw new Error("useI18n must be used within LocaleProvider.");
  return context;
}
