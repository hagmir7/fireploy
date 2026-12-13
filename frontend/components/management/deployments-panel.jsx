"use client";

import { useEffect, useRef, useState } from "react";
import { Button } from "@/components/ui/button";
import { useI18n } from "@/components/locale-provider";
import { hostingRequest, hostingError } from "@/lib/hosting-api";
import { deploymentDelay, itemRoute, plainLogs, queryRoute, routes } from "@/lib/workspace-contract.mjs";
import { usePolling } from "@/lib/workspace-polling";
import { EditorDialog, Feedback, ListState, useCollection, useOperation } from "./shared";
import { CopyButton, StatusBadge } from "./workspace-controls";

function LogViewer({ deployment }) {
  const { t } = useI18n();
  const [paused, setPaused] = useState(false);
  const [wrapped, setWrapped] = useState(false);
  const view = useRef(null);
  const text = plainLogs(deployment.logs);
  useEffect(() => {
    if (!paused && view.current) view.current.scrollTop = view.current.scrollHeight;
  }, [text, paused]);

  function download() {
    const url = URL.createObjectURL(new Blob([text], { type: "text/plain" }));
    const link = document.createElement("a");
    link.href = url;
    link.download = `deployment-${deployment.id}.log`;
    link.click();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
  }

  return <div className="min-w-0 space-y-3">
    <div className="flex flex-wrap items-center gap-2">
      <StatusBadge scope="deploy" status={deployment.status} />
      {deployment.source_ref && <code dir="ltr" title={deployment.source_ref}>{deployment.source_ref.slice(0, 8)}</code>}
      <Button size="sm" variant="outline" aria-pressed={paused} onClick={() => setPaused(!paused)}>
        {t(paused ? "contract.resume" : "contract.pause")}
      </Button>
      <Button size="sm" variant="outline" aria-pressed={wrapped} onClick={() => setWrapped(!wrapped)}>{t("contract.wrap")}</Button>
      <CopyButton text={text} />
      <Button size="sm" variant="outline" onClick={download}>{t("contract.download")}</Button>
    </div>
    <pre ref={view} dir="ltr" tabIndex={0} aria-label={t("contract.logs")}
      className={`h-56 overflow-auto rounded-lg bg-slate-950 p-4 text-xs leading-6 text-slate-100 ${wrapped ? "whitespace-pre-wrap break-all" : ""}`}>
      {text || t("contract.noLogs")}
    </pre>
    <details className="rounded-md border p-3">
      <summary className="cursor-pointer text-sm font-medium">{t("contract.snapshot")}</summary>
      <pre dir="ltr" className="mt-2 max-h-52 overflow-auto whitespace-pre-wrap break-all text-xs">
        {JSON.stringify(deployment.config_snapshot, null, 2)}
      </pre>
    </details>
  </div>;
}

export default function DeploymentsPanel({ project, projectUuid, canApprove, autoDeploy, onBusy }) {
  const { t, locale } = useI18n();
  const path = queryRoute(routes.deployments, { project });
  const history = useCollection(path);
  const [updated, setUpdated] = useState(null);
  const [selectedId, setSelectedId] = useState(null);
  const [pollError, setPollError] = useState("");
  const [review, setReview] = useState(null);
  const operation = useOperation(onBusy);
  const rows = updated ?? history.rows;
  const selected = rows.find(row => row.id === selectedId) || rows[0];
  const active = rows.some(row => row.status === "running");
  usePolling(active, async signal => {
    try {
      const { body } = await hostingRequest(path, { signal });
      if (signal.aborted) return false;
      const next = Array.isArray(body) ? body : body.results;
      setUpdated(next);
      setPollError("");
      return next.some(row => row.status === "running");
    } catch (error) {
      if (!signal.aborted) setPollError(hostingError(error, t));
    }
  }, deploymentDelay);

  function deploy() {
    operation.run(async notice => {
      const { body } = await hostingRequest(routes.deployments, { method: "POST", data: { project } });
      setUpdated(current => [body, ...(current ?? history.rows).filter(row => row.id !== body.id)]);
      setSelectedId(body.id);
      if (body.status === "running") notice(t("contract.deployStarted"));
    });
  }

  const approvalPath = `${itemRoute(routes.projects, projectUuid)}deployment-approval/`;

  function reviewSource() {
    operation.run(async () => {
      const { body } = await hostingRequest(approvalPath);
      setReview(body);
    });
  }

  function approveSource(event) {
    event.preventDefault();
    operation.run(async notice => {
      await hostingRequest(approvalPath, { method: "POST", data: { revision: review.revision } });
      setReview(null);
      notice(t("contract.sourceApproved"));
    });
  }

  return <div className="min-w-0 space-y-3">
    {autoDeploy && !rows.length && <p className="text-sm text-muted-foreground">{t("contract.deployReady")}</p>}
    <div className="flex flex-wrap gap-2">
      <Button size="sm" disabled={operation.busy || active || history.loading} onClick={deploy}>{t("contract.deployNow")}</Button>
      {canApprove && <Button size="sm" variant="outline" disabled={operation.busy || active} onClick={reviewSource}>
        {t("contract.reviewSource")}
      </Button>}
      <Button size="sm" variant="outline" disabled={operation.busy} onClick={() => {
        setUpdated(null); setPollError(""); history.refresh();
      }}>{t("manage.refresh")}</Button>
    </div>
    {review ? <EditorDialog title={t("contract.reviewSource")} description={t("contract.sourceReviewHint")}
      busy={operation.busy} onClose={() => { setReview(null); operation.reset(); }}>
      <form onSubmit={approveSource} className="space-y-4">
        <div className="rounded-md bg-muted p-3 text-sm" dir="ltr">
          {review.commit_url ? <a href={review.commit_url} target="_blank" rel="noopener noreferrer"
            className="break-all font-mono underline">{review.revision}</a> :
            <code className="block break-all">{review.revision}</code>}
        </div>
        <Feedback operation={operation} />
        {review.approved ? <p role="status" className="text-sm">{t("contract.sourceApproved")}</p> :
          <Button type="submit" size="sm" disabled={operation.busy}>{t("contract.approveSource")}</Button>}
      </form>
    </EditorDialog> : <Feedback operation={operation} />}
    {pollError && <p role="alert" className="text-sm text-destructive">{pollError}</p>}
    <ListState collection={{ ...history, rows }}>
      <div className="grid min-w-0 gap-3 lg:grid-cols-[minmax(12rem,1fr)_minmax(0,3fr)]">
        <ul className="space-y-1">
          {rows.map(row => <li key={row.id}><Button size="sm" variant={row.id === selected?.id ? "secondary" : "ghost"}
            className="h-auto w-full flex-wrap justify-between" onClick={() => setSelectedId(row.id)}>
            <span>{new Date(row.date).toLocaleString(locale)}</span><StatusBadge scope="deploy" status={row.status} />
          </Button></li>)}
        </ul>
        {selected && <LogViewer key={itemRoute(routes.deployments, selected.id)} deployment={selected} />}
      </div>
    </ListState>
  </div>;
}
