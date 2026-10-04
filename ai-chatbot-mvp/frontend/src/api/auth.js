import { apiFetch } from "./client.js";

export function registerUser({ email, displayName, password }) {
  return apiFetch("/api/auth/register", {
    method: "POST",
    body: JSON.stringify({ email, display_name: displayName, password }),
  });
}

export function loginUser({ email, password }) {
  return apiFetch("/api/auth/login", {
    method: "POST",
    body: JSON.stringify({ email, password }),
  });
}

export function fetchMe(token) {
  return apiFetch("/api/auth/me", { token });
}

export function updateProfile({ displayName }, token) {
  return apiFetch("/api/auth/me", {
    method: "PATCH",
    token,
    body: JSON.stringify({ display_name: displayName }),
  });
}

export function googleLogin(credential) {
  return apiFetch("/api/auth/google", {
    method: "POST",
    body: JSON.stringify({ credential }),
  });
}
