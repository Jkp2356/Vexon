import { BACKEND_URL } from "./client.js";

/**
 * Streams a chat completion from the backend.
 * Calls onChunk(text) for every piece of text received, and onDone() when
 * the stream finishes (or onError(message) if something goes wrong).
 *
 * If conversationId is provided, the backend persists both the user turn
 * and the assistant's reply onto that conversation.
 *
 * Returns an AbortController the caller can use to cancel generation.
 */
export function streamChat({
  messages,
  token,
  conversationId,
  attachmentIds,
  regenerate = false,
  onChunk,
  onDone,
  onError,
}) {
  const controller = new AbortController();

  (async () => {
    try {
      const response = await fetch(`${BACKEND_URL}/api/chat`, {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          ...(token ? { Authorization: `Bearer ${token}` } : {}),
        },
        body: JSON.stringify({
          messages,
          conversation_id: conversationId ?? null,
          attachment_ids: attachmentIds ?? [],
          regenerate,
        }),
        signal: controller.signal,
      });

      if (!response.ok || !response.body) {
        let detail = `Request failed with status ${response.status}`;
        try {
          const data = await response.json();
          if (data?.detail) detail = data.detail;
        } catch {
          // Body wasn't JSON — keep the generic message.
        }
        throw new Error(detail);
      }

      const reader = response.body.getReader();
      const decoder = new TextDecoder();

      while (true) {
        const { value, done } = await reader.read();
        if (done) break;
        const text = decoder.decode(value, { stream: true });
        if (text) onChunk(text);
      }
      onDone?.();
    } catch (err) {
      if (err.name === "AbortError") return;
      onError?.(err.message || "Something went wrong while talking to the server.");
    }
  })();

  return controller;
}
