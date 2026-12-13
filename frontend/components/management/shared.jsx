"use client";

import { cloneElement, useEffect, useId, useRef, useState } from "react";
import { AlertCircle, CheckCircle2, Inbox, Loader2, RefreshCw, Search, X } from "lucide-react";
import { useI18n } from "@/components/locale-provider";
import { hostingError, hostingRequest } from "@/lib/hosting-api";
import { Button } from "@/components/ui/button";
import { Input as UIInput } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Badge } from "@/components/ui/badge";
import { Card, CardHeader, CardTitle, CardDescription, CardContent } from "@/components/ui/card";
import { Alert, AlertDescription } from "@/components/ui/alert";
import { Skeleton } from "@/components/ui/skeleton";
import { Dialog, DialogContent, DialogHeader, DialogTitle, DialogDescription } from "@/components/ui/dialog";
import { AlertDialog, AlertDialogContent, AlertDialogHeader, AlertDialogTitle, AlertDialogDescription, AlertDialogFooter, AlertDialogAction, AlertDialogCancel } from "@/components/ui/alert-dialog";

export function Field({ label, children, hint, error }) {
  const id = useId();
  const description = [hint && `${id}-hint`, error && `${id}-error`].filter(Boolean).join(" ");
  return <div className="min-w-0 space-y-2"><Label htmlFor={id}>{label}</Label>{cloneElement(children, {
    id, "aria-describedby": description || undefined, "aria-invalid": error ? true : undefined,
  })}{hint && <p id={`${id}-hint`} className="text-[13px] leading-5 text-muted-foreground">{hint}</p>}
    {error && <p id={`${id}-error`} role="alert" className="break-words text-sm text-destructive">{error}</p>}</div>;
}

export function Input({ label, hint, error, ...props }) {
  return <Field label={label} hint={hint} error={error}><UIInput className="h-10 text-base sm:text-[15px]" {...props} /></Field>;
}

export function ResourceSearch({ value, onChange, records = false }) {
  const { t } = useI18n();
  const label = t(records ? "manage.search" : "manage.searchResources");
  return <div className="relative w-full sm:max-w-sm"><Search className="pointer-events-none absolute start-3 top-1/2 size-4 -translate-y-1/2 text-muted-foreground" aria-hidden="true" /><UIInput type="search" aria-label={label} placeholder={label} value={value} onChange={event => onChange(event.target.value)} className="h-10 ps-9 text-base sm:h-9 sm:text-sm" /></div>;
}

export function useCollection(path) {
  const { t } = useI18n();
  const [version, setVersion] = useState(0);
  const [state, setState] = useState({ path, rows: [], loading: true, error: "" });
  useEffect(() => {
    if (!path) return;
    const controller = new AbortController();
    async function load() {
      try {
        const { body } = await hostingRequest(path, { signal: controller.signal });
        const rows = Array.isArray(body) ? body : body.results;
        if (!Array.isArray(rows)) throw new TypeError("Expected a resource list");
        if (!controller.signal.aborted) setState({ path, rows, loading: false, error: "" });
      } catch (error) {
        if (!controller.signal.aborted) setState({ path, rows: [], loading: false, error: hostingError(error, t) });
      }
    }
    load();
    return () => controller.abort();
  }, [path, version, t]);
  function refresh() {
    setState({ path, rows: [], loading: true, error: "" });
    setVersion((value) => value + 1);
  }
  return { ...(state.path === path ? state : { rows: [], loading: true, error: "" }), refresh };
}

export function useOperation(onBusy) {
  const { t } = useI18n();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [fields, setFields] = useState({});
  const pending = useRef(false);
  async function run(operation) {
    if (pending.current) return;
    pending.current = true;
    setBusy(true); onBusy?.(true); setError(""); setNotice(""); setFields({});
    try { await operation(setNotice); }
    catch (error) {
      setFields(error.fields || {});
      setError(hostingError(error, t));
    }
    finally { pending.current = false; setBusy(false); onBusy?.(false); }
  }
  return { busy, error, fields, notice, run, reset: () => { setError(""); setNotice(""); setFields({}); } };
}

export function Feedback({ operation }) {
  const { t } = useI18n();
  return <div aria-live="polite" className="space-y-3">{operation.busy && <p role="status" className="mt-3 flex items-center gap-2 text-sm text-muted-foreground"><Loader2 className="size-4 animate-spin" aria-hidden="true" />{t("manage.working")}</p>}{operation.error && <Alert variant="destructive" className="mt-3"><AlertCircle /><AlertDescription>{operation.error}</AlertDescription></Alert>}{operation.notice && <Alert role="status" className="mt-3 border-teal-200 bg-teal-50 text-teal-900"><CheckCircle2 /><AlertDescription className="text-teal-900">{operation.notice}</AlertDescription></Alert>}</div>;
}

export function ListState({ collection, children, busy = false, emptyKey = "manage.empty" }) {
  const { t } = useI18n();
  if (collection.loading) return <div role="status" aria-label={t("manage.loading")} className="space-y-3 py-2">{[0, 1, 2].map(id => <Skeleton key={id} className="h-16 w-full" />)}</div>;
  if (collection.error) return <Alert variant="destructive"><AlertCircle /><AlertDescription><p>{collection.error}</p><Button size="sm" variant="outline" disabled={busy} onClick={collection.refresh} className="mt-3">{t("common.retry")}</Button></AlertDescription></Alert>;
  if (!collection.rows.length) return <div className="flex flex-col items-center gap-3 rounded-lg border border-dashed py-14 text-center"><span className="rounded-full bg-muted p-3"><Inbox className="size-5 text-muted-foreground" /></span><p className="max-w-xs px-4 text-sm leading-6 text-muted-foreground">{t(emptyKey)}</p></div>;
  return children;
}

export function Panel({ title, description, icon: Icon, collection, busy, actions, children }) {
  const { t, locale } = useI18n();
  return (
    <Card className="min-w-0 gap-0 overflow-hidden py-0 shadow-xs">
      <CardHeader className="grid-rows-1 gap-0 border-b px-3 py-3 [.border-b]:pb-3 sm:px-4">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="flex min-w-0 items-center gap-2.5">
            {Icon && <span className="flex size-8 shrink-0 items-center justify-center rounded-lg border bg-muted/40"><Icon className="size-4 text-primary" aria-hidden="true" /></span>}
            <div className="min-w-0">
              <div className="flex flex-wrap items-center gap-2">
                <CardTitle className="text-base font-semibold leading-6 tracking-tight sm:text-lg"><h2>{title}</h2></CardTitle>
                {collection && !collection.loading && !collection.error && <Badge variant="secondary" className="px-1.5 py-0 text-[11px] font-medium leading-5 tabular-nums">{new Intl.NumberFormat(locale).format(collection.rows.length)}</Badge>}
              </div>
              <CardDescription className="mt-1 max-w-2xl text-sm leading-5">{description}</CardDescription>
            </div>
          </div>
          <div className="flex shrink-0 items-center gap-2">
            {collection && <Button size="sm" variant="outline" disabled={busy || collection.loading} onClick={collection.refresh}><RefreshCw className={collection.loading ? "animate-spin" : ""} aria-hidden="true" /><span className="sr-only sm:not-sr-only">{t("manage.refresh")}</span></Button>}
            {actions}
          </div>
        </div>
      </CardHeader>
      <CardContent className="min-w-0 p-3 sm:p-4">{children}</CardContent>
    </Card>
  );
}

export function EditorDialog({ title, description, busy = false, onClose, children, size = "default", icon: Icon }) {
  const { t, locale } = useI18n();
  const origin = useRef(typeof document === "undefined" ? null : document.activeElement);
  return <Dialog open onOpenChange={open => { if (!open && !busy) onClose(); }}><DialogContent showCloseButton={false} dir={locale === "ar" ? "rtl" : "ltr"} className={`min-w-0 grid-cols-[minmax(0,1fr)] max-h-[85svh] overflow-y-auto overscroll-contain p-5 ${size === "drawer" ? "end-0 top-0! left-auto! h-dvh max-h-dvh! max-w-full! translate-x-0! translate-y-0! content-start rounded-none sm:max-w-md!" : size === "wide" ? "sm:max-w-xl" : "sm:max-w-md"}`} onEscapeKeyDown={event => { if (busy) event.preventDefault(); }} onInteractOutside={event => { if (busy) event.preventDefault(); }} onCloseAutoFocus={event => { event.preventDefault(); if (origin.current?.isConnected) origin.current.focus(); }}><DialogHeader className="min-w-0 pe-9 text-start sm:text-start"><div className="flex min-w-0 items-start gap-3">{Icon && <span className="flex size-9 shrink-0 items-center justify-center rounded-lg border bg-muted/40"><Icon className="size-4 text-primary" aria-hidden="true" /></span>}<div className="min-w-0"><DialogTitle className="text-lg leading-6">{title}</DialogTitle><DialogDescription className="mt-1 break-all text-[13px] leading-5">{description}</DialogDescription></div></div></DialogHeader><Button type="button" size="icon-sm" variant="ghost" className="absolute end-3 top-3" disabled={busy} onClick={onClose}><X /><span className="sr-only">{t("manage.close")}</span></Button>{children}</DialogContent></Dialog>;
}

export function Confirm({ target, busy, onCancel, onConfirm, descriptionKey = "manage.confirmDelete" }) {
  const { t, locale } = useI18n();
  return <AlertDialog open onOpenChange={open => { if (!open && !busy) onCancel(); }}><AlertDialogContent dir={locale === "ar" ? "rtl" : "ltr"}><AlertDialogHeader className="text-start sm:text-start"><AlertDialogTitle>{t("manage.confirmTitle")}</AlertDialogTitle><AlertDialogDescription className="break-words leading-6">{t(descriptionKey, { name: target })}</AlertDialogDescription></AlertDialogHeader><AlertDialogFooter><AlertDialogCancel size="sm" disabled={busy} onClick={onCancel}>{t("manage.cancel")}</AlertDialogCancel><AlertDialogAction size="sm" variant="destructive" disabled={busy} onClick={onConfirm}>{t(busy ? "manage.working" : "manage.delete")}</AlertDialogAction></AlertDialogFooter></AlertDialogContent></AlertDialog>;
}
