"""The only door to OpenAI. Price, budget, retries, cache and records live here once.

A failed call gives a reply without a value, and never an exception that a caller could
forget. Only an exceeded budget raises, because then nothing was asked.
"""

import hashlib
import json
import random
import threading
import time
import uuid
from base64 import b64decode
from collections.abc import Callable, Sequence
from contextlib import AbstractContextManager, nullcontext
from dataclasses import dataclass, field
from decimal import Decimal
from enum import StrEnum
from pathlib import Path
from typing import Any
from weakref import WeakValueDictionary

import httpx2
import numpy as np
import openai
import structlog
from pydantic import BaseModel, ValidationError

from app.core.settings import Settings
from app.llm.prices import MILLION, Usage, cost, embedding_price_of, price_of
from app.llm.prompts import Prompt

OPENAI_URL = "https://api.openai.com/v1"
MAX_ATTEMPTS = 3
LONGEST_PAUSE = 30.0  # seconds
DIMENSIONS = 1536  # of every embedding, so that models can be exchanged
EMBEDDING = "embedding"  # stands in a record where a question has its prompt version
BYTES_PER_TOKEN = 4  # for estimates; 4.4 measured on 100 pages. The budget counts every byte
# These arrive as 429 like a rate limit, but waiting does not help.
NO_MONEY = {
    "insufficient_quota",
    "credit_balance_exhausted",
    "organization_spend_limit_exceeded",
    "project_spend_limit_exceeded",
    "api_key_spend_limit_exceeded",
    "organization_usage_limit_exceeded",
}

log = structlog.get_logger(__name__)


class Outcome(StrEnum):
    OK = "ok"
    REFUSED = "refused"
    INCOMPLETE = "incomplete"  # ran into the output limit
    INVALID = "invalid"  # does not fit the schema
    ERROR = "error"  # no reply at all


class BudgetExceeded(Exception):
    """The next call could cost more than is left, so it was not made."""


class Budget:
    """Money for one question or one run. A question can draw on the budget of its run."""

    def __init__(self, limit_usd: Decimal, parent: "Budget | None" = None) -> None:
        self.limit = limit_usd
        self.parent = parent
        self.spent = Decimal(0)  # reserved money included
        self._lock = threading.Lock()

    def reserve(self, amount: Decimal) -> None:
        """Set money aside before a call, so that parallel calls cannot overspend together."""
        with self._lock:
            if self.spent + amount > self.limit:
                raise BudgetExceeded(
                    f"the call could cost ${amount:.4f}, and ${self.limit - self.spent:.4f} is left"
                )
            self.spent += amount
        if self.parent:
            try:
                self.parent.reserve(amount)
            except BudgetExceeded:
                self._add(-amount)
                raise

    def settle(self, reserved: Decimal, actual: Decimal) -> None:
        self._add(actual - reserved)
        if self.parent:
            self.parent.settle(reserved, actual)

    def _add(self, amount: Decimal) -> None:
        with self._lock:
            self.spent += amount


@dataclass(frozen=True)
class CallRecord:
    model: str
    prompt_version: str
    outcome: Outcome
    attempts: int
    from_cache: bool
    input_tokens: int
    cached_tokens: int
    output_tokens: int
    reasoning_tokens: int
    cost_usd: Decimal  # what this call cost. Nothing if it came from the cache
    original_cost_usd: Decimal  # what the reply cost when it was made
    latency_ms: int
    original_latency_ms: int
    error: str | None = None  # a code and never a message, which can quote the key
    response: dict[str, Any] | None = field(default=None, repr=False)


class ModelUnavailable(Exception):
    """There was no reply, so nothing can be said about the question."""

    def __init__(self, call: CallRecord) -> None:
        super().__init__(call.error)
        self.call = call


@dataclass(frozen=True)
class Reply[T: BaseModel]:
    value: T | None
    record: CallRecord


@dataclass(frozen=True)
class Embedded:
    vectors: list[list[float]] | None  # in the order of the texts
    record: CallRecord


class Gateway:
    def __init__(
        self,
        settings: Settings,
        *,
        cache: Path | None = None,
        base_url: str = OPENAI_URL,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        if settings.openai_api_key is None:
            raise ValueError("OPENAI_API_KEY is not set")
        self._settings = settings
        self._price = price_of(settings.llm_model)
        self._embedding_price = embedding_price_of(settings.embedding_model)
        self._cache = cache
        self._sleep = sleep
        self._guard = threading.Lock()
        # Weak, so that the lock of a finished request disappears.
        self._turns: WeakValueDictionary[Path, threading.Lock] = WeakValueDictionary()
        self._client = openai.OpenAI(
            api_key=settings.openai_api_key.get_secret_value(),
            base_url=base_url,
            timeout=settings.llm_timeout_seconds,
            max_retries=0,  # we retry ourselves, because every attempt counts in the budget
        )

    def ask[T: BaseModel](
        self, prompt: Prompt, user_text: str, reply: type[T], budget: Budget
    ) -> Reply[T]:
        """Send one request, or take its reply from the cache."""
        request = self._request(prompt, user_text, reply)
        file = self._cache_file(request)
        with self._turn(file):
            return self._ask(prompt, request, file, reply, budget)

    def _turn(self, file: Path | None) -> AbstractContextManager[object]:
        """Identical requests take turns, so the second one finds the reply of the first."""
        if file is None:
            return nullcontext()
        with self._guard:
            return self._turns.setdefault(file, threading.Lock())

    def _ask[T: BaseModel](
        self,
        prompt: Prompt,
        request: dict[str, Any],
        file: Path | None,
        reply: type[T],
        budget: Budget,
    ) -> Reply[T]:
        started = time.perf_counter()
        stored = _read(file)
        attempts, error, paid = 0, None, Decimal(0)
        if stored is None:
            response, attempts, error, paid = self._create(request, budget)
            if response and response.get("status") not in ("completed", "incomplete"):
                # OpenAI can also report its own failure inside a reply.
                error = (response.get("error") or {}).get("code") or "no_result"
                response = None
        else:
            response = stored["response"]
        latency_ms = round((time.perf_counter() - started) * 1000)
        if response is not None and stored is None:
            _write(file, {"request": request, "response": response, "latency_ms": latency_ms})

        value, outcome = _parse(response, reply)
        usage = _usage(response)
        record = CallRecord(
            model=self._settings.llm_model,
            prompt_version=prompt.version,
            outcome=outcome,
            attempts=attempts,
            from_cache=stored is not None,
            input_tokens=usage.input,
            cached_tokens=usage.cached,
            output_tokens=usage.output,
            reasoning_tokens=usage.reasoning,
            cost_usd=paid,
            original_cost_usd=self._cost(response) if stored else paid,
            latency_ms=latency_ms,
            original_latency_ms=stored["latency_ms"] if stored else latency_ms,
            error=error,
            response=response,
        )
        _log(record)
        return Reply(value, record)

    def expected_cost(
        self, prompt: Prompt, user_text: str, reply: type[BaseModel], output_tokens: int
    ) -> Decimal:
        """A realistic guess, not the upper limit. A reply in the cache costs nothing."""
        request = self._request(prompt, user_text, reply)
        if _read(self._cache_file(request)) is not None:
            return Decimal(0)
        size = len(json.dumps(request, ensure_ascii=False).encode())
        usage = Usage(input=size // BYTES_PER_TOKEN, output=output_tokens)
        return cost(self._price, usage, self._settings.llm_service_tier)

    def _request(self, prompt: Prompt, user_text: str, reply: type[BaseModel]) -> dict[str, Any]:
        return {
            "model": self._settings.llm_model,
            "reasoning": {"effort": self._settings.llm_effort},
            "max_output_tokens": self._settings.llm_max_output_tokens,
            "store": False,
            # Off, because the shared part is too short to be reused and writing costs extra.
            "prompt_cache_options": {"mode": "explicit"},
            "input": [
                {"role": "developer", "content": prompt.text},
                {"role": "user", "content": user_text},
            ],
            "text": {
                "format": {
                    "type": "json_schema",
                    "name": reply.__name__,
                    "schema": reply.model_json_schema(),
                    "strict": True,
                }
            },
        }

    @property
    def embedding_model(self) -> str:
        return self._settings.embedding_model

    def embedding_price(self, texts: Sequence[str]) -> Decimal:
        """A realistic guess, as in expected_cost."""
        size = sum(len(text.encode()) for text in texts)
        return self._embedding_price * size / BYTES_PER_TOKEN / MILLION

    def embed(self, texts: Sequence[str], budget: Budget, *, keep: bool = True) -> Embedded:
        """Turn texts into vectors. An index build does not keep them here, but in its table."""
        request: dict[str, Any] = {
            "model": self.embedding_model,
            "input": list(texts),
            "dimensions": DIMENSIONS,
            "encoding_format": "base64",  # four times shorter than numbers as text
        }
        file = self._cache_file(request) if keep else None
        with self._turn(file):
            started = time.perf_counter()
            stored = _read(file)
            attempts, error, paid = 0, None, Decimal(0)
            if stored is None:
                # A token is at least one byte, so this can only be too high.
                size = sum(len(text.encode()) for text in texts)
                highest = self._embedding_price * size / MILLION
                response, attempts, error, paid = self._call(
                    # The SDK's type knows only lists of numbers and would warn about base64.
                    lambda: self._client.embeddings.create(**request).to_dict(
                        mode="json", warnings=False
                    ),
                    self._embedding_cost,
                    highest,
                    budget,
                )
            else:
                response = stored["response"]
            latency_ms = round((time.perf_counter() - started) * 1000)
            vectors = _vectors(response, len(texts))
            if vectors is not None and stored is None:
                _write(file, {"request": request, "response": response, "latency_ms": latency_ms})
        outcome = Outcome.ERROR if response is None else Outcome.INVALID
        record = CallRecord(
            model=self.embedding_model,
            prompt_version=EMBEDDING,
            outcome=outcome if vectors is None else Outcome.OK,
            attempts=attempts,
            from_cache=stored is not None,
            input_tokens=_usage(response).input,
            cached_tokens=0,
            output_tokens=0,
            reasoning_tokens=0,
            cost_usd=paid,
            original_cost_usd=self._embedding_cost(response) if stored else paid,
            latency_ms=latency_ms,
            original_latency_ms=stored["latency_ms"] if stored else latency_ms,
            error=error,
        )
        _log(record)
        return Embedded(vectors, record)

    def _embedding_cost(self, response: dict[str, Any] | None) -> Decimal:
        return self._embedding_price * _usage(response).input / MILLION

    def _create(
        self, request: dict[str, Any], budget: Budget
    ) -> tuple[dict[str, Any] | None, int, str | None, Decimal]:
        # A token is at least one byte, so this can only be too high.
        size = len(json.dumps(request, ensure_ascii=False).encode())
        most = Usage(input=size, output=request["max_output_tokens"])
        tier = self._settings.llm_service_tier

        def send() -> dict[str, Any]:
            answer: dict[str, Any] = self._client.responses.create(
                **request, service_tier=tier
            ).to_dict(mode="json")
            return answer

        return self._call(send, self._cost, cost(self._price, most, tier), budget)

    def _call(
        self,
        send: Callable[[], dict[str, Any]],
        cost_of: Callable[[dict[str, Any] | None], Decimal],
        highest: Decimal,
        budget: Budget,
    ) -> tuple[dict[str, Any] | None, int, str | None, Decimal]:
        """The response, the number of attempts, an error code, and the money spent."""
        paid = Decimal(0)
        error = "unknown"
        for attempt in range(1, MAX_ATTEMPTS + 1):
            try:
                budget.reserve(highest)
            except BudgetExceeded:
                if attempt == 1:
                    raise
                return None, attempt - 1, error, paid
            try:
                response = send()
            except openai.OpenAIError as problem:
                error, may_be_billed, pause = _judge(problem, attempt)
                booked = highest if may_be_billed else Decimal(0)
                budget.settle(highest, booked)
                paid += booked
                if pause is None or attempt == MAX_ATTEMPTS:
                    return None, attempt, error, paid
                self._sleep(pause)
                continue
            spent = cost_of(response)
            budget.settle(highest, spent)
            return response, attempt, None, paid + spent
        raise AssertionError("the loop always returns")

    def _cost(self, response: dict[str, Any] | None) -> Decimal:
        tier = (response or {}).get("service_tier") or "default"
        return cost(self._price, _usage(response), tier)

    def _cache_file(self, request: dict[str, Any]) -> Path | None:
        if self._cache is None:
            return None
        text = json.dumps(request, sort_keys=True, ensure_ascii=False)
        key = hashlib.sha256(text.encode()).hexdigest()
        return self._cache / key[:2] / f"{key}.json"


def _judge(problem: openai.OpenAIError, attempt: int) -> tuple[str, bool, float | None]:
    """An error code, whether we may be billed, and the pause before the next attempt."""
    pause = 2 ** (attempt - 1) * random.uniform(0.5, 1)  # noqa: S311 - spreads load, no secret
    if isinstance(problem, openai.APITimeoutError):
        return "timeout", True, pause
    if isinstance(problem, openai.APIConnectionError):
        never_arrived = isinstance(problem.__cause__, httpx2.ConnectError)
        return "connection", not never_arrived, pause
    if not isinstance(problem, openai.APIStatusError):
        return type(problem).__name__, True, None

    code = problem.code or f"http_{problem.status_code}"
    headers = problem.response.headers
    passing = problem.status_code == 429 or problem.status_code >= 500
    if (
        not passing
        or {problem.code, problem.type} & NO_MONEY
        or headers.get("x-should-retry") == "false"
    ):
        return code, False, None
    for name, unit in (("retry-after-ms", 1000), ("retry-after", 1)):
        value = headers.get(name, "")
        if value.replace(".", "", 1).isdigit():
            pause = float(value) / unit
            break
    return code, False, pause if pause <= LONGEST_PAUSE else None


def _parse[T: BaseModel](
    response: dict[str, Any] | None, reply: type[T]
) -> tuple[T | None, Outcome]:
    if response is None:
        return None, Outcome.ERROR
    if response.get("status") != "completed":
        return None, Outcome.INCOMPLETE
    parts = [
        part
        for item in response.get("output", [])
        if item.get("type") == "message"
        for part in item.get("content", [])
    ]
    if any(part.get("type") == "refusal" for part in parts):
        return None, Outcome.REFUSED
    text = "".join(part.get("text", "") for part in parts)
    try:
        return reply.model_validate_json(text), Outcome.OK
    except ValidationError:
        return None, Outcome.INVALID


def _vectors(response: dict[str, Any] | None, count: int) -> list[list[float]] | None:
    """The vectors in the order of the texts, or nothing if any is missing or malformed."""
    data = sorted((response or {}).get("data", []), key=lambda item: item["index"])
    if [item["index"] for item in data] != list(range(count)):
        return None
    vectors = [np.frombuffer(b64decode(item["embedding"]), dtype="<f4").tolist() for item in data]
    return vectors if all(len(vector) == DIMENSIONS for vector in vectors) else None


def _log(record: CallRecord) -> None:
    shown = {name: value for name, value in vars(record).items() if name != "response"}
    log.info("model_call", **{k: str(v) if isinstance(v, Decimal) else v for k, v in shown.items()})


def _usage(response: dict[str, Any] | None) -> Usage:
    usage = (response or {}).get("usage") or {}
    details = usage.get("input_tokens_details") or {}
    return Usage(
        input=usage.get("input_tokens", usage.get("prompt_tokens", 0)),
        cached=details.get("cached_tokens", 0),
        cache_write=details.get("cache_write_tokens", 0),
        output=usage.get("output_tokens", 0),
        reasoning=(usage.get("output_tokens_details") or {}).get("reasoning_tokens", 0),
    )


def _read(file: Path | None) -> dict[str, Any] | None:
    if file is None or not file.exists():
        return None
    try:
        stored: dict[str, Any] = json.loads(file.read_text(encoding="utf-8"))
        return stored if {"response", "latency_ms"} <= stored.keys() else None
    except ValueError:  # damaged, so ask again
        return None


def _write(file: Path | None, content: dict[str, Any]) -> None:
    if file is None:
        return
    file.parent.mkdir(parents=True, exist_ok=True)
    part = file.with_name(f"{file.stem}.{uuid.uuid4().hex}.part")
    part.write_text(json.dumps(content, ensure_ascii=False), encoding="utf-8", newline="\n")
    part.replace(file)  # the real name appears only when the file is complete
