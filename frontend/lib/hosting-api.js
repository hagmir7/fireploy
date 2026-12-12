import { authOptions } from "./auth";

export class HostingError extends Error {
  constructor(status) { super(String(status)); this.status = status; }
}

export async function hostingRequest(path, { method = "GET", data, signal, text = false } = {}) {
  const headers = { Accept: text ? "text/plain" : "application/json", "Accept-Language": document.documentElement.lang || "en" };
  if (method !== "GET") {
    const options = await authOptions();
    headers["X-CSRFToken"] = options.csrfToken;
    headers["Content-Type"] = "application/json";
  }
  const response = await fetch(`/api/${path}`, {
    method, headers, signal, credentials: "same-origin", cache: "no-store",
    ...(data === undefined ? {} : { body: JSON.stringify(data) }),
  });
  if (!response.ok) throw new HostingError(response.status);
  const body = response.status === 204 ? null : text ? await response.text() : await response.json();
  return { body, status: response.status };
}

export function hostingError(error, t) {
  const key = { 400: "invalid", 401: "permission", 403: "permission", 404: "missing", 409: "conflict", 429: "rate", 503: "configuration" }[error.status];
  return t(`manage.error.${key || (error.status >= 500 ? "provider" : "network")}`);
}
