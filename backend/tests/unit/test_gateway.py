"""The gateway to the model: price, budget, retries, cache and records.

It uses the real OpenAI client against a server on this machine that plays OpenAI.
"""

import json
import struct
import threading
import time
from base64 import b64encode
from collections.abc import Callable, Iterator
from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

import pytest
from app.core.logging import configure_logging
from app.core.settings import Settings
from app.llm.gateway import Budget, BudgetExceeded, Gateway, Outcome
from app.llm.prices import PRICES, UnknownModel
from app.llm.prompts import Prompt
from pydantic import BaseModel, ConfigDict, SecretStr

KEY = "sk-FAKE-do-not-leak"
PROMPT = Prompt("test.v1", "Answer with one word.")


class Word(BaseModel):
    model_config = ConfigDict(extra="forbid")

    word: str


def body(text: str = '{"word": "blue"}', **changes: Any) -> dict[str, Any]:
    content = {"type": "output_text", "text": text, "annotations": []}
    return {
        "id": "resp_1",
        "object": "response",
        "created_at": 1,
        "model": "gpt-6-luna",
        "status": "completed",
        "service_tier": "default",
        "output": [
            {"type": "reasoning", "id": "rs_1", "summary": []},
            {
                "type": "message",
                "id": "msg_1",
                "role": "assistant",
                "status": "completed",
                "content": [content],
            },
        ],
        "usage": {
            "input_tokens": 1000,
            "input_tokens_details": {"cached_tokens": 200, "cache_write_tokens": 100},
            "output_tokens": 300,
            "output_tokens_details": {"reasoning_tokens": 250},
            "total_tokens": 1300,
        },
        **changes,
    }


def failure(code: str, kind: str = "requests") -> dict[str, Any]:
    return {"error": {"message": f"Bad key {KEY}", "type": kind, "code": code, "param": None}}


class FakeOpenAI:
    def __init__(self) -> None:
        self.replies: list[tuple[int, dict[str, Any], dict[str, str]]] = []
        self.requests: list[dict[str, Any]] = []
        self.delay = 0.0
        fake = self

        class Handler(BaseHTTPRequestHandler):
            def do_POST(self) -> None:
                size = int(self.headers["Content-Length"])
                fake.requests.append(json.loads(self.rfile.read(size)))
                time.sleep(fake.delay)
                status, reply, headers = fake.replies.pop(0) if fake.replies else (200, body(), {})
                data = json.dumps(reply).encode()
                self.send_response(status)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(data)))
                for name, value in headers.items():
                    self.send_header(name, value)
                self.end_headers()
                self.wfile.write(data)

            def log_message(self, *_: object) -> None:
                pass

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.url = f"http://127.0.0.1:{self.server.server_port}/v1"
        serve = self.server.serve_forever
        threading.Thread(target=serve, args=(0.02,), daemon=True).start()


@pytest.fixture
def openai() -> Iterator[FakeOpenAI]:
    fake = FakeOpenAI()
    yield fake
    fake.server.shutdown()
    fake.server.server_close()


@pytest.fixture
def pauses() -> list[float]:
    return []


Build = Callable[..., Gateway]


@pytest.fixture
def build(openai: FakeOpenAI, tmp_path: Path, pauses: list[float]) -> Build:
    def make(cache: bool = False, **changes: Any) -> Gateway:
        settings = Settings(
            _env_file=None,
            db_app_password=SecretStr("x"),
            openai_api_key=SecretStr(KEY),
            **{"llm_timeout_seconds": 5, **changes},
        )
        return Gateway(
            settings,
            cache=tmp_path / "cache" if cache else None,
            base_url=openai.url,
            sleep=pauses.append,
        )

    return make


def budget(limit: str = "0.01") -> Budget:
    return Budget(Decimal(limit))


def test_a_reply_with_its_record(openai: FakeOpenAI, build: Build) -> None:
    spent = budget()
    reply = build().ask(PROMPT, "Which colour?", Word, spent)

    assert reply.value == Word(word="blue")
    record = reply.record
    assert (record.model, record.prompt_version) == ("gpt-6-luna", "test.v1")
    assert (record.outcome, record.attempts, record.from_cache) == (Outcome.OK, 1, False)
    assert (record.input_tokens, record.cached_tokens) == (1000, 200)
    assert (record.output_tokens, record.reasoning_tokens) == (300, 250)
    # 700 at $0.10, 200 cached at $0.01, 100 written to the cache at $0.125, 300 at $0.50
    assert record.cost_usd == Decimal("0.0002345")
    assert spent.spent == record.cost_usd
    assert record.latency_ms >= 0
    assert record.response is not None


def test_the_request(openai: FakeOpenAI, build: Build) -> None:
    build(llm_effort="medium", llm_max_output_tokens=500).ask(PROMPT, "Why?", Word, budget())

    [request] = openai.requests
    assert request["model"] == "gpt-6-luna"
    assert request["reasoning"] == {"effort": "medium"}
    assert request["max_output_tokens"] == 500
    assert request["store"] is False
    assert request["prompt_cache_options"] == {"mode": "explicit"}  # so no cache is written
    assert [message["role"] for message in request["input"]] == ["developer", "user"]
    schema = request["text"]["format"]
    assert (schema["type"], schema["strict"]) == ("json_schema", True)
    assert schema["schema"]["additionalProperties"] is False
    assert schema["schema"]["required"] == ["word"]


def test_flex_costs_half(openai: FakeOpenAI, build: Build) -> None:
    openai.replies = [(200, body(service_tier="flex"), {}), (200, body(), {})]
    gateway = build(llm_service_tier="flex")

    assert gateway.ask(PROMPT, "a", Word, budget()).record.cost_usd == Decimal("0.00011725")
    # OpenAI says which tier it used. That one is billed.
    assert gateway.ask(PROMPT, "b", Word, budget()).record.cost_usd == Decimal("0.0002345")
    assert openai.requests[0]["service_tier"] == "flex"


REFUSAL = body()
REFUSAL["output"][1]["content"] = [{"type": "refusal", "refusal": "I cannot help."}]


@pytest.mark.parametrize(
    ("reply", "outcome"),
    [
        (REFUSAL, Outcome.REFUSED),
        (
            body(status="incomplete", incomplete_details={"reason": "max_output_tokens"}),
            Outcome.INCOMPLETE,
        ),
        (body(text='{"colour": "blue"}'), Outcome.INVALID),
        (body(text="blue"), Outcome.INVALID),
        (body(output=[]), Outcome.INVALID),
    ],
)
def test_a_reply_without_an_answer_still_costs_money(
    openai: FakeOpenAI, build: Build, reply: dict[str, Any], outcome: Outcome
) -> None:
    openai.replies = [(200, reply, {})]
    result = build().ask(PROMPT, "x", Word, budget())

    assert result.value is None
    assert result.record.outcome is outcome
    assert result.record.cost_usd == Decimal("0.0002345")
    assert len(openai.requests) == 1


@pytest.mark.parametrize(
    ("status", "error"),
    [
        (429, failure("rate_limit_exceeded")),
        (429, failure("slow_down", "rate_limit_error")),
        (500, failure("server_error")),
        (503, failure("server_is_overloaded")),
    ],
)
def test_a_passing_problem_is_tried_again(
    openai: FakeOpenAI, build: Build, pauses: list[float], status: int, error: dict[str, Any]
) -> None:
    openai.replies = [(status, error, {}), (status, error, {}), (200, body(), {})]
    reply = build().ask(PROMPT, "x", Word, budget())

    assert reply.value == Word(word="blue")
    assert reply.record.attempts == 3
    assert reply.record.cost_usd == Decimal("0.0002345")  # refused requests are free
    assert 0.5 <= pauses[0] <= 1 <= pauses[1] <= 2


def test_it_gives_up_after_three_attempts(openai: FakeOpenAI, build: Build) -> None:
    openai.replies = [(500, failure("server_error"), {})] * 9
    reply = build().ask(PROMPT, "x", Word, budget())

    assert (reply.value, reply.record.outcome) == (None, Outcome.ERROR)
    assert reply.record.error == "server_error"
    assert (reply.record.attempts, reply.record.cost_usd) == (3, Decimal(0))
    assert len(openai.requests) == 3


@pytest.mark.parametrize(
    ("status", "error", "headers"),
    [
        (429, failure("credit_balance_exhausted", "insufficient_quota"), {}),
        (429, failure("project_spend_limit_exceeded"), {}),
        (401, failure("invalid_api_key"), {}),
        (400, failure("invalid_request_error"), {}),
        (503, failure("server_is_overloaded"), {"x-should-retry": "false"}),
        (429, failure("rate_limit_exceeded"), {"Retry-After": "3600"}),
    ],
)
def test_a_lasting_problem_is_not_tried_again(
    openai: FakeOpenAI,
    build: Build,
    pauses: list[float],
    status: int,
    error: dict[str, Any],
    headers: dict[str, str],
) -> None:
    openai.replies = [(status, error, headers)]
    reply = build().ask(PROMPT, "x", Word, budget())

    assert reply.record.error == error["error"]["code"]
    assert (len(openai.requests), pauses) == (1, [])


@pytest.mark.parametrize("headers", [{"Retry-After": "7"}, {"Retry-After-Ms": "7000"}])
def test_the_pause_that_openai_asks_for(
    openai: FakeOpenAI, build: Build, pauses: list[float], headers: dict[str, str]
) -> None:
    openai.replies = [(429, failure("rate_limit_exceeded"), headers)]
    build().ask(PROMPT, "x", Word, budget())

    assert pauses == [7]


def test_a_timeout_is_booked_at_the_highest_price(openai: FakeOpenAI, build: Build) -> None:
    openai.delay = 1.3
    spent = budget("0.0025")
    reply = build(llm_timeout_seconds=1).ask(PROMPT, "x", Word, spent)

    assert (reply.record.outcome, reply.record.error) == (Outcome.ERROR, "timeout")
    # 4,000 output tokens cost $0.002, so the budget has no room for a second attempt.
    assert reply.record.attempts == 1
    assert Decimal("0.002") < reply.record.cost_usd <= Decimal("0.0025")
    assert spent.spent == reply.record.cost_usd


def test_a_call_that_could_exceed_the_budget_is_never_made(
    openai: FakeOpenAI, build: Build
) -> None:
    with pytest.raises(BudgetExceeded):
        build().ask(PROMPT, "x", Word, budget("0.002"))

    assert openai.requests == []


def test_a_question_also_draws_on_the_budget_of_its_run(openai: FakeOpenAI, build: Build) -> None:
    run = budget("0.0025")
    gateway = build()
    first = gateway.ask(PROMPT, "a", Word, Budget(Decimal("0.005"), run))
    assert run.spent == first.record.cost_usd

    gateway.ask(PROMPT, "b", Word, Budget(Decimal("0.005"), run))
    question = Budget(Decimal("0.005"), run)
    with pytest.raises(BudgetExceeded):
        gateway.ask(PROMPT, "c", Word, question)
    assert question.spent == 0  # nothing stays set aside for a call that was not made
    assert len(openai.requests) == 2


def test_the_budget_holds_when_questions_run_at_the_same_time() -> None:
    run = budget("1")
    granted: list[int] = []

    def reserve() -> None:
        for _ in range(200):
            try:
                Budget(Decimal(1), run).reserve(Decimal("0.01"))
            except BudgetExceeded:
                continue
            granted.append(1)

    threads = [threading.Thread(target=reserve) for _ in range(8)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()

    assert len(granted) == 100


def test_the_same_request_comes_from_the_cache(openai: FakeOpenAI, build: Build) -> None:
    first = build(cache=True).ask(PROMPT, "x", Word, budget())
    spent = budget("0")
    second = build(cache=True, llm_service_tier="flex").ask(PROMPT, "x", Word, spent)

    assert len(openai.requests) == 1
    assert second.value == first.value
    assert second.record.from_cache
    assert second.record.cost_usd == spent.spent == 0
    assert second.record.original_cost_usd == first.record.cost_usd
    assert second.record.output_tokens == first.record.output_tokens


@pytest.mark.parametrize(
    ("prompt", "text", "changes"),
    [
        (PROMPT, "y", {}),
        (Prompt("test.v1", "Other words."), "x", {}),
        (PROMPT, "x", {"llm_effort": "high"}),
        (PROMPT, "x", {"llm_model": "gpt-6.2-sol", "question_budget_usd": 1}),
        (PROMPT, "x", {"llm_max_output_tokens": 100}),
    ],
)
def test_any_change_asks_again(
    openai: FakeOpenAI, build: Build, prompt: Prompt, text: str, changes: dict[str, Any]
) -> None:
    build(cache=True).ask(PROMPT, "x", Word, budget())
    build(cache=True, **changes).ask(prompt, text, Word, budget("1"))

    assert len(openai.requests) == 2


def test_errors_are_not_cached_but_cut_off_replies_are(openai: FakeOpenAI, build: Build) -> None:
    cut_off = body(status="incomplete", incomplete_details={"reason": "max_output_tokens"})
    openai.replies = [(400, failure("bad"), {}), (200, cut_off, {})]
    gateway = build(cache=True)
    outcomes = [gateway.ask(PROMPT, "x", Word, budget()).record.outcome for _ in range(3)]

    assert outcomes == [Outcome.ERROR, Outcome.INCOMPLETE, Outcome.INCOMPLETE]
    assert len(openai.requests) == 2


def test_a_failure_inside_a_reply_is_an_error_and_not_cached(
    openai: FakeOpenAI, build: Build
) -> None:
    problem = {"code": "server_error", "message": f"Bad key {KEY}"}
    openai.replies = [(200, body(status="failed", error=problem, output=[], usage=None), {})]
    gateway = build(cache=True)
    first, second = (gateway.ask(PROMPT, "x", Word, budget()) for _ in range(2))

    assert (first.record.outcome, first.record.error) == (Outcome.ERROR, "server_error")
    assert second.value == Word(word="blue")


def test_a_damaged_cache_file_is_ignored(openai: FakeOpenAI, build: Build, tmp_path: Path) -> None:
    build(cache=True).ask(PROMPT, "x", Word, budget())
    [file] = (tmp_path / "cache").rglob("*.json")
    file.write_text("{", encoding="utf-8")

    assert build(cache=True).ask(PROMPT, "x", Word, budget()).value == Word(word="blue")
    assert len(openai.requests) == 2


def test_the_key_is_never_written_down(
    openai: FakeOpenAI, build: Build, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    configure_logging("DEBUG")
    openai.replies = [(401, failure("invalid_api_key"), {}), (200, body(), {})]
    gateway = build(cache=True)
    failed = gateway.ask(PROMPT, "the question", Word, budget())
    gateway.ask(PROMPT, "the question", Word, budget())

    printed = capsys.readouterr()
    log = printed.out + printed.err
    files = "".join(p.read_text(encoding="utf-8") for p in tmp_path.rglob("*.json"))
    for place in (log, files, repr(failed), repr(gateway), repr(vars(gateway))):
        assert KEY not in place
        assert "FAKE" not in place
    assert '"event": "model_call"' in log
    assert "the question" not in log


def test_a_model_without_a_price_is_refused(build: Build) -> None:
    with pytest.raises(UnknownModel):
        build(llm_model="gpt-99")


def test_prices_are_plausible() -> None:
    for price in PRICES.values():
        assert 0 < price.cached < price.input < price.cache_write < price.output


def test_the_expected_price_is_below_the_limit_and_nothing_for_a_known_reply(
    openai: FakeOpenAI, build: Build
) -> None:
    gateway = build(cache=True)
    before = gateway.expected_cost(PROMPT, "x", Word, output_tokens=500)
    assert openai.requests == []  # asking for the price is free
    gateway.ask(PROMPT, "x", Word, budget())

    assert Decimal("0.00025") < before < Decimal("0.0005")  # 500 output tokens and a short text
    assert gateway.expected_cost(PROMPT, "x", Word, output_tokens=500) == 0
    assert gateway.expected_cost(PROMPT, "y", Word, output_tokens=500) == before


def test_identical_requests_at_the_same_time_are_paid_once(
    openai: FakeOpenAI, build: Build
) -> None:
    openai.delay = 0.2
    gateway = build(cache=True)
    with ThreadPoolExecutor(4) as pool:
        texts = ["same", "same", "same", "other"]
        records = [
            r.record for r in pool.map(lambda t: gateway.ask(PROMPT, t, Word, budget()), texts)
        ]

    assert len(openai.requests) == 2
    assert sorted(record.from_cache for record in records) == [False, False, True, True]


def vectors(*first: float, size: int = 1536) -> dict[str, Any]:
    """An answer of the embeddings API, with the positions out of order."""
    data = [
        {
            "object": "embedding",
            "index": i,
            "embedding": b64encode(struct.pack(f"<{size}f", value, *[0.5] * (size - 1))).decode(),
        }
        for i, value in enumerate(first)
    ]
    usage = {"prompt_tokens": 40, "total_tokens": 40}
    return {"object": "list", "model": "m", "data": data[::-1], "usage": usage}


def test_texts_become_vectors_in_their_order(openai: FakeOpenAI, build: Build) -> None:
    openai.replies = [(200, vectors(1.0, 2.0), {})]
    spent = budget()
    found = build(llm_service_tier="flex").embed(["one", "two"], spent)

    assert found.vectors is not None
    assert [vector[0] for vector in found.vectors] == [1.0, 2.0]
    assert {len(vector) for vector in found.vectors} == {1536}
    record = found.record
    assert (record.model, record.prompt_version) == ("text-embedding-3-small", "embedding")
    assert (record.outcome, record.input_tokens) == (Outcome.OK, 40)
    # 40 tokens at $0.02 per million. There is no cheaper tier.
    assert record.cost_usd == spent.spent == Decimal("0.0000008")
    assert record.response is None
    [request] = openai.requests
    assert (request["input"], request["dimensions"]) == (["one", "two"], 1536)


def test_the_same_question_is_embedded_once(openai: FakeOpenAI, build: Build) -> None:
    openai.replies = [(200, vectors(1.0), {}), (200, vectors(2.0), {}), (200, vectors(3.0), {})]
    first = build(cache=True).embed(["one"], budget())
    again = build(cache=True).embed(["one"], budget("0"))
    not_kept = build(cache=True).embed(["two"], budget(), keep=False)
    build(cache=True).embed(["two"], budget(), keep=False)

    assert again.vectors == first.vectors
    assert (again.record.from_cache, again.record.cost_usd) == (True, Decimal(0))
    assert not_kept.record.outcome is Outcome.OK
    assert len(openai.requests) == 3


@pytest.mark.parametrize("reply", [vectors(1.0), vectors(1.0, 2.0, size=3)])
def test_vectors_that_do_not_fit_are_refused(
    openai: FakeOpenAI, build: Build, reply: dict[str, Any]
) -> None:
    openai.replies = [(200, reply, {})]
    found = build(cache=True).embed(["one", "two"], budget())

    assert (found.vectors, found.record.outcome) == (None, Outcome.INVALID)
    assert found.record.cost_usd > 0


def test_a_failed_embedding_is_tried_again_and_recorded(openai: FakeOpenAI, build: Build) -> None:
    openai.replies = [(500, failure("x"), {})] * 3
    found = build().embed(["one"], budget())

    assert (found.vectors, found.record.outcome, found.record.attempts) == (None, Outcome.ERROR, 3)


def test_embedding_never_exceeds_the_budget(openai: FakeOpenAI, build: Build) -> None:
    with pytest.raises(BudgetExceeded):
        build().embed(["x" * 1000], budget("0.00001"))
    assert openai.requests == []


def test_the_expected_price_of_embeddings(build: Build) -> None:
    assert build().embedding_price(["x" * 4_000_000]) == Decimal("0.02")
