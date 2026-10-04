import { useState } from "react";

export default function ShareDialog({ path, onClose, onRevoke }) {
  const [copied, setCopied] = useState(false);
  const url = `${window.location.origin}${path}`;

  function copy() {
    navigator.clipboard.writeText(url).then(() => {
      setCopied(true);
      setTimeout(() => setCopied(false), 1500);
    });
  }

  return (
    <div
      className="fixed inset-0 bg-black/50 backdrop-blur-sm flex items-center justify-center z-50 p-4"
      onClick={onClose}
    >
      <div
        className="w-full max-w-md bg-base border border-line rounded-xl p-6 shadow-xl"
        onClick={(e) => e.stopPropagation()}
      >
        <h2 className="font-semibold text-text text-lg">Share this conversation</h2>
        <p className="text-subtext text-sm mt-1">
          Anyone with this link gets a read-only view — no login required.
        </p>

        <div className="mt-4 flex items-center gap-2 bg-side border border-line rounded-lg px-3 py-2">
          <input readOnly value={url} className="flex-1 bg-transparent text-sm text-text outline-none truncate" />
          <button
            onClick={copy}
            className="shrink-0 px-3 py-1.5 rounded-md bg-text text-base text-xs font-medium"
          >
            {copied ? "Copied!" : "Copy"}
          </button>
        </div>

        <div className="mt-6 flex items-center justify-between">
          <button onClick={onRevoke} className="text-sm text-danger-text hover:text-danger-text transition-colors">
            Stop sharing
          </button>
          <button onClick={onClose} className="text-sm text-subtext hover:text-text transition-colors">
            Done
          </button>
        </div>
      </div>
    </div>
  );
}
