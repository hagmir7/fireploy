const API_URL = process.env.NEXT_PUBLIC_API_URL?.replace(/\/+$/, "");

export async function apiGet(path, { signal } = {}) {
  if (!API_URL) {
    throw new Error("Set NEXT_PUBLIC_API_URL in frontend/.env.local and restart Next.js.");
  }
  const response = await fetch(`${API_URL}/${path.replace(/^\/+/, "")}`, {
    headers: { Accept: "application/json" },
    cache: "no-store",
    signal,
  });
  if (!response.ok) {
    throw new Error(`API request failed (${response.status}).`);
  }
  return response.json();
}
