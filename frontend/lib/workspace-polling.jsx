"use client";

import { useEffect, useEffectEvent } from "react";
import { startPolling } from "./poll-scheduler.mjs";

export function usePolling(active, task, delay) {
  const run = useEffectEvent(task);
  const nextDelay = useEffectEvent(delay);
  useEffect(() => {
    if (!active) return;
    return startPolling(signal => run(signal), attempt => nextDelay(attempt));
  }, [active]);
}
