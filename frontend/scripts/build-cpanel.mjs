import { spawnSync } from "node:child_process";
import { cpSync, existsSync, rmSync } from "node:fs";
import { basename, join } from "node:path";
import { fileURLToPath } from "node:url";

const frontend = fileURLToPath(new URL("../", import.meta.url));
const cli = join(frontend, "node_modules", "next", "dist", "bin", "next");
const djangoOrigin = process.env.DJANGO_API_ORIGIN?.trim() || "https://api.wecima.blog";
const build = spawnSync(process.execPath, [cli, "build", "--webpack"], {
  cwd: frontend,
  env: {
    ...process.env,
    FIREPLOY_CPANEL_BUILD: "1",
    DJANGO_API_ORIGIN: djangoOrigin,
    NEXT_PUBLIC_API_URL: "/api",
  },
  stdio: "inherit",
});
if (build.error) throw build.error;
if (build.status !== 0) process.exit(build.status ?? 1);

const next = join(frontend, ".next");
const standalone = join(next, "standalone");
cpSync(join(next, "static"), join(standalone, ".next", "static"), { recursive: true });

const publicAssets = join(frontend, "public");
if (existsSync(publicAssets)) {
  cpSync(publicAssets, join(standalone, "public"), {
    recursive: true,
    filter: path => basename(path) !== "mockServiceWorker.js",
  });
}
for (const name of [".env", ".env.production"]) {
  rmSync(join(standalone, name), { force: true });
}
