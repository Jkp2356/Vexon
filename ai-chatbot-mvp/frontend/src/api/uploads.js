import { BACKEND_URL } from "./client.js";

/**
 * Uploads a file to the backend, reporting progress via onProgress(0-100).
 * Resolves with the attachment metadata: { id, filename, file_type, status, ... }
 */
export function uploadFile({ file, token, conversationId, onProgress }) {
  return new Promise((resolve, reject) => {
    const xhr = new XMLHttpRequest();
    const params = new URLSearchParams();
    if (conversationId) params.set("conversation_id", conversationId);
    const query = params.toString() ? `?${params.toString()}` : "";

    xhr.open("POST", `${BACKEND_URL}/api/uploads${query}`);
    if (token) xhr.setRequestHeader("Authorization", `Bearer ${token}`);

    xhr.upload.onprogress = (e) => {
      if (e.lengthComputable && onProgress) {
        onProgress(Math.round((e.loaded / e.total) * 100));
      }
    };

    xhr.onload = () => {
      let data = null;
      try {
        data = JSON.parse(xhr.responseText);
      } catch {
        // ignore
      }
      if (xhr.status >= 200 && xhr.status < 300) {
        resolve(data);
      } else {
        const message = data?.detail || `Upload failed (${xhr.status}).`;
        reject(new Error(message));
      }
    };

    xhr.onerror = () =>
      reject(
        new Error(
          `Couldn't reach the backend at ${BACKEND_URL}. Make sure it's running and that this ` +
            "page's address is listed in CORS_ORIGINS."
        )
      );

    const form = new FormData();
    form.append("file", file);
    xhr.send(form);
  });
}

export function attachmentFileUrl(attachmentId) {
  return `${BACKEND_URL}/api/uploads/${attachmentId}/file`;
}

/**
 * Polls GET /api/uploads/{id} until the server has finished processing the
 * file (status "ready" or "error"). Big or scanned PDFs are processed in the
 * background, so the upload request itself returns right away.
 */
export async function waitForAttachment({ id, token, intervalMs = 1000, timeoutMs = 15 * 60 * 1000 }) {
  const started = Date.now();
  let failures = 0;
  while (true) {
    try {
      const response = await fetch(`${BACKEND_URL}/api/uploads/${id}`, {
        headers: token ? { Authorization: `Bearer ${token}` } : {},
      });
      if (!response.ok) throw new Error(`Status check failed (${response.status}).`);
      const attachment = await response.json();
      if (attachment.status !== "processing") return attachment;
      failures = 0;
    } catch (err) {
      // Tolerate brief hiccups (e.g. server busy), but not a dead backend.
      failures += 1;
      if (failures >= 5) throw new Error(err.message || "Lost contact with the server while processing.");
    }
    if (Date.now() - started > timeoutMs) {
      throw new Error("Processing is taking too long. Try a smaller file.");
    }
    await new Promise((resolve) => setTimeout(resolve, intervalMs));
  }
}
