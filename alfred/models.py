"""Opt-in text-only model transport for chat-completions-compatible endpoints."""

from dataclasses import dataclass, field
import json
import os
from typing import Protocol
from urllib.error import URLError
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener


class ModelError(Exception):
    """A model could not be configured or contacted."""


class Model(Protocol):
    def ask(self, prompt: str, style: str = "") -> str: ...


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        # Never forward credentials or a prompt to a redirected destination.
        return None


@dataclass(frozen=True)
class ChatModel:
    endpoint: str
    model: str
    api_key: str = field(default="", repr=False)
    timeout: int = 30

    def __post_init__(self):
        url = urlsplit(self.endpoint)
        loopback = url.hostname in {"localhost", "127.0.0.1", "::1"}
        if (not url.hostname or url.username or url.password or url.query or url.fragment
                or not (url.scheme == "https" or (url.scheme == "http" and loopback))
                or not url.path.rstrip("/").endswith("/chat/completions")):
            raise ModelError("Set a full HTTPS chat/completions URL (HTTP only for loopback).")
        if not self.model.strip():
            raise ModelError("Set ALFRED_MODEL to your provider's model name.")

    @classmethod
    def from_env(cls):
        return cls(
            endpoint=os.environ.get("ALFRED_LLM_ENDPOINT", ""),
            model=os.environ.get("ALFRED_MODEL", ""),
            api_key=os.environ.get("ALFRED_API_KEY", ""),
        )

    def ask(self, prompt: str, style: str = "") -> str:
        body = json.dumps({
            "model": self.model,
            "messages": [
                {"role": "system", "content": (
                    "You are ALFRED, a concise, helpful personal assistant. "
                    "You can provide text advice and planning only. "
                    "Never claim to have executed an action or accessed private data."
                    + (f" {style}" if style else "")
                )},
                {"role": "user", "content": prompt},
            ],
            "stream": False,
        }).encode("utf-8")
        headers = {"Content-Type": "application/json", "Accept": "application/json"}
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"
        request = Request(self.endpoint, data=body, headers=headers, method="POST")
        try:
            with build_opener(NoRedirect()).open(request, timeout=self.timeout) as response:
                raw = response.read(1_000_001)
            if len(raw) > 1_000_000:
                raise ModelError("Model response exceeded the size limit.")
            result = json.loads(raw)["choices"][0]["message"]["content"]
            if not isinstance(result, str) or not result.strip():
                raise ModelError("The model returned no usable text.")
            return result.strip()
        except (URLError, OSError, ValueError, KeyError, IndexError, TypeError) as exc:
            # Do not expose API credentials, prompts or provider response bodies.
            raise ModelError("Model request failed. Check endpoint, model, key and network.") from exc
