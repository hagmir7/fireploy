export const routes = {
  categories: "template-categories/",
  technologies: "technologies/",
  templates: "templates/",
  projects: "projects/",
  projectDomainOptions: "projects/domain-options/",
  deployments: "deployments/",
  domains: "domains/",
  cpanelDomains: "cpanel/domains",
};

/** @param {string} base @param {string | number} id */
export const itemRoute = (base, id) => `${base}${encodeURIComponent(id)}/`;
/** @param {string} route @param {Record<string, string | number>} values */
export function queryRoute(route, values) {
  const query = new URLSearchParams();
  for (const [key, value] of Object.entries(values)) if (value !== "") query.set(key, String(value));
  return query.size ? `${route}?${query}` : route;
}

export const DNS_TYPES = ["A", "AAAA", "CNAME", "MX", "TXT"];
export const MAX_ZIP_BYTES = 100 * 1024 * 1024;
export const BRANCH_PATTERN = /^[A-Za-z0-9._][A-Za-z0-9._/-]{0,99}$/;
export const SUBDOMAIN_PATTERN = /^[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?$/;

/** @param {string} value */
export function validGitUrl(value) {
  const match = /^https:\/\/github\.com\/[a-z0-9-]{1,39}\/([a-z0-9_.-]{1,100})\/?$/i.exec(value);
  if (!match || /\s/.test(value)) return false;
  const name = match[1].replace(/\.git$/, "");
  return !!name && name !== "." && name !== "..";
}

/** @param {string} value */
export function validRedirect(value) {
  if (!value) return true;
  if (!/^https?:\/\//i.test(value) || /[$%\s]/.test(value)) return false;
  try {
    const url = new URL(value);
    return !!url.hostname && !url.username && !url.password;
  } catch {
    return false;
  }
}

/** @param {string} name @param {string} domain */
export function relativeDnsName(name, domain) {
  const label = name.replace(/\.$/, "");
  const zone = domain.replace(/\.$/, "").toLowerCase();
  if (label.toLowerCase() === zone) return "@";
  return label.toLowerCase().endsWith(`.${zone}`) ? label.slice(0, -zone.length - 1) : name;
}

/** @param {{type: string, name: string, value: string, ttl: string|number, priority?: string|number}} record */
export function validateDns(record) {
  if (!DNS_TYPES.includes(record.type)) return "type";
  if (!record.name.trim() || /\s/.test(record.name) || (record.type === "CNAME" && record.name.trim() === "@")) return "name";
  if (!record.value.trim()) return "value";
  if (record.type === "A") {
    const parts = record.value.split(".");
    if (parts.length !== 4 || parts.some(part => !/^\d{1,3}$/.test(part) || Number(part) > 255)) return "value";
  }
  if (record.type === "AAAA") {
    try {
      if (!/^[\da-f:.]+$/i.test(record.value) || !new URL(`http://[${record.value}]/`).hostname) return "value";
    } catch {
      return "value";
    }
  }
  if (["CNAME", "MX"].includes(record.type) && !/^(?:[a-z\d](?:[a-z\d-]{0,61}[a-z\d])?\.)*[a-z\d](?:[a-z\d-]{0,61}[a-z\d])?\.?$/i.test(record.value)) return "value";
  if (!Number.isInteger(Number(record.ttl)) || Number(record.ttl) < 300 || Number(record.ttl) > 86400) return "ttl";
  if (record.type === "MX" && (record.priority === "" || record.priority === undefined ||
    !Number.isInteger(Number(record.priority)) || Number(record.priority) < 0 || Number(record.priority) > 65535)) return "priority";
  return "";
}

/** @param {unknown} body */
export function apiFeedback(body) {
  /** @type {Record<string, string>} */
  const fields = {};
  if (!body || typeof body !== "object") return { fields, message: "" };
  let message = "";
  for (const [key, value] of Object.entries(body)) {
    const text = typeof value === "string" ? value :
      Array.isArray(value) ? value.filter(item => typeof item === "string").join(" ") : "";
    if (key === "detail" || key === "non_field_errors") message ||= text;
    else if (text) fields[key] = text;
    else if (value && typeof value === "object") {
      for (const [field, error] of Object.entries(apiFeedback(value).fields)) fields[`${key}.${field}`] = error;
    }
  }
  return { fields, message };
}

/** @param {number} attempts */
export const deploymentDelay = attempts => Math.min(10_000, 3_000 + Math.max(0, attempts - 3) * 1000);
/** @param {string} status */
export const deploymentPending = status => status === "pending" || status === "running";
/** @param {string} value */
export function plainLogs(value) {
  // Strip terminal escape sequences, including OSC hyperlinks and CSI color codes.
  const controls = new RegExp("\\x1b(?:\\][^\\x07\\x1b]*(?:\\x07|\\x1b\\\\)|\\[[0-?]*[ -/]*[@-~]|[@-Z\\\\-_])", "g");
  return value.replace(controls, "");
}
