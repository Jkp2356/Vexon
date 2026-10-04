import { useEffect, useState } from "react";
import Message from "./Message.jsx";
import { Mark } from "./Icons.jsx";
import { getSharedConversation } from "../api/conversations.js";

export default function SharedView({ shareToken }) {
  const [conversation, setConversation] = useState(null);
  const [error, setError] = useState(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    getSharedConversation(shareToken)
      .then(setConversation)
      .catch((err) => setError(err.message || "This link isn't available."))
      .finally(() => setLoading(false));
  }, [shareToken]);

  return (
    <div className="min-h-[100dvh] w-screen bg-base text-text flex items-start justify-center p-4 sm:p-8">
      <div className="w-full max-w-2xl">
        <header className="flex items-center gap-3 mb-6">
          <Mark size={28} />
          <div>
            <h1 className="font-semibold text-text leading-none">Vexon</h1>
            <p className="text-xs text-subtext mt-0.5">Shared conversation · read-only</p>
          </div>
        </header>

        {loading && <p className="text-subtext text-sm">Loading…</p>}

        {error && (
          <div className="rounded-xl px-4 py-3 text-sm bg-danger-bg border border-danger-border text-danger-text">
            {error}
          </div>
        )}

        {conversation && (
          <>
            <h2 className="text-xl font-semibold text-text mb-4">{conversation.title}</h2>
            <div className="pb-10">
              {conversation.messages.map((m) => (
                <Message key={m.id} role={m.role} content={m.content} />
              ))}
            </div>
          </>
        )}

        <footer className="border-t border-line pt-4 pb-8 text-center">
          <a href="/" className="text-sm text-accent hover:underline">
            Start your own conversation on Vexon →
          </a>
        </footer>
      </div>
    </div>
  );
}
