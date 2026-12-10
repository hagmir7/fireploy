Fireploy.com: free hosting platform frontend + Django API
=======================================

Authentication: see AUTH_SETUP.txt for email login/registration, verification,
Google/GitHub OAuth credentials, password reset and SMTP settings.
The public frontend now presents Fireploy's free hosting services: static sites,
Node.js apps (React, Next.js, Vue.js), Laravel/WordPress backends, and MySQL /
PostgreSQL databases. It includes an interactive service preview, hosting cards,
signup calls to action, FAQs and a project workspace in all four languages.
Workspace projects are device-local drafts grouped by the authenticated user ID.
Actual application deployment and database provisioning are not implemented.
Contributors and agents: read AGENTS.md for project rules and the requirement
to update those rules and the change record with every project change.

Languages: English is the default at / (no /en prefix). Arabic uses /ar,
French /fr, and Spanish /es. The language switcher keeps the current page and
query parameters. Arabic uses right-to-left layout. For example:
  /login       English
  /ar/login    Arabic
  /fr/login    French
  /es/login    Spanish

Translations live in frontend/messages/*.json. Locale pages and the root layout
live in frontend/app/[locale]/. Routing is handled by frontend/proxy.js.
Run npm --prefix frontend test (npm.cmd on Windows) for routing/dictionary checks.

Versions verified on December 8, 2026:
- Django 5.2.20: latest patch of the latest released Django LTS series (5.2).
- Node.js 26.14.0: latest LTS release (Lithium).
- Next.js 16.5.1: current stable release; create-next-app is pinned to 16.5.1.
- Also installed: DRF 3.18.3, django-cors-headers 4.9.0, python-dotenv 1.2.4,
  React 19.3.1, Tailwind CSS 4.3.3, ESLint 9.39.5.
  ESLint 9 is selected to match the peer support of Next's bundled plugins.

Sources:
https://www.djangoproject.com/download/
https://nodejs.org/dist/index.json
https://registry.npmjs.org/next/latest
https://nextjs.org/docs/app/api-reference/cli/create-next-app

Use Python 3.13 or 3.14 with venv support. The scaffold was tested with Python
3.13. Node 26.14.0 was downloaded and checksum-verified locally under .tools/
for validation; it does not replace the system Node installation.

The project is already created. Use section A to set it up on another machine.
Use section B only to recreate the project from an empty directory.
SOURCE_CODE.txt contains complete, copy-paste-ready contents of all project
source/configuration files, including the initial migration and empty package
initializers. Generated dependencies, database, secrets, and build output are
created by the commands below. The npm lockfile is supplied at
frontend/package-lock.json; preserve it and use npm ci for repeatable installs.

Structure
---------
<project_root>/
  .gitignore
  .nvmrc
  dev.py
  README.txt
  SOURCE_CODE.txt
  backend/
    venv/                         generated local Python environment
    .env                          generated local secret and development settings
    .env.example
    requirements.txt
    init_env.py
    manage.py
    db.sqlite3                    generated development database
    main/
      __init__.py
      settings.py
      urls.py
      asgi.py
      wsgi.py
    hosting/
      __init__.py
      admin.py
      apps.py
      models.py
      serializers.py
      views.py
      urls.py
      tests.py
      migrations/
        __init__.py
        0001_initial.py
      management/
        __init__.py
        commands/
          __init__.py
          seed_demo.py
  frontend/
    .env.local                    copied from .env.example
    .env.example
    .gitignore
    package.json
    package-lock.json
    next.config.mjs
    eslint.config.mjs
    jsconfig.json
    app/
      globals.css
      [locale]/
        layout.jsx
        page.jsx
        login/page.jsx
        register/page.jsx
        forgot-password/page.jsx
        reset-password/page.jsx
        verify-email/page.jsx
        complete-signup/page.jsx
        auth/callback/page.jsx
        dashboard/page.jsx
    messages/                     en.json, ar.json, fr.json, es.json
    proxy.js                      public locale routing
    components/                   shared auth, navigation, locale and hosting UI
      project-workspace.jsx       device-local project draft composer
      service-icon.jsx            hosting service icons
    lib/
      api.js
      auth.js
      hosting.mjs                 supported services and draft validation
      i18n/                       locale routing and dictionary loaders

A. Set up the existing scaffold
------------------------------
Prerequisites: install Python 3.13 or 3.14, plus Node.js 26.14.0. If you use
a version manager, the optional commands are:

Windows, with nvm-windows already installed:
  nvm install 26.14.0
  nvm use 26.14.0

Linux, with nvm already installed in your shell:
  nvm install 26.14.0
  nvm use 26.14.0

Alternatively install the selected version from:
https://nodejs.org/dist/v26.14.0/
nvm-windows: https://github.com/coreybutler/nvm-windows
nvm for Linux: https://github.com/nvm-sh/nvm

Windows PowerShell: start in <project_root>, then run in order:

  node --version
  python --version
  python -m venv backend/venv
  .\backend\venv\Scripts\python.exe -m pip install -r backend/requirements.txt
  Set-Location backend
  .\venv\Scripts\python.exe init_env.py
  .\venv\Scripts\python.exe manage.py migrate
  .\venv\Scripts\python.exe manage.py seed_demo
  .\venv\Scripts\python.exe manage.py check
  .\venv\Scripts\python.exe manage.py test
  Set-Location ../frontend
  if (-not (Test-Path -LiteralPath .env.local)) { Copy-Item .env.example .env.local }
  npm.cmd ci
  npm.cmd run lint
  npm.cmd run build
  Set-Location ..

Using the venv's Python directly avoids PowerShell activation-policy changes.
Optional activation, if your policy allows it: .\backend\venv\Scripts\Activate.ps1
Use npm.cmd and npx.cmd in PowerShell to avoid npm.ps1 execution-policy issues.

Linux Bash: start in <project_root>, then run in order:

  node --version
  python3 --version
  python3 -m venv backend/venv
  source backend/venv/bin/activate
  python -m pip install -r backend/requirements.txt
  cd backend
  python init_env.py
  python manage.py migrate
  python manage.py seed_demo
  python manage.py check
  python manage.py test
  cd ../frontend
  test -f .env.local || cp .env.example .env.local
  npm ci
  npm run lint
  npm run build
  cd ..

On Debian/Ubuntu, if venv support is missing, install the venv package matching
your Python interpreter (for example python3-venv for the system python3).
Do not copy an existing venv or node_modules directory between operating systems.

B. Recreate from an empty directory
----------------------------------
These commands show the generator steps in order. Do not run startproject or
create-next-app over the scaffold that already exists.
Python and Node prerequisites are the same as section A.

Windows PowerShell:

  New-Item -ItemType Directory fireploy
  Set-Location fireploy
  New-Item -ItemType Directory backend
  python -m venv backend/venv
  .\backend\venv\Scripts\python.exe -m pip install Django==5.2.20 djangorestframework==3.18.3 django-cors-headers==4.9.0 python-dotenv==1.2.4
  Set-Location backend
  .\venv\Scripts\python.exe -m django startproject main .
  .\venv\Scripts\python.exe manage.py startapp hosting
  Set-Location ..
  npx.cmd --yes create-next-app@16.5.1 frontend --js --tailwind --eslint --app --no-src-dir --no-react-compiler --no-cache-components --no-agents-md --no-agent-feedback --import-alias "@/*" --use-npm --disable-git --yes

Linux Bash:

  mkdir fireploy
  cd fireploy
  mkdir backend
  python3 -m venv backend/venv
  source backend/venv/bin/activate
  python -m pip install Django==5.2.20 djangorestframework==3.18.3 django-cors-headers==4.9.0 python-dotenv==1.2.4
  cd backend
  python -m django startproject main .
  python manage.py startapp hosting
  cd ..
  npx --yes create-next-app@16.5.1 frontend --js --tailwind --eslint --app --no-src-dir --no-react-compiler --no-cache-components --no-agents-md --no-agent-feedback --import-alias "@/*" --use-npm --disable-git --yes

Next, create/replace each source file using SOURCE_CODE.txt, making parent
directories where necessary. Remove the generated frontend/app/page.js and
frontend/app/layout.js because this scaffold uses the locale-aware JSX pages
and root layout under frontend/app/[locale]/.
The generated favicon.ico, public/*.svg and frontend/README.md are unused;
you may remove them. Keep the CSS loader in next.config.mjs: this version of
create-next-app configures Tailwind through @tailwindcss/turbopack.

The Django project package is main; the application package is hosting.
HostingConfig retains the internal app label "main" for existing migration
records, content types, permissions and main_item tables. Use test hosting
for the test package and makemigrations main for the migration app label.
No database changes are required for this package rename.

The initial migration is supplied. Run section A from <project_root> to finish
setup. If you did not copy the supplied frontend/package-lock.json, first run
npm install inside frontend to generate it, then use section A. If you choose
to omit the supplied migration, run manage.py makemigrations main after
init_env.py and before migrate. For future model edits, always generate and
commit new migrations.

C. Environment configuration
----------------------------
backend/init_env.py generates backend/.env with a random SECRET_KEY. It
preserves an existing file. Development settings are:

  SECRET_KEY=<random value generated by init_env.py>
  DEBUG=True
  ALLOWED_HOSTS=localhost,127.0.0.1
  CORS_ALLOWED_ORIGINS=http://localhost:3000,http://127.0.0.1:3000

DEBUG is parsed as a boolean; comma-separated lists are stripped of whitespace.
System environment variables take precedence over values from backend/.env.
CorsMiddleware is before CommonMiddleware and applies only to /api/ routes.

frontend/.env.local:

  NEXT_PUBLIC_API_URL=http://127.0.0.1:8000/api

This is the API base URL, including /api, without an endpoint suffix. The client
helper accepts paths such as items/ and health/. NEXT_PUBLIC_ values are public
browser configuration. Restart the Next.js dev server after editing .env.local;
rebuild a production frontend to change its embedded URL. If using a different
frontend origin or port, add the exact origin to CORS_ALLOWED_ORIGINS and restart
Django. The frontend makes browser requests, so the API URL must be reachable
from the browser's machine.

API routes (keep the trailing slash):
  GET                     /api/health/       {"status":"ok"}
  GET, POST               /api/items/
  GET, PUT, PATCH, DELETE  /api/items/<id>/
  GET                     /api/             browsable router index
  /admin/                                   Django admin

The sample Item ViewSet permits public reads and authenticated writes using
session cookies and CSRF protection. Items remain shared demo data; add ownership
rules for private data. The admin retains Django's session/CSRF protection.
The health endpoint reports application liveness.

D. Switching development SQLite to MySQL
----------------------------------------
SQLite requires no separate database server. To switch, provision a MySQL
database and user, install mysqlclient in the backend venv, and record that
dependency in requirements.txt. Example, using the active venv:

  python -m pip install "mysqlclient>=2.2.1,<3"

On Windows without venv activation, use .\venv\Scripts\python.exe instead.
mysqlclient may require native development libraries and compiler tools on
Linux, or a compatible wheel/build environment on Windows.

Add these values to backend/.env, replacing the example password:

  MYSQL_DATABASE=fireploy
  MYSQL_USER=fireploy
  MYSQL_PASSWORD=replace-with-your-database-password
  MYSQL_HOST=127.0.0.1
  MYSQL_PORT=3306

Replace the entire DATABASES assignment in backend/main/settings.py with:

  DATABASES = {
      "default": {
          "ENGINE": "django.db.backends.mysql",
          "NAME": os.environ["MYSQL_DATABASE"],
          "USER": os.environ["MYSQL_USER"],
          "PASSWORD": os.environ["MYSQL_PASSWORD"],
          "HOST": os.environ.get("MYSQL_HOST", "127.0.0.1"),
          "PORT": os.environ.get("MYSQL_PORT", "3306"),
          "OPTIONS": {"charset": "utf8mb4"},
      },
  }

Then run python manage.py migrate and python manage.py seed_demo. Migrations
create the schema in MySQL; existing SQLite data needs a separate export/import.
Configure the database with utf8mb4 and strict SQL mode. See Django's MySQL notes:
https://docs.djangoproject.com/en/5.2/ref/databases/#mysql-notes

E. Run both servers, then test the connection
--------------------------------------------
Start both servers with one command from <project_root>:

Windows PowerShell:

  python dev.py

Linux Bash:

  python3 dev.py

The launcher uses backend/venv automatically and uses the downloaded Node LTS
under .tools/ on Windows when available; otherwise it uses node from PATH.
Both servers keep their development reloaders. Output is prefixed with the
server name. Ctrl+C stops both servers and their child processes. If either
server exits, the launcher also stops the other server.

Alternatively, run them individually as follows.
Open two terminals at <project_root>. Stop each server with Ctrl+C.

Windows PowerShell, terminal 1:

  Set-Location backend
  .\venv\Scripts\python.exe manage.py runserver 127.0.0.1:8000

Windows PowerShell, terminal 2:

  Set-Location frontend
  npm.cmd run dev -- --hostname 127.0.0.1 --port 3000

Linux Bash, terminal 1:

  cd backend
  ./venv/bin/python manage.py runserver 127.0.0.1:8000

Linux Bash, terminal 2:

  cd frontend
  npm run dev -- --hostname 127.0.0.1 --port 3000

Quick API checks in a third terminal, Windows PowerShell:

  Invoke-RestMethod http://127.0.0.1:8000/api/health/
  Invoke-RestMethod http://127.0.0.1:8000/api/items/

Linux Bash:

  curl -fsS http://127.0.0.1:8000/api/health/
  curl -fsS http://127.0.0.1:8000/api/items/

Open http://127.0.0.1:3000 for the hosting landing page. The service selector
updates the project preview, signup links open registration, and FAQs expand.
Sign in to open the workspace and save/remove project drafts on this device.
The original sample API remains available through /api/health/ and /api/items/;
use the API commands above to test it directly. Item writes require login and
a CSRF token. The landing page itself does not depend on the sample item API.

Subdomain API (shared cPanel account)
------------------------------------
Staff users can manage subdomains using a Django session. Obtain a CSRF token
from GET /api/auth/options and send X-CSRFToken with POST and PATCH requests.
Ordinary users and anonymous requests receive 403. These operations affect the
configured shared cPanel account; no per-user subdomain ownership is implemented.

  GET   /api/subdomains/
  POST  /api/subdomains/
  PATCH /api/subdomains/<fqdn>/docroot/

Slashless aliases are supported. GET returns {"count": N, "results": [...]}.
Each result contains fqdn, label, rootdomain and docroot. Addon-domain system
subdomains are hidden by default; use ?include_addon_system=true to include them.

Create JSON:
  {"label": "blog", "rootdomain": "example.com", "docroot": "public_html/blog"}
Only label is required. rootdomain defaults to the cPanel main domain; docroot
defaults to public_html/<fqdn>. A verified creation returns 201 and the subdomain.
Edit-root JSON:
  {"docroot": "public_html/blog-v2"}
PATCH returns 200 with the updated subdomain and a detail message. Document roots
are relative to the cPanel home directory; traversal paths are rejected.

Errors: 400 invalid input, 403 permission/CSRF failure, 404 missing subdomain,
409 duplicate, 502 provider failure, 503 missing credentials, 504 provider timeout.
A timed-out mutation may still have completed; list before retrying creation.

Set CPANEL_BASE_URL (HTTPS cPanel origin), CPANEL_USERNAME and CPANEL_PASSWORD in
backend/.env. See backend/.env.example. Keep credentials server-side and out of
source control. requirements.txt includes requests and beautifulsoup4 for the
existing cPanel client. No database migrations are required for these endpoints.
Validation uses mocked cPanel calls; live account connectivity is not verified.

DNS Zone Editor API (staff only)
--------------------------------
Uses the same private CPANEL_BASE_URL, CPANEL_USERNAME and CPANEL_PASSWORD as
subdomain administration. A staff session is required on every endpoint; send
X-CSRFToken from GET /api/auth/options for POST, PUT, PATCH and DELETE.
Canonical URLs below have trailing slashes; slashless aliases also work.

  GET    /api/zones/                              list zone names
  GET    /api/zones/<zone>/records/               list records
  POST   /api/zones/<zone>/records/               add a record (201)
  PATCH  /api/zones/<zone>/records/<line_index>/  edit a record (200)
  DELETE /api/zones/<zone>/records/<line_index>/  delete a record (204)
  PUT    /api/zones/<zone>/upsert/                create or replace (200)
  PUT    /api/zones/<zone>/spf/                   replace the SPF TXT policy
  PUT    /api/zones/<zone>/dmarc/                 replace the DMARC TXT policy
  GET    /api/zones/<zone>/export/                download a text zone backup
  POST   /api/zones/<zone>/bulk/                  atomic add/edit/remove

Zone/record lists return {"count": N, "results": [...]}. Filter records with
?type=A&name=blog. Names accept @, relative labels, or fully qualified names.
Supported writable types: A, AAAA, CNAME, MX, TXT, SRV, CAA and NS. TTL defaults
to 14400 and must be 1..2147483647. Create/upsert JSON examples:

  {"name":"blog", "type":"A", "data":"192.0.2.1", "ttl":300}
  {"name":"@", "type":"AAAA", "data":"2001:db8::1"}
  {"name":"www", "type":"CNAME", "data":"example.com."}
  {"name":"@", "type":"MX", "data":"10 mail.example.com."}
  {"name":"@", "type":"TXT", "data":"google-site-verification=abc"}
  {"name":"_sip._tcp", "type":"SRV", "data":"10 5 5060 sip.example.com."}
  {"name":"@", "type":"CAA", "data":["0","issue","letsencrypt.org"]}
  {"name":"delegated", "type":"NS", "data":"ns.example.com."}

Data accepts a string or list of strings. TXT is chunked by the existing
service. Absolute DNS targets should end with a dot as in the examples.
Each returned record includes zone, line_index, name, type, ttl, data (an array),
plus the display fields label and value. For edit/delete, send the full record
from your last list response as "record". Example PATCH for line_index 3:

  {
    "record": {
      "zone":"example.com", "line_index":3, "name":"blog.example.com.",
      "type":"A", "ttl":300, "data":["192.0.2.1"]
    },
    "ttl":600, "data":"192.0.2.2"
  }

At least one of name, data or ttl is required for PATCH; record type cannot be
changed by PATCH. DELETE JSON is {"record": <full record>, "force": false}.
The URL line_index and snapshot zone must match the record. Never cache line
indexes across writes: reload the records after every mutation. A changed or
missing snapshot returns 409. SOA edits/deletes are refused. Apex NS removal is
refused unless force=true; it is still available only to staff.

SPF PUT JSON: {"value":"v=spf1 +a +mx ~all", "ttl":300}
DMARC PUT JSON: {"value":"v=DMARC1; p=quarantine; rua=mailto:you@example.com"}
These preserve unrelated TXT records. Upsert refuses ambiguous multi-record
sets; use explicit edits/bulk operations instead.

Bulk POST JSON (each array is optional, but at least one must be non-empty):
  {
    "add":[{"name":"api", "type":"A", "data":"192.0.2.2", "ttl":300}],
    "edit":[{"record": <full record>, "ttl":600}],
    "remove":[<another full record>],
    "force":false
  }
Replace angle-bracket placeholders with record objects. A record may be edited
or removed only once per request. Each array is limited to 500 entries. Bulk
passes all operations through one service call pinned to the current SOA serial
and returns the resulting record list. Export a backup before larger changes.
Writes verify the complete expected record set including TTLs. HTTP 409 means a
conflict/duplicate: reload and review before retrying. Other statuses match the
subdomain API (400, 403, 404, 502, 503, 504). After an upstream error, re-read the
zone before retrying because a mutation may already have completed.

These endpoints edit the configured provider's zone. Public DNS changes depend
on authoritative nameservers and resolver caches. Tests mock provider calls;
live repeated-parameter handling and real DNS changes have not been verified.
