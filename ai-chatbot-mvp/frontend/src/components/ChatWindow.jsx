import { useEffect, useRef, useState } from "react";
import Message from "./Message.jsx";
import AttachmentChip from "./AttachmentChip.jsx";
import AttachmentPreviewModal from "./AttachmentPreviewModal.jsx";
import Icon, { Mark } from "./Icons.jsx";
import { uploadFile, waitForAttachment } from "../api/uploads.js";
import { useSpeechToText, useTextToSpeech } from "../hooks/useVoice.js";

const SUGGESTIONS = [
  { icon: "doc", title: "Summarize a PDF", hint: "Scanned files too, with page references", attach: true, prefill: "Explain the whole PDF point wise" },
  { icon: "deck", title: "Explain a presentation", hint: "Slide by slide, in points", attach: true, prefill: "Explain the whole presentation slide by slide" },
  { icon: "img", title: "Read an image", hint: "Notes, charts, screenshots", attach: true, prefill: "What does this image say?" },
  { icon: "code", title: "Debug code", hint: "Paste a traceback or attach a file", prefill: "Help me debug this:\n\n" },
];

// Any file can be attached: the server reads documents, spreadsheets, slides,
// code/text, HTML, e-books and images, and clearly explains anything it can't
// read. So the picker is intentionally unrestricted.
const IMAGE_EXTS = new Set(["png", "jpg", "jpeg", "webp", "gif", "bmp", "tif", "tiff"]);
const TYPE_BY_EXT = {
  pdf: "pdf",
  docx: "docx",
  doc: "docx",
  odt: "docx",
  rtf: "docx",
  pptx: "pptx",
  ppt: "pptx",
  odp: "pptx",
  csv: "csv",
  tsv: "csv",
  xlsx: "xlsx",
  xls: "xlsx",
  ods: "xlsx",
  zip: "zip",
};

function guessTypeFromName(name) {
  const ext = name.split(".").pop()?.toLowerCase();
  if (IMAGE_EXTS.has(ext)) return "image";
  return TYPE_BY_EXT[ext] || "txt";
}

export default function ChatWindow({
  messages,
  isStreaming,
  onSend,
  onStop,
  onRegenerate,
  conversationTitle,
  isShared,
  canShare,
  onShareClick,
  shareBusy,
  token,
  conversationId,
  onOpenSidebar,
}) {
  const [input, setInput] = useState("");
  const [pending, setPending] = useState([]); // [{localId, filename, fileType, status, progress, errorMessage, attachment}]
  const [previewAttachment, setPreviewAttachment] = useState(null);
  const bottomRef = useRef(null);
  const fileInputRef = useRef(null);
  const textareaRef = useRef(null);

  // Voice: mic input fills the composer live as the user speaks; the
  // recognizer instance is created fresh each press, so it keeps working
  // after New Chat or switching conversations without any extra wiring.
  const speech = useSpeechToText({ onResult: setInput });
  const tts = useTextToSpeech();

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages]);

  // Stop any in-progress mic/TTS when the conversation changes so voice
  // features never "leak" from one chat into another.
  useEffect(() => {
    speech.stop();
    tts.stop();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [conversationId]);

  function handlePickFiles(e) {
    const files = Array.from(e.target.files || []);
    e.target.value = "";
    files.forEach(startUpload);
  }

  function startUpload(file) {
    const localId = `${file.name}-${Date.now()}-${Math.random()}`;
    setPending((prev) => [
      ...prev,
      { localId, filename: file.name, fileType: guessTypeFromName(file.name), status: "uploading", progress: 0 },
    ]);

    uploadFile({
      file,
      token,
      conversationId,
      onProgress: (pct) =>
        setPending((prev) =>
          prev.map((p) => (p.localId === localId ? { ...p, progress: pct, status: "processing" } : p))
        ),
    })
      .then((attachment) => {
        // Documents are processed server-side in the background: show the chip
        // as "processing" and poll until the file is actually ready/failed.
        if (attachment.status !== "processing") return attachment;
        setPending((prev) =>
          prev.map((p) => (p.localId === localId ? { ...p, status: "processing", progress: 100 } : p))
        );
        return waitForAttachment({ id: attachment.id, token });
      })
      .then((attachment) => {
        setPending((prev) =>
          prev.map((p) =>
            p.localId === localId
              ? {
                  ...p,
                  status: attachment.status,
                  fileType: attachment.file_type,
                  errorMessage: attachment.error_message,
                  attachment,
                }
              : p
          )
        );
      })
      .catch((err) => {
        setPending((prev) =>
          prev.map((p) =>
            p.localId === localId ? { ...p, status: "error", errorMessage: err.message } : p
          )
        );
      });
  }

  function removePending(localId) {
    setPending((prev) => prev.filter((p) => p.localId !== localId));
  }

  const filesBusy = pending.some((p) => p.status === "uploading" || p.status === "processing");

  function handleSend(overrideText) {
    // Don't send while a file is still being read -- it would go out without it.
    if (filesBusy) return;
    const text = overrideText ?? input;
    const readyAttachments = pending.filter((p) => p.status === "ready").map((p) => p.attachment);
    if ((!text.trim() && readyAttachments.length === 0) || isStreaming) return;
    speech.stop();
    onSend(text, readyAttachments);
    setInput("");
    setPending([]);
  }

  useEffect(() => {
    const el = textareaRef.current;
    if (!el) return;
    el.style.height = "auto";
    el.style.height = `${Math.min(el.scrollHeight, 160)}px`;
  }, [input]);

  function pickSuggestion(sug) {
    setInput(sug.prefill);
    if (sug.attach) fileInputRef.current?.click();
    else textareaRef.current?.focus();
  }

  function handleKeyDown(e) {
    if (e.key === "Enter" && !e.shiftKey) {
      e.preventDefault();
      handleSend();
    }
  }

  const hasMessages = messages.length > 0;
  const canSend = !filesBusy && (input.trim() || pending.some((p) => p.status === "ready"));

  const composer = (
    <div>
      <div className="border border-line rounded-[14px] px-3 pt-3 pb-2.5 bg-base focus-within:border-accent transition-colors">
        {pending.length > 0 && (
          <div className="flex flex-wrap gap-2 mb-2.5">
            {pending.map((p) => (
              <AttachmentChip
                key={p.localId}
                filename={p.filename}
                fileType={p.fileType}
                status={p.status}
                progress={p.progress}
                errorMessage={p.errorMessage}
                sizeBytes={p.attachment?.size_bytes}
                pageCount={p.attachment?.page_count}
                onRemove={() => removePending(p.localId)}
              />
            ))}
          </div>
        )}
        <textarea
          ref={textareaRef}
          rows={1}
          value={input}
          onChange={(e) => setInput(e.target.value)}
          onKeyDown={handleKeyDown}
          placeholder={speech.listening ? "Listening…" : "Message Vexon"}
          className="w-full bg-transparent resize-none outline-none placeholder:text-subtext text-text text-[15px] px-1 mb-2.5 max-h-40"
        />
        <div className="flex items-center gap-1">
          <input ref={fileInputRef} type="file" multiple onChange={handlePickFiles} className="hidden" />
          <button
            onClick={() => fileInputRef.current?.click()}
            title="Attach a file"
            className="w-8 h-8 rounded-lg grid place-items-center text-subtext hover:bg-panel2 hover:text-text"
          >
            <Icon name="clip" />
          </button>
          {speech.supported && (
            <button
              onClick={() => speech.toggle(input)}
              title={speech.listening ? "Stop listening" : "Speak your message"}
              className={`w-8 h-8 rounded-lg grid place-items-center ${
                speech.listening ? "bg-accentbg text-accent animate-pulse" : "text-subtext hover:bg-panel2 hover:text-text"
              }`}
            >
              <Icon name="mic" />
            </button>
          )}
          {isStreaming ? (
            <button
              onClick={onStop}
              title="Stop"
              className="ml-auto w-8 h-8 rounded-full grid place-items-center bg-text text-base"
            >
              <Icon name="stop" className="!w-4 !h-4" />
            </button>
          ) : (
            <button
              onClick={() => handleSend()}
              disabled={!canSend}
              title="Send"
              className="ml-auto w-8 h-8 rounded-full grid place-items-center bg-text text-base disabled:opacity-30"
            >
              <Icon name="up" />
            </button>
          )}
        </div>
      </div>
      {pending.some((p) => p.status === "error") && (
        <div className="mt-2 space-y-1">
          {pending
            .filter((p) => p.status === "error")
            .map((p) => (
              <p key={p.localId} className="text-xs text-danger-text">
                {p.filename}: {p.errorMessage || "This file couldn't be read."}
              </p>
            ))}
        </div>
      )}
      {filesBusy && (
        <p className="text-xs text-subtext mt-2">
          Reading your file — big or scanned PDFs can take a moment. You can send once it's ready.
        </p>
      )}
      <p className="text-center text-xs text-subtext mt-2.5">Answers can be wrong. Check anything important.</p>
    </div>
  );

  return (
    <div className="flex flex-col h-full min-h-0">
      <header
        className="flex items-center justify-between gap-3 px-4 sm:px-5 py-3 border-b border-line"
        style={{ paddingTop: "max(12px, env(safe-area-inset-top))" }}
      >
        <div className="flex items-center gap-2 min-w-0">
          <button
            onClick={onOpenSidebar}
            className="md:hidden w-8 h-8 -ml-1 grid place-items-center rounded-lg text-subtext hover:bg-panel2"
            title="Menu"
          >
            <Icon name="menu" />
          </button>
          <div className="min-w-0 font-medium">
            <span className="block truncate">{conversationTitle || "New chat"}</span>
            <small className="block font-normal text-subtext text-[12.5px]">
              {isShared ? "Shared · read-only link active" : "Private to you"}
            </small>
          </div>
        </div>
        <button
          onClick={onShareClick}
          disabled={!canShare || shareBusy}
          className="shrink-0 flex items-center gap-2 border border-line bg-base rounded-lg px-2.5 py-2 text-sm font-medium hover:bg-panel2 disabled:opacity-40 disabled:cursor-not-allowed"
        >
          <Icon name="share" />
          {shareBusy ? "Sharing…" : "Share"}
        </button>
      </header>

      {!hasMessages ? (
        <div className="flex-1 overflow-y-auto flex flex-col justify-center py-8">
          <div className="w-full max-w-[720px] mx-auto px-4 sm:px-5">
            <Mark size={48} />
            <h2 className="text-[26px] font-semibold tracking-tight mt-3.5">How can I help today?</h2>
            <p className="text-subtext text-sm mt-1 mb-5">Everything You Need to Level Up.</p>
            {composer}
            <div className="mt-[22px] border-t border-line">
              {SUGGESTIONS.map((sug) => (
                <button
                  key={sug.title}
                  onClick={() => pickSuggestion(sug)}
                  className="w-full flex items-center gap-3 px-1 py-3 border-b border-line text-[14.5px] text-left hover:bg-side"
                >
                  <Icon name={sug.icon} className="text-subtext" />
                  {sug.title}
                  <span className="hidden sm:block ml-auto text-subtext text-[13px] text-right">{sug.hint}</span>
                </button>
              ))}
            </div>
          </div>
        </div>
      ) : (
        <>
          <div className="flex-1 overflow-y-auto py-6">
            <div className="w-full max-w-[720px] mx-auto px-4 sm:px-5">
              {messages.map((m, i) => {
                const isLastAssistant = m.role === "assistant" && i === messages.length - 1;
                return (
                  <Message
                    key={i}
                    role={m.role}
                    content={m.content}
                    attachments={m.attachments}
                    onPreviewAttachment={setPreviewAttachment}
                    streaming={isStreaming && isLastAssistant}
                    canRegenerate={isLastAssistant && !isStreaming}
                    onRegenerate={() => onRegenerate?.(i)}
                    speaking={tts.speakingId === i}
                    onSpeak={tts.supported ? () => tts.speak(i, m.content) : null}
                    onShareConversation={canShare ? onShareClick : undefined}
                    shareConversationBusy={shareBusy}
                  />
                );
              })}
              <div ref={bottomRef} />
            </div>
          </div>
          <div
            className="w-full max-w-[720px] mx-auto px-4 sm:px-5 pb-4"
            style={{ paddingBottom: "max(16px, env(safe-area-inset-bottom))" }}
          >
            {composer}
          </div>
        </>
      )}

      {previewAttachment && (
        <AttachmentPreviewModal attachment={previewAttachment} token={token} onClose={() => setPreviewAttachment(null)} />
      )}
    </div>
  );
}
