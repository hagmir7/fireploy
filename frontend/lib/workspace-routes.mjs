const sections = {
  projects: "projects",
  "my-domains": "ownedDomains",
  "my-databases": "myDatabases",
  drafts: "drafts",
  templates: "templates",
  categories: "categories",
  technologies: "technologies",
  domains: "domains",
  subdomains: "subdomains",
  dns: "zones",
  mysql: "mysql",
};

const uuidPattern = /^[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}$/i;
const projectTabs = ["overview", "deployments", "domains", "settings"];

export function dashboardPath(section = "summary") {
  const segment = Object.keys(sections).find(key => sections[key] === section);
  return segment ? `/dashboard/${segment}` : "/dashboard";
}

export function dashboardProjectPath(uuid, tab = "overview") {
  const project = `${dashboardPath("projects")}/${uuid}`;
  return tab === "overview" ? project : `${project}/${tab}`;
}

export function parseWorkspaceRoute(parts = []) {
  const [segment, identifier, tab = "overview"] = parts;
  if (parts.length === 0) return { section: "summary" };
  if (!Object.hasOwn(sections, segment)) return null;
  const section = sections[segment];
  if (parts.length === 1) return { section };
  if (section !== "projects" || parts.length > 3) return null;
  if (identifier === "new" && parts.length === 2) return { section, create: true };
  if (!uuidPattern.test(identifier) || !projectTabs.includes(tab)) return null;
  return { section, uuid: identifier.toLowerCase(), tab };
}
