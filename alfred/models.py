"""Opt-in text-only model transport for chat-completions-compatible endpoints."""

from collections.abc import Sequence
from dataclasses import dataclass, field
from http.client import HTTPException
import json
import os
from typing import Protocol
from urllib.error import URLError
from urllib.parse import urlsplit, urlunsplit
from urllib.request import HTTPRedirectHandler, ProxyHandler, Request, build_opener

MAX_TIMEOUT = 600


class ModelError(Exception):
    """A model could not be configured or contacted."""


class Model(Protocol):
    def ask(self, prompt: str, *, system: str, history: Sequence[dict[str, str]] = ()) -> str: ...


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

    allow_remote: bool = False
    provider: str = "compatible"

    def __post_init__(self):
        try:
            url = urlsplit(self.endpoint)
            port = url.port
            host = url.hostname
        except ValueError as exc:
            raise ModelError("Invalid model endpoint.") from exc
        if any(ch.isspace() or ord(ch) < 32 or ch == chr(92) for ch in self.endpoint):
            raise ModelError("Invalid model endpoint.")
        loopback = host in {"localhost", "127.0.0.1", "::1"}
        if (not host or url.username is not None or url.password is not None
                or url.query or url.fragment or port == 0
                or not (url.scheme == "https" or (url.scheme == "http" and loopback))
                or not url.path.rstrip("/").endswith("/chat/completions")):
            raise ModelError("Set a full HTTPS chat/completions URL (HTTP only for loopback).")
        if not loopback and not self.allow_remote:
            raise ModelError("Remote model blocked. Explicitly enable --allow-remote-model.")
        # Resolve localhost to a literal loopback address, not DNS or hosts-file
        # entries. IPv6 users can explicitly configure [::1].
        if host == "localhost":
            netloc = "127.0.0.1" + (f":{port}" if port is not None else "")
            object.__setattr__(self, "endpoint", urlunsplit((url.scheme, netloc, url.path, "", "")))
        if self.provider not in {"compatible", "ollama"}:
            raise ModelError("ALFRED_PROVIDER must be compatible or ollama.")
        if not self.model.strip():
            raise ModelError("Set ALFRED_MODEL to your provider's model name.")
        if not 1 <= self.timeout <= MAX_TIMEOUT:
            raise ModelError(f"ALFRED_TIMEOUT must be 1 to {MAX_TIMEOUT} seconds.")

    @property
    def is_remote(self) -> bool:
        return urlsplit(self.endpoint).hostname not in {"127.0.0.1", "::1"}

    @classmethod
    def from_env(cls, *, allow_remote: bool = False):
        timeout = os.environ.get("ALFRED_TIMEOUT", "30")
        if not (timeout.isascii() and timeout.isdigit() and len(timeout) <= 4):
            raise ModelError(f"ALFRED_TIMEOUT must be 1 to {MAX_TIMEOUT} seconds.")
        provider = os.environ.get("ALFRED_PROVIDER", "compatible").strip().lower()
        default_endpoint = "http://127.0.0.1:11434/v1/chat/completions" if provider == "ollama" else ""
        return cls(
            endpoint=os.environ.get("ALFRED_LLM_ENDPOINT", default_endpoint),
            model=os.environ.get("ALFRED_MODEL", ""),
            api_key=os.environ.get("ALFRED_API_KEY", ""),
            timeout=int(timeout),
            allow_remote=allow_remote,
            provider=provider,
        )

    def ask(self, prompt: str, *, system: str, history: Sequence[dict[str, str]] = ()) -> str:
        body = json.dumps({
            "model": self.model,
            "messages": [
                {"role": "system", "content": system},
                *history,
                {"role": "user", "content": prompt},
            ],
            "stream": False,
        }).encode("utf-8")
        headers = {"Content-Type": "application/json", "Accept": "application/json"}
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"
        request = Request(self.endpoint, data=body, headers=headers, method="POST")
        try:
            with build_opener(ProxyHandler({}), NoRedirect()).open(request, timeout=self.timeout) as response:
                raw = response.read(1_000_001)
            if len(raw) > 1_000_000:
                raise ModelError("Model response exceeded the size limit.")
            result = json.loads(raw)["choices"][0]["message"]["content"]
            if not isinstance(result, str) or not result.strip():
                raise ModelError("The model returned no usable text.")
            return result.strip()
        except (URLError, HTTPException, OSError, ValueError, KeyError, IndexError, TypeError, RecursionError) as exc:
            # Do not expose API credentials, prompts or provider response bodies.
            raise ModelError("Model request failed. Check endpoint, model, key and network.") from exc
