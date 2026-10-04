import { useEffect, useRef, useState } from "react";

const CLIENT_ID = import.meta.env.VITE_GOOGLE_CLIENT_ID;
const SCRIPT_SRC = "https://accounts.google.com/gsi/client";

function loadGoogleScript() {
  return new Promise((resolve, reject) => {
    if (window.google?.accounts?.id) return resolve();
    const existing = document.querySelector(`script[src="${SCRIPT_SRC}"]`);
    const script = existing || document.createElement("script");
    script.addEventListener("load", () => resolve());
    script.addEventListener("error", () => reject(new Error("Couldn't load Google sign-in.")));
    if (!existing) {
      script.src = SCRIPT_SRC;
      script.async = true;
      document.head.appendChild(script);
    }
  });
}

export const GoogleLogo = () => (
  <svg viewBox="0 0 48 48" className="w-[18px] h-[18px]" aria-hidden="true">
    <path fill="#EA4335" d="M24 9.5c3.54 0 6.71 1.22 9.21 3.6l6.85-6.85C35.9 2.38 30.47 0 24 0 14.62 0 6.51 5.38 2.56 13.22l7.98 6.19C12.43 13.72 17.74 9.5 24 9.5z" />
    <path fill="#4285F4" d="M46.98 24.55c0-1.57-.15-3.09-.38-4.55H24v9.02h12.94c-.58 2.96-2.26 5.48-4.78 7.18l7.73 6c4.51-4.18 7.09-10.36 7.09-17.65z" />
    <path fill="#FBBC05" d="M10.53 28.59c-.48-1.45-.76-2.99-.76-4.59s.27-3.14.76-4.59l-7.98-6.19C.92 16.46 0 20.12 0 24c0 3.88.92 7.54 2.56 10.78l7.97-6.19z" />
    <path fill="#34A853" d="M24 48c6.48 0 11.93-2.13 15.89-5.81l-7.73-6c-2.15 1.45-4.92 2.3-8.16 2.3-6.26 0-11.57-4.22-13.47-9.91l-7.98 6.19C6.51 42.62 14.62 48 24 48z" />
  </svg>
);

/**
 * "Continue with Google". When VITE_GOOGLE_CLIENT_ID is set, Google's own
 * button is rendered (and stretched over our styled one, so it looks the
 * same as the other provider buttons but opens the real Google flow).
 * Without a client id it shows the styled button and explains what to set up.
 */
export default function GoogleButton({ onCredential, onError, disabled }) {
  const holder = useRef(null);
  const [ready, setReady] = useState(false);

  useEffect(() => {
    if (!CLIENT_ID) return undefined;
    let cancelled = false;
    loadGoogleScript()
      .then(() => {
        if (cancelled || !holder.current) return;
        window.google.accounts.id.initialize({
          client_id: CLIENT_ID,
          callback: (res) => res.credential && onCredential(res.credential),
        });
        const width = Math.min(400, holder.current.parentElement.offsetWidth || 360);
        window.google.accounts.id.renderButton(holder.current, {
          type: "standard",
          theme: "outline",
          size: "large",
          text: "continue_with",
          shape: "rectangular",
          logo_alignment: "left",
          width,
        });
        setReady(true);
      })
      .catch((e) => onError?.(e.message));
    return () => {
      cancelled = true;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  return (
    <div className="relative">
      <button
        type="button"
        disabled={disabled}
        onClick={() =>
          !CLIENT_ID &&
          onError?.("Google sign-in isn't set up yet. Add VITE_GOOGLE_CLIENT_ID to frontend/.env (see README).")
        }
        className="w-full flex items-center justify-center gap-2.5 border border-line bg-base text-text rounded-lg py-2.5 text-sm font-medium hover:bg-panel2 disabled:opacity-50"
      >
        <GoogleLogo />
        Continue with Google
      </button>
      {/* Google's real button, invisible, laid over ours so clicks reach it. */}
      {CLIENT_ID && (
        <div
          ref={holder}
          className={`absolute inset-0 overflow-hidden opacity-[0.01] [&>div]:!w-full ${ready ? "" : "pointer-events-none"}`}
          style={{ colorScheme: "light" }}
        />
      )}
    </div>
  );
}
