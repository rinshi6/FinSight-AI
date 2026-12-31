"""Runs an experiment on dev questions, scores it, and stores it.

The model gets questions and pages. Labels are used only afterwards, by summarise().
"""

import time
import uuid
from collections import Counter, defaultdict
from collections.abc import Callable, Mapping, Sequence
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from decimal import Decimal
from typing import Any

from sqlalchemy import Connection, insert

from app.evaluation.baseline import ask_directly, value_of
from app.evaluation.labels import Label
from app.evaluation.metrics import Category, interval, judge
from app.evaluation.tables import result
from app.evaluation.tuning_sample import stratum
from app.ingestion.finqa import Question
from app.llm.gateway import Budget, BudgetExceeded, CallRecord, Outcome
from app.normalization.pages import Page
from app.workflow.answer import Model
from app.workflow.store import save_query
from app.workflow.tables import run as run_table

FREE_LIMIT_USD = Decimal("0.25")  # above this, the owner decides (constitution, rule 15)
PARALLEL = 8


class ApprovalNeeded(Exception):
    """The run is expected to cost more than was allowed."""


@dataclass(frozen=True)
class Prediction:
    question: Question
    value: Decimal | bool | None  # None for an abstention or a failure
    sources: tuple[str, ...]
    call: CallRecord | None  # None if the budget did not allow the call
    latency_ms: int


def check_price(estimate: Decimal, approved: Decimal | None) -> Decimal:
    """Return the most that the run may spend, or refuse to start it."""
    limit = FREE_LIMIT_USD if approved is None else approved
    if estimate > limit:
        raise ApprovalNeeded(
            f"This run would cost about ${estimate:.4f}, and ${limit:.2f} is allowed. "
            "If the owner agrees to the price, add --approve-usd with a higher limit."
        )
    return limit


def run_baseline(
    model: Model,
    questions: Sequence[Question],
    pages: Mapping[str, Page],
    budget: Budget,
    question_budget: Decimal,
    progress: Callable[[], None] = lambda: None,
) -> list[Prediction]:
    """One prediction for each question, in the same order, whatever happens (rule 8)."""

    def predict(question: Question) -> Prediction:
        started = time.perf_counter()
        evidence = pages[question.document_id].evidence
        value: Decimal | bool | None = None
        sources: tuple[str, ...] = ()
        call = None
        try:
            reply = ask_directly(
                model, question.question, evidence, Budget(question_budget, parent=budget)
            )
        except BudgetExceeded:
            pass  # counts as a question without an answer
        else:
            value, call = value_of(reply.value), reply.record
            sources = tuple(reply.value.sources) if reply.value else ()
        progress()
        latency_ms = round((time.perf_counter() - started) * 1000)
        return Prediction(question, value, sources, call, latency_ms)

    with ThreadPoolExecutor(PARALLEL) as pool:
        return list(pool.map(predict, questions))


def summarise(
    predictions: Sequence[Prediction], labels: Mapping[str, Label]
) -> tuple[dict[str, Any], dict[str, Category]]:
    """The totals, and the category of each question."""
    categories = {
        each.question.key: judge(each.value, labels[each.question.key].exe_ans)
        for each in predictions
    }
    groups: dict[str, defaultdict[str, list[bool]]] = {
        "steps": defaultdict(list),
        "evidence": defaultdict(list),
    }
    for key, category in categories.items():
        steps, evidence = stratum(labels[key])
        groups["steps"]["3 or more" if steps == 3 else str(steps)].append(category == "correct")
        groups["evidence"][evidence].append(category == "correct")

    correct = sum(category is Category.CORRECT for category in categories.values())
    low, high = interval(correct, len(categories))
    counted = Counter(categories.values())
    summary = {
        "answer_match": {
            "correct": correct,
            "questions": len(categories),
            "share": round(correct / len(categories), 4),
            "interval_95": [round(low, 4), round(high, 4)],
        },
        "categories": {category.value: counted[category] for category in Category},
        "by_steps": _shares(groups["steps"]),
        "by_evidence": _shares(groups["evidence"]),
        "calls": _calls([each.call for each in predictions]),
    }
    return summary, categories


def _shares(groups: Mapping[str, list[bool]]) -> dict[str, dict[str, int]]:
    return {
        name: {"correct": sum(groups[name]), "questions": len(groups[name])}
        for name in sorted(groups)
    }


def _calls(records: Sequence[CallRecord | None]) -> dict[str, Any]:
    calls = [record for record in records if record]
    # A failed call says little about how long an answer takes, so it is left out here. It is
    # counted under "outcomes".
    latencies = [call.original_latency_ms for call in calls if call.outcome is not Outcome.ERROR]
    return {
        "not_made": len(records) - len(calls),
        "reported_models": sorted({str(call.response["model"]) for call in calls if call.response}),
        "from_cache": sum(call.from_cache for call in calls),
        "repeated_attempts": sum(max(call.attempts - 1, 0) for call in calls),
        "outcomes": dict(sorted(Counter(call.outcome.value for call in calls).items())),
        "input_tokens": sum(call.input_tokens for call in calls),
        "cached_tokens": sum(call.cached_tokens for call in calls),
        "output_tokens": sum(call.output_tokens for call in calls),
        "reasoning_tokens": sum(call.reasoning_tokens for call in calls),
        "cost_usd": str(sum((call.cost_usd for call in calls), Decimal(0))),
        "cost_without_cache_usd": str(sum((call.original_cost_usd for call in calls), Decimal(0))),
        "latency_ms": {
            "median": percentile(latencies, 50),
            "p95": percentile(latencies, 95),
            "longest": percentile(latencies, 100),
        }
        if latencies
        else None,
    }


def percentile(values: Sequence[int], percent: int) -> int:
    """The nearest-rank percentile, which is always one of the measured values."""
    ordered = sorted(values)
    return ordered[max(0, -(-len(ordered) * percent // 100) - 1)]


def save_run(
    connection: Connection,
    *,
    config: dict[str, Any],
    git_commit: str,
    dataset_checksum: str,
    predictions: Sequence[Prediction],
    categories: Mapping[str, Category],
) -> uuid.UUID:
    """Store the run with every raw response. Nothing is final until the caller commits."""
    run_id = uuid.uuid4()
    connection.execute(
        insert(run_table).values(
            id=run_id, config=config, git_commit=git_commit, dataset_checksum=dataset_checksum
        )
    )
    for each in predictions:
        failed = each.call is None or each.call.outcome is Outcome.ERROR
        prediction = plain(each.value)
        query_id = save_query(
            connection,
            run_id=run_id,
            question=each.question.question,
            document_id=each.question.document_id,
            status="failed" if failed else "abstained" if each.value is None else "answered",
            answer={"value": prediction, "sources": list(each.sources)},
            calls=[each.call] if each.call else [],
            latency_ms=each.latency_ms,
        )
        connection.execute(
            insert(result).values(
                query_id=query_id,
                question_key=each.question.key,
                prediction=prediction,
                category=categories[each.question.key].value,
            )
        )
    return run_id


def plain(value: Decimal | bool | None) -> str | None:
    """For JSON: the exact number as text, or "yes" or "no"."""
    if isinstance(value, bool):
        return "yes" if value else "no"
    return None if value is None else format(value, "f")
