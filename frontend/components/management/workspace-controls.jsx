"use client";

import { useState } from "react";
import { LayoutTemplate } from "lucide-react";
import { DynamicIcon, iconNames } from "lucide-react/dynamic";
import { useI18n } from "@/components/locale-provider";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";

const icons = new Map(iconNames.map(name => [name.replace(/-/g, ""), name]));

function FallbackIcon() {
  return <LayoutTemplate className="size-5 shrink-0 text-primary" aria-hidden="true" />;
}

function ImageIcon({ url }) {
  const [failed, setFailed] = useState(false);
  if (failed) return <FallbackIcon />;
  // User-managed icon URLs have no Next.js image host allowlist.
  // eslint-disable-next-line @next/next/no-img-element
  return <img alt="" src={url} loading="lazy" referrerPolicy="no-referrer"
    className="size-5 shrink-0 rounded object-contain" onError={() => setFailed(true)} />;
}

export function CatalogIcon({ value }) {
  const match = icons.get(value?.trim().replace(/-/g, "").toLowerCase());
  if (/^https?:\/\//i.test(value || "")) {
    return <ImageIcon key={value} url={value} />;
  }
  return match ? <DynamicIcon key={match} name={match} fallback={FallbackIcon}
    className="size-5 shrink-0 text-primary" aria-hidden="true" /> : <FallbackIcon />;
}

export function StatusBadge({ scope, status }) {
  const { t } = useI18n();
  return <Badge variant={status === "failed" ? "destructive" : "secondary"}
    className={["active", "success"].includes(status) ? "bg-teal-50 text-teal-900" : undefined}>
    {t(`contract.${scope}.${status}`)}
  </Badge>;
}

export function WorkspaceTabs({ values, value, setValue, disabled }) {
  const { t } = useI18n();
  return <div className="mb-4 flex flex-wrap gap-1 border-b pb-2" aria-label={t("contract.sections")}>
    {values.map(tab => <Button key={tab} type="button" size="sm" disabled={disabled}
      variant={tab === value ? "secondary" : "ghost"} aria-pressed={tab === value} onClick={() => setValue(tab)}>
      {t(`contract.tab.${tab}`)}
    </Button>)}
  </div>;
}

export function CopyButton({ text, label }) {
  const { t } = useI18n();
  const [result, setResult] = useState("");
  return <span className="inline-flex items-center gap-2">
    <Button type="button" size="sm" variant="outline" aria-label={label}
      onClick={async () => {
        try { await navigator.clipboard.writeText(text); setResult("contract.copied"); }
        catch { setResult("contract.copyFailed"); }
      }}>{t("contract.copy")}</Button>
    {result && <span role="status" className="text-xs">{t(result)}</span>}
  </span>;
}
