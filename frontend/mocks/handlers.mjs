import { http, HttpResponse } from "msw";
import { DNS_TYPES, SUBDOMAIN_PATTERN, validateDns, validGitUrl, validRedirect } from "../lib/workspace-contract.mjs";

export function createDemoHandlers({ staff = false } = {}) {
  const user = { id: 1, email: staff ? "staff@example.test" : "member@example.test", is_staff: staff };
  const now = () => new Date().toISOString();
  const categories = [{ id: 1, name: "Frontend", icon: "Globe2", description: "Web interfaces" }];
  const technologies = [{ id: 1, name: "Node.js", description: "JavaScript runtime" },
    { id: 2, name: "PHP", description: "PHP runtime" }];
  const templates = [{ id: 1, name: "Static site", category: 1, technology: 1, icon: "FileCode",
    description: "A simple HTML project", deploy_config: { document_root: "", required_files: ["index.html"] } },
  { id: 2, name: "Laravel", category: 1, technology: 2, icon: "FileCode",
    description: "A PHP application", deploy_config: { document_root: "public", required_files: ["artisan"], requires_database: true } }];
  const projects = [];
  const workspaceDatabases = [];
  const deployments = [];
  const domains = [];
  const cpanel = [];
  const records = new Map();
  const settings = new Map();
  const attempts = new Map();
  let sequence = 2;
  let signedIn = true;

  const json = (value, status = 200) => HttpResponse.json(value, { status });
  const empty = () => new HttpResponse(null, { status: 204 });
  const fail = (status, detail) => json({ detail }, status);
  const missing = () => fail(404, "Resource not found.");
  const nextId = () => ++sequence;
  const find = (rows, id) => rows.find(row => String(row.id) === String(id));
  const findProject = identifier => projects.find(row => row.uuid === identifier || String(row.id) === String(identifier));
  const drop = (rows, row) => rows.splice(rows.indexOf(row), 1);
  const byName = (rows, data, id) => rows.some(row => row.name === data.name && row.id !== id);
  const configDefault = { force_https: true, www_redirect: "keep", redirect_url: "", php_version: "" };

  function templateRow(row) {
    return { ...row, category_name: find(categories, row.category)?.name || "", technology_name: find(technologies, row.technology)?.name || "" };
  }
  function projectRow(row) {
    return { ...row, template_name: find(templates, row.template)?.name || null, technology_name: find(technologies, row.technology)?.name || "" };
  }

  function catalog(path, rows, serialize = row => row, linked = () => false) {
    function valid(data, id) {
      if (!data.name?.trim()) return json({ name: ["Enter a name."] }, 400);
      if (byName(rows, data, id)) return json({ name: ["A record with this name already exists."] }, 400);
      if (path === "templates" && !find(categories, data.category)) return json({ category: ["Select a category."] }, 400);
      if (path === "templates" && !find(technologies, data.technology)) return json({ technology: ["Select a technology."] }, 400);
      return null;
    }
    return [
      http.get(`/api/${path}/`, ({ request }) => {
        const query = new URL(request.url).searchParams;
        const list = rows.filter(row => ["category", "technology"].every(key => !query.has(key) || String(row[key]) === query.get(key)));
        return json(list.map(serialize));
      }),
      http.post(`/api/${path}/`, async ({ request }) => {
        if (!staff) return fail(403, "Staff permission required.");
        const data = await request.json();
        const error = valid(data);
        if (error) return error;
        const row = { description: "", icon: "", ...data, id: nextId() };
        rows.push(row);
        return json(serialize(row), 201);
      }),
      http.all(`/api/${path}/:id/`, async ({ params, request }) => {
        const row = find(rows, params.id);
        if (!row) return missing();
        if (request.method === "GET") return json(serialize(row));
        if (!staff) return fail(403, "Staff permission required.");
        if (request.method === "DELETE") {
          if (linked(row.id)) return fail(409, "This catalog item is still in use.");
          drop(rows, row);
          return empty();
        }
        const data = { ...row, ...await request.json() };
        const error = valid(data, row.id);
        if (error) return error;
        Object.assign(row, data);
        return json(serialize(row));
      }),
    ];
  }

  function domainRow(row) {
    return { ...row, parent_name: find(domains, row.parent)?.name || null,
      verification_record: row.kind === "addon" && row.status !== "active"
        ? { type: "TXT", name: `_fireploy-verify.${row.name}`, value: `demo-${row.id}-verification` } : null };
  }
  function deploymentRow(row) {
    const age = Date.now() - Date.parse(row.date);
    const status = age < 3500 ? "running" : "success";
    const logs = status === "running" ? "\x1b[36mPreparing workspace\x1b[0m\n" : "Preparing workspace\nDeployment complete";
    return { ...row, status, logs, source_ref: status === "success" ? "ad37e580fad24a32" : "" };
  }

  function zoneRecord(domain, data) {
    const field = validateDns(data);
    if (field) return { error: json({ [field]: ["Enter a valid DNS value."] }, 400) };
    const label = data.name.replace(/\.$/, "");
    const name = data.name === "@" ? `${domain.name}.` :
      data.name.endsWith(".") ? data.name : `${label}.${domain.name}.`;
    return { row: { type: data.type, name, value: data.value, ttl: Number(data.ttl),
      priority: data.type === "MX" ? Number(data.priority) : null, editable: true } };
  }

  return [
    http.all("/api/*", ({ request }) => {
      const path = new URL(request.url).pathname;
      if (!signedIn && !path.startsWith("/api/auth/") &&
        !(request.method === "GET" && /^\/api\/(templates|technologies|template-categories)\//.test(path))) {
        return fail(401, "Sign in first.");
      }
    }),
    http.get("/api/auth/options", () => json({ csrfToken: "demo-csrf", providers: { google: false, github: false } })),
    http.get("/api/auth/profile", () => signedIn ? json(user) : fail(403, "Sign in first.")),
    http.get("/api/auth/browser/v1/auth/session", () => json({ meta: { is_authenticated: signedIn }, data: { user } }, signedIn ? 200 : 401)),
    http.delete("/api/auth/browser/v1/auth/session", () => { signedIn = false; return json({ meta: { is_authenticated: false } }, 401); }),
    http.post("/api/auth/browser/v1/auth/login", () => { signedIn = true; return json({ meta: { is_authenticated: true }, data: { user } }); }),
    ...catalog("template-categories", categories, row => row, id => templates.some(row => row.category === id)),
    ...catalog("technologies", technologies, row => row, id => templates.some(row => row.technology === id) || projects.some(row => row.technology === id)),
    ...catalog("templates", templates, templateRow, id => projects.some(row => row.template === id)),
    http.get("/api/workspace-databases/", () => json({ results: workspaceDatabases })),
    http.post("/api/workspace-databases/", async ({ request }) => {
      const { label, kind, host, port, name, username } = await request.json();
      if (!label || workspaceDatabases.some(row => row.label === label)) return json({ label: ["Choose another label."] }, 400);
      const id = nextId();
      const row = { id, label, kind, host: host || "localhost", port: Number(port || 3306),
        name: name || `demo_db_${id}`, username: username || `demo_db_${id}` };
      workspaceDatabases.push(row);
      return json(row, 201);
    }),
    http.get("/api/projects/domain-options/", () => json({ platform_domain: "sites.example.test" })),
    http.get("/api/projects/", () => json({ results: projects.map(projectRow) })),
    http.post("/api/projects/", async ({ request }) => {
      const multipart = request.headers.get("content-type")?.includes("multipart");
      const data = multipart ? Object.fromEntries(await request.formData()) : await request.json();
      const template = find(templates, data.template);
      if (!template) return json({ template: ["Select a template."] }, 400);
      const database = find(workspaceDatabases, data.database);
      if (!database && template.deploy_config?.requires_database) return json({ database: ["Choose a database."] }, 400);
      if (!data.name?.trim() || byName(projects, data)) return json({ name: ["Enter a unique name."] }, 400);
      if (data.source_type === "git" && !validGitUrl(data.git_url || "")) return json({ git_url: ["Use a public GitHub HTTPS URL."] }, 400);
      if (data.source_type === "upload" && !data.source_archive?.name?.toLowerCase().endsWith(".zip")) return json({ source_archive: ["Upload a ZIP file."] }, 400);
      const domain = data.default_subdomain ? `${data.default_subdomain}.sites.example.test` : "";
      if (domain && (!SUBDOMAIN_PATTERN.test(data.default_subdomain) || projects.some(row => row.domain === domain))) {
        return json({ default_subdomain: ["Choose another subdomain."] }, 400);
      }
      const id = nextId();
      const publicRoot = template.deploy_config?.document_root?.split("/").filter(part => part && part !== ".").join("/");
      const row = { id, uuid: crypto.randomUUID(), name: data.name, slug: `project-${id}`, owner: user.id, technology: template.technology,
        template: template.id, database: database?.id ?? null, database_required: !!template.deploy_config?.requires_database,
        source_type: data.source_type, source_archive: data.source_archive?.name || null,
        git_url: data.git_url || "", git_branch: data.git_branch || "main", domain, status: "draft",
        docroot: domain ? [`www/users/${user.id}/project-${id}`, publicRoot].filter(Boolean).join("/") : "",
        default_domain_status: domain ? "active" : null,
        created_at: now(), updated_at: now(),
        git_sync: data.source_type === "git" ? {
          revision: "a11ce001".padEnd(40, "0"), error: "", checkout: `www/users/${user.id}/project-${id}`,
        } : null };
      projects.unshift(row);
      return json(projectRow(row), 201);
    }),
    http.post("/api/projects/:id/sync-source/", ({ params }) => {
      const row = findProject(params.id);
      if (!row) return missing();
      if (row.source_type !== "git") return fail(400, "Only Git projects can sync source code.");
      row.git_sync = { ...row.git_sync, revision: "a11ce002".padEnd(40, "0"), error: "" };
      return json(row.git_sync);
    }),
    http.all("/api/projects/:id/deployment-approval/", async ({ params, request }) => {
      if (!staff) return fail(403, "Staff access is required.");
      const row = findProject(params.id);
      if (!row) return missing();
      const revision = row.source_type === "git" ? row.git_sync?.revision : row.id.toString(16).padStart(64, "0");
      if (!revision) return fail(400, "Clone the repository before reviewing it.");
      if (request.method === "POST") {
        const body = await request.json();
        if (body.revision !== revision) return fail(400, "The source changed after you opened the review.");
        row.approved_deployment_source = revision;
      }
      const commit_url = row.source_type === "git" ? `${row.git_url.replace(/\.git$/, "")}/commit/${revision}` : undefined;
      return json({ revision, commit_url, approved: row.approved_deployment_source === revision });
    }),
    http.all("/api/projects/:id/", async ({ params, request }) => {
      const row = findProject(params.id);
      if (!row) return missing();
      if (request.method === "DELETE") {
        drop(projects, row);
        for (const domain of domains) if (domain.project === row.id) domain.project = null;
        return empty();
      }
      if (request.method === "PATCH") {
        const data = await request.json();
        if ("name" in data) {
          if (!data.name?.trim() || byName(projects, data, row.id)) return json({ name: ["Enter a unique name."] }, 400);
          row.name = data.name;
        }
        if ("database" in data) {
          const database = find(workspaceDatabases, data.database);
          if (!database && (row.database_required || data.database !== null)) return json({ database: ["Choose a database."] }, 400);
          row.database = database?.id ?? null;
        }
        row.updated_at = now();
      }
      return json(projectRow(row));
    }),
    http.get("/api/deployments/", ({ request }) => {
      const project = new URL(request.url).searchParams.get("project");
      return json(deployments.filter(row => !project || String(row.project) === project).map(deploymentRow));
    }),
    http.post("/api/deployments/", async ({ request }) => {
      const { project } = await request.json();
      const row = find(projects, project);
      if (!row) return json({ project: ["Select a project."] }, 400);
      if (deployments.some(job => job.project === row.id && deploymentRow(job).status !== "success")) return fail(409, "A deployment is already running.");
      const deployment = { id: nextId(), project: row.id, date: now(), config_snapshot: find(templates, row.template)?.deploy_config || {} };
      deployments.unshift(deployment);
      return json(deploymentRow(deployment), 201);
    }),
    http.get("/api/domains/", ({ request }) => {
      const query = new URL(request.url).searchParams;
      return json({ results: domains.filter(row => ["kind", "status"].every(key => !query.has(key) || row[key] === query.get(key))).map(domainRow) });
    }),
    http.post("/api/domains/", async ({ request }) => {
      const data = await request.json();
      if (domains.length >= 5) return fail(400, "Domain limit reached.");
      if (!data.name?.includes(".") || byName(domains, data)) return json({ name: ["Enter a unique domain name."] }, 400);
      const parent = find(domains, data.parent);
      if (data.parent && (!parent || parent.kind !== "addon" || parent.status !== "active")) return json({ parent: ["Use an active addon domain."] }, 400);
      const project = find(projects, data.project);
      const row = { id: nextId(), name: data.name, parent: parent?.id ?? null, project: project?.id ?? null,
        kind: parent ? "subdomain" : "addon", status: parent ? "provisioning" : "pending",
        docroot: project ? `www/users/${user.id}/${project.slug}` : "", created_at: now(),
        verified_at: parent ? now() : null };
      domains.unshift(row);
      return json(domainRow(row), parent ? 202 : 201);
    }),
    http.post("/api/domains/:id/verify/", ({ params }) => {
      const row = find(domains, params.id);
      if (!row) return missing();
      if (row.status === "active") return json(domainRow(row));
      const attempt = (attempts.get(row.id) || 0) + 1;
      attempts.set(row.id, attempt);
      if (row.kind === "addon" && attempt === 1) return fail(400, "TXT record not found yet.");
      if (row.kind === "addon" && attempt === 2) {
        row.status = "provisioning";
        return json(domainRow(row), 202);
      }
      row.status = "active";
      row.verified_at = now();
      return json(domainRow(row));
    }),
    http.all("/api/domains/:id/config/", async ({ params, request }) => {
      const row = find(domains, params.id);
      if (!row) return missing();
      const config = settings.get(row.id) || configDefault;
      if (request.method === "GET") return json(config);
      const data = { ...config, ...await request.json() };
      if (!validRedirect(data.redirect_url)) return json({ redirect_url: ["Use a valid HTTP or HTTPS URL."] }, 400);
      settings.set(row.id, data);
      return json(data);
    }),
    http.all("/api/domains/:id/zone/", async ({ params, request }) => {
      const row = find(domains, params.id);
      if (!row) return missing();
      if (row.kind !== "addon") return fail(400, "Use the parent's zone.");
      if (row.status !== "active") return fail(409, "Activate the domain first.");
      if (!records.has(row.id)) records.set(row.id, [{
        line: nextId(), type: "NS", name: `${row.name}.`, value: "ns1.example.test.", ttl: 14400, priority: null, editable: false,
      }]);
      const list = records.get(row.id);
      if (request.method === "GET") return json({ domain: row.name, count: list.length, results: list });
      const result = zoneRecord(row, await request.json());
      if (result.error) return result.error;
      if (list.some(record => record.name === result.row.name && record.type === result.row.type && record.value === result.row.value)) return fail(409, "Record already exists.");
      list.push({ ...result.row, line: nextId() });
      return json({ detail: "Record added." }, 201);
    }),
    http.all("/api/domains/:id/zone/:line/", async ({ params, request }) => {
      const row = find(domains, params.id);
      if (!row) return missing();
      if (row.kind !== "addon") return fail(400, "Use the parent's zone.");
      if (row.status !== "active") return fail(409, "Activate the domain first.");
      const list = records.get(row.id) || [];
      const record = list.find(item => String(item.line) === params.line);
      if (!record) return missing();
      if (!record.editable || !DNS_TYPES.includes(record.type)) return fail(400, "Record is read-only.");
      if (request.method === "DELETE") {
        const query = new URL(request.url).searchParams;
        if (query.get("type") !== record.type || query.get("name") !== record.name) return missing();
        drop(list, record);
        return empty();
      }
      const data = await request.json();
      if (data.expect_type !== record.type || data.expect_name !== record.name) return missing();
      const result = zoneRecord(row, data);
      if (result.error) return result.error;
      Object.assign(record, result.row);
      return json({ detail: "Record updated." });
    }),
    http.all("/api/domains/:id/", async ({ params, request }) => {
      const row = find(domains, params.id);
      if (!row) return missing();
      if (request.method === "DELETE") {
        if (domains.some(domain => domain.parent === row.id)) return fail(409, "Delete its subdomains first.");
        drop(domains, row);
        return empty();
      }
      if (request.method === "PATCH") {
        const data = await request.json();
        const project = find(projects, data.project);
        if (data.project !== null && !project) return json({ project: ["Select a project."] }, 400);
        row.project = project?.id ?? null;
        row.docroot = project ? `www/users/${user.id}/${project.slug}` : "";
      }
      return json(domainRow(row));
    }),
    http.all("/api/cpanel/domains", async ({ request }) => {
      if (!staff) return fail(403, "Staff permission required.");
      if (request.method === "GET") return json({ count: cpanel.length, results: cpanel });
      const data = await request.json();
      if (cpanel.some(row => row.domain === data.domain)) return fail(409, "Domain already exists.");
      cpanel.push({ domain: data.domain, docroot: data.docroot || `public_html/${data.domain}` });
      return json({ detail: "Submitted." }, 202);
    }),
    http.patch("/api/cpanel/domains/:domain/docroot", async ({ params, request }) => {
      if (!staff) return fail(403, "Staff permission required.");
      const row = cpanel.find(item => item.domain === params.domain);
      if (!row) return missing();
      row.docroot = (await request.json()).docroot;
      return json(row);
    }),
    http.delete("/api/cpanel/domains/:domain", ({ params }) => {
      if (!staff) return fail(403, "Staff permission required.");
      const row = cpanel.find(item => item.domain === params.domain);
      if (!row) return missing();
      drop(cpanel, row);
      return json({ detail: "Deleted." });
    }),
    http.get("/api/subdomains/", () => json({ results: [] })),
    http.get("/api/zones/", () => json({ results: [] })),
    http.get("/api/mysql/databases/", () => json({ results: [] })),
  ];
}
