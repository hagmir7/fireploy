const AUTH_URL = "/api/auth/browser/v1";

function currentLocale() {
  return typeof document === "undefined" ? "en" : document.documentElement.lang || "en";
}

export async function authOptions() {
  const response = await fetch("/api/auth/options", { cache: "no-store", credentials: "same-origin", headers: { "Accept-Language": currentLocale() } });
  if (!response.ok) throw new Error("Unable to connect. Please try again.");
  return response.json();
}

export async function authRequest(path, { method = "GET", data, signal } = {}) {
  const headers = { Accept: "application/json", "Accept-Language": currentLocale() };
  if (method !== "GET") {
    const options = await authOptions();
    headers["X-CSRFToken"] = options.csrfToken;
    headers["Content-Type"] = "application/json";
  }
  const response = await fetch(`${AUTH_URL}/${path}`, {
    method, headers, credentials: "same-origin", cache: "no-store", signal,
    ...(data !== undefined ? { body: JSON.stringify(data) } : {}),
  });
  const body = await response.json().catch(() => ({}));
  return { ...body, status: response.status };
}

export function authError(result, t) {
  if (result.status === 429) return t("common.rateLimit");
  if (result.status >= 500) return t("common.serverError");
  return result.errors?.map((error) => error.message).filter(Boolean).join(" ") || t("common.requestError");
}

export function pendingFlow(result, id) {
  return result.data?.flows?.some((flow) => flow.id === id && flow.is_pending);
}

export async function startSocialLogin(provider, callbackPath) {
  const options = await authOptions();
  if (!options.providers[provider]) throw new Error("provider_unavailable");
  const form = document.createElement("form");
  form.method = "POST";
  form.action = `${AUTH_URL}/auth/provider/redirect`;
  const fields = {
    provider, process: "login", callback_url: `${window.location.origin}${callbackPath}`,
    csrfmiddlewaretoken: options.csrfToken,
  };
  for (const [name, value] of Object.entries(fields)) {
    const input = document.createElement("input");
    input.type = "hidden";
    input.name = name;
    input.value = value;
    form.appendChild(input);
  }
  document.body.appendChild(form);
  form.submit();
}
