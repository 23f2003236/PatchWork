"""Explicitly approved free routes, synthetic replay, and bounded HTTPS adapters."""

import http.client
import json
import re
import time
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from datetime import UTC, date, datetime
from email.utils import parsedate_to_datetime
from typing import TypeVar

from .contract import Blocked, InvalidResponse, digest, strict_json

HOSTS = {
    "openrouter": ("openrouter.ai", "/api/v1/chat/completions"),
    "groq": ("api.groq.com", "/openai/v1/chat/completions"),
    "nvidia": ("integrate.api.nvidia.com", "/v1/chat/completions"),
    "gemini": ("generativelanguage.googleapis.com", "/v1beta/models/{}:generateContent"),
}
OUTPUT = 2048
BODY_LIMIT = 128 * 1024
T = TypeVar("T")


@dataclass(frozen=True)
class Result[T]:
    value: T
    provider: str
    model: str
    requests: int
    budget_tokens: int


class Replay:
    """Deterministic offline adapter. It has no access to credentials or transport."""

    def __init__(self, response: str):
        self.response = response

    def generate(self, prompt: str, validate: Callable[[str], T]) -> Result[T]:
        return Result(validate(self.response), "replay", "fixture", 0, 0)


@dataclass(frozen=True)
class Reply:
    status: int
    data: bytes = b""
    retry_after: str = ""


def payload(route: str, model: str, prompt: str) -> bytes:
    if route == "gemini":
        body = {
            "contents": [{"role": "user", "parts": [{"text": prompt}]}],
            "generationConfig": {
                "maxOutputTokens": OUTPUT,
                "responseMimeType": "application/json",
            },
        }
    else:
        body = {
            "model": model,
            "messages": [{"role": "user", "content": prompt}],
            "max_tokens": OUTPUT,
        }
        if route == "openrouter":
            body["provider"] = {"allow_fallbacks": False}
    return json.dumps(body, ensure_ascii=False).encode()


def send_https(route: str, model: str, key: str, body: bytes, timeout: float) -> Reply:
    """Only direct HTTPS to compiled-in destinations. No redirects or raw error bodies."""
    host, path = HOSTS[route]
    headers = {"Content-Type": "application/json"}
    if route == "gemini":
        headers["x-goog-api-key"] = key
    else:
        headers["Authorization"] = "Bearer " + key
    conn = http.client.HTTPSConnection(host, timeout=min(timeout, 30))
    try:
        conn.request("POST", path.format(model), body=body, headers=headers)
        response = conn.getresponse()
        data = response.read(BODY_LIMIT + 1) if response.status == 200 else b""
        return Reply(response.status, data, response.getheader("Retry-After", ""))
    finally:
        conn.close()


def unpack(route: str, data: bytes) -> tuple[str, int | None]:
    if len(data) > BODY_LIMIT:
        raise Blocked("RESPONSE_LIMIT")
    try:
        obj = strict_json(data.decode())
        if route == "gemini":
            choice = obj["candidates"][0]
            if choice.get("finishReason") != "STOP":
                raise InvalidResponse("INCOMPLETE_RESPONSE")
            content = "".join(
                part["text"] for part in choice["content"]["parts"] if not part.get("thought")
            )
            usage = obj.get("usageMetadata", {}).get("totalTokenCount")
        else:
            choice = obj["choices"][0]
            if choice.get("finish_reason") != "stop":
                raise InvalidResponse("INCOMPLETE_RESPONSE")
            content = choice["message"]["content"]
            usage = obj.get("usage", {}).get("total_tokens")
        if not isinstance(content, str) or not content.strip():
            raise InvalidResponse("EMPTY_RESPONSE")
        return content, usage if type(usage) is int and usage > 0 else None
    except (AttributeError, KeyError, IndexError, TypeError, UnicodeError):
        raise InvalidResponse("INVALID_ENVELOPE") from None


def retry_delay(header: str) -> float:
    if not header:
        return 1
    if header.isascii() and header.isdecimal() and len(header) <= 9:
        return int(header)
    try:
        return max(0, (parsedate_to_datetime(header) - datetime.now(UTC)).total_seconds())
    except (TypeError, ValueError, OverflowError):
        return 300


def model_allowed(route: str, model: str) -> bool:
    if not re.fullmatch(
        r"[A-Za-z0-9][A-Za-z0-9._-]*(?:/[A-Za-z0-9][A-Za-z0-9._-]*)?(?::free)?", model
    ):
        return False
    if "latest" in model.lower() or model.startswith("openrouter/"):
        return False
    if route == "openrouter":
        return model.endswith(":free") and "/" in model
    return ":" not in model and (route != "gemini" or "/" not in model)


def configured(env: Mapping[str, str]) -> list[tuple[str, str]]:
    if env.get("PATCHWORK_FREE_ONLY", "true") != "true":
        raise Blocked("FREE_ONLY_REQUIRED")
    if env.get("PATCHWORK_OFFLINE") != "false":
        raise Blocked("OFFLINE")
    order = env.get("PATCHWORK_ENABLED_PROVIDERS", "").split(",")
    pairs = env.get("PATCHWORK_ALLOWED_MODELS", "").split(",")
    if order == [""] or pairs == [""]:
        raise Blocked("NO_ALLOWED_ROUTE")
    if len(set(order)) != len(order) or not set(order) <= HOSTS.keys():
        raise Blocked("INVALID_CONFIGURATION")
    models = {}
    for pair in pairs:
        provider, _, model = pair.partition("=")
        if provider not in HOSTS or provider in models or not model_allowed(provider, model):
            raise Blocked("INVALID_MODEL")
        models[provider] = model
    return [(route, models[route]) for route in order if route in models]


def authorize(env, review, route, model, fingerprint, reserve):
    """Require current, exact per-destination consent before resolving its credential."""
    if not isinstance(review, dict) or review.get("prompt_sha256") != fingerprint:
        return None
    if review.get("data_class") != "public_demo" or review.get("model") != model:
        return None
    if review.get("free") is not True or review.get("feature") != "text_json":
        return None
    try:
        today = datetime.now(UTC).date()
        if (
            not date.fromisoformat(review["reviewed"])
            <= today
            < date.fromisoformat(review["expires"])
        ):
            return None
    except (KeyError, ValueError, TypeError):
        return None
    context = review.get("context_tokens")
    if type(context) is not int or reserve > context:
        return None
    key = env.get(route.upper() + "_API_KEY", "")
    if (
        not key
        or not re.fullmatch(r"[!-~]+", key)
        or review.get("key_sha256") != digest(key.encode())
    ):
        return None
    return key


class Gateway:
    """One gateway invocation per proposal. All retries share the same budget."""

    def __init__(
        self,
        env: Mapping[str, str],
        reviews: dict | Callable[[], dict],
        *,
        send=send_https,
        clock=time.monotonic,
        sleep=time.sleep,
    ):
        self.env = env
        self.reviews = reviews
        self.send = send
        self.clock = clock
        self.sleep = sleep

    def generate(self, prompt: str, validate: Callable[[str], T]) -> Result[T]:
        deadline = self.clock() + 300
        fingerprint = digest(prompt.encode())
        requests = spent = 0
        corrected = False
        failure = "NO_ELIGIBLE_ROUTE"
        for route, model in configured(self.env):
            retry = False
            message = prompt
            while True:
                body = payload(route, model, message)
                # Conservative byte estimate plus an output reservation.
                reserve = len(body) + OUTPUT
                if (route, model) not in configured(self.env):
                    break
                reviews = self.reviews() if callable(self.reviews) else self.reviews
                key = authorize(
                    self.env, reviews.get(route), route, model, fingerprint, reserve
                )
                if not key:
                    break
                remaining = deadline - self.clock()
                if remaining <= 0 or requests >= 12 or spent + reserve > 60_000:
                    raise Blocked("BUDGET_EXHAUSTED")
                spent += reserve
                requests += 1
                try:
                    reply = self.send(route, model, key, body, remaining)
                except (OSError, http.client.HTTPException):
                    reply = Reply(503)
                if self.clock() >= deadline:
                    raise Blocked("DEADLINE")
                if reply.status in {408, 429, 500, 502, 503, 504}:
                    failure = "RATE_LIMIT" if reply.status == 429 else "UNAVAILABLE"
                    wait = retry_delay(reply.retry_after)
                    if retry or wait >= deadline - self.clock():
                        break
                    retry = True
                    self.sleep(wait)
                    continue
                if reply.status != 200:
                    failure = {
                        401: "AUTH_DENIED",
                        403: "AUTH_DENIED",
                        402: "COST_OR_QUOTA",
                    }.get(reply.status, "PROVIDER_REJECTED")
                    break
                try:
                    content, usage = unpack(route, reply.data)
                    if usage is not None:
                        spent += usage - reserve
                    if spent > 60_000:
                        raise Blocked("BUDGET_EXHAUSTED")
                    value = validate(content)
                    return Result(value, route, model, requests, spent)
                except InvalidResponse:
                    if corrected:
                        raise
                    corrected = True
                    message = prompt + "\nCorrect the format. Return only the required JSON."
        raise Blocked(failure)
