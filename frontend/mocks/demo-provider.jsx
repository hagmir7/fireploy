"use client";

import { useEffect, useState } from "react";
import { setupWorker } from "msw/browser";
import { useI18n } from "@/components/locale-provider";
import { createDemoHandlers } from "./handlers.mjs";

let startup;
function start() {
  if (!startup) {
    const staff = new URLSearchParams(window.location.search).get("demo") === "staff";
    const worker = setupWorker(...createDemoHandlers({ staff }));
    startup = worker.start({ quiet: true, onUnhandledRequest: "bypass", serviceWorker: { url: "/mockServiceWorker.js" } });
  }
  return startup;
}

export default function DemoProvider({ children }) {
  const { t } = useI18n();
  const [state, setState] = useState("loading");
  useEffect(() => {
    let active = true;
    start().then(
      () => { if (active) setState("ready"); },
      () => { if (active) setState("failed"); },
    );
    return () => { active = false; };
  }, []);

  if (state !== "ready") return <p className="p-4" role="status">{t(state === "loading" ? "manage.loading" : "contract.demoFailed")}</p>;
  return <><div className="bg-amber-50 p-2 text-center text-xs text-amber-950">{t("contract.demo")}</div>{children}</>;
}
