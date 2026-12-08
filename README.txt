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
    api/
      __init__.py
      settings.py
      urls.py
      asgi.py
      wsgi.py
    main/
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
  .\venv\Scripts\python.exe -m django startproject api .
  .\venv\Scripts\python.exe manage.py startapp main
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
  python -m django startproject api .
  python manage.py startapp main
  cd ..
  npx --yes create-next-app@16.5.1 frontend --js --tailwind --eslint --app --no-src-dir --no-react-compiler --no-cache-components --no-agents-md --no-agent-feedback --import-alias "@/*" --use-npm --disable-git --yes

Next, create/replace each source file using SOURCE_CODE.txt, making parent
directories where necessary. Remove the generated frontend/app/page.js and
frontend/app/layout.js because this scaffold uses the locale-aware JSX pages
and root layout under frontend/app/[locale]/.
The generated favicon.ico, public/*.svg and frontend/README.md are unused;
you may remove them. Keep the CSS loader in next.config.mjs: this version of
create-next-app configures Tailwind through @tailwindcss/turbopack.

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

Replace the entire DATABASES assignment in backend/api/settings.py with:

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
