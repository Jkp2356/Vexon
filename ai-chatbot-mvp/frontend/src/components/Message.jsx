import { useState } from "react";
import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";
import { Prism as SyntaxHighlighter } from "react-syntax-highlighter";
import { oneDark } from "react-syntax-highlighter/dist/esm/styles/prism";
import AttachmentChip from "./AttachmentChip.jsx";
import Icon from "./Icons.jsx";
import { markdownToShareText, truncateForUrl } from "../utils/shareText.js";

function Act({ icon, children, on, ...props }) {
  return (
    <button
      {...props}
      className={`flex items-center gap-1.5 px-2 py-[5px] rounded-[7px] text-[13px] ${
        on ? "bg-panel2 text-text" : "text-subtext hover:bg-panel2 hover:text-text"
      }`}
    >
      <Icon name={icon} className="!w-[15px] !h-[15px]" />
      {children}
    </button>
  );
}

const pill = "border border-line rounded-lg px-[11px] py-[5px] text-[13px] text-text hover:bg-panel2 disabled:opacity-40";

export default function Message({
  role,
  content,
  streaming,
  attachments,
  onPreviewAttachment,
  canRegenerate,
  onRegenerate,
  speaking,
  onSpeak,
  onShareConversation,
  shareConversationBusy,
}) {
  const isUser = role === "user";
  const [copied, setCopied] = useState(false);
  const [shareOpen, setShareOpen] = useState(false);
  const canNativeShare = typeof navigator !== "undefined" && typeof navigator.share === "function";

  async function handleNativeShare() {
    try {
      await navigator.share({ title: "Vexon answer", text: markdownToShareText(content) });
      setShareOpen(false);
    } catch {
      /* dismissed */
    }
  }

  async function handleCopy() {
    try {
      await navigator.clipboard.writeText(content || "");
      setCopied(true);
      setTimeout(() => setCopied(false), 1500);
    } catch {
      /* clipboard denied */
    }
  }

  // Your messages get a soft bubble; replies read like a document.
  if (isUser) {
    return (
      <div className="flex justify-end mb-[22px]">
        <div className="max-w-[92%] sm:max-w-[82%] bg-panel2 rounded-[14px] px-3.5 py-2.5">
          {attachments && attachments.length > 0 && (
            <div className={`flex flex-wrap gap-2 ${content ? "mb-2" : ""}`}>
              {attachments.map((a) => (
                <AttachmentChip
                  key={a.id}
                  filename={a.filename}
                  fileType={a.file_type}
                  sizeBytes={a.size_bytes}
                  pageCount={a.page_count}
                  status="ready"
                  onClick={() => onPreviewAttachment?.(a)}
                />
              ))}
            </div>
          )}
          {content && <p className="whitespace-pre-wrap">{content}</p>}
        </div>
      </div>
    );
  }

  return (
    <div className="mb-8">
      <div className="prose prose-sm prose-signal max-w-none text-[15px] leading-relaxed prose-p:my-2 prose-headings:font-semibold prose-headings:tracking-tight prose-h1:text-lg prose-h2:text-lg prose-h2:mt-0 prose-h2:mb-2 prose-h3:text-[15px] prose-h3:mt-5 prose-h3:mb-1.5 prose-h4:text-[15px] prose-li:my-1 prose-ul:my-1.5 prose-ol:my-1.5 prose-pre:bg-transparent prose-pre:p-0 prose-code:before:content-none prose-code:after:content-none">
        <ReactMarkdown
          remarkPlugins={[remarkGfm]}
          components={{
            code({ node, className, children, ...props }) {
              const text = String(children);
              const match = /language-([\w-]+)/.exec(className || "");
              const isBlock = Boolean(match) || text.includes("\n");
              return isBlock ? (
                <SyntaxHighlighter
                  style={oneDark}
                  language={match ? match[1] : "text"}
                  PreTag="div"
                  customStyle={{ borderRadius: "0.6rem", fontSize: "13px", border: "1px solid var(--color-line)" }}
                  {...props}
                >
                  {text.replace(/\n$/, "")}
                </SyntaxHighlighter>
              ) : (
                <code className="bg-panel2 px-1.5 py-0.5 rounded text-text font-mono text-[13px]" {...props}>
                  {children}
                </code>
              );
            },
            table({ node, children, ...props }) {
              return (
                <div className="overflow-x-auto my-3 rounded-lg border border-line">
                  <table className="my-0 w-full" {...props}>
                    {children}
                  </table>
                </div>
              );
            },
          }}
        >
          {content || " "}
        </ReactMarkdown>
        {streaming && <span className="cursor-blink text-subtext font-mono">▍</span>}
      </div>

      {!streaming && content && (
        <>
          <div className="flex flex-wrap items-center gap-0.5 mt-3.5 -ml-2">
            <Act icon={copied ? "check" : "copy"} onClick={handleCopy} title="Copy response">
              {copied ? "Copied" : "Copy"}
            </Act>
            {onSpeak && (
              <Act icon={speaking ? "stop" : "vol"} onClick={onSpeak} on={speaking} title={speaking ? "Stop reading" : "Read aloud"}>
                {speaking ? "Stop" : "Read aloud"}
              </Act>
            )}
            <Act icon="share" on={shareOpen} onClick={() => setShareOpen((v) => !v)} aria-expanded={shareOpen} title="Share this answer">
              Share
            </Act>
            {canRegenerate && (
              <Act icon="redo" onClick={onRegenerate} title="Regenerate response">
                Regenerate
              </Act>
            )}
          </div>

          {shareOpen && (
            <div className="flex flex-wrap gap-2 mt-1.5">
              {canNativeShare && (
                <button onClick={handleNativeShare} className={pill}>
                  Share…
                </button>
              )}
              <a
                href={`https://wa.me/?text=${encodeURIComponent(truncateForUrl(markdownToShareText(content)))}`}
                target="_blank"
                rel="noopener noreferrer"
                className={pill}
              >
                WhatsApp
              </a>
              <a
                href={`mailto:?subject=${encodeURIComponent("Answer from Vexon")}&body=${encodeURIComponent(
                  truncateForUrl(markdownToShareText(content))
                )}`}
                className={pill}
              >
                Email
              </a>
              {onShareConversation && (
                <button
                  onClick={() => {
                    setShareOpen(false);
                    onShareConversation();
                  }}
                  disabled={shareConversationBusy}
                  title="Create a public read-only link to this whole conversation"
                  className={pill}
                >
                  Link to chat
                </button>
              )}
            </div>
          )}
        </>
      )}
    </div>
  );
}
