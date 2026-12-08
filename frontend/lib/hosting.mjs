export const hostingServices = [
  { id: "static", stacks: ["HTML / CSS / JavaScript"] },
  { id: "node", stacks: ["Node.js", "React", "Next.js", "Vue.js"] },
  { id: "backend", stacks: ["Laravel", "WordPress"] },
  { id: "database", stacks: ["MySQL", "PostgreSQL"] },
];

export function validDraft(draft) {
  const service = hostingServices.find((item) => item.id === draft?.service);
  return typeof draft?.id === "string" && draft.id.length > 0 && draft.id.length <= 128 && typeof draft?.name === "string"
    && /^[a-z0-9](?:[a-z0-9-]{0,46}[a-z0-9])?$/.test(draft.name)
    && Boolean(service?.stacks.includes(draft.stack));
}
