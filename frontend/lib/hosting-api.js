import { authOptions } from "./auth";
import { apiFeedback } from "./workspace-contract.mjs";

export const demoMode = process.env.NODE_ENV === "development" && process.env.NEXT_PUBLIC_WORKSPACE_DEMO === "1";
export const ownedDomainsEnabled = demoMode || process.env.NEXT_PUBLIC_OWNED_DOMAINS === "1";
const base = (demoMode ? "/api" : process.env.NEXT_PUBLIC_API_URL || "/api").replace(/\/+$/, "");

export class HostingError extends Error {
  constructor(status, body) {
    const { message, fields } = apiFeedback(body);
    super(message || String(status));
    this.status = status;
    this.detail = message;
    this.fields = fields;
  }
}

function upload(url, method, headers, body, signal, onProgress) {
  return new Promise((resolve, reject) => {
    const request = new XMLHttpRequest();
    request.open(method, url);
    request.withCredentials = true;
    for (const [key, value] of Object.entries(headers)) request.setRequestHeader(key, value);
    const abort = () => request.abort();
    request.addEventListener("loadend", () => signal?.removeEventListener("abort", abort));
    request.addEventListener("abort", () => reject(new DOMException("Upload cancelled", "AbortError")));
    request.addEventListener("error", () => reject(new Error("Upload failed")));
    request.addEventListener("load", () => resolve(new Response(
      request.status === 204 ? null : request.responseText, { status: request.status },
    )));
    request.upload.addEventListener("progress", event => {
      if (event.lengthComputable) onProgress(Math.round(event.loaded / event.total * 100));
    });
    if (signal?.aborted) reject(new DOMException("Upload cancelled", "AbortError"));
    else {
      signal?.addEventListener("abort", abort, { once: true });
      request.send(body);
    }
  });
}

export async function hostingRequest(path, { method = "GET", data, signal, text = false, onProgress } = {}) {
  const headers = { Accept: text ? "text/plain" : "application/json", "Accept-Language": document.documentElement.lang || "en" };
  const multipart = data instanceof FormData;
  if (method !== "GET") {
    const options = await authOptions();
    headers["X-CSRFToken"] = options.csrfToken;
    if (!multipart) headers["Content-Type"] = "application/json";
  }
  const url = `${base}/${path}`;
  const body = data === undefined ? undefined : multipart ? data : JSON.stringify(data);
  const response = multipart && onProgress
    ? await upload(url, method, headers, body, signal, onProgress)
    : await fetch(url, { method, headers, signal, credentials: "include", cache: "no-store", body });
  if (!response.ok) throw new HostingError(response.status, await response.json().catch(() => null));
  const result = response.status === 204 ? null : text ? await response.text() : await response.json();
  if (process.env.NODE_ENV === "development" && !text && (!path.startsWith("domains/") || ownedDomainsEnabled)) {
    const { validateWorkspaceResponse } = await import("./workspace-schema.mjs");
    validateWorkspaceResponse(path, method, response.status, result);
  }
  return { body: result, status: response.status };
}

export function hostingError(error, t) {
  if (error.name === "AbortError") return t("contract.cancelled");
  if (error.status === 502 || error.status === 504) return t("contract.upstream");
  if ([400, 409].includes(error.status) && error.detail) return error.detail;
  const key = { 400: "invalid", 401: "permission", 403: "permission", 404: "missing", 409: "conflict", 429: "rate", 503: "configuration" }[error.status];
  return t(`manage.error.${key || (error.status >= 500 ? "provider" : "network")}`);
}
