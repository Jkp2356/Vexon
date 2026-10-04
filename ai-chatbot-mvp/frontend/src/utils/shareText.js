// Turns a Markdown answer into text that reads well when pasted into chat apps
// (WhatsApp uses *bold*), email and share sheets.
export function markdownToShareText(markdown) {
  let text = String(markdown || "").replace(/\r\n/g, "\n");

  // Keep fenced code blocks as-is (WhatsApp renders ``` as monospace); only
  // transform the prose outside them.
  const parts = text.split(/(```[\s\S]*?```)/g);
  text = parts
    .map((part) => {
      if (part.startsWith("```")) return part;
      return part
        .replace(/^#{1,6}\s+(.+)$/gm, "*$1*") // headings -> bold line
        .replace(/\*\*(.+?)\*\*/g, "*$1*") // **bold** -> *bold*
        .replace(/^\s*[-*+]\s+/gm, "• ") // bullets
        // table separator rows (|---|---|), removed together with their newline
        .replace(/^[ \t]*\|?[ \t]*:?-{3,}:?[ \t]*(\|[ \t]*:?-{3,}:?[ \t]*)*\|?[ \t]*\n?/gm, "");
    })
    .join("");

  return text.replace(/\n{3,}/g, "\n\n").trim();
}

// URL-based channels (WhatsApp link, mailto) have practical length limits.
// Cut at a line boundary and say so, rather than silently losing the end.
export function truncateForUrl(text, max = 1500) {
  if (text.length <= max) return text;
  const cut = text.slice(0, max);
  const lastBreak = cut.lastIndexOf("\n");
  const base = lastBreak > max * 0.6 ? cut.slice(0, lastBreak) : cut;
  return `${base}\n…(continued — full answer in Vexon)`;
}
