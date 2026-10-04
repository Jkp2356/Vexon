import { useCallback, useEffect, useRef, useState } from "react";
import Sidebar from "./Sidebar.jsx";
import ChatWindow from "./ChatWindow.jsx";
import ProfilePage from "./ProfilePage.jsx";
import ShareDialog from "./ShareDialog.jsx";
import Toast from "./Toast.jsx";
import { useAuth } from "../context/AuthContext.jsx";
import { streamChat } from "../api/chat.js";
import {
  createConversation,
  deleteConversation,
  getConversation,
  listConversations,
  renameConversation,
  shareConversation,
  unshareConversation,
} from "../api/conversations.js";

export default function ChatShell() {
  const { token, user } = useAuth();
  const [conversations, setConversations] = useState([]);
  const [activeId, setActiveId] = useState(null);
  const [messages, setMessages] = useState([]);
  const [isStreaming, setIsStreaming] = useState(false);
  const [error, setError] = useState(null);
  const [view, setView] = useState("chat"); // "chat" | "profile"
  const [shareInfo, setShareInfo] = useState(null); // { share_path } | null
  const [shareBusy, setShareBusy] = useState(false);
  const [sidebarOpen, setSidebarOpen] = useState(false);
  const controllerRef = useRef(null);

  useEffect(() => {
    listConversations(token)
      .then(setConversations)
      .catch(() => {
        /* non-fatal: sidebar just starts empty */
      });
  }, [token]);

  const upsertConversation = useCallback((convo) => {
    setConversations((prev) => {
      const rest = prev.filter((c) => c.id !== convo.id);
      return [convo, ...rest].sort((a, b) => new Date(b.updated_at) - new Date(a.updated_at));
    });
  }, []);

  function handleNewChat() {
    controllerRef.current?.abort();
    setActiveId(null);
    setMessages([]);
    setError(null);
    setIsStreaming(false);
    setView("chat");
  }

  async function handleSelect(id) {
    if (id === activeId && view === "chat") return;
    controllerRef.current?.abort();
    setIsStreaming(false);
    setError(null);
    setView("chat");
    setActiveId(id);
    try {
      const convo = await getConversation(token, id);
      setMessages(convo.messages.map((m) => ({ role: m.role, content: m.content })));
    } catch (err) {
      setError(err.message || "Couldn't load that conversation.");
      setMessages([]);
    }
  }

  async function handleDelete(id) {
    try {
      await deleteConversation(token, id);
    } catch (err) {
      setError(err.message || "Couldn't delete that conversation.");
      return;
    }
    setConversations((prev) => prev.filter((c) => c.id !== id));
    if (activeId === id) {
      setActiveId(null);
      setMessages([]);
    }
  }

  async function handleRename(id, title) {
    try {
      const updated = await renameConversation(token, id, title);
      upsertConversation(updated);
    } catch (err) {
      setError(err.message || "Couldn't rename that conversation.");
    }
  }

  // Shared streaming plumbing used by both send() and regenerate(). Assumes
  // `messages` state already reflects the desired optimistic UI (the new
  // user+assistant pair for send, or the cleared assistant slot for
  // regenerate) -- this just drives the network call and appends chunks to
  // whichever message is at `assistantIndex`.
  function runStream({ conversationId, outgoingMessages, attachmentIds, regenerate, assistantIndex }) {
    setIsStreaming(true);
    let assistantText = "";
    controllerRef.current = streamChat({
      messages: outgoingMessages,
      token,
      conversationId,
      attachmentIds,
      regenerate,
      onChunk: (chunk) => {
        assistantText += chunk;
        setMessages((prev) => {
          const copy = [...prev];
          copy[assistantIndex] = { role: "assistant", content: assistantText };
          return copy;
        });
      },
      onDone: async () => {
        setIsStreaming(false);
        // Re-fetch so the sidebar picks up the server-generated title and
        // fresh updated_at, rather than guessing at either on the client.
        try {
          const fresh = await getConversation(token, conversationId);
          upsertConversation({
            id: fresh.id,
            title: fresh.title,
            created_at: fresh.created_at,
            updated_at: fresh.updated_at,
            is_shared: fresh.is_shared,
          });
        } catch {
          /* non-fatal */
        }
      },
      onError: (message) => {
        setError(message);
        setIsStreaming(false);
      },
    });
  }

  async function send(text, attachments = []) {
    const trimmed = text.trim();
    if ((!trimmed && attachments.length === 0) || isStreaming) return;

    setError(null);

    let conversationId = activeId;
    if (!conversationId) {
      try {
        const convo = await createConversation(token, null);
        conversationId = convo.id;
        setActiveId(convo.id);
        upsertConversation(convo);
      } catch (err) {
        setError(err.message || "Couldn't start a new conversation.");
        return;
      }
    }

    const userMessage = { role: "user", content: trimmed, attachments };
    const assistantMessage = { role: "assistant", content: "" };
    // Only plain text goes to the model as conversation history; the backend
    // re-derives attachment context from attachment_ids on this turn only.
    const nextMessages = [...messages, { role: "user", content: trimmed }];
    const nextUiMessages = [...messages, userMessage, assistantMessage];

    setMessages(nextUiMessages);
    runStream({
      conversationId,
      outgoingMessages: nextMessages,
      attachmentIds: attachments.map((a) => a.id),
      regenerate: false,
      assistantIndex: nextUiMessages.length - 1,
    });
  }

  // Re-runs generation for the assistant reply at `assistantIndex`, reusing
  // the same preceding user turn. The backend swaps out the previous reply
  // rather than persisting a duplicate user message.
  function regenerate(assistantIndex) {
    if (isStreaming || !activeId) return;
    if (messages[assistantIndex]?.role !== "assistant") return;

    setError(null);
    const historyForModel = messages.slice(0, assistantIndex + 1).map((m) => ({
      role: m.role,
      content: m.content,
    }));

    setMessages((prev) => {
      const copy = [...prev];
      copy[assistantIndex] = { role: "assistant", content: "" };
      return copy;
    });

    runStream({
      conversationId: activeId,
      outgoingMessages: historyForModel,
      attachmentIds: [],
      regenerate: true,
      assistantIndex,
    });
  }

  function stop() {
    controllerRef.current?.abort();
    setIsStreaming(false);
  }

  async function openShare() {
    if (!activeId) return;
    setShareBusy(true);
    setError(null);
    try {
      const res = await shareConversation(token, activeId);
      setShareInfo(res);
      const current = conversations.find((c) => c.id === activeId);
      if (current) upsertConversation({ ...current, is_shared: true });
    } catch (err) {
      setError(err.message || "Couldn't create a share link.");
    } finally {
      setShareBusy(false);
    }
  }

  async function revokeShare() {
    if (!activeId) return;
    try {
      const updated = await unshareConversation(token, activeId);
      upsertConversation(updated);
      setShareInfo(null);
    } catch (err) {
      setError(err.message || "Couldn't revoke the share link.");
    }
  }

  const activeConversation = conversations.find((c) => c.id === activeId) || null;

  return (
    <div className="h-[100dvh] w-screen bg-base text-text flex overflow-hidden">
      <Sidebar
        conversations={conversations}
        activeId={activeId}
        view={view}
        onSelect={handleSelect}
        onNewChat={handleNewChat}
        onDelete={handleDelete}
        onRename={handleRename}
        user={user}
        onOpenProfile={() => setView("profile")}
        open={sidebarOpen}
        onClose={() => setSidebarOpen(false)}
      />
      <div className="flex-1 min-w-0 flex flex-col">
        {view === "profile" ? (
          <ProfilePage onBack={() => setView("chat")} onOpenSidebar={() => setSidebarOpen(true)} />
        ) : (
          <ChatWindow
            messages={messages}
            isStreaming={isStreaming}
            onSend={send}
            onStop={stop}
            onRegenerate={regenerate}
            conversationTitle={activeConversation?.title}
            isShared={activeConversation?.is_shared}
            canShare={Boolean(activeId)}
            onShareClick={openShare}
            shareBusy={shareBusy}
            token={token}
            conversationId={activeId}
            onOpenSidebar={() => setSidebarOpen(true)}
          />
        )}
      </div>

      {shareInfo && (
        <ShareDialog path={shareInfo.share_path} onClose={() => setShareInfo(null)} onRevoke={revokeShare} />
      )}

      <Toast message={error} onClose={() => setError(null)} />
    </div>
  );
}
