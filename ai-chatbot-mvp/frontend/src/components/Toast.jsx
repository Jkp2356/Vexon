import { useEffect } from "react";

/**
 * A single dismissible toast, auto-closing after `duration` ms unless the
 * user hovers it. Rendered fixed to the bottom-right of the viewport.
 */
export default function Toast({ message, tone = "danger", onClose, duration = 6000 }) {
  useEffect(() => {
    if (!duration) return undefined;
    const timer = setTimeout(() => onClose?.(), duration);
    return () => clearTimeout(timer);
  }, [message, duration, onClose]);

  if (!message) return null;

  const toneClasses =
    tone === "danger"
      ? "bg-danger-bg border-danger-border text-danger-text"
      : "bg-base border-line text-text";

  return (
    <div className="fixed bottom-5 right-5 z-[60] max-w-sm">
      <div
        className={`toast-in flex items-start gap-3 rounded-xl border px-4 py-3 text-sm shadow-lg ${toneClasses}`}
        role="alert"
      >
        <span className="mt-0.5 shrink-0" aria-hidden="true">
          {tone === "danger" ? "⚠" : "ℹ"}
        </span>
        <p className="flex-1 leading-snug">{message}</p>
        <button
          onClick={onClose}
          className="shrink-0 opacity-70 hover:opacity-100 transition-opacity"
          title="Dismiss"
        >
          ✕
        </button>
      </div>
    </div>
  );
}
