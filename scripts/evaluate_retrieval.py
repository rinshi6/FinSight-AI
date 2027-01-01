"""Measure search on all 883 dev questions: uv run python scripts/evaluate_retrieval.py

Four methods, within the page of each question and across all pages. It takes about 20 minutes,
mostly for the local reranker. The first run embeds the questions for less than $0.001, and later
runs take them from data/cache/. The results go to evaluation/results/retrieval/, in one file for
each scope. A stored result is never replaced, only compared.
"""

import json
import sys
import time
from collections.abc import Mapping, Sequence
from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "backend"))

from app.core.database import create_db_engine, create_owner_engine
from app.core.logging import configure_logging
from app.core.settings import SettingsError, load_owner_settings, load_settings
from app.evaluation.experiment import FREE_LIMIT_USD, percentile
from app.evaluation.labels import load_labels
from app.evaluation.retrieval import (
    CUTOFFS,
    PAGE_CUTOFFS,
    PageRank,
    Ranking,
    choose_default,
    difference,
    rank_gold,
    rank_page,
    summarise,
    summarise_pages,
)
from app.evaluation.tuning_sample import stratum
from app.ingestion.download import FINQA_FILES
from app.ingestion.finqa import DatasetError, Question, load_finqa
from app.llm.gateway import Budget, CallRecord, Gateway, ModelUnavailable
from app.llm.prices import UnknownModel
from app.retrieval.keyword import IndexNotReady, Scope
from app.retrieval.rerank import NAME, REVISION, Reranker, RerankerNotReady
from app.retrieval.search import CANDIDATES, Method, Searcher
from app.workflow.store import save_call
from evaluate import ALL, CACHE, RAW, RESULTS, SAMPLE, choose, git
from sqlalchemy.exc import SQLAlchemyError

METHODS: tuple[Method, ...] = ("keyword", "semantic", "hybrid", "reranked")
RESULTS_WANTED = 100  # the longest page has 94 units
PARALLEL = 2  # the reranker uses four threads for each
TIMED_QUESTIONS = 30
CAVEATS = {
    "page": "These are our own metrics, on dev, within the page of each question.",
    "all_pages": "This is our own metric, on dev. FinQA names one right page for each question. "
    "Another page can hold the same fact, so this is a lower bound.",
}

type Found = dict[Method, list[Sequence[str]]]  # the unit IDs for each question


def search_all(
    searcher: Searcher, questions: Sequence[Question], scope_name: str, calls: list[CallRecord]
) -> Found:
    budget = Budget(FREE_LIMIT_USD)
    found: Found = {}
    for method in METHODS:

        def units(question: Question, method: Method = method) -> Sequence[str]:
            scope = Scope(document_id=question.document_id) if scope_name == "page" else Scope()
            try:
                result = searcher.search(question.question, method, scope, RESULTS_WANTED, budget)
            except ModelUnavailable as error:  # finds nothing, and is still in the count
                calls.append(error.call)
                return []
            if result.call:
                calls.append(result.call)
            return [hit.unit_id for hit in result.hits]

        start = time.perf_counter()
        with ThreadPoolExecutor(PARALLEL) as pool:
            found[method] = list(pool.map(units, questions))
        print(f"{scope_name}, {method}: {time.perf_counter() - start:.0f}s", flush=True)
    return found


def time_searches(
    searcher: Searcher, questions: Sequence[Question], scope_name: str
) -> dict[str, Any]:
    """Milliseconds without the embedding call, one search after another."""
    result: dict[str, Any] = {}
    for method in METHODS:
        taken = []
        for question in questions:
            scope = Scope(document_id=question.document_id) if scope_name == "page" else Scope()
            start = time.perf_counter()
            searcher.search(question.question, method, scope, 5)
            taken.append(round((time.perf_counter() - start) * 1000))
        result[method] = {"median": percentile(taken, 50), "p95": percentile(taken, 95)}
    return result


def compare(
    groups: Mapping[Method, Sequence[Ranking | PageRank]], cutoffs: Sequence[int]
) -> dict[tuple[str, str], dict[int, Any]]:
    """Each method against every simpler one."""
    return {
        (method, simpler): {
            cutoff: difference(groups[method], groups[simpler], cutoff) for cutoff in cutoffs
        }
        for place, method in enumerate(METHODS)
        for simpler in METHODS[:place]
    }


def named(comparisons: dict[tuple[str, str], dict[int, Any]]) -> dict[str, Any]:
    return {f"{a}_minus_{b}": result for (a, b), result in comparisons.items()}


def store(name: str, summary: dict[str, Any], rows: list[dict[str, Any]]) -> str:
    folder = RESULTS / "retrieval"
    path = folder / f"{name}.json"
    text = "\n".join(json.dumps(row) for row in rows) + "\n"
    if path.exists():
        same = path.with_suffix(".jsonl").read_text(encoding="utf-8") == text
        verdict = "the same ranking for every question" if same else "THE RANKINGS DIFFER"
        return f"{name}, compared with the stored run: {verdict}. It was not replaced."
    folder.mkdir(parents=True, exist_ok=True)
    path.with_suffix(".jsonl").write_text(text, encoding="utf-8", newline="\n")
    path.write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8", newline="\n")
    return f"Stored in {path}"


def main() -> int:
    try:
        return evaluate()
    except IndexNotReady:
        print("The index is not complete. Run scripts/embed.py first.", file=sys.stderr)
    except RerankerNotReady as error:
        print(f"{error}. Run scripts/download_reranker.py first.", file=sys.stderr)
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
    commit = git("rev-parse", "HEAD")
    questions = choose(list(load_finqa(RAW).questions.values()), ALL)
    labels = load_labels(RAW, "dev")
    gateway = Gateway(settings, cache=CACHE)
    engine = create_db_engine(settings)
    searcher = Searcher(engine, gateway, settings.question_budget_usd, Reranker())
    sample = set(json.loads(SAMPLE.read_text(encoding="utf-8")))
    timed = [each for each in questions if each.key in sample][:TIMED_QUESTIONS]

    calls: list[CallRecord] = []
    in_page = search_all(searcher, questions, "page", calls)
    everywhere = search_all(searcher, questions, "all_pages", calls)
    with create_owner_engine(load_owner_settings()).begin() as connection:
        for call in calls:
            save_call(connection, call)

    rankings = {
        method: [
            rank_gold(
                each.key,
                stratum(labels[each.key])[1],
                list(labels[each.key].gold_inds),
                [unit.partition("#")[2] for unit in units],
            )
            for each, units in zip(questions, in_page[method], strict=True)
        ]
        for method in METHODS
    }
    pages = {
        method: [
            rank_page(each.key, each.document_id, units)
            for each, units in zip(questions, everywhere[method], strict=True)
        ]
        for method in METHODS
    }
    page_gaps, all_gaps = compare(rankings, CUTOFFS), compare(pages, PAGE_CUTOFFS)
    default = choose_default(
        {pair: result[5] for pair, result in page_gaps.items()},
        {pair: result[5] for pair, result in all_gaps.items()},
    )
    shared = {
        "git_commit": commit,
        "dataset_checksum": next(file.sha256 for file in FINQA_FILES if file.name == "dev.json"),
        "embedding_model": settings.embedding_model,
        "keyword": "BM25, corpus-wide word statistics, no stemming",
        "hybrid": "Reciprocal Rank Fusion with 60",
        "reranker": f"{NAME} at {REVISION}, on the best {CANDIDATES}, as a third vote",
        "default_by_the_rule": default,
        "calls": {
            "made": sum(not call.from_cache for call in calls),
            "from_cache": sum(call.from_cache for call in calls),
            "failed": sum(call.outcome != "ok" for call in calls),
            "cost_usd": str(sum((call.cost_usd for call in calls), Decimal(0))),
        },
    }
    best = {
        str(cutoff): round(
            sum(min(1.0, cutoff / len(labels[q.key].gold_inds)) for q in questions)
            / len(questions),
            4,
        )
        for cutoff in CUTOFFS
    }
    summary = shared | {
        "methods": {method: summarise(group) for method, group in rankings.items()},
        "differences": named(page_gaps),
        "best_possible_recall": best,
        "latency_ms": time_searches(searcher, timed, "page"),
        "caveat": CAVEATS["page"],
    }
    rows: list[dict[str, Any]] = [
        {"key": each.key, "method": method, "kind": each.kind, "gold": each.gold_ranks}
        | {"first": each.first}
        for method, group in rankings.items()
        for each in group
    ]
    print(json.dumps(summary, indent=1))
    print(store("page-four-methods", summary, rows))
    summary = shared | {
        "methods": {method: summarise_pages(group) for method, group in pages.items()},
        "differences": named(all_gaps),
        "latency_ms": time_searches(searcher, timed, "all_pages"),
        "caveat": CAVEATS["all_pages"],
    }
    rows = [
        {"key": each.key, "method": method, "page_rank": each.rank}
        for method, ranks in pages.items()
        for each in ranks
    ]
    print(json.dumps(summary, indent=1))
    print(store("all_pages-four-methods", summary, rows))
    return 0


if __name__ == "__main__":
    sys.exit(main())
