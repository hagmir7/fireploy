# Fireploy

Fireploy is a Django and Next.js hosting dashboard. The workspace includes a template catalog, project creation and deployment history, and a domain and DNS console for compatible APIs.

## Run locally

Use Python 3.13 or 3.14 and Node.js 26.14.0.
On Debian or Ubuntu, install `build-essential`, `pkg-config`, `default-libmysqlclient-dev`, and the development headers for your Python installation before installing the backend requirements.

```bash
python3 -m venv backend/venv
backend/venv/bin/python -m pip install -r backend/requirements.txt
backend/venv/bin/python backend/init_env.py
backend/venv/bin/python backend/manage.py migrate
npm --prefix frontend ci
python3 dev.py
```

Open [Fireploy on localhost](http://127.0.0.1:3000). Use an existing staff account to manage templates, categories, technologies, and the shared cPanel tools. See [setup and deployment configuration](README.txt) and [authentication setup](AUTH_SETUP.txt) for Windows commands, email verification, OAuth, and provider credentials.

## API configuration

Copy `frontend/.env.example` to `frontend/.env.local` if you need to override the defaults.

| Variable | Default | Purpose |
| --- | --- | --- |
| `NEXT_PUBLIC_API_URL` | `/api` | Workspace API base. The relative default keeps cookies and CSRF on the frontend origin. |
| `DJANGO_API_ORIGIN` | `http://127.0.0.1:8000` locally, `https://api.wecima.blog` for cPanel builds | Server-side proxy destination for Django API and authentication requests. |
| `NEXT_PUBLIC_OWNED_DOMAINS` | `0` | Set to `1` when the configured API exposes the owner-scoped domain and DNS contract. |
| `NEXT_PUBLIC_WORKSPACE_DEMO` | Off | Development-only flag set by the demo script. |

Backend cPanel credentials stay in `backend/.env`. Set `LOCAL_WORKSPACE_ROOT` there to enable a local copy of workspace directories. The backend and API limitations are listed in [BACKEND_GAPS.md](BACKEND_GAPS.md).

### GitHub project sources

Create a project using a public GitHub HTTPS URL and a branch. Fireploy clones the source on the Django host. In **Projects → Overview**, use **Clone repository** to retry or initialize an existing project, and **Pull changes** to advance its checkout. The commit shown is the latest successfully synced revision.

Django needs Git on its `PATH`. By default, checkouts, sync state, and locks live under `GIT_SOURCE_ROOT` (`~/.fireploy-git`), outside the web root. In the project overview, copy the **Private Git checkout** path to open the cloned files in the Django host’s terminal. The **Hosting directory** is where published files go. Source sync leaves Composer and publishing to the deployment workflow.

#### Store Git checkouts in project workspaces

On cPanel the workspace path is `/home/sc4agha6919/www/users/<user-id>/<project-slug>/source/<source-version>/`. On a local Django host, set `LOCAL_WORKSPACE_ROOT` to the directory that contains the user-ID folders.

Before enabling this on cPanel, have the hosting administrator block HTTP access to each project’s `source` tree in the server configuration and ignore all repository `.htaccess` files there. For example, where `www` resolves to `public_html`, an Apache rule for the physical path is:

```apache
<Directory "/home/sc4agha6919/public_html/users/*/*/source">
    AllowOverride None
    AllowOverrideList None
    Require all denied
</Directory>
```

Apply the protection to every web server and virtual host that can serve the physical directory. Verify that a harmless test file under a project's `source` directory is inaccessible over HTTP before enabling the setting. Keep that directory out of site document roots.

Set `GIT_WORKSPACE_CHECKOUTS=True` in Django’s `backend/.env`, then restart Django. Keep the workspace and `GIT_SOURCE_ROOT` on the same filesystem so Git checkouts can move atomically. Subsequent syncs use the workspace path. For existing projects, **Pull changes** moves the checkout on its next sync, including any local edits. Sync state and locks stay under `GIT_SOURCE_ROOT`.

### Default project domains

Set `PLATFORM_DOMAIN` in `backend/.env` to a DNS domain hosted in the configured cPanel account and restart Django. Use a different registered domain from the dashboard and API when serving user-controlled sites. Leave the setting blank to disable default project addresses.

During project creation, choose a label such as `testwebsite`. Fireploy reserves the hostname and asks cPanel to map it to the project's `published/` directory plus the template's document root. A Laravel template with a `public` document root points to `www/users/<user-id>/<project-slug>/published/public`. Open the project Overview to retry incomplete cPanel setup. cPanel routing, DNS and TLS must be available before serving traffic, and the publish directory needs site files before it can display the application.

### Django application database

SQLite is the local default. The backend requirements install the MySQL driver. To use an existing MySQL server, set `DB_ENGINE=mysql` and the `MYSQL_*` settings in `backend/.env`. `MYSQL_SSL_CA` enables server identity verification for TLS. Review the migration plan before applying migrations and restart Django after changing the environment. See [MySQL setup](README.txt) for the migration commands.

Existing SQLite accounts and projects require a separate data migration.

## Demo without Django

```bash
npm --prefix frontend run dev:demo -- --hostname 127.0.0.1 --port 3137
```

Open the [member demo](http://127.0.0.1:3137/dashboard) or the [staff demo](http://127.0.0.1:3137/dashboard?demo=staff). MSW handles the requests in the browser. A reload resets the demo data. The first TXT verification attempt simulates propagation, and the deployment demo moves through pending, running, and successful states.

## Checks

```bash
npm --prefix frontend run lint
npm --prefix frontend run typecheck
npm --prefix frontend test
npm --prefix frontend run build
cd frontend
npx playwright install chromium
npm run test:e2e
```

Playwright starts the demo on port 3137. The typecheck covers the workspace contract, response schemas and polling scheduler in the project's JavaScript stack.

## Build on cPanel

If Next.js reports a missing glibc version and falls back to WebAssembly, use the Webpack build from `frontend/`:

```bash
npm ci --include=dev
npm run build:cpanel
```

The build packages the standalone server, CSS, JavaScript, fonts, and public assets. It uses the frontend's same-origin `/api` path and proxies Django requests to `https://api.wecima.blog`. To target a different server, export `DJANGO_API_ORIGIN` in the shell before building. Next.js stores the destination in the build, so changing an environment variable in the Node.js app settings requires a rebuild. Use `server.js` as the startup file and restart the app after a successful build.

For the `wecima.blog` test deployment, use the API at `https://api.wecima.blog`:

```bash
DJANGO_API_ORIGIN=https://api.wecima.blog NEXT_PUBLIC_API_URL=/api npm run build:cpanel
```

Django's frontend origin for verification and password reset links is `FRONTEND_URL=https://wecima.blog`. Keep `wecima.blog` and `api.wecima.blog` in Django's host allowlist as appropriate for direct and proxied requests, and trust `https://wecima.blog` for CSRF.

## Layout

- `frontend/app/[locale]/dashboard/` loads the authenticated workspace.
- `frontend/components/management/` contains the catalog, projects, deployment history and logs, and domain and DNS screens.
- `frontend/lib/` contains the API client, route and query helpers, schemas, validation and polling.
- `frontend/mocks/` and `frontend/tests/` contain the MSW demo and unit and browser tests.
- `backend/hosting/` contains the Django API and migrations.
