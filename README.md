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

The workspace starts at `/dashboard`. Sections have their own URLs, including `/dashboard/projects`, `/dashboard/templates`, and `/dashboard/dns`. Projects use `/dashboard/projects/<uuid>`, with separate `/deployments` and `/settings` pages. Locale prefixes still apply. Apply the Django migrations before releasing the frontend so existing projects receive their permanent UUIDs.

### GitHub project sources

Create a project using a public GitHub HTTPS URL and a branch. Fireploy clones the source on the Django host. In **Projects → Overview**, use **Clone repository** to retry or initialize an existing project, and **Pull changes** to advance its checkout. The commit shown is the latest successfully synced revision.

Django needs Git on its `PATH`. Sync state and locks live under `GIT_SOURCE_ROOT` (`~/.fireploy-git`), outside the web root. The project overview shows the checkout path. Source sync leaves Composer and publishing to the deployment workflow.

#### Store Git checkouts in project workspaces

Set `GIT_WORKSPACE_CHECKOUTS=True` to place the Git checkout directly in the per-project folder under the user-ID directory created at email verification. On cPanel the path is `/home/sc4agha6919/www/users/<user-id>/<project-slug>/`. On a local Django host, set `LOCAL_WORKSPACE_ROOT` to the directory that contains the user-ID folders. With workspace checkouts disabled, Git continues to use the private root.

Before enabling this on cPanel, have the hosting administrator block HTTP access to the raw checkouts and ignore repository `.htaccess` files in the project folders. This includes the Git metadata and any application source, configuration or secrets. For project folders used for source storage only, an example Apache rule where `www` resolves to `public_html` is:

```apache
<Directory "/home/sc4agha6919/public_html/users/*/*">
    AllowOverride None
    AllowOverrideList None
    Require all denied
</Directory>
```

Apply the protection to every web server and virtual host that can serve the physical directory. Verify that a harmless test file in a project root is inaccessible over HTTP. Then set `GIT_PROJECT_ROOT_HTTP_PROTECTED=True` on cPanel and restart Django. Serving a site from this arrangement requires a server configuration that exposes only the application's public files.

Keep the workspace and `GIT_SOURCE_ROOT` on the same filesystem. Fireploy can install a fresh or existing checkout in a project folder that is empty or contains only cPanel's empty `cgi-bin` directory. It can also move a sole checkout from the previous `source/<source-version>/` layout into the project root. Occupied folders and existing local edits are preserved. Pulls allow unrelated untracked files and stop when the incoming change would overwrite a local file, including ignored files.

If sync reports a storage error, check the specific message on the project overview. The Django process needs Git on its `PATH` and write access to the project workspace and the private `GIT_SOURCE_ROOT` outside the web root. On cPanel, enabling workspace checkouts without confirming server-level protection blocks the clone. After configuring protection and setting `GIT_PROJECT_ROOT_HTTP_PROTECTED=True` in the running Django application's environment, restart Django and retry the sync.

### Default project domains

Set `PLATFORM_DOMAIN` in `backend/.env` to a DNS domain hosted in the configured cPanel account and restart Django. Use a different registered domain from the dashboard and API when serving user-controlled sites. Leave the setting blank to disable default project addresses.

During project creation, choose a label such as `testwebsite`. Fireploy reserves the hostname and appends the template’s document root to the project path for the cPanel mapping. For example, `public` maps the subdomain to `/home/sc4agha6919/www/users/<user-id>/<project-slug>/public`. Leaving the document root blank maps it to the project directory. The Git checkout still uses the project directory. Fireploy waits for the selected public directory to exist before configuring cPanel. Open the project Overview to retry setup or apply a changed template root to an existing default domain.

Keep application internals private. Apply server-level protection to the raw checkout, including when it is reachable through another hostname under the account's shared web root. Allow traffic only to the intended public directory. The domain mapping sets up routing. Publishing, DNS propagation, and TLS readiness are separate.

### Laravel template

In **Templates**, choose the PHP technology and set **Document root** to `public`. Turn on **Requires a MySQL database** if the project uses MySQL. Add these paths under **Required files**, one per line.

```text
artisan
composer.json
composer.lock
.env.example
public/index.php
```

From the checkout root on the hosting account, initialize Laravel after cloning your trusted repository. Use the PHP version and extensions required by your `composer.json`. A configured deployment worker can run these commands as template steps. On an account without a worker, run them in the project's hosting environment.

```bash
if [ ! -e .env ]; then
  (umask 077; cp .env.example .env)
fi
composer install --no-dev --optimize-autoloader --no-interaction
if grep -Eq '^APP_KEY=[[:space:]]*$' .env; then
  php artisan key:generate --force
fi
```

Set `APP_ENV=production`, `APP_DEBUG=false` and `APP_URL` to the HTTPS site URL in the private `.env`. Fireploy writes the selected connection's `DB_*` values before template commands run and preserves the existing `APP_KEY`. If you deploy manually, set the database credentials in the private `.env`. For an app using Vite, run `npm ci` and `npm run build`. Run `php artisan optimize` after completing the environment configuration. Keep credentials and the generated key out of Git and template fields. [Laravel deployment](https://laravel.com/docs/deployment) · [Laravel configuration](https://laravel.com/docs/configuration)

### Project MySQL databases

Open **My databases** to create a MySQL database with a dedicated cPanel user or save an external MySQL connection. When a template requires MySQL, the project wizard lets you choose one of your saved connections or add one on the spot. For an existing project, select and save the connection in **Settings → Project database**, then click **Deploy now**. An external MySQL server must accept connections from the deployment and application host. Managed database creation uses the existing cPanel credentials.

Database passwords are stored encrypted using Django's secret key. Preserve that key across releases and keep existing keys in Django's configured fallback list during rotation. Deployment sets the connection for template commands and writes it to the project's private `.env`. Configure a public subdirectory such as `public` and protect the checkout from HTTP access. This is separate from Django's own database configuration. Before releasing the feature, install `backend/requirements.txt` and apply Django migrations.

### Direct deployments

**Deploy now** starts a separate process for that request using a frozen copy of the template configuration. The page polls that deployment while it runs. Command output appears as it becomes available. The process verifies the source and runtime, runs install, build and post-deploy commands in order, and checks the document root and entry point. Where configured, it applies the default domain root and checks its health URL.

Staff can open the project's **Deployments** tab, choose **Review deployment source**, verify the Git commit or ZIP SHA-256, and click **Approve this revision**. Fireploy saves the exact approval for the project. Project owners can deploy that revision repeatedly. A Git pull that advances the commit or a replacement ZIP requires a new approval. A deployment refuses to run if its approval changes before the process starts.

The existing `DEPLOY_TRUSTED_SOURCES` environment mapping remains available as a fallback for projects without a saved approval. Only approve repositories, working files, and staff-authored template commands you trust to execute as the hosting account.

Git projects must already be cloned into their workspace. ZIP deployments preserve `.env`, `cgi-bin` and the configured writable paths and keep the previous directory in private deployment storage. On cPanel, protect the project root and ensure PHP, Composer or Node is on Django's `PATH`. Click **Deploy now** to supersede old pending jobs and start a fresh deployment.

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

For Django admin CSS and JavaScript on cPanel, run this from the deployed backend directory with its Python environment active:

```bash
DJANGO_STATIC_ROOT=/home/sc4agha6919/api.wecima.blog/static python manage.py collectstatic --noinput
```

cPanel serves that directory at `https://api.wecima.blog/static/`. Repeat collection when backend dependencies or static files change. The default local output is `backend/staticfiles/`.

## Layout

- `frontend/app/[locale]/dashboard/` loads the authenticated workspace.
- `frontend/components/management/` contains the catalog, projects, deployment history and logs, and domain and DNS screens.
- `frontend/lib/` contains the API client, route and query helpers, schemas, validation and polling.
- `frontend/mocks/` and `frontend/tests/` contain the MSW demo and unit and browser tests.
- `backend/hosting/` contains the Django API and migrations.
