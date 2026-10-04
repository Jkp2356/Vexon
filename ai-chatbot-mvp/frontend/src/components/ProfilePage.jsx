import { useState } from "react";
import { useAuth } from "../context/AuthContext.jsx";
import Icon from "./Icons.jsx";

export default function ProfilePage({ onBack, onOpenSidebar }) {
  const { user, updateProfile, logout } = useAuth();
  const [displayName, setDisplayName] = useState(user?.display_name || "");
  const [status, setStatus] = useState(null);
  const [saving, setSaving] = useState(false);

  async function handleSave(e) {
    e.preventDefault();
    setSaving(true);
    setStatus(null);
    try {
      await updateProfile(displayName.trim());
      setStatus({ type: "success", message: "Profile updated." });
    } catch (err) {
      setStatus({ type: "error", message: err.message || "Couldn't save changes." });
    } finally {
      setSaving(false);
    }
  }

  const memberSince = user?.created_at
    ? new Date(user.created_at).toLocaleDateString(undefined, { year: "numeric", month: "long" })
    : "";

  return (
    <div className="flex-1 overflow-y-auto">
      <header className="px-4 sm:px-5 py-3 border-b border-line flex items-center gap-2" style={{ paddingTop: "max(12px, env(safe-area-inset-top))" }}>
        <button onClick={onOpenSidebar} className="md:hidden w-8 h-8 -ml-1 grid place-items-center rounded-lg text-subtext hover:bg-panel2" title="Menu">
          <Icon name="menu" />
        </button>
        <button onClick={onBack} className="flex items-center gap-1.5 text-subtext hover:text-text text-sm">
          <Icon name="back" className="!w-4 !h-4" /> Back to chat
        </button>
      </header>

      <div className="max-w-xl mx-auto px-6 py-10">
        <div className="flex items-center gap-4 mb-8">
          <div className="w-16 h-16 rounded-full bg-accentbg text-accent grid place-items-center text-2xl font-semibold">
            {(user?.display_name || "?").slice(0, 1).toUpperCase()}
          </div>
          <div>
            <h1 className="text-xl font-semibold text-text">{user?.display_name}</h1>
            <p className="text-subtext text-sm">{user?.email}</p>
            {memberSince && <p className="text-subtext text-xs mt-0.5">Member since {memberSince}</p>}
          </div>
        </div>

        <form onSubmit={handleSave} className="border border-line rounded-xl p-6 space-y-4">
          <h2 className="font-semibold text-text text-sm">Profile details</h2>
          <label className="block">
            <span className="block text-xs font-medium text-subtext mb-1.5">Display name</span>
            <input
              type="text"
              value={displayName}
              onChange={(e) => setDisplayName(e.target.value)}
              className="w-full bg-base border border-line rounded-lg px-3.5 py-2.5 text-sm text-text outline-none focus:border-accent transition-colors"
            />
          </label>
          <label className="block">
            <span className="block text-xs font-medium text-subtext mb-1.5">Email</span>
            <input
              type="email"
              disabled
              value={user?.email || ""}
              className="w-full bg-panel2 border border-line rounded-lg px-3.5 py-2.5 text-sm text-subtext outline-none opacity-70 cursor-not-allowed"
            />
          </label>

          {status && (
            <p
              className={`text-sm rounded-lg px-3 py-2 border ${
                status.type === "success"
                  ? "text-accent bg-accentbg border-line"
                  : "text-danger-text bg-danger-bg border-danger-border"
              }`}
            >
              {status.message}
            </p>
          )}

          <button
            type="submit"
            disabled={saving}
            className="px-5 py-2.5 rounded-lg bg-text text-base text-sm font-medium disabled:opacity-50"
          >
            {saving ? "Saving…" : "Save changes"}
          </button>
        </form>

        <button onClick={logout} className="mt-6 text-sm text-danger-text hover:text-danger-text transition-colors">
          Log out
        </button>
      </div>
    </div>
  );
}
