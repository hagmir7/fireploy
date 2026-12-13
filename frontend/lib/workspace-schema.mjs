import { z } from "zod";

const id = z.union([z.number(), z.string()]);
const name = z.object({ id, name: z.string() });
const catalog = name.extend({ description: z.string(), icon: z.string().optional() });
const template = catalog.extend({
  category: id, category_name: z.string(), technology: id, technology_name: z.string(),
});
const gitSync = z.object({ revision: z.string(), error: z.string(), checkout: z.string().optional() });
const project = name.extend({
  uuid: z.uuid(), slug: z.string().optional(), owner: id.optional(), technology: id, technology_name: z.string(),
  template: id.nullable(), template_name: z.string().nullish(), source_type: z.enum(["upload", "git"]),
  source_archive: z.string().nullable(), git_url: z.string(), git_branch: z.string(), domain: z.string(),
  docroot: z.string(), status: z.enum(["draft", "active", "archived"]),
  default_domain_status: z.enum(["pending", "provisioning", "active", "failed"]).nullish(),
  database: id.nullish(), database_required: z.boolean().optional(),
  created_at: z.string(), updated_at: z.string(), git_sync: gitSync.nullish(),
});
const workspaceDatabase = z.object({
  id, label: z.string(), kind: z.enum(["managed", "external"]),
  host: z.string(), port: z.number(), name: z.string(), username: z.string(),
});
const deployment = z.object({
  id, project: id, status: z.enum(["pending", "running", "success", "failed"]),
  logs: z.string(), source_ref: z.string(), config_snapshot: z.record(z.string(), z.unknown()), date: z.string(),
});
const domain = name.extend({
  kind: z.enum(["addon", "subdomain"]), parent: id.nullable(), parent_name: z.string().nullish(),
  project: id.nullable(), docroot: z.string(), status: z.enum(["pending", "provisioning", "active", "failed"]),
  verified_at: z.string().nullable(), verification_record: z.object({
    type: z.literal("TXT"), name: z.string(), value: z.string(),
  }).nullish(), created_at: z.string(),
});
const domainSettings = z.object({
  force_https: z.boolean(), www_redirect: z.enum(["keep", "to_www", "to_root"]),
  redirect_url: z.string(), php_version: z.string(),
});
const record = z.object({
  line: z.number(), type: z.string(), name: z.string(), value: z.string(),
  ttl: z.number(), priority: z.number().nullish(), editable: z.boolean(),
});
const zone = z.object({ domain: z.string(), count: z.number(), results: z.array(record) });
const cpanel = z.object({ domain: z.string(), docroot: z.string().optional() });
const detail = z.object({ detail: z.string().optional() });

/** @param {import("zod").ZodType} schema */
const list = schema => z.union([z.array(schema), z.object({ results: z.array(schema) })]);

/** @param {string} path @param {string} method @param {number} status @param {unknown} body */
export function validateWorkspaceResponse(path, method, status, body) {
  if (status === 204) return;
  const [resource, item, action] = path.split("?")[0].split("/");
  const schemas = { "template-categories": catalog, technologies: catalog, templates: template, projects: project,
    deployments: deployment, "workspace-databases": workspaceDatabase };
  /** @type {import("zod").ZodType | undefined} */
  let schema = schemas[/** @type {keyof typeof schemas} */ (resource)];
  if (resource === "projects" && action === "sync-source") schema = gitSync;
  if (resource === "projects" && action === "deployment-approval") {
    schema = z.object({ revision: z.string(), approved: z.boolean(), commit_url: z.string().optional() });
  }
  if (resource === "projects" && item === "domain-options") schema = z.object({ platform_domain: z.string() });
  if (resource === "domains") {
    schema = action === "zone" ? (method === "GET" ? zone : detail) :
      action === "config" ? domainSettings : domain;
  }
  if (resource === "cpanel" && item === "domains") {
    schema = method === "GET" ? list(cpanel) : detail;
  } else if (schema && !item && method === "GET") {
    schema = list(schema);
  }
  const result = schema?.safeParse(body);
  if (result && !result.success) {
    console.warn("Workspace API schema drift", path, result.error.issues.map(issue => ({
      path: issue.path.join("."), code: issue.code,
    })));
  }
}
