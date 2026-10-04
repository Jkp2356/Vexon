import { apiFetch } from "./client.js";

export function listConversations(token) {
  return apiFetch("/api/conversations", { token });
}

export function createConversation(token, title = null) {
  return apiFetch("/api/conversations", {
    method: "POST",
    token,
    body: JSON.stringify({ title }),
  });
}

export function getConversation(token, id) {
  return apiFetch(`/api/conversations/${id}`, { token });
}

export function renameConversation(token, id, title) {
  return apiFetch(`/api/conversations/${id}`, {
    method: "PATCH",
    token,
    body: JSON.stringify({ title }),
  });
}

export function deleteConversation(token, id) {
  return apiFetch(`/api/conversations/${id}`, { method: "DELETE", token });
}

export function shareConversation(token, id) {
  return apiFetch(`/api/conversations/${id}/share`, { method: "POST", token });
}

export function unshareConversation(token, id) {
  return apiFetch(`/api/conversations/${id}/unshare`, { method: "POST", token });
}

export function getSharedConversation(shareToken) {
  return apiFetch(`/api/conversations/shared/${shareToken}`);
}
