"""
Retrieval-augmented generation over uploaded documents.

Two distinct paths, per the spec:

1. Whole-document questions ("summarize this", "what is this about") never
   use retrieval -- they read every page, summarize each, and merge the
   summaries into one complete explanation (map-reduce).
2. Specific questions ("what does page 8 say", "what are the advantages")
   use semantic retrieval: embed the query, find the closest chunks, merge
   adjacent chunks from the same page/area, and hand that as context.
"""
from __future__ import annotations

import json
import logging
import re

import numpy as np
from fastapi.concurrency import run_in_threadpool
from sqlalchemy.orm import Session

from app.config import settings
from app.database import SessionLocal
from app.models import Attachment, DocumentChunk
from app.services import file_processing
from app.services.ollama_service import OllamaError, embed_text, generate_once

logger = logging.getLogger(__name__)


# --- Intent detection --------------------------------------------------

_DOC_NOUN = (
    r"(?:pdf|pdfs|ppt|pptx|powerpoint|presentation|slides?|slide deck|deck|document|doc|docx|"
    r"file|notes|paper|article|book|report|attachment|handout|lecture)"
)
_STRONG_DOC_NOUN = r"(?:pdf|ppt|pptx|powerpoint|presentation|slides|slide deck|deck|document|doc|file)"
_EXPLAIN_VERB = (
    r"(?:explain|summari[sz]e|describe|walk me through|go through|break ?down|teach me|"
    r"read|cover|analy[sz]e)"
)
_WHOLE_DOC_PATTERNS = [
    r"\bsummar(?:y|ize|ise)\b",
    r"\boverview\b",
    r"\btl;?dr\b",
    # "explain this ppt", "explain the uploaded pdf in points", "walk me through this file"
    rf"\b{_EXPLAIN_VERB}\s+(?:me\s+)?(?:this|the|that|my|attached|uploaded)\s+(?:\w+\s+){{0,2}}{_DOC_NOUN}\b(?!\s+(?:system|format|structure|extension|descriptor|handling))",
    # "explain ppt", "explain pdf"
    rf"\bexplain\s+{_STRONG_DOC_NOUN}\b",
    # "explain the whole/entire/full ppt", "go through all the slides"
    rf"\b{_EXPLAIN_VERB}\b[^.?!\n]{{0,30}}\b(?:whole|entire|full|complete|all)\b[^.?!\n]{{0,20}}\b{_DOC_NOUN}\b",
    # "give me notes of this pdf", "key points from the document"
    rf"\b(?:notes|key points|main points|short notes|points)\b[^.?!\n]{{0,25}}\b{_DOC_NOUN}\b",
    r"\bnotes (?:from|of) (?:this|it|that)\b",
    rf"\beverything\b[^.?!\n]{{0,20}}\b(?:this|the)\s+(?:\w+\s+)?{_DOC_NOUN}\b",
    # "what is this pdf about", "what does this file contain"
    rf"\bwhat(?:'s| is| does)\b[^.?!\n]{{0,15}}\b(?:this|the)\s+(?:\w+\s+)?{_DOC_NOUN}\b[^.?!\n]{{0,15}}\b(?:about|contain|cover|say|include)",
    r"\bwhat('s| is) this about\b",
    r"\b(?:slide by slide|page by page|section by section)\b",
]
_WHOLE_DOC_RE = re.compile("|".join(_WHOLE_DOC_PATTERNS), re.IGNORECASE)


# "page 8", "pages 3-5", "p. 12", "slide 4", "pg 2"
_PAGE_REF_RE = re.compile(
    r"\b(?:pages?|pg\.?|p\.|slides?)\s*(\d{1,4})(?:\s*(?:-|\u2013|to)\s*(\d{1,4}))?",
    re.IGNORECASE,
)
_MAX_PAGES_PER_REF = 10


def extract_page_refs(question: str) -> set[int]:
    """Page/slide numbers the user explicitly asked about (ranges expanded)."""
    pages: set[int] = set()
    for m in _PAGE_REF_RE.finditer(question or ""):
        start = int(m.group(1))
        end = int(m.group(2)) if m.group(2) else start
        if end < start or end - start >= _MAX_PAGES_PER_REF:
            end = start
        pages.update(range(start, end + 1))
    return pages


def is_whole_document_question(question: str) -> bool:
    # "Summarize page 8" is a *targeted* question: it must go through
    # page-aware retrieval, not the whole-document map-reduce summary.
    if extract_page_refs(question):
        return False
    return bool(_WHOLE_DOC_RE.search(question or ""))


# --- Ingestion: chunk + embed an attachment -----------------------------


async def process_document_attachment(db: Session, attachment: Attachment) -> None:
    """
    Extracts text, stores it on the attachment, chunks it, and embeds each
    chunk for later retrieval. Any failure marks the attachment as errored
    rather than raising -- uploads should never crash the backend.
    """
    logger.info("Processing document attachment %s (%s)", attachment.id, attachment.filename)
    try:
        from pathlib import Path

        # PDF parsing / OCR is CPU-bound and synchronous: run it in the
        # threadpool so a big scan can't freeze every other request.
        result = await run_in_threadpool(
            file_processing.extract,
            Path(attachment.storage_path),
            attachment.file_type,
            attachment.mime_type,
        )
        notes = list(result.notes)
        if not result.pages and len(result.full_text) > settings.MAX_INDEXED_CHARS:
            result.full_text = result.full_text[: settings.MAX_INDEXED_CHARS]
            notes.append(
                f"This file is very large, so only its first {settings.MAX_INDEXED_CHARS:,} "
                "characters were read and indexed."
            )
        attachment.extracted_text = result.full_text
        attachment.page_count = result.page_count
        # Non-fatal caveats (e.g. "pages 3, 5 are scanned and OCR is missing").
        attachment.error_message = " ".join(notes) if notes else None

        if result.pages:
            chunks = file_processing.chunk_pages(
                result.pages, settings.CHUNK_SIZE_CHARS, settings.CHUNK_OVERLAP_CHARS
            )
        else:
            chunks = file_processing.chunk_plain_text(
                result.full_text, settings.CHUNK_SIZE_CHARS, settings.CHUNK_OVERLAP_CHARS
            )

        # Chunks are stored WITHOUT embeddings so the file is usable (keyword
        # + page retrieval) the moment text extraction finishes. Embeddings
        # are filled in afterwards by embed_attachment_chunks() in the
        # background, so a slow Ollama never holds the upload hostage.
        for i, chunk in enumerate(chunks):
            db.add(
                DocumentChunk(
                    attachment_id=attachment.id,
                    chunk_index=i,
                    page_number=chunk.page_number,
                    text=chunk.text,
                    embedding_json=None,
                )
            )

        attachment.status = "ready"
        db.commit()
        logger.info(
            "Attachment %s ready (%d pages, %d chunks)",
            attachment.id, result.page_count or 0, len(chunks),
        )
    except file_processing.ExtractionError as exc:
        logger.warning("Extraction error for attachment %s: %s", attachment.id, exc)
        db.rollback()
        attachment.status = "error"
        attachment.error_message = str(exc)
        db.commit()
    except Exception as exc:  # noqa: BLE001 - last line of defense, never crash
        logger.error("Unexpected error processing attachment %s", attachment.id, exc_info=True)
        db.rollback()
        attachment.status = "error"
        attachment.error_message = "Something went wrong while processing this file."
        db.commit()


async def embed_attachment_chunks(attachment_id: str) -> None:
    """Background step: embeds every not-yet-embedded chunk of an attachment,
    committing in small batches. Uses its own DB session (the request's session
    is gone by the time this runs). Never raises."""
    db = SessionLocal()
    try:
        chunks = (
            db.query(DocumentChunk)
            .filter(DocumentChunk.attachment_id == attachment_id, DocumentChunk.embedding_json.is_(None))
            .order_by(DocumentChunk.chunk_index)
            .all()
        )
        consecutive_failures = 0
        done = 0
        for i, chunk in enumerate(chunks):
            try:
                chunk.embedding_json = json.dumps(await embed_text(chunk.text))
                consecutive_failures = 0
                done += 1
            except OllamaError:
                consecutive_failures += 1
                logger.warning("Embedding failed for chunk %d of %s", chunk.chunk_index, attachment_id, exc_info=True)
                if consecutive_failures >= 3:
                    logger.warning(
                        "Embeddings unavailable; leaving %s on keyword retrieval.", attachment_id
                    )
                    break
            if (i + 1) % 8 == 0:
                db.commit()
        db.commit()
        logger.info("Embedded %d/%d chunks for attachment %s", done, len(chunks), attachment_id)
    except Exception:  # noqa: BLE001
        logger.error("Background embedding crashed for %s", attachment_id, exc_info=True)
        db.rollback()
    finally:
        db.close()


async def process_document_in_background(attachment_id: str) -> None:
    """Whole ingestion pipeline for the upload endpoint's background task:
    extract/OCR -> chunk -> mark ready -> embed. Never raises."""
    db = SessionLocal()
    ready = False
    try:
        attachment = db.query(Attachment).filter(Attachment.id == attachment_id).first()
        if attachment is None:
            return
        await process_document_attachment(db, attachment)
        ready = attachment.status == "ready"
    except Exception:  # noqa: BLE001
        logger.error("Background processing crashed for %s", attachment_id, exc_info=True)
        try:
            db.rollback()
            attachment = db.query(Attachment).filter(Attachment.id == attachment_id).first()
            if attachment is not None:
                attachment.status = "error"
                attachment.error_message = "Something went wrong while processing this file."
                db.commit()
        except Exception:  # noqa: BLE001
            logger.error("Could not record failure for %s", attachment_id, exc_info=True)
    finally:
        db.close()
    if ready:
        await embed_attachment_chunks(attachment_id)


# --- Whole-document summarization (map-reduce) --------------------------


def _group_pages_for_summarization(full_text: str, max_group_chars: int = 3000) -> list[str]:
    """Groups the "[Page N]\\n..." blocks produced by extraction into chunks
    small enough for a single summarization call, without splitting a page
    across two groups when avoidable."""
    blocks = re.split(r"(?=\[Page \d+\]|\[Slide \d+\])", full_text)
    blocks = [b for b in blocks if b.strip()]
    if not blocks:
        return [full_text] if full_text.strip() else []

    # A single block can exceed the limit (any unpaged file: txt, code, csv,
    # docx...). Split those so no summarization call overflows the context.
    sized: list[str] = []
    for block in blocks:
        if len(block) > max_group_chars:
            sized.extend(
                c.text for c in file_processing.chunk_plain_text(block, max_group_chars, 0)
            )
        else:
            sized.append(block)
    blocks = sized

    groups: list[str] = []
    current = ""
    for block in blocks:
        if current and len(current) + len(block) > max_group_chars:
            groups.append(current)
            current = block
        else:
            current += block
    if current:
        groups.append(current)
    return groups


_MAP_PROMPT = (
    "You are making study notes from one part of a larger document (it may be slides or "
    "pages). Write POINT-WISE notes in Markdown: for every slide/page or topic in this "
    "excerpt, give a bold title line, then 2-6 short bullet points covering definitions, "
    "key facts, steps, formulas, numbers and examples. Do not skip any slide/page. Put the "
    "reference on the title line, like **Slide 4 - Topic** or **Topic (p. 4)**, using the "
    "[Page N] / [Slide N] markers. Use only what is in the excerpt. No introduction and no "
    "conclusion.\n\n"
)
_CONDENSE_PROMPT = (
    "Condense these study notes to roughly half their length. Keep EVERY bold title line "
    "(with its slide/page reference) and the most important bullet under each; drop minor "
    "detail. Output Markdown in the same style.\n\n"
)
_SINGLE_PROMPT = (
    "Write POINT-WISE study notes in Markdown for the following document: a bold title line "
    "for each slide/page or topic, then short bullet points with the key facts, definitions, "
    "steps, formulas and examples. Keep references like (p. N) / (Slide N) on the title "
    "lines, using the [Page N] / [Slide N] markers.\n\n"
)
# Notes passed to the final answer must fit comfortably inside the model's context window.
_NOTES_BUDGET_CHARS = 12000


async def summarize_whole_document(attachment: Attachment) -> str:
    """
    Builds point-wise notes for a whole file. Short files are done in one call;
    longer ones map over groups of pages/slides (notes per group, in order) and,
    only if the notes would be too long for the final answer's context window,
    condense them in rounds. The chat turn then turns these notes into the final
    structured explanation.
    """
    text = (attachment.extracted_text or "").strip()
    if not text:
        return "I couldn't find any readable text in this file to summarize."

    if len(text) <= 4000:
        return await generate_once(_SINGLE_PROMPT + text)

    groups = _group_pages_for_summarization(text, max_group_chars=4000)
    sampled = False
    if len(groups) > settings.MAX_SUMMARY_GROUPS:
        # Very long file: cover evenly spaced sections rather than make
        # hundreds of sequential model calls.
        n = settings.MAX_SUMMARY_GROUPS
        picks = sorted({round(i * (len(groups) - 1) / (n - 1)) for i in range(n)})
        groups = [groups[i] for i in picks]
        sampled = True
    logger.info("Explaining %s in %d group(s)", attachment.filename, len(groups))

    notes: list[str] = []
    for i, group in enumerate(groups):
        try:
            notes.append(await generate_once(_MAP_PROMPT + group))
        except OllamaError as exc:
            logger.warning("Notes step %d failed for %s: %s", i, attachment.filename, exc)

    merged = "\n\n".join(n.strip() for n in notes if n.strip())
    if not merged:
        raise OllamaError("Couldn't generate notes for this file.")

    rounds = 0
    while len(merged) > _NOTES_BUDGET_CHARS and rounds < 3:
        parts, cur = [], ""
        for block in merged.split("\n\n"):
            if cur and len(cur) + len(block) > 8000:
                parts.append(cur)
                cur = ""
            cur += ("\n\n" if cur else "") + block
        if cur:
            parts.append(cur)
        condensed = []
        for part in parts:
            try:
                condensed.append((await generate_once(_CONDENSE_PROMPT + part)).strip())
            except OllamaError:
                condensed.append(part[: _NOTES_BUDGET_CHARS // max(len(parts), 1)])
        merged = "\n\n".join(condensed)
        rounds += 1
    merged = merged[:_NOTES_BUDGET_CHARS]

    if sampled:
        merged = (
            "(Note: this is a very long file; these notes cover evenly spaced "
            "sections, not every page. Say so briefly.)\n\n" + merged
        )
    return merged


# --- Semantic retrieval for specific questions --------------------------


def _cosine_sim(a: np.ndarray, b: np.ndarray) -> float:
    denom = (np.linalg.norm(a) * np.linalg.norm(b))
    if denom == 0:
        return 0.0
    return float(np.dot(a, b) / denom)


_STOPWORDS = frozenset(
    "the and for are but not you all can had her was one our out has have this that "
    "with from what when where which who how why does did about into than then them "
    "they their there these those will would could should been being were your page "
    "pages slide slides pdf document file tell explain say says mention mentioned".split()
)


def _keyword_scores(chunks: list[DocumentChunk], query: str) -> list[tuple[float, DocumentChunk]]:
    """Cheap lexical fallback used when embeddings are unavailable."""
    terms = {
        w for w in re.findall(r"[a-z0-9]{3,}", (query or "").lower()) if w not in _STOPWORDS
    }
    scored: list[tuple[float, DocumentChunk]] = []
    for chunk in chunks:
        if not terms:
            scored.append((0.0, chunk))
            continue
        text = chunk.text.lower()
        hits = sum(1 for t in terms if t in text)
        scored.append((hits / len(terms), chunk))
    return scored


async def _score_chunks(
    chunks: list[DocumentChunk], query: str
) -> list[tuple[float, DocumentChunk]]:
    """Cosine similarity when embeddings exist; keyword overlap otherwise."""
    embedded = [c for c in chunks if c.embedding_json]
    # Embeddings are filled in after upload; until every chunk has one, mixing
    # scores would skew results, so use keyword matching in the meantime.
    if embedded and len(embedded) == len(chunks):
        try:
            query_vec = np.array(await embed_text(query))
            return [
                (_cosine_sim(query_vec, np.array(json.loads(c.embedding_json))), c)
                for c in embedded
            ]
        except OllamaError as exc:
            logger.warning("Query embedding failed, using keyword retrieval: %s", exc)
    else:
        logger.info("Embeddings not (fully) available yet; using keyword retrieval.")
    return _keyword_scores(chunks, query)


async def semantic_retrieve(
    db: Session, attachments: list[Attachment], query: str, top_k: int | None = None
) -> str:
    """
    Finds the most relevant chunks across the given attachments and returns
    one context string where every excerpt carries a page/slide label, so the
    model can cite pages.

    Selection order (all bounded by RETRIEVAL_MAX_CONTEXT_CHARS):
      1. chunks on any page the user explicitly named ("what does page 8 say")
      2. the top_k chunks by semantic (or keyword, as fallback) similarity
      3. neighbouring chunks of those hits, while budget remains
    The result is returned in reading order.
    """
    top_k = top_k or settings.RETRIEVAL_TOP_K
    budget = settings.RETRIEVAL_MAX_CONTEXT_CHARS

    by_attachment: dict[str, list[DocumentChunk]] = {
        att.id: sorted(att.chunks, key=lambda c: c.chunk_index) for att in attachments
    }
    all_chunks = [c for lst in by_attachment.values() for c in lst]
    if not all_chunks:
        logger.warning("No chunks stored for these attachments; using raw text.")
        return "\n\n".join((a.extracted_text or "")[: budget // max(len(attachments), 1)] for a in attachments)

    selected: dict[str, DocumentChunk] = {}
    used = 0

    def try_add(chunk: DocumentChunk) -> bool:
        nonlocal used
        if chunk.id in selected:
            return True
        # Always allow the first chunk, even if it alone exceeds the budget.
        if selected and used + len(chunk.text) > budget:
            return False
        selected[chunk.id] = chunk
        used += len(chunk.text)
        return True

    # 1. Explicit page references.
    wanted_pages = extract_page_refs(query)
    if wanted_pages:
        for c in all_chunks:
            if c.page_number in wanted_pages:
                try_add(c)

    # 2. Best matches.
    scored = await _score_chunks(all_chunks, query)
    scored.sort(key=lambda x: x[0], reverse=True)
    top_chunks = [c for _, c in scored[:top_k]]
    for c in top_chunks:
        try_add(c)

    # 3. Neighbours, so excerpts aren't cut off mid-thought.
    for c in top_chunks:
        siblings = by_attachment.get(c.attachment_id, [])
        idx = next((i for i, x in enumerate(siblings) if x.id == c.id), None)
        if idx is None:
            continue
        for j in (idx - 1, idx + 1):
            if 0 <= j < len(siblings):
                try_add(siblings[j])

    # Reading order: by document (as attached), then chunk order.
    att_order = {att.id: i for i, att in enumerate(attachments)}
    att_by_id = {att.id: att for att in attachments}
    ordered = sorted(
        selected.values(), key=lambda c: (att_order.get(c.attachment_id, 0), c.chunk_index)
    )

    multi = len(attachments) > 1
    parts = []
    for c in ordered:
        att = att_by_id.get(c.attachment_id)
        unit = "Slide" if att is not None and att.file_type == "pptx" else "Page"
        name = att.filename if (multi and att is not None) else None
        if c.page_number and name:
            label = f"[{name} - {unit} {c.page_number}]"
        elif c.page_number:
            label = f"[{unit} {c.page_number}]"
        elif name:
            label = f"[{name}]"
        else:
            label = ""
        parts.append(f"{label}\n{c.text.strip()}" if label else c.text.strip())

    return "\n\n---\n\n".join(parts)
