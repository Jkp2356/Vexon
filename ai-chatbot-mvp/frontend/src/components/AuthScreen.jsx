import { useState } from "react";
import { useAuth } from "../context/AuthContext.jsx";
import GoogleButton from "./GoogleButton.jsx";
import { Mark } from "./Icons.jsx";

const inputClass =
  "w-full bg-base border border-line rounded-lg px-3.5 py-2.5 text-sm text-text placeholder:text-subtext outline-none focus:border-accent transition-colors";

const MsLogo = () => (
  <svg viewBox="0 0 24 24" className="w-[18px] h-[18px]" aria-hidden="true">
    <path fill="#F25022" d="M2 2h9.5v9.5H2z" />
    <path fill="#7FBA00" d="M12.5 2H22v9.5h-9.5z" />
    <path fill="#00A4EF" d="M2 12.5h9.5V22H2z" />
    <path fill="#FFB900" d="M12.5 12.5H22V22h-9.5z" />
  </svg>
);
const AppleLogo = () => (
  <svg viewBox="0 0 24 24" className="w-[18px] h-[18px]" fill="currentColor" aria-hidden="true">
    <path d="M16.365 1.43c0 1.14-.493 2.27-1.177 3.08-.744.9-1.99 1.57-2.987 1.57-.12 0-.23-.02-.3-.03-.01-.06-.04-.22-.04-.39 0-1.15.572-2.27 1.206-2.98.804-.94 2.142-1.64 3.248-1.68.03.13.05.28.05.43zm4.565 15.71c-.03.07-.463 1.58-1.518 3.12-.945 1.34-1.94 2.71-3.43 2.71-1.517 0-1.9-.88-3.63-.88-1.698 0-2.302.91-3.67.91-1.377 0-2.332-1.26-3.428-2.8-1.287-1.82-2.323-4.63-2.323-7.28 0-4.28 2.797-6.55 5.552-6.55 1.448 0 2.675.95 3.6.95.865 0 2.222-1.01 3.902-1.01.613 0 2.886.06 4.374 2.19-.13.09-2.383 1.37-2.383 4.19 0 3.26 2.854 4.42 2.955 4.45z" />
  </svg>
);

function SoonButton({ icon, label }) {
  return (
    <button
      type="button"
      disabled
      title="Coming soon"
      className="w-full flex items-center justify-center gap-2.5 border border-line bg-base text-text rounded-lg py-2.5 text-sm font-medium opacity-50 cursor-not-allowed"
    >
      {icon}
      {label}
      <span className="text-[11px] text-subtext border border-line rounded px-1.5 leading-4">Soon</span>
    </button>
  );
}

export default function AuthScreen() {
  const [mode, setMode] = useState("login"); // "login" | "register"
  const [email, setEmail] = useState("");
  const [displayName, setDisplayName] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState(null);
  const [submitting, setSubmitting] = useState(false);
  const { login, register, loginWithGoogle } = useAuth();

  async function handleSubmit(e) {
    e.preventDefault();
    setError(null);
    setSubmitting(true);
    try {
      if (mode === "login") await login(email.trim(), password);
      else await register(email.trim(), displayName.trim(), password);
    } catch (err) {
      setError(err.message || "Something went wrong.");
    } finally {
      setSubmitting(false);
    }
  }

  async function handleGoogle(credential) {
    setError(null);
    setSubmitting(true);
    try {
      await loginWithGoogle(credential);
    } catch (err) {
      setError(err.message || "Google sign-in failed.");
      setSubmitting(false);
    }
  }

  const isLogin = mode === "login";

  return (
    <div className="min-h-[100dvh] w-full bg-side flex items-center justify-center p-4">
      <div className="w-full max-w-[400px] bg-base border border-line rounded-xl px-6 sm:px-8 py-8">
        <div className="flex flex-col items-center text-center">
          <Mark size={56} />
          <p className="text-[13px] font-medium tracking-wide text-subtext mt-3">Everything You Need to Level Up.</p>
          <h1 className="text-2xl font-semibold tracking-tight mt-5">
            {isLogin ? "Welcome back" : "Create your account"}
          </h1>
          <p className="text-subtext text-sm mt-1.5 mb-6">
            {isLogin ? "Log in to Vexon to continue." : "Start chatting with Vexon in a minute."}
          </p>
        </div>

        <div className="space-y-2.5">
          <GoogleButton onCredential={handleGoogle} onError={setError} disabled={submitting} />
          <SoonButton icon={<MsLogo />} label="Continue with Microsoft" />
          <SoonButton icon={<AppleLogo />} label="Continue with Apple" />
        </div>

        <div className="flex items-center gap-3 my-5 text-xs text-subtext">
          <span className="flex-1 h-px bg-line" />
          OR
          <span className="flex-1 h-px bg-line" />
        </div>

        <form onSubmit={handleSubmit} className="space-y-3">
          {!isLogin && (
            <input
              type="text"
              required
              value={displayName}
              onChange={(e) => setDisplayName(e.target.value)}
              placeholder="Name"
              autoComplete="name"
              className={inputClass}
            />
          )}
          <input
            type="email"
            required
            value={email}
            onChange={(e) => setEmail(e.target.value)}
            placeholder="Email address"
            autoComplete="email"
            className={inputClass}
          />
          <input
            type="password"
            required
            minLength={8}
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            placeholder={isLogin ? "Password" : "Password (at least 8 characters)"}
            autoComplete={isLogin ? "current-password" : "new-password"}
            className={inputClass}
          />

          {error && (
            <p className="text-sm text-danger-text bg-danger-bg border border-danger-border rounded-lg px-3 py-2">
              {error}
            </p>
          )}

          <button
            type="submit"
            disabled={submitting}
            className="w-full py-2.5 rounded-lg bg-text text-base text-sm font-medium disabled:opacity-50"
          >
            {submitting ? "Please wait…" : isLogin ? "Continue" : "Create account"}
          </button>
        </form>

        <p className="text-sm text-subtext mt-5 text-center">
          {isLogin ? "Don't have an account?" : "Already have an account?"}{" "}
          <button
            onClick={() => {
              setMode(isLogin ? "register" : "login");
              setError(null);
            }}
            className="text-accent hover:underline font-medium"
          >
            {isLogin ? "Sign up" : "Log in"}
          </button>
        </p>
      </div>
    </div>
  );
}
