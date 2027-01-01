"""Runs an experiment on dev questions, scores it, and stores it.

The model gets questions and pages. Labels are used afterwards, by summarise(), and by without()
to take evidence away.
"""

import time
import uuid
from collections import Counter, defaultdict
from collections.abc import Callable, Iterable, Mapping, Sequence
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from decimal import Decimal
from typing import Any, NamedTuple

from sqlalchemy import Connection, insert

from app.evaluation.baseline import ask_directly, value_of
from app.evaluation.labels import Label
from app.evaluation.metrics import Category, interval, judge
from app.evaluation.retrieval import paired_interval
from app.evaluation.tables import result
from app.evaluation.tuning_sample import stratum
from app.ingestion.finqa import Question
from app.llm.gateway import EMBEDDING, Budget, BudgetExceeded, CallRecord, ModelUnavailable, Outcome
from app.normalization.pages import EvidenceUnit
from app.workflow.answer import Answer, Model
from app.workflow.graph import Found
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
    calls: tuple[CallRecord, ...]  # empty if the budget did not allow any
    latency_ms: int
    reason: str | None = None  # why there is no answer
    warnings: tuple[str, ...] = ()  # the checks that failed
    answer: Answer | None = None  # of a system that writes programs


class Outcomes(NamedTuple):
    """What a system said about one question."""

    value: Decimal | bool | None
    sources: tuple[str, ...]
    calls: tuple[CallRecord, ...]
    reason: str | None = None
    warnings: tuple[str, ...] = ()
    answer: Answer | None = None


type System = Callable[[Question, Budget], Outcomes]


def check_price(estimate: Decimal, approved: Decimal | None) -> Decimal:
    """Return the most that the run may spend, or refuse to start it."""
    limit = FREE_LIMIT_USD if approved is None else approved
    if estimate > limit:
        raise ApprovalNeeded(
            f"This run would cost about ${estimate:.4f}, and ${limit:.2f} is allowed. "
            "If the owner agrees to the price, add --approve-usd with a higher limit."
        )
    return limit


def baseline(model: Model, find: Callable[[Question], Found]) -> System:
    def ask(question: Question, budget: Budget) -> Outcomes:
        found = find(question)
        reply = ask_directly(model, question.question, found, budget)
        if reply.record.outcome is Outcome.ERROR:
            raise ModelUnavailable(reply.record)
        sources = tuple(reply.value.sources) if reply.value else ()
        return Outcomes(value_of(reply.value), sources, (*found.calls, reply.record))

    return ask


def workflow(answer: Callable[[Question, Budget], Answer]) -> System:
    """The plain pipeline or the graph, which both give an Answer."""

    def ask(question: Question, budget: Budget) -> Outcomes:
        found = answer(question, budget)
        if found.calculation is None:
            return Outcomes(None, (), found.calls, found.reason, answer=found)
        sources = tuple(each.source_id for each in found.calculation.citations)
        warnings = tuple(check.name for check in found.checks if not check.passed)
        return Outcomes(found.calculation.value, sources, found.calls, None, warnings, found)

    return ask


def without(
    evidence: Iterable[EvidenceUnit], labelled: Mapping[str, str]
) -> tuple[EvidenceUnit, ...]:
    """The page without its labelled evidence, so the right reaction is to give no answer."""
    return tuple(unit for unit in evidence if unit.id.partition("#")[2] not in labelled)


def run_questions(
    system: System,
    questions: Sequence[Question],
    budget: Budget,
    question_budget: Decimal,
    progress: Callable[[], None] = lambda: None,
) -> list[Prediction]:
    """One prediction for each question, in the same order, whatever happens (rule 8)."""

    def predict(question: Question) -> Prediction:
        started = time.perf_counter()
        try:
            found = system(question, Budget(question_budget, parent=budget))
        except BudgetExceeded:
            found = Outcomes(None, (), ())  # counts as a question without an answer
        except ModelUnavailable as error:
            found = Outcomes(None, (), (error.call,))
        progress()
        latency_ms = round((time.perf_counter() - started) * 1000)
        return Prediction(
            question,
            found.value,
            found.sources,
            found.calls,
            latency_ms,
            found.reason,
            found.warnings,
            found.answer,
        )

    with ThreadPoolExecutor(PARALLEL) as pool:
        return list(pool.map(predict, questions))


def against(before: Mapping[str, str], now: Mapping[str, Category]) -> dict[str, Any]:
    """This system minus another one on the same questions, with a paired 95% interval."""
    if before.keys() != now.keys():
        raise ValueError("both systems must have answered the same questions")
    gaps = [(now[key] == "correct") - (before[key] == "correct") for key in sorted(now)]
    return {
        "newly_correct": gaps.count(1),
        "newly_wrong": gaps.count(-1),
        **paired_interval(gaps),
    }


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
    warned = Counter(categories[each.question.key].value for each in predictions if each.warnings)
    summary = {
        "answer_match": {
            "correct": correct,
            "questions": len(categories),
            "share": round(correct / len(categories), 4),
            "interval_95": [round(low, 4), round(high, 4)],
        },
        "categories": {category.value: counted[category] for category in Category},
        "with_a_warning": dict(sorted(warned.items())),
        "by_steps": _shares(groups["steps"]),
        "by_evidence": _shares(groups["evidence"]),
        "calls": _calls([each.calls for each in predictions]),
    }
    return summary, categories


def _shares(groups: Mapping[str, list[bool]]) -> dict[str, dict[str, int]]:
    return {
        name: {"correct": sum(groups[name]), "questions": len(groups[name])}
        for name in sorted(groups)
    }


def _calls(records: Sequence[tuple[CallRecord, ...]]) -> dict[str, Any]:
    calls = [record for group in records for record in group]
    planning = Counter(sum(each.prompt_version != EMBEDDING for each in group) for group in records)
    # A failed call says little about how long an answer takes, so it is left out here. It is
    # counted under "outcomes".
    latencies = [call.original_latency_ms for call in calls if call.outcome is not Outcome.ERROR]
    return {
        "not_made": sum(not group for group in records),
        "questions_by_planning_calls": {str(n): planning[n] for n in sorted(planning)},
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
        failed = not each.calls or (len(each.calls) == 1 and each.calls[0].outcome is Outcome.ERROR)
        prediction = plain(each.value)
        query_id = save_query(
            connection,
            run_id=run_id,
            question=each.question.question,
            document_id=each.question.document_id,
            status="failed" if failed else "abstained" if each.value is None else "answered",
            answer={"value": prediction, "sources": list(each.sources)},
            calls=each.calls,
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
