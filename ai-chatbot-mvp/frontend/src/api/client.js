const BACKEND_URL = import.meta.env.VITE_BACKEND_URL || "http://localhost:8000";

/**
 * Small JSON fetch wrapper: attaches the bearer token when present, parses
 * JSON responses, and turns non-2xx responses into thrown Errors with a
 * readable message (pulled from FastAPI's {"detail": "..."} shape when
 * available).
 */
export async function apiFetch(path, { method = "GET", body, token } = {}) {
  const headers = { "Content-Type": "application/json" };
  if (token) headers.Authorization = `Bearer ${token}`;

  const response = await fetch(`${BACKEND_URL}${path}`, { method, headers, body });

  const raw = await response.text();
  let data = null;
  if (raw) {
    try {
      data = JSON.parse(raw);
    } catch {
      data = raw;
    }
  }

  if (!response.ok) {
    const detail = data && typeof data === "object" ? data.detail : null;
    const message = typeof detail === "string" ? detail : `Request failed (${response.status}).`;
    throw new Error(message);
  }

  return data;
}

export { BACKEND_URL };
