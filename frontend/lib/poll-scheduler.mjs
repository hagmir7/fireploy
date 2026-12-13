/**
 * @param {(signal: AbortSignal) => Promise<boolean | void>} task
 * @param {(attempt: number) => number} delay
 */
export function startPolling(task, delay) {
  const controller = new AbortController();
  /** @type {ReturnType<typeof setTimeout>} */
  let timer;
  let attempt = 0;

  function schedule() {
    timer = setTimeout(async () => {
      if (controller.signal.aborted) return;
      try {
        if (await task(controller.signal) !== false && !controller.signal.aborted) {
          attempt += 1;
          schedule();
        }
      } catch {
        // Callers decide which request failures may be retried.
      }
    }, delay(attempt));
  }

  schedule();
  return () => {
    controller.abort();
    clearTimeout(timer);
  };
}
