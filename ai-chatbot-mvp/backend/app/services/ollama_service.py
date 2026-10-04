"""
Thin service layer around the Ollama HTTP API.

Keeping this separate from the router means we can later swap the backing
model/provider (e.g. a hosted API) without touching the API surface the
frontend depends on.
"""
from collections.abc import AsyncGenerator
import json
import logging
import time

import httpx

from app.config import settings
from app.schemas.chat import ChatMessage

logger = logging.getLogger(__name__)


class OllamaError(Exception):
    """Raised when Ollama can't be reached or returns an error."""


MODEL_MISSING_HINT = (
    "Gemma 3 model not found.\nRun:\nollama pull {model}"
)


def _model_missing_error(model: str) -> OllamaError:
    return OllamaError(MODEL_MISSING_HINT.format(model=model))


def _is_model_missing_response(status_code: int, body_text: str) -> bool:
    if status_code == 404:
        return True
    lowered = body_text.lower()
    return "not found" in lowered and "model" in lowered


# Positive results are cached briefly: embed_text() runs once per chunk during
# PDF ingestion, and re-listing installed models for every chunk doubled the
# number of HTTP calls to Ollama for no benefit.
_MODEL_OK_TTL_SECONDS = 60.0
_model_ok_until: dict[str, float] = {}


async def check_model_available(model: str | None = None) -> bool:
    """
    Checks whether the configured model is already pulled in Ollama, so we
    can show a friendly "run ollama pull ..." message instead of letting a
    404 bubble up mid-stream.
    """
    target = model or settings.OLLAMA_MODEL
    if _model_ok_until.get(target, 0.0) > time.monotonic():
        return True
    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            response = await client.get(f"{settings.OLLAMA_BASE_URL}/api/tags")
            if response.status_code != 200:
                # Can't tell either way -- let the actual chat call surface the error.
                return True
            data = response.json()
            names = {m.get("name", "") for m in data.get("models", [])}
            # Ollama tags are usually "name:tag" (e.g. "gemma3:4b"); accept an
            # exact match or a bare-name match against any installed tag.
            base = target.split(":")[0]
            found = any(n == target or n.split(":")[0] == base for n in names)
            if found:
                _model_ok_until[target] = time.monotonic() + _MODEL_OK_TTL_SECONDS
            return found
    except httpx.HTTPError:
        logger.warning("Could not reach Ollama to check installed models.", exc_info=True)
        return True  # don't block on a health-check failure; let the real call fail loudly


async def stream_chat(
    messages: list[ChatMessage],
    model: str | None = None,
    images: list[str] | None = None,
) -> AsyncGenerator[str, None]:
    """
    Streams assistant response tokens from Ollama's /api/chat endpoint.

    `images`, if given, is a list of base64-encoded image strings attached to
    the *last* message in `messages` (Ollama's vision input format), so
    Gemma 3 sees the image alongside whatever prompt/context precedes it.

    Yields raw text chunks as they arrive. Callers are responsible for
    packaging these into whatever wire format they expose (SSE, plain
    text stream, etc).
    """
    target_model = model or settings.OLLAMA_MODEL

    logger.info("Starting chat stream (model=%s, turns=%d, images=%d)",
                target_model, len(messages), len(images or []))

    if not await check_model_available(target_model):
        logger.warning("Model '%s' is not pulled in Ollama.", target_model)
        raise _model_missing_error(target_model)

    ollama_messages = [
        {"role": "system", "content": settings.SYSTEM_PROMPT},
        *[{"role": m.role, "content": m.content} for m in messages],
    ]
    if images and ollama_messages:
        ollama_messages[-1] = {**ollama_messages[-1], "images": images}

    payload = {
        "model": target_model,
        "messages": ollama_messages,
        "stream": True,
        "options": {"num_ctx": settings.OLLAMA_NUM_CTX},
    }

    timeout = httpx.Timeout(settings.OLLAMA_TIMEOUT_SECONDS)

    try:
        async with httpx.AsyncClient(timeout=timeout) as client:
            async with client.stream(
                "POST", f"{settings.OLLAMA_BASE_URL}/api/chat", json=payload
            ) as response:
                if response.status_code != 200:
                    body = await response.aread()
                    body_text = body.decode(errors="ignore")
                    if _is_model_missing_response(response.status_code, body_text):
                        raise _model_missing_error(target_model)
                    raise OllamaError(f"Ollama returned {response.status_code}: {body_text}")

                async for line in response.aiter_lines():
                    if not line.strip():
                        continue
                    try:
                        data = json.loads(line)
                    except json.JSONDecodeError:
                        continue

                    chunk = data.get("message", {}).get("content", "")
                    if chunk:
                        yield chunk

                    if data.get("done"):
                        break
        logger.info("Chat stream finished (model=%s)", target_model)
    except httpx.ConnectError as exc:
        logger.error("Could not connect to Ollama at %s", settings.OLLAMA_BASE_URL)
        raise OllamaError(
            "Could not connect to Ollama. Is it running? "
            f"(expected at {settings.OLLAMA_BASE_URL})"
        ) from exc
    except httpx.TimeoutException as exc:
        logger.error("Ollama timed out (model=%s)", target_model)
        raise OllamaError("Ollama took too long to respond.") from exc


async def generate_once(prompt: str, model: str | None = None, images: list[str] | None = None) -> str:
    """
    Non-streaming single-shot generation. Used internally for things the
    user never sees directly as a "chat message" -- e.g. per-page PDF
    summaries that later get merged into one final explanation.
    """
    target_model = model or settings.OLLAMA_MODEL

    if not await check_model_available(target_model):
        raise _model_missing_error(target_model)

    message: dict = {"role": "user", "content": prompt}
    if images:
        message["images"] = images

    payload = {
        "model": target_model,
        "messages": [message],
        "stream": False,
        "options": {"num_ctx": settings.OLLAMA_NUM_CTX},
    }

    timeout = httpx.Timeout(settings.OLLAMA_TIMEOUT_SECONDS)
    try:
        async with httpx.AsyncClient(timeout=timeout) as client:
            response = await client.post(f"{settings.OLLAMA_BASE_URL}/api/chat", json=payload)
            if response.status_code != 200:
                body_text = response.text
                if _is_model_missing_response(response.status_code, body_text):
                    raise _model_missing_error(target_model)
                raise OllamaError(f"Ollama returned {response.status_code}: {body_text}")
            data = response.json()
            return data.get("message", {}).get("content", "").strip()
    except httpx.ConnectError as exc:
        raise OllamaError(
            "Could not connect to Ollama. Is it running? "
            f"(expected at {settings.OLLAMA_BASE_URL})"
        ) from exc
    except httpx.TimeoutException as exc:
        raise OllamaError("Ollama took too long to respond.") from exc


async def embed_text(text: str) -> list[float]:
    """Gets a single embedding vector from Ollama's /api/embeddings endpoint."""
    if not await check_model_available(settings.EMBED_MODEL):
        raise OllamaError(
            f"Embedding model not found.\nRun:\nollama pull {settings.EMBED_MODEL}"
        )

    timeout = httpx.Timeout(settings.EMBED_TIMEOUT_SECONDS)
    try:
        async with httpx.AsyncClient(timeout=timeout) as client:
            response = await client.post(
                f"{settings.OLLAMA_BASE_URL}/api/embeddings",
                json={"model": settings.EMBED_MODEL, "prompt": text},
            )
            if response.status_code != 200:
                raise OllamaError(f"Ollama returned {response.status_code}: {response.text}")
            data = response.json()
            embedding = data.get("embedding")
            if not embedding:
                raise OllamaError("Ollama returned an empty embedding.")
            return embedding
    except httpx.ConnectError as exc:
        raise OllamaError(
            "Could not connect to Ollama. Is it running? "
            f"(expected at {settings.OLLAMA_BASE_URL})"
        ) from exc
    except httpx.TimeoutException as exc:
        raise OllamaError("Ollama took too long to respond while creating embeddings.") from exc


async def check_ollama_health() -> bool:
    """Quick check used by the /health endpoint."""
    try:
        async with httpx.AsyncClient(timeout=5.0) as client:
            response = await client.get(f"{settings.OLLAMA_BASE_URL}/api/tags")
            return response.status_code == 200
    except httpx.HTTPError:
        return False
