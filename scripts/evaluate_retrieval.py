"""Measure search on all 883 dev questions: uv run python scripts/evaluate_retrieval.py

Each question searches its own page, because FinQA labels no other page. The first run embeds the
questions for less than $0.001, and later runs take them from data/cache/. It writes the summary
and the rank of every gold unit into evaluation/results/retrieval/. A stored result is never
replaced, only compared.
"""

import json
import sys
import time
from collections.abc import Sequence
from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "backend"))

from app.core.database import create_db_engine, create_owner_engine
from app.core.logging import configure_logging
from app.core.settings import SettingsError, load_owner_settings, load_settings
from app.evaluation.experiment import FREE_LIMIT_USD, percentile
from app.evaluation.labels import Label, load_labels
from app.evaluation.retrieval import CUTOFFS, Ranking, difference, rank_gold, summarise
from app.evaluation.tuning_sample import stratum
from app.ingestion.download import FINQA_FILES
from app.ingestion.finqa import DatasetError, Question, load_finqa
from app.llm.gateway import Budget, CallRecord, Gateway, ModelUnavailable
from app.llm.prices import UnknownModel
from app.retrieval.keyword import IndexNotReady, Scope
from app.retrieval.search import Method, Searcher
from app.workflow.store import save_call
from evaluate import ALL, CACHE, RAW, RESULTS, SAMPLE, choose, git
from sqlalchemy.exc import SQLAlchemyError

METHODS: tuple[Method, ...] = ("keyword", "semantic")
WHOLE_PAGE = 100  # the longest page has 94 units
PARALLEL = 4
CAVEAT = "These are our own metrics, on dev, within the page of each question."


def measure(
    searcher: Searcher, questions: Sequence[Question], labels: dict[str, Label], method: Method
) -> tuple[list[Ranking], list[CallRecord]]:
    calls: list[CallRecord] = []
    budget = Budget(FREE_LIMIT_USD)

    def rank(question: Question) -> Ranking:
        label = labels[question.key]
        scope = Scope(document_id=question.document_id)
        returned: list[str] = []
        try:
            found = searcher.search(question.question, method, scope, WHOLE_PAGE, budget)
        except ModelUnavailable as error:  # a miss for every gold unit, and still in the count
            calls.append(error.call)
        else:
            returned = [hit.unit_id.partition("#")[2] for hit in found.hits]
            if found.call:
                calls.append(found.call)
        return rank_gold(question.key, stratum(label)[1], list(label.gold_inds), returned)

    with ThreadPoolExecutor(PARALLEL) as pool:
        return list(pool.map(rank, questions)), calls


def time_searches(searcher: Searcher, questions: Sequence[Question]) -> dict[str, Any]:
    """Milliseconds without the embedding call, one search after another."""
    result: dict[str, Any] = {}
    for method in METHODS:
        for name in ("page", "all_pages"):
            taken = []
            for question in questions:
                scope = Scope(document_id=question.document_id) if name == "page" else Scope()
                start = time.perf_counter()
                searcher.search(question.question, method, scope, 5)
                taken.append(round((time.perf_counter() - start) * 1000))
            times = {"median": percentile(taken, 50), "p95": percentile(taken, 95)}
            result[f"{method}, {name}"] = times
    return result


def store(name: str, summary: dict[str, Any], rankings: dict[str, list[Ranking]]) -> str:
    folder = RESULTS / "retrieval"
    path = folder / f"{name}.json"
    rows = [
        {"key": each.key, "method": method, "kind": each.kind, "gold": each.gold_ranks}
        | {"first": each.first}
        for method, group in rankings.items()
        for each in group
    ]
    text = "\n".join(json.dumps(row) for row in rows) + "\n"
    if path.exists():
        same = path.with_suffix(".jsonl").read_text(encoding="utf-8") == text
        verdict = "the same ranking for every question" if same else "THE RANKINGS DIFFER"
        return f"Compared with the stored run: {verdict}. It was not replaced."
    folder.mkdir(parents=True, exist_ok=True)
    path.with_suffix(".jsonl").write_text(text, encoding="utf-8", newline="\n")
    path.write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8", newline="\n")
    return f"Stored in {path}"


def main() -> int:
    try:
        return evaluate()
    except IndexNotReady:
        print("The index is not complete. Run scripts/embed.py first.", file=sys.stderr)
    except (SettingsError, DatasetError, UnknownModel) as error:
        print(error, file=sys.stderr)
    except SQLAlchemyError as error:
        print(f"The database failed: {getattr(error, 'orig', None) or error}", file=sys.stderr)
    return 1


def evaluate() -> int:
    configure_logging("WARNING")
    settings = load_settings()
    if settings.openai_api_key is None:
        raise SettingsError("Meaning search needs OPENAI_API_KEY in .env.")
    changes = git("status", "--porcelain")
    if changes:
        raise SettingsError("Commit your changes first, so the run can name the code it used.")
    questions = choose(list(load_finqa(RAW).questions.values()), ALL)
    labels = load_labels(RAW, "dev")
    gateway = Gateway(settings, cache=CACHE)
    searcher = Searcher(create_db_engine(settings), gateway, settings.question_budget_usd)

    rankings: dict[str, list[Ranking]] = {}
    calls: list[CallRecord] = []
    for method in METHODS:
        rankings[method], made = measure(searcher, questions, labels, method)
        calls += made
    with create_owner_engine(load_owner_settings()).begin() as connection:
        for call in calls:
            save_call(connection, call)

    sample = set(json.loads(SAMPLE.read_text(encoding="utf-8")))
    latency = time_searches(searcher, [each for each in questions if each.key in sample])
    embedding = [call.original_latency_ms for call in calls]
    latency["embedding call"] = {
        "median": percentile(embedding, 50),
        "p95": percentile(embedding, 95),
    }
    summary = {
        "git_commit": git("rev-parse", "HEAD"),
        "dataset_checksum": next(file.sha256 for file in FINQA_FILES if file.name == "dev.json"),
        "embedding_model": settings.embedding_model,
        "keyword": "BM25, corpus-wide word statistics, no stemming",
        "methods": {method: summarise(group) for method, group in rankings.items()},
        "semantic_minus_keyword": {
            f"recall_{cutoff}": difference(rankings["semantic"], rankings["keyword"], cutoff)
            for cutoff in CUTOFFS
        },
        "best_possible_recall": {
            str(cutoff): round(
                sum(min(1.0, cutoff / len(labels[q.key].gold_inds)) for q in questions)
                / len(questions),
                4,
            )
            for cutoff in CUTOFFS
        },
        "latency_ms": latency,
        "calls": {
            "made": sum(not call.from_cache for call in calls),
            "from_cache": sum(call.from_cache for call in calls),
            "failed": sum(call.outcome != "ok" for call in calls),
            "cost_usd": str(sum((call.cost_usd for call in calls), Decimal(0))),
        },
        "caveat": CAVEAT,
    }
    print(json.dumps(summary, indent=1))
    print(store(f"page-{settings.embedding_model}", summary, rankings))
    return 0


if __name__ == "__main__":
    sys.exit(main())
