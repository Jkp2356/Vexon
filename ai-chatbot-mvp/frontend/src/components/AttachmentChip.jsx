import Icon from "./Icons.jsx";

const EXT_LABEL = {
  image: "IMG",
  pdf: "PDF",
  docx: "DOC",
  txt: "TXT",
  pptx: "PPT",
  csv: "CSV",
  xlsx: "XLS",
  zip: "ZIP",
};

export function labelForType(fileType) {
  return EXT_LABEL[fileType] || "FILE";
}

function formatSize(bytes) {
  if (!bytes) return "";
  if (bytes < 1024 * 1024) return `${Math.max(1, Math.round(bytes / 1024))} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
}

/**
 * Attachment card: type badge + filename + "size, N pages" line. Works for
 * the composer (progress / error / remove) and for sent messages (click to
 * preview).
 */
export default function AttachmentChip({
  filename,
  fileType,
  status, // "uploading" | "processing" | "ready" | "error"
  progress,
  errorMessage,
  sizeBytes,
  pageCount,
  onClick,
  onRemove,
}) {
  const clickable = status === "ready" && Boolean(onClick);
  const busy = status === "uploading" || status === "processing";

  let sub = [formatSize(sizeBytes), pageCount ? `${pageCount} page${pageCount === 1 ? "" : "s"}` : ""]
    .filter(Boolean)
    .join(", ");
  if (status === "uploading") sub = `Uploading ${progress ?? 0}%`;
  else if (status === "processing") sub = "Reading file…";
  else if (status === "error") sub = errorMessage || "Couldn't be read";

  return (
    <div
      onClick={clickable ? onClick : undefined}
      title={status === "error" ? errorMessage : filename}
      className={`group flex items-center gap-2.5 max-w-[260px] rounded-[10px] border pl-2 pr-3 py-[7px] text-[13px] leading-snug ${
        status === "error" ? "border-danger-border bg-danger-bg text-danger-text" : "border-line bg-base text-text"
      } ${clickable ? "cursor-pointer hover:border-accent" : ""}`}
    >
      <span
        className={`w-[30px] h-[30px] rounded-md grid place-items-center text-[10.5px] font-semibold shrink-0 bg-accentbg text-accent ${
          busy ? "animate-pulse" : ""
        }`}
      >
        {labelForType(fileType)}
      </span>
      <span className="min-w-0 flex-1">
        <span className="block truncate">{filename}</span>
        {sub && <small className={`block truncate ${status === "error" ? "" : "text-subtext"}`}>{sub}</small>}
      </span>
      {onRemove && !busy && (
        <button
          onClick={(e) => {
            e.stopPropagation();
            onRemove();
          }}
          className="shrink-0 text-subtext hover:text-text"
          title="Remove"
        >
          <Icon name="x" className="!w-4 !h-4" />
        </button>
      )}
    </div>
  );
}
