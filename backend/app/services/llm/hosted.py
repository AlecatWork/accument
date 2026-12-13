"""Hosted mode, used by the live demo: Groq writes the answers, ChromaDB's built-in model embeds.

Turned on by setting GROQ_API_KEY. Without it the app keeps using Ollama.
"""

import json
from collections.abc import Iterator

import httpx

from app.config import settings
from app.core.logging import logger
from app.services.llm.base import Generation, Writer
from app.services.llm.ollama import OllamaError, OllamaWriter

URL = "https://api.groq.com/openai/v1/chat/completions"
BUSY = "The AI service is busy or unavailable. Please try again in a minute."

_embedder = None


def local_embed(texts: list[str]) -> list[list[float]]:
    """Embed inside this server (no Ollama needed)."""
    global _embedder
    if _embedder is None:
        from chromadb.utils.embedding_functions import DefaultEmbeddingFunction

        _embedder = DefaultEmbeddingFunction()
    return [[float(x) for x in vector] for vector in _embedder(texts)]


class HostedWriter(Writer):
    def _request(self, prompt: str, stream: bool) -> dict:
        body = {
            "model": settings.groq_model,
            "messages": [{"role": "user", "content": prompt}],
            "temperature": 0.2,
            "stream": stream,
        }
        if stream:
            body["stream_options"] = {"include_usage": True}
        headers = {"Authorization": f"Bearer {settings.groq_api_key}"}
        return {"json": body, "headers": headers, "timeout": 60}

    def generate(self, prompt: str) -> Generation:
        try:
            reply = httpx.post(URL, **self._request(prompt, False))
            reply.raise_for_status()
        except httpx.HTTPError as exc:
            logger.info("Hosted writer failed: %s", exc)
            raise OllamaError(BUSY) from exc
        data = reply.json()
        usage = data.get("usage") or {}
        return Generation(
            text=(data["choices"][0]["message"].get("content") or "").strip(),
            prompt_tokens=usage.get("prompt_tokens"),
            completion_tokens=usage.get("completion_tokens"),
        )

    def stream(self, prompt: str) -> Iterator[tuple[str, object]]:
        usage: dict = {}
        try:
            with httpx.stream("POST", URL, **self._request(prompt, True)) as reply:
                reply.raise_for_status()
                for line in reply.iter_lines():
                    if not line.startswith("data: ") or line == "data: [DONE]":
                        continue
                    data = json.loads(line[6:])
                    usage = data.get("usage") or usage
                    for choice in data.get("choices") or []:
                        text = (choice.get("delta") or {}).get("content")
                        if text:
                            yield "token", text
        except httpx.HTTPError as exc:
            logger.info("Hosted streaming failed: %s", exc)
            raise OllamaError(BUSY) from exc
        yield "usage", {
            "prompt_tokens": usage.get("prompt_tokens"),
            "completion_tokens": usage.get("completion_tokens"),
        }


def get_writer() -> Writer:
    return HostedWriter() if settings.groq_api_key else OllamaWriter()
