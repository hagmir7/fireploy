import { spawn, spawnSync } from "node:child_process";
import { mkdirSync } from "node:fs";

mkdirSync("public", { recursive: true });
const generated = spawnSync(process.execPath, ["node_modules/msw/cli/index.js", "init", "public", "--no-save"], { stdio: "inherit" });
if (generated.status !== 0) process.exit(generated.status || 1);
const next = spawn(process.execPath, ["node_modules/next/dist/bin/next", "dev", ...process.argv.slice(2)], {
  stdio: "inherit",
  env: { ...process.env, NEXT_PUBLIC_WORKSPACE_DEMO: "1" },
});
for (const signal of ["SIGTERM", "SIGINT"]) process.on(signal, () => next.kill(signal));
next.on("exit", code => { process.exitCode = code || 0; });
