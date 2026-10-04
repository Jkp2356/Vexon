import { useEffect, useState } from "react";
import { attachmentFileUrl } from "../api/uploads.js";

export default function AttachmentPreviewModal({ attachment, token, onClose }) {
  const [blobUrl, setBlobUrl] = useState(null);
  const [error, setError] = useState(null);

  useEffect(() => {
    let revoked = false;
    let objectUrl = null;

    async function load() {
      try {
        const response = await fetch(attachmentFileUrl(attachment.id), {
          headers: token ? { Authorization: `Bearer ${token}` } : {},
        });
        if (!response.ok) throw new Error("Couldn't load this file.");
        const blob = await response.blob();
        objectUrl = URL.createObjectURL(blob);
        if (!revoked) setBlobUrl(objectUrl);
      } catch (err) {
        if (!revoked) setError(err.message || "Couldn't load this file.");
      }
    }
    load();

    return () => {
      revoked = true;
      if (objectUrl) URL.revokeObjectURL(objectUrl);
    };
  }, [attachment.id, token]);

  const isImage = attachment.file_type === "image";
  const isPdf = attachment.file_type === "pdf";

  return (
    <div
      className="fixed inset-0 bg-black/60 flex items-center justify-center z-50 p-6"
      onClick={onClose}
    >
      <div
        className="bg-panel border border-line rounded-2xl max-w-3xl w-full max-h-[85vh] flex flex-col overflow-hidden"
        onClick={(e) => e.stopPropagation()}
      >
        <div className="flex items-center justify-between px-5 py-3 border-b border-line">
          <p className="text-sm text-text truncate">{attachment.filename}</p>
          <button onClick={onClose} className="text-subtext hover:text-text text-sm">
            ✕
          </button>
        </div>

        <div className="flex-1 overflow-auto p-4 flex items-center justify-center bg-base/30">
          {error && <p className="text-sm text-danger-text">{error}</p>}
          {!error && !blobUrl && <p className="text-sm text-subtext">Loading preview…</p>}
          {!error && blobUrl && isImage && (
            <img src={blobUrl} alt={attachment.filename} className="max-h-[70vh] rounded-lg" />
          )}
          {!error && blobUrl && isPdf && (
            <iframe title={attachment.filename} src={blobUrl} className="w-full h-[70vh] rounded-lg bg-white" />
          )}
          {!error && blobUrl && !isImage && !isPdf && (
            <div className="text-center text-sm text-subtext space-y-3">
              <p>Preview isn't available for this file type.</p>
              <a
                href={blobUrl}
                download={attachment.filename}
                className="inline-block px-4 py-2 rounded-xl bg-panel2 border border-line text-text hover:border-accent transition-colors"
              >
                Download {attachment.filename}
              </a>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
