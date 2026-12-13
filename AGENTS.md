# Fireploy project rules

Last updated: 2026-12-13.

## Scope and maintenance

- This file applies to the entire repository. Also read any `AGENTS.md` inside the directory being edited; `frontend/AGENTS.md` contains additional Next.js instructions.
- Follow the user's current instructions when they change an established project decision. Update the affected rules here to reflect the accepted decision.
- **Whenever you change any project file, update this `AGENTS.md` in the same task before finishing.** This includes code, configuration, dependencies, fonts/assets, scripts, and documentation.
- Update the relevant sections when behavior, architecture, commands, versions, environment keys, routes, or conventions change. For changes that do not alter a rule, still add a recent-change entry.
- Keep `Last updated` current and add one dated entry per task under `Recent changes`, with the affected files/areas, a short description, and actual validation performed. Keep the latest 10 entries; the maintained sections describe the complete current rules.
- Keep `README.md`, `README.txt`, `AUTH_SETUP.txt`, `BACKEND_GAPS.md`, `.env.example` files, and `SOURCE_CODE.txt` consistent with applicable changes. Source/configuration files are authoritative; the source bundle is a generated snapshot, not the place to implement changes.
- This is an instruction for contributors and agents, not an automatic file watcher. Do not claim to have automatically tracked edits made outside the task.

## Project structure and stack

- Fireploy.com is a **free hosting platform**. Prioritize its frontend product experience: static HTML/CSS/JavaScript sites, Node.js apps (including React, Next.js and Vue.js), Laravel/WordPress backends, and MySQL/PostgreSQL databases.
- The public homepage is the hosting product landing page, not the Django starter/API demo. Keep marketing copy, metadata, navigation and auth branding consistent in every language; do not invent uptime, customer counts, resource quotas or unsupported features.
- The authenticated dashboard lets users create server-backed projects from templates and keeps device-local drafts isolated by user ID. Verified accounts receive a cPanel workspace directory keyed by Django user ID. My databases lists each owner's managed cPanel MySQL databases and saved external MySQL connections. Staff manage the platform catalog and shared cPanel domains, subdomains, DNS records and MySQL databases. Deploy Now starts a process directly for an approved source. Isolated tenant execution and per-user domain management are unfinished.
- Service definitions live in `frontend/lib/hosting.mjs`; the shared service icon and project composer are in `frontend/components/`. Do not store passwords, tokens or database credentials in draft/browser storage.

- `backend/`: Django project `main`, app `hosting`, SQLite by default or an existing MySQL database via backend environment settings. The local Python virtual environment is at `backend/venv/`.
- `frontend/`: Next.js App Router, JavaScript/JSX, Tailwind CSS, ESLint, self-hosted fonts.
- `frontend/app/[locale]/`: locale-aware pages and root layout. `frontend/messages/` contains the English, Arabic, French, and Spanish dictionaries. `frontend/next.config.mjs` maps public locale routes and `frontend/proxy.js` sets the language cookie.
- `dev.py`: standard-library launcher for both development servers.
- `README.txt`: Windows/Linux setup, generators, general configuration, and MySQL migration notes.
- `AUTH_SETUP.txt`: account flows, OAuth callbacks, email delivery, and deployment configuration.
- `SOURCE_CODE.txt`: complete copy-paste source/configuration snapshot.
- `.tools/`: ignored local tooling and temporary validation artifacts; it is not a required deployment dependency.

Current pinned versions:

| Component | Version/source |
| --- | --- |
| Python | 3.13 tested; setup supports 3.13 or 3.14 |
| Django LTS | 5.2.20 |
| Django REST Framework | 3.18.3 |
| django-cors-headers | 4.9.0 |
| python-dotenv | 1.2.4 |
| django-allauth | 65.23.1, with `headless` and `socialaccount` extras |
| Node.js LTS | 26.14.0, recorded in `.nvmrc` |
| Next.js stable | 16.5.1 |
| React / React DOM | 19.3.1 |
| Tailwind CSS / Turbopack loader / PostCSS plugin | 4.3.3 |
| ESLint | 9.39.5, compatible with the bundled plugins' declared peers |
| Fontsource packages | Inter, Noto Sans Arabic, Tajawal; 5.3.1 |
| Dashboard components | shadcn/ui New York, JavaScript source in `frontend/components/ui/` |
| Radix UI / Lucide React | 1.8.4 / 1.91.0 |
| Component utilities | `cn` 0.5.2, class-variance-authority 0.7.1, tw-animate-css 1.4.0 |
| cPanel HTTP/HTML dependencies | requests 2.34.2, beautifulsoup4 4.15.0 |
| Git checkout lock | filelock 4.5.3 |
| Django MySQL driver | mysqlclient 2.3.2 |
| Project password encryption | cryptography 51.0.1 |

- Check `backend/requirements.txt`, `frontend/package.json`, and `frontend/package-lock.json` for the installed dependency declarations.
- Keep Django and Node on supported LTS lines and Next.js on a stable release. Before a requested upgrade, verify versions from official release sources and check compatibility. Do not upgrade unrelated dependencies during another task.
- Keep all Python dependencies, including the MySQL driver, in `backend/requirements.txt`. Keep npm dependency declarations and the lockfile synchronized; use `npm ci` on existing checkouts.

## Development commands

Run commands from the repository root unless stated otherwise.

Start both servers with hot reload and combined output:

```powershell
# Windows PowerShell
python dev.py
```

```bash
# Linux
python3 dev.py
```

- Frontend: `http://127.0.0.1:3000`.
- API: `http://127.0.0.1:8000/api/`.
- Ctrl+C stops both servers and their child processes. If either server exits, the launcher stops the other.
- The launcher checks ports 3000 and 8000 before starting and exits with a clear message if either is occupied; it does not replace an existing process.
- The launcher uses `backend/venv` automatically. On Windows it prefers `.tools/node-v26.14.0-win-x64/node.exe` when present, otherwise Node from `PATH`.
- Use the same frontend hostname throughout an authentication session. Do not stop or replace a user's existing server merely to run a check.
- Use `npm run build:cpanel` from `frontend/` for hosts whose native Next.js SWC bindings cannot load. The script builds with Webpack and packages the standalone server and static assets for `frontend/server.js`. It builds with same-origin `/api` and the Django destination `https://api.wecima.blog`. A `DJANGO_API_ORIGIN` exported in the build shell overrides the destination.

Backend setup/update, Windows:

```powershell
python -m venv backend/venv
.\backend\venv\Scripts\python.exe -m pip install -r backend/requirements.txt
.\backend\venv\Scripts\python.exe backend/init_env.py
.\backend\venv\Scripts\python.exe backend/manage.py migrate
.\backend\venv\Scripts\python.exe backend/manage.py seed_demo
```

Backend setup/update, Linux:

Install the MySQL client development libraries, compiler tools, pkg-config and
the headers for your Python installation before installing requirements.

```bash
python3 -m venv backend/venv
backend/venv/bin/python -m pip install -r backend/requirements.txt
backend/venv/bin/python backend/init_env.py
backend/venv/bin/python backend/manage.py migrate
backend/venv/bin/python backend/manage.py seed_demo
```

Frontend setup:

```powershell
# Windows; first copy frontend/.env.example to frontend/.env.local if absent.
npm.cmd --prefix frontend ci
```

```bash
# Linux; first copy frontend/.env.example to frontend/.env.local if absent.
npm --prefix frontend ci
```

Do not overwrite an existing environment file. See `README.txt` for complete first-time setup. Direct venv executable paths avoid changing PowerShell activation policy; `npm.cmd` avoids `npm.ps1` execution-policy issues.

## Backend conventions

- Keep Django settings and root URL configuration in `backend/main/`; put starter models, serializers, views, routers, and tests in `backend/hosting/`.
- `hosting.apps.HostingConfig` keeps `label = "main"` to preserve existing migration history, content types, permissions, and `main_*` tables. Use `test hosting` for tests and `makemigrations main` for the internal migration label.
- Use Django ORM and DRF serializers/ViewSets for API data. Validate inputs on the backend even when the frontend validates them.
- Preserve the existing Django User model and user/database records. Do not replace the user model or recreate the database as a shortcut.
- Model changes require migrations. Generate them with `manage.py makemigrations`, inspect them, include them with the change, and apply/test them as appropriate.
- Migration `main.0002_hosting_catalog_and_projects` adds the catalog, project, deployment and domain models. The current Project and Deployment tables are `main_hosting_project` and `main_hosting_deployment` so older databases keep their separate `main_project` and `main_deployment` tables and rows. This migration does not import legacy rows into the current models.
- SQLite is the development default. Set `DB_ENGINE=mysql` with private `MYSQL_*` configuration to use an existing Fireploy database. Use a dedicated database and login, utf8mb4, verified TLS with `MYSQL_SSL_CA` when configured, and strict SQL mode. Review migration plans before applying them. Schema migrations do not transfer existing SQLite data.
- Keep `seed_demo` repeatable. It creates/fetches the `Hello from Django` sample item.
- Keep `CorsMiddleware` before `CommonMiddleware` and preserve the allauth account middleware.
- `/api/health/` reports application liveness. `/api/items/` permits public reads and authenticated writes with session/CSRF protection.
- Items are shared demo data. Add ownership rules before treating them as private user data.
- DNS administration uses `hosting/zone_views.py` and `zone_serializers.py`: staff-only session/CSRF endpoints under `/api/zones/` list zones/records, create/edit/delete records, upsert, set SPF/DMARC, export and bulk edit. Canonical routes end in `/`, with slashless aliases. Edit/delete require a full original `DnsRecord` snapshot matching the URL; conflicts return 409. Keep SOA/apex NS safeguards, serial-pinned bulk operations, and full post-write record/TTL verification in `ZoneEditorService`.
- DNS and hosting integration tests mock cPanel. Staff restrictions, subdomain upstream-error/FQDN checks, and DNS TTL conflict/verification checks are enforced. Post-write DNS verification allows the provider to advance the SOA serial while checking user-managed records and SOA count.
- Subdomain endpoints: `GET/POST /api/subdomains/` and `PATCH /api/subdomains/<fqdn>/docroot/`, with slashless aliases. Require staff sessions and CSRF for mutations because credentials target a shared cPanel account. Reuse `SubdomainService`; validate input before contacting cPanel. Default listings hide addon system subdomains; `include_addon_system=true` includes them.
- Domain APIs require staff/session/CSRF checks and accept canonical trailing-slash routes as well as the original slashless paths. Validate domain/root inputs with serializers before calling the service.
- `GET/POST /api/mysql/databases/` (plus slashless alias) list MySQL databases or create a database, user and privileges through `MySQLService`. Creation returns connection details once with `Cache-Control: no-store, private`. Keep rollback behavior for partially created resources. Passwords are never included in list responses.
- `GET/POST /api/workspace-databases/` uses session authentication, CSRF on writes and owner-scoped access. Managed provisioning uses a generated name and a dedicated MySQL user. External connections accept existing MySQL credentials. The API never returns saved passwords. Keep Django's secret key and configured fallbacks available for decryption.
- `/api/auth/profile` returns `id`, `email`, and `is_staff`. The frontend uses `is_staff` for navigation; backend permissions enforce access independently.
- cPanel credentials are server-only `CPANEL_BASE_URL`, `CPANEL_USERNAME`, `CPANEL_PASSWORD`; absent credentials return 503. Hosting error mapping is 400 validation, 404 missing, 409 duplicate, 502 upstream failure, 504 timeout. Mocked cPanel tests do not verify live provisioning.

## Implemented hosting features and file map

This section describes the accumulated implementation, independently of the rolling recent-change log. Source files remain authoritative.

| Area | Source files | Current behavior |
| --- | --- | --- |
| Django package rename | `backend/main/`, `backend/hosting/apps.py`, `backend/manage.py` | Project package `api` became `main`; app package `main` became `hosting`. Keep internal app label `main`, migration history, legacy tables/content types/permissions and existing data. Settings, URLconf and WSGI/ASGI imports use the renamed packages. No database recreation is needed. |
| Shared hosting APIs | `backend/hosting/views.py`, `serializers.py`, `urls.py` | Staff/session/CSRF-protected domain and subdomain operations, input validation, credential checks and provider error mapping. Health/sample item endpoints retain their separate access rules. |
| DNS administration | `backend/hosting/zone_views.py`, `zone_serializers.py`, `services/zone_editor.py` | Record CRUD, filters, upsert, SPF/DMARC, text export and atomic bulk editing with snapshot/serial checks and post-write verification. |
| MySQL provisioning | `backend/hosting/mysql_views.py`, `services/mysql.py` | List databases or create a database/user with ALL PRIVILEGES. Apply provider prefixes/name limits, generate an omitted password, reject existing objects and roll back newly created objects on failure. |
| Project databases | `backend/hosting/database_views.py`, `database_credentials.py`, `deploy.py`, `frontend/components/management/project-database-field.jsx` | Publish owner-scoped connections at `/dashboard/my-databases` and allow selecting a connection in the wizard or project Settings. A template can require MySQL. Snapshot the connection ID and inject credentials into template commands and the private application environment. Set the template document root to a public subdirectory when deploying with a database. |
| Provider integration | `backend/hosting/services/client.py`, `domains.py`, `subdomains.py`, `exceptions.py` | Reuse the cPanel session/client and service layer; credentials remain in the server environment. Preserve settings and user-authored service code when refactoring. |
| Verified account workspaces | `backend/hosting/signals.py`, `services/workspace.py`, `management/commands/provision_workspace.py` | After email verification or an already-verified signup commits, create the empty `/home/sc4agha6919/www/users/<user-id>/` through cPanel File Manager. An optional `LOCAL_WORKSPACE_ROOT` creates the user directory locally for testing. Attempt both destinations independently and support retry with `manage.py provision_workspace <user-id>`. |
| Hosting catalog and project records | `backend/hosting/models.py`, `views.py`, `serializers.py`, `migrations/` | Catalog APIs are publicly readable with staff-only writes. Project creation assigns a stable per-owner workspace slug. Project and deployment records are scoped to their owner with staff access. Deployments start directly from an approved source. Keep the incomplete per-user domain viewset off the router and preserve the staff domain endpoints and their cPanel aliases. |
| Authenticated dashboard | `frontend/app/[locale]/dashboard/[[...workspace]]/page.jsx`, `frontend/components/dashboard.jsx`, `frontend/components/hosting-workspace.jsx` | Load the protected profile and show the workspace overview, projects and device-local drafts on localized routes. Staff additionally manage the catalog and shared cPanel resources. Project routes use `/dashboard/projects/<uuid>` and tab paths. Use a compact title, fixed desktop sidebar, logical RTL offsets and one visible Fireploy logo. |
| Catalog and project workspace | `frontend/components/management/catalog-panel.jsx`, `projects-panel.jsx`, `backend/hosting/serializers.py` | Staff manage categories, technologies and templates. Template writes can include `deploy_config` with `document_root` and `required_files`. Projects use a configured template and its technology with a public GitHub HTTPS source or a ZIP upload up to 100 MB. Keep build commands outside the dashboard. |
| Project identifiers | `backend/hosting/models.py`, `backend/hosting/views.py`, `backend/hosting/migrations/0003_project_uuid.py`, `frontend/lib/workspace-routes.mjs` | Each project has a unique immutable UUID in API responses. Owner/staff detail routes and actions accept UUIDs and existing numeric IDs. Keep the numeric primary key for relationships and workspace slugs for filesystem paths. Apply migrations before releasing the UUID frontend. |
| GitHub source sync | `backend/hosting/services/git_source.py`, `backend/hosting/views.py`, `frontend/components/management/projects-panel.jsx` | New Git projects attempt a checkout. An authorized `POST /api/projects/<id>/sync-source/` initializes an existing project or pulls with fast-forward semantics. Checkout locks serialize concurrent writes, and sync preserves local edits and reports the last synced commit. With `GIT_WORKSPACE_CHECKOUTS=True`, the Git checkout is the project folder itself at `<workspace>/<user-id>/<project-slug>/`. The next sync can relocate a private checkout into an empty folder or flatten a sole checkout from the previous nested layout. Keep workspace sources inaccessible over HTTP and keep sync separate from publishing. |
| Default project domains | `backend/hosting/services/project_domains.py`, `backend/hosting/views.py`, project wizard and overview | `GET /api/projects/domain-options/` supplies the cPanel-hosted suffix. Project creation optionally reserves a unique `default_subdomain` and appends the template's relative document root to the project folder for cPanel. Keep the Git checkout in the project directory. A nested document root must exist as a directory before provisioning. The owner/staff retry action reconciles an existing mapping only with its recorded cPanel root and verifies the final provider root. DNS, TLS and publishing are separate. |
| Project workflow and deployment logs | `frontend/components/management/project-wizard.jsx`, `projects-panel.jsx`, `deployments-panel.jsx`, `backend/hosting/deploy.py` | The wizard chooses a template, source and name. The API freezes the template snapshot and immediately launches one approved deployment process per project. The dashboard polls running jobs every three to ten seconds and shows plain-text output while commands run. A fresh deployment supersedes historical pending jobs. |
| Owned domains and DNS | `frontend/components/management/owned-domains-panel.jsx`, `domain-zone.jsx`, `mocks/handlers.mjs` | Enable for the demo or for a compatible owner-scoped API via `NEXT_PUBLIC_OWNED_DOMAINS=1`. Keep staff raw cPanel tools at `/cpanel/domains`. Verify TXT proof, show settings, and require the exact listed record type and name for DNS updates and deletes. The current Django gaps are documented in `BACKEND_GAPS.md`. |
| Management screens | `frontend/components/management/` | Shared shadcn panels, searchable resource tables, modal create/edit forms, delete confirmation, loading/empty/error/pending/success feedback, refreshed lists and disabled navigation during writes. |
| Account and branding | `frontend/components/account-menu.jsx`, `brand-link.jsx`, `navigation.jsx` | One rounded avatar dropdown for read-only account settings/security link, language modal and CSRF-protected logout. Keep public-page language controls and localized home links. |
| UI system | `frontend/components.json`, `frontend/components/ui/`, `frontend/app/globals.css` | Official shadcn New York JavaScript components, Radix behavior, Lucide icons, semantic theme tokens and animation utilities. Maintain compact controls, exact existing font stacks and translated/RTL overlays. |
| Request and locale helpers | `frontend/lib/hosting-api.js`, `auth.js`, `i18n/routing.mjs`, `frontend/messages/*.json` | Same-origin session requests, fresh CSRF for mutations, translated errors, exactly four languages, and language changes preserving route/query/fragment. |
| Project drafts | `frontend/components/project-workspace.jsx`, `frontend/lib/hosting.mjs` | Preserve per-user device-local draft validation/save/remove behavior; drafts never create provider resources or contain credentials. |

Hosting API reference (all routes below require staff sessions; mutations require CSRF). Canonical paths end in `/`; slashless aliases remain supported:

| Method | Route | Behavior |
| --- | --- | --- |
| GET, POST | `/api/domains/` | List/add addon domains; create returns 201 when listed or 202 while pending. Refresh before retrying a pending request. |
| PATCH | `/api/domains/<domain>/docroot/` | Change document root. |
| DELETE | `/api/domains/<domain>/` | Remove addon domain configuration. |
| GET, POST | `/api/subdomains/` | List/create subdomains; system addon subdomains are hidden unless `include_addon_system=true`. |
| PATCH | `/api/subdomains/<fqdn>/docroot/` | Change a subdomain document root. |
| GET | `/api/zones/` | List hosted zone names. |
| GET, POST | `/api/zones/<zone>/records/` | Filter/list or add records. |
| PATCH, DELETE | `/api/zones/<zone>/records/<line_index>/` | Edit/remove using the complete original record snapshot. |
| PUT | `/api/zones/<zone>/upsert/` | Create/replace a single unambiguous name/type record. |
| PUT | `/api/zones/<zone>/spf/`, `/api/zones/<zone>/dmarc/` | Set the corresponding TXT policy while preserving unrelated TXT records. |
| GET | `/api/zones/<zone>/export/` | Download a plain-text zone backup. |
| POST | `/api/zones/<zone>/bulk/` | Atomic add/edit/remove; each array allows at most 500 entries and a record cannot be edited/removed twice in one request. |
| GET, POST | `/api/mysql/databases/` | List databases without passwords, or create a database/user and return one-time connection details. |

- DNS writable types are A, AAAA, CNAME, MX, TXT, SRV, CAA and NS. TTL accepts 1..2147483647 seconds; the service/API defaults to 14400 and the dashboard new-record form starts at 300. Existing-record TTLs are preserved unless edited.
- Keep duplicate/CNAME checks, immutable SOA protection, stale-record/TTL detection and serial-pinned bulk writes. Removing apex NS requires explicit API `force=true`; the dashboard does not offer that deletion. Re-read after writes; line indexes are not stable identifiers.
- Dashboard DNS forms use a wider desktop dialog, shrinkable form/fieldset/grid sizing, a wrapping fixed-size monospace TXT editor and a separate TTL section. Long TXT/DKIM previews are visually clamped in tables, but submissions preserve the complete value and original snapshot.
- MySQL connection details remain in component memory, masked by default, until the credential dialog closes or the screen unmounts. Creation responses are private/no-store. Database deletion, standalone database-user administration and per-customer ownership of shared cPanel resources are unfinished.
- Advanced DNS bulk/upsert/SPF/DMARC operations are API features; dashboard forms expose ordinary record CRUD/filter/export. Account settings does not implement profile/email mutations; its password action uses the existing localized reset flow.

## Authentication and security

- Use django-allauth's headless **browser** API for account lifecycle and Google/GitHub OAuth. Reuse its verification, token validation, password hashing, and rate-limit mechanisms.
- Failed-login lockouts are production-only: `backend/main/settings.py` sets `ACCOUNT_RATE_LIMITS = {"login_failed": None} if DEBUG else {}`. Keep general login, signup, reset and other allauth defaults active in both modes. Invalid development passwords still fail normally; do not merely hide a lockout message in the frontend or clear unrelated cache entries. Production (`DEBUG=False`) must retain the original lockout behavior and message.
- Use server-side sessions and HTTP-only cookies. Do not store passwords, session identifiers, or OAuth secrets in browser storage or public configuration.
- Preserve CSRF checks for every mutation, including login, signup, logout, password reset, and OAuth initiation. `frontend/lib/auth.js` obtains a fresh token from `/api/auth/options` before mutations.
- Email verification is mandatory. Login uses email; signup does not require a username.
- Workspace provisioning uses the existing server-only cPanel credentials for `sc4agha6919` and an optional writable local test root. Provision after verification commits and preserve successful email verification when either destination fails. With cPanel credentials and the local root unset, no directories are created.
- Password-reset links expire after one hour and cannot be reused after a successful password change. Password changes invalidate existing sessions.
- Keep reset responses non-disclosing for unknown email addresses. Do not automatically link existing accounts solely because provider emails match.
- Profile access must be enforced by backend permissions, not just frontend redirects. `/api/auth/profile` is authenticated.
- Default email delivery is the console backend: verification/reset links print in the Django terminal. Real delivery requires SMTP configuration.
- Keep Google/GitHub buttons disabled until credentials are configured. Handle provider cancellation, errors, pending verification, and missing-email signup completion.
- Live OAuth verification requires valid external credentials; mocked provider tests do not prove live provider configuration.

Auth API route conventions (no trailing slash):

```text
GET     /api/auth/options
GET     /api/auth/profile
GET     /api/auth/browser/v1/auth/session
DELETE  /api/auth/browser/v1/auth/session
POST    /api/auth/browser/v1/auth/signup
POST    /api/auth/browser/v1/auth/login
POST    /api/auth/browser/v1/auth/email/verify
POST    /api/auth/browser/v1/auth/password/request
POST    /api/auth/browser/v1/auth/password/reset
POST    /api/auth/browser/v1/auth/provider/redirect
POST    /api/auth/browser/v1/auth/provider/signup
```

- An allauth HTTP 401 response may describe a successful transition into a pending flow, such as email verification, or a logged-out session. Inspect `meta.is_authenticated`, `data.flows`, and errors rather than assuming every 401 is a failed submission.
- On sign-in and registration pages, send users with a confirmed session to the localized dashboard. After an HTTP 409 from either form, recheck the session because the browser may have signed in since the page loaded.
- Anonymous access to protected DRF profile/item writes returns HTTP 403 with the current session-auth setup.

## Frontend and proxy conventions

- Use App Router and `.jsx` for components/pages. Keep JavaScript; do not introduce TypeScript without a requested migration.
- Read the relevant installed Next.js guide under `frontend/node_modules/next/dist/docs/` before editing frontend code, as required by `frontend/AGENTS.md`.
- Resource Panel headers use 12px top/bottom padding, 32px icons, 16px mobile/18px desktop titles and 14px descriptions with 20px line height. Override CardHeader bottom spacing with the matching `[.border-b]:pb-3` variant; plain vertical padding does not override its default `[.border-b]:pb-6`.
- The dashboard uses official shadcn/ui New York JavaScript components under `frontend/components/ui/`, configured by `frontend/components.json`; dependencies are pinned in package.json and the lockfile. Use the generated Button/Card/Table/Badge/Input/Label/NativeSelect/Textarea/Dialog/AlertDialog/DropdownMenu/Avatar/Alert/Separator/Skeleton primitives instead of re-creating controls with utility strings. Preserve the local mobile sizing and logical RTL adaptations when adding/updating components.
- At desktop widths (lg, 1024px and above), fix the 224px dashboard sidebar to the logical start edge for the full 100dvh viewport; allow its navigation to scroll and keep its account footer at the bottom. Offset both dashboard content and the top navigation by 14rem using logical spacing. Below lg, keep navigation in normal document flow. Use tight dashboard/panel/table padding without reducing mobile touch targets.
- `frontend/components/account-menu.jsx` uses shadcn DropdownMenu/Avatar for one rounded dashboard top-nav trigger. Settings displays the authenticated email read-only and links to the existing localized password-reset page; language opens a translated modal with explicit Apply/Cancel and preserves the current path/query/hash. Logout reuses `authRequest` for fresh-CSRF session deletion and displays recoverable errors. Public pages keep the existing language selector. Return keyboard focus to the trigger after closing account dialogs; do not store session/profile credentials or locale state in browser storage.
- Reuse `frontend/components/brand-link.jsx` for the Fireploy home logo. Show it once on the dashboard: in the fixed sidebar at desktop widths, or in top navigation on mobile. Do not add a separate Hosting console brand header; that label is only a breadcrumb. Public pages retain their normal single top-nav logo.
- Keep the dashboard page header compact: only the localized title. Account, language and Sign out actions belong in the rounded top-nav account menu. Do not repeat the workspace label, description, account email or home link above the console; the sidebar carries account identity and the logo links home.
- DNS editor dialogs use a wider desktop layout with a responsive name/type row, fixed-sizing wrapping monospace TXT textarea, and a separate TTL section. Keep dialog grid columns, forms and fieldsets shrinkable (`min-w-0`) to prevent long DKIM/TXT values from causing horizontal overflow. Visual wrapping and two-line table previews must not alter saved values or original record snapshots; keep actions reachable on short/mobile screens.
- Dashboard resources use searchable tables with create/edit Dialog forms, AlertDialog deletion confirmation, skeleton loading, and temporary MySQL credential dialogs. Keep overlays translated, direction-aware, keyboard accessible and protected from dismissal during writes. Display provider record snapshots, never reconstruct them from line indexes alone.
- shadcn semantic color/radius tokens and tw-animate-css live in `frontend/app/globals.css`. Preserve the established exact font stacks; the component theme must not replace Fontsource imports or introduce remote fonts. Marketing navigation retains its existing appearance; dashboard navigation hides marketing/sign-in actions and keeps locale switching.
- Dashboard management is in `frontend/components/hosting-workspace.jsx` and `frontend/components/management/`. Use the workspace API client for session/CSRF JSON and multipart requests, and map server validation errors to their fields. Keep Platform catalog, shared cPanel Domains and Databases groups staff-only. Keep Projects and Project drafts distinct and available to both roles.
- Refresh resource lists after mutations and discard DNS editors on refresh; send the original full record snapshot for edits/deletes. Disable section changes during writes. Use an accessible confirmation dialog before deleting domains/records. SOA is read-only and apex NS deletion is unavailable in the UI.
- MySQL connection credentials stay only in component memory, are masked by default, and clear on dismissal or section exit. Never use browser storage or URLs for credentials. The draft composer remains device-local and separate from these real provider resources.
- Keep shared auth UI in `frontend/components/`, auth helpers in `frontend/lib/auth.js`, and the public demo API helper in `frontend/lib/api.js`.
- Auth pages: `/login`, `/register`, `/forgot-password`, `/reset-password`, `/verify-email`, `/complete-signup`, `/auth/callback`, `/dashboard`.
- These are English URLs; Arabic/French/Spanish use the same paths with `/ar`, `/fr`, or `/es` prefixes.
- Use `next/link` and App Router navigation for internal navigation. Use full browser form navigation when initiating OAuth. Do not accept unchecked external redirect targets.
- Wrap components using `useSearchParams` in Suspense where needed for production prerendering.
- Maintain loading, pending, error, empty, and success states; label form inputs, use appropriate autocomplete, and support keyboard navigation and mobile layouts.
- Auth requests use same-origin `/api/auth/` paths through Next.js. Preserve cookie and CSRF transport through the proxy.
- `DJANGO_API_ORIGIN` is the server-only proxy destination and defaults to `http://127.0.0.1:8000` for standard builds. The cPanel build script sets its production defaults explicitly. `NEXT_PUBLIC_API_URL` sets the workspace and sample-data API base, with `/api` recommended for same-origin session access. Validate workspace API responses with Zod in development and log schema paths and issue codes without response values.
- Preserve rewrite ordering: auth paths retain their slashless endpoints; ordinary Django API routes and OAuth callbacks use their required trailing slashes. Preserve `skipTrailingSlashRedirect` behavior to avoid redirect loops.
- OAuth callbacks are registered at the public frontend origin, through `/accounts/google/login/callback/` and `/accounts/github/login/callback/`; see `AUTH_SETUP.txt`.
- Trust forwarded host/protocol headers only behind a trusted proxy. Production configuration must use HTTPS, explicit host/origin allowlists, Secure cookies, and a shared rate-limit cache for multiple backend workers.

## Languages and localized routing

- Support exactly `en` (English), `ar` (العربية), `fr` (Français), and `es` (Español). English is the default and has **no public `/en` prefix**: `/`, `/login`, `/register`, etc.
- Non-English examples: `/ar`, `/ar/login`, `/fr/register`, `/es/forgot-password`. Redirect explicitly requested `/en/...` URLs permanently to the clean English equivalent, retaining the query string.
- Do not auto-redirect clean English URLs based on browser language or a stored preference. The URL determines the page language.
- Use relative Next.js configuration rewrites from clean English URLs to `/en/...` under `app/[locale]` and a relative permanent redirect from explicit `/en/...` URLs. Keep internal paths and upstream listener ports out of public redirects and links. The proxy sets only the language cookie.
- Keep `/api/`, `/accounts/`, Next.js internals, and static assets outside locale routing. OAuth provider callback registrations remain unprefixed.
- Generate local links with `localizedPath` from `frontend/lib/i18n/routing.mjs` or `useI18n().href`. Switching languages must replace an existing prefix and preserve query strings and fragments, including reset/verification keys.
- Set the actual server-rendered `<html lang>` and `dir` in `frontend/app/[locale]/layout.jsx`: Arabic is RTL; English, French, and Spanish are LTR. Use logical alignment/spacing, and isolate emails and user-provided mixed-direction data where appropriate.
- Put interface strings in all four `frontend/messages/*.json` files. Keep keys and interpolation placeholders aligned; do not hardcode new user-facing English strings in components.
- Use the locale provider for translated UI, metadata, loading/success/error states, and navigation. User-authored API content is not automatically translated.
- Auth requests send the active `Accept-Language`; the UI proxy sets the non-secret `django_language` cookie for backend messages and OAuth continuity.
- Preserve Django's `LocaleMiddleware` after `SessionMiddleware` and before `CommonMiddleware`, the four-language allowlist, and `LANGUAGE_CODE="en"`.
- `hosting.adapters.LocalizedHeadlessAdapter` prefixes allauth verification/reset links and provider-error returns for non-English requests. Keep `FRONTEND_URL` as the origin without a locale; the adapter adds the language.
- Test default English behavior, every language, Arabic direction/mobile layout, query preservation, backend localized links, and API/OAuth exclusions when changing locale routing.

## Styling and fonts

- Use Tailwind CSS. The standard build uses the `@tailwindcss/turbopack` loader. The cPanel Webpack build uses `@tailwindcss/postcss` through `frontend/postcss.config.mjs`. Keep `@import "tailwindcss"` in `frontend/app/globals.css` for both.
- Preserve these exact font stacks and their ordering unless the user requests a change:

```css
--font-base: "Inter", "Noto Sans Arabic", "Roobert", "Helvetica Neue", Helvetica, Arial, sans-serif;
--font-display: "Roobert", "Tajawal", "Inter", "Helvetica Neue", Helvetica, Arial, sans-serif;
```

- Body text uses the base stack; headings use the display stack. Tailwind utilities are `font-base`, `font-display`, and `font-sans` (mapped to the base stack).
- Inter, Noto Sans Arabic, and Tajawal are self-hosted through Fontsource imports in `frontend/app/[locale]/layout.jsx`. Preserve Arabic glyph coverage.
- Roobert is referenced as a preferred family; no Roobert font file is supplied. Keep the fallbacks working and use an appropriately licensed file if one is supplied later.
- Preserve the established slate/teal styling and responsive forms unless a redesign is requested.
- Prefer the user's compact layout: 14px body copy, smaller headings, 24-32px main vertical padding, tight form/card spacing, and restrained container widths. Keep mobile controls at least 40px tall and retain 16px mobile input text to avoid focus zoom. Dashboard action buttons use compact widths and 32px minimum height on desktop; dashboard content uses 14px resource-header descriptions, 15px resource names, 16px mobile/18px desktop panel headings, and full-width dashboard content beside the desktop sidebar. Keep navigation targets 40px tall, restrained slate/teal surfaces, and readable Arabic/RTL layouts.

## Environment files and generated files

- Backend keys: `SECRET_KEY`, `DEBUG`, `ALLOWED_HOSTS`, `CORS_ALLOWED_ORIGINS`, `FRONTEND_URL`, `CSRF_TRUSTED_ORIGINS`, Google/GitHub client IDs/secrets, email/SMTP settings, server-only cPanel settings, and `LOCAL_WORKSPACE_ROOT` for optional local testing. Refer to `backend/.env.example` for exact names/defaults.
- `DJANGO_STATIC_ROOT` sets the `collectstatic` destination and defaults to the ignored `backend/staticfiles/` directory. On cPanel, collect into the API domain document root's `static/` directory so its web server serves Django admin assets with `DEBUG=False`.
- `GIT_SOURCE_ROOT` sets private Git state, lock, and default checkout storage on the Django host and defaults to `~/.fireploy-git`. Keep it outside web document roots and user-managed serving paths.
- `GIT_WORKSPACE_CHECKOUTS` uses the project folder itself when enabled. Locally, configure `LOCAL_WORKSPACE_ROOT` to use this mode. Keep the workspace and state on the same filesystem for atomic checkout placement. On cPanel, set `GIT_PROJECT_ROOT_HTTP_PROTECTED=True` only after protecting the full checkout at the server level.
- Git source sync reports distinct errors for missing workspace protection, missing workspace configuration, an invalid state path, write permissions, different filesystems and failure to start Git. Filesystem failures during relocation preserve the last synced revision when the existing checkout remains available.
- Initial checkout placement accepts an empty cPanel `cgi-bin` directory as the sole existing entry and preserves it. Occupied destinations produce a separate error. Pulls allow unrelated untracked files and use Git's no-overwrite-ignore option to protect ignored local files.
- `PLATFORM_DOMAIN` opts into default project subdomains and must be present on the configured cPanel account. Use a distinct registered domain from the dashboard and API for user-controlled sites.
- Staff approve a specific Git commit or ZIP SHA-256 with `GET/POST /api/projects/<uuid>/deployment-approval/`. The review identifies the current source, and approval stores its exact digest on the project. The deployment record pins that digest before launching. `DEPLOY_TRUSTED_SOURCES` remains an environment fallback for projects without saved approval. Approve only sources, working files and templates trusted to execute on the hosting account.
- Django database keys are `DB_ENGINE` (`sqlite` or `mysql`), `MYSQL_DATABASE`, `MYSQL_USER`, `MYSQL_PASSWORD`, `MYSQL_HOST`, `MYSQL_PORT` and optional `MYSQL_SSL_CA`. Keep application database credentials separate from cPanel settings.
- Frontend keys: `NEXT_PUBLIC_API_URL`, server-only `DJANGO_API_ORIGIN`, `NEXT_PUBLIC_OWNED_DOMAINS` and demo-only `NEXT_PUBLIC_WORKSPACE_DEMO`. The demo command generates its MSW worker and keeps build output in `.next-demo/`. Refer to `frontend/.env.example` and `README.md`.
- Add new configuration keys to the matching example file and document them. Keep secrets out of source, logs, screenshots, and the source bundle.
- `backend/init_env.py` creates a random secret only when `.env` is absent. Preserve existing user values when adding missing configuration.
- Never hand-edit dependency internals, the venv, `node_modules`, generated build output, or the SQLite file to implement a feature.
- Do not commit local `.env` files, credentials, `venv/`, `node_modules/`, `.next/`, SQLite files, `.tools/`, uploaded archives in `project_uploads/`, or transient test artifacts.
- When refreshing `SOURCE_CODE.txt`, include current project source/configuration and `AGENTS.md`; omit the bundle itself, local environment files, secrets, dependencies, database files, build output, and temporary tooling. Avoid recursive self-embedding.
- Preserve the generated blocks in `frontend/AGENTS.md`; Next.js may regenerate them. Put durable project-wide rules here.

## Validation and completion

- Run checks appropriate to the changed behavior. Do not create tests for prose-only changes or checks that merely repeat an implementation. For documentation changes, verify links, paths, commands, and consistency.
- Backend changes: run Django system checks and affected tests; for authentication/security changes, exercise the relevant permission, CSRF, session, reset-token, and OAuth cases.
- Frontend changes: run ESLint and a production build as appropriate. Check visible UI behavior and responsiveness for significant form/layout changes.
- Before broader or repeated validation, identify a new change, failure, or unresolved concern that justifies it.

```powershell
# Windows, from project root
.\backend\venv\Scripts\python.exe backend/manage.py check
.\backend\venv\Scripts\python.exe backend/manage.py test hosting
npm.cmd --prefix frontend run lint
npm.cmd --prefix frontend test
npm.cmd --prefix frontend run build
```

```bash
# Linux, from project root
backend/venv/bin/python backend/manage.py check
backend/venv/bin/python backend/manage.py test hosting
npm --prefix frontend run lint
npm --prefix frontend test
npm --prefix frontend run build
```

- Use the configured Node LTS for frontend checks; prepend the workspace-local Node directory to `PATH` on Windows if using that installation.
- Backend coverage is in `backend/hosting/tests.py`, `test_auth.py`, `test_subdomains.py`, `test_zones.py`, and `test_management.py`. Temporary Playwright helpers under `.tools/` are local artifacts, not guaranteed checkout dependencies.
- `frontend/tests/i18n.test.mjs` uses Node's built-in test runner to check locale URL behavior and completeness of translation dictionaries; it needs no additional test dependency.
- Workspace checks include `npm --prefix frontend run typecheck`, `npm --prefix frontend test` and `npm --prefix frontend run test:e2e`. Playwright runs against the MSW demo on port 3137, separate from the regular development server.
- `frontend/tests/hosting.test.mjs` checks supported hosting categories and validation of persisted project drafts. Browser checks of workspace controls can mock account APIs; report that distinction and never claim such checks provisioned resources or verified live authentication.
- Never claim a test passed without running it. Distinguish tested browser flows, mocked OAuth responses, and unverified external credentials/delivery.
- Remove only temporary data/processes created by the task; preserve user data and existing running services.
- Finish by reporting what changed, checks performed, and any remaining setup requirements. Make the mandatory documentation update before that final response.

## Recent changes

| Date | Area | Change | Validation |
| --- | --- | --- | --- |
| 2026-12-13 | Project MySQL, template catalog, deployment, migration, dashboard, guides | Create owner-scoped managed MySQL databases, save external connections and apply the selected credentials during deployment. | Applied local migration 0005 and preserved five users and one project. All 72 Django tests, frontend lint, typecheck, unit tests, the managed-to-external browser scenario and the cPanel build passed. |
| 2026-12-13 | Deployment approvals, staff dashboard, migration, tests, guides | Save exact Git or ZIP source approvals from the staff deployment screen, pin the revision at launch and retain the environment fallback. | Applied migration 0004 to local SQLite and verified existing project records. All 70 Django tests, frontend lint, typecheck, unit tests and the staff approval browser scenario passed. |
| 2026-12-13 | Direct deployment launcher, incremental logs, tests, guides, snapshot | Start deployments directly from the API and display command output during execution. Supersede old pending jobs on the next approved start. | Verified there is no cPanel schedule from the interrupted action. All 69 Django tests, lint, typecheck, frontend unit tests, the direct-start browser test and the cPanel build passed. A real subprocess and isolated SQLite database verified immediate Running status, live output and successful publication. No migration was needed. |
| 2026-12-13 | Deployment queue worker, template steps, cPanel setup, tests, snapshot | Added a scheduled worker for approved Git and ZIP sources using frozen template configurations. Added workspace checks, command output and final deployment status. | Django checks and all 68 tests passed. Worker tests verified snapshot ordering, ZIP publication, Git revision approval and preservation of an existing .env. No migration was needed. Verified the cPanel backend and Python paths read-only. |
| 2026-12-13 | Django static settings, cPanel admin, deployment guides, snapshot | Configure the static collection root and restore production admin assets. | Django check and all 66 tests passed. Collected and published the matching Django 5.2.20 admin assets on cPanel. Verified all seven stylesheet and script requests from the live admin sign-in page returned HTTP 200 and matched the collected files. |
| 2026-12-13 | Template document roots, cPanel mapping, Laravel guide, snapshot | Use the template's relative public directory for default subdomains and reconcile existing mappings. Document Laravel environment, Composer, and key setup. | Verified the live laragon.wecima.blog document root ends in /public. All 66 Django tests, lint, typecheck, frontend unit tests and the Git browser scenario passed. No migration was needed. |
| 2026-12-13 | Git checkout placement, conflict feedback, guide, snapshot | Allow cPanel's empty `cgi-bin` directory during clone and relocation, and allow non-overlapping untracked files during pull. | Confirmed the empty `cgi-bin` was the sole entry in the affected cPanel project. Django system checks and all 66 tests passed, including checkout placement and ignored-file collision protection. Frontend lint and unit tests passed. |
| 2026-12-13 | Dashboard routes, project API and migration, tests, guides, snapshot | Added section URLs and UUID project and tab URLs. Backfilled existing projects while preserving numeric API routes and owner/staff access. | Applied the local SQLite migration and preserved existing IDs and slugs. Verified unique UUIDs for two pre-existing projects in an isolated migration. All 66 Django tests, frontend lint, typecheck, unit tests, six Playwright cases and the cPanel build passed. Standalone browser checks covered direct links, refresh, French locale and malformed UUIDs. |
| 2026-12-13 | Git storage diagnostics, translations, guide, snapshot | Report why Git could not use project storage and retain existing checkout status after a failed relocation. | Django system checks and all 66 tests passed, including protection, permissions and cross-filesystem cases. Frontend lint and unit tests passed. |
| 2026-12-13 | Git checkout placement, cPanel settings, project demo, guides, snapshot | Clone directly into the existing project folder, support safe relocation of old checkouts, and require full project-root HTTP protection on cPanel. | Django system checks and all 65 tests passed. Git fixture covered relocation, local edits, conflicting files, repository identity and fast-forward pull. Frontend lint, unit tests and the project browser check passed. |
