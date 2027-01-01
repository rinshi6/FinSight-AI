"""Measure a system on dev: uv run python scripts/evaluate.py --system graph --questions 10

With the right page given:
baseline: the model answers directly from the page, without our calculation engine
plain:    the model plans once, and the engine calculates
graph:    the same, and a refused plan may be corrected once
missing:  the graph, with the labelled evidence taken off the page. It should give no answers

With three of 2,789 pages, which the system has to find:
model-semantic, model-hybrid: the model answers directly
plain-hybrid, graph-hybrid:   as plain and graph
search:                       the graph with reranked pages, which is the product

The command prints the
expected price first and stops if that is above $0.25. It stores the run in the database, and the
summary and predictions in evaluation/results/. A stored result is never replaced: running the
same experiment again takes the replies from data/cache/ and compares the scores.

--final-test uses the test split instead. It is for the chosen system, once, after everything
else is fixed.
"""

import argparse
import json
import subprocess
import sys
from collections.abc import Callable, Mapping
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from decimal import Decimal
from functools import cache
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "backend"))

from app.core.database import create_db_engine, create_owner_engine
from app.core.logging import configure_logging
from app.core.settings import Settings, SettingsError, load_owner_settings, load_settings
from app.evaluation.baseline import (
    BASELINE_PAGES_PROMPT,
    BASELINE_PROMPT,
    DirectReply,
    direct_request,
)
from app.evaluation.experiment import (
    ApprovalNeeded,
    Prediction,
    System,
    against,
    baseline,
    check_price,
    plain,
    run_questions,
    save_run,
    summarise,
    without,
    workflow,
)
from app.evaluation.finqa_format import tokens
from app.evaluation.labels import Label, load_labels
from app.evaluation.metrics import TOLERANCE, Category, interval
from app.evaluation.official import score
from app.ingestion.download import COMMIT, FINQA_FILES
from app.ingestion.finqa import DatasetError, FinQA, Question, load_finqa
from app.llm.gateway import Budget, CallRecord, Gateway, ModelUnavailable
from app.llm.prices import UnknownModel, price_of
from app.normalization.pages import EvidenceUnit, build_page
from app.retrieval.keyword import IndexNotReady, Scope
from app.retrieval.rerank import Reranker, RerankerNotReady
from app.retrieval.search import DEFAULT_METHOD, Method, Searcher
from app.workflow.answer import PLAN_PROMPT, Answer, PlanReply
from app.workflow.find import PAGES, find_pages
from app.workflow.graph import MOST_PLANS, PAGES_PROMPT, Found, Tools, plan_request, run_graph
from sqlalchemy.exc import SQLAlchemyError

ROOT = Path(__file__).resolve().parent.parent
RAW = ROOT / "data" / "raw"
CACHE = ROOT / "data" / "cache"
SAMPLE = ROOT / "evaluation" / "dev_sample_100.json"
RESULTS = ROOT / "evaluation" / "results"


@dataclass(frozen=True)
class Setup:
    about: str
    plans: int  # 0 if the model calculates by itself
    search: Method | None = None  # None if the page is given
    compared_with: str | None = None


SYSTEMS = {
    "baseline": Setup("1, baseline: the model answers directly from the gold page", 0),
    "plain": Setup("the model plans once on the gold page, and the engine calculates", 1),
    "graph": Setup("as plain, and a refused plan may be corrected once", MOST_PLANS, None, "plain"),
    "missing": Setup("as graph, with the labelled evidence taken off the page", MOST_PLANS),
    "model-semantic": Setup(
        f"2: as baseline, with the best {PAGES} pages from semantic search",
        0,
        "semantic",
        "baseline",
    ),
    "model-hybrid": Setup(
        "3: as 2, with hybrid search instead of semantic", 0, "hybrid", "model-semantic"
    ),
    "plain-hybrid": Setup("4: as 3, and our engine calculates", 1, "hybrid", "model-hybrid"),
    "graph-hybrid": Setup(
        "5: as 4, and a refused plan may be corrected once", MOST_PLANS, "hybrid", "plain-hybrid"
    ),
    "search": Setup(
        f"6: as 5, with {DEFAULT_METHOD} search", MOST_PLANS, DEFAULT_METHOD, "graph-hybrid"
    ),
}
# Raised when our code changes what it answers, so that older results stay and can be compared.
# v2: same scale within a column, and words around a cited number. v3: checks, and the asked unit.
# v4: up to one cent for a question, and the second calculation finds numbers by their value
VERSION = "v4"
ALL = 883
OUTPUT_TOKENS = 150  # for the estimate, reasoning included; 106 measured on 100 questions
FLEX_TIMEOUT = 600  # seconds, because cheap requests can wait in a queue
CAVEAT = (
    "FinQA has been public since 2021, so the model may have seen these questions. "
    "Answer match is our own metric and not one of FinQA's official scores."
)


def choose(questions: list[Question], count: int) -> list[Question]:
    """All dev questions, the fixed sample, or every tenth question of that sample."""
    dev = {question.key: question for question in questions if question.split == "dev"}
    if count == ALL:
        return list(dev.values())
    keys: list[str] = json.loads(SAMPLE.read_text(encoding="utf-8"))
    return [dev[key] for key in keys[:: len(keys) // count]]


def git(*arguments: str) -> str:
    command = ["git", *arguments]
    done = subprocess.run(command, cwd=ROOT, capture_output=True, text=True, check=True)  # noqa: S603
    return done.stdout.strip()


@cache
def labels_of(split: str) -> dict[str, Label]:
    return load_labels(RAW, split)


@dataclass(frozen=True)
class Ranked:
    """What a search found, best first."""

    document_ids: tuple[str, ...]
    calls: tuple[CallRecord, ...]


@dataclass(frozen=True)
class Pages:
    """What each question may read. A search runs before the price is known, and costs nothing
    for dev, because the embedded questions are in the cache."""

    finqa: FinQA
    system: str
    searched: Mapping[str, "Ranked | ModelUnavailable"]

    def read(self, document_id: str) -> tuple[EvidenceUnit, ...]:
        return build_page(self.finqa.pages[document_id]).evidence

    def find(self, question: Question) -> Found:
        if SYSTEMS[self.system].search is None:
            page = self.read(question.document_id)
            if self.system == "missing":
                page = without(page, labels_of("dev")[question.key].gold_inds)
            return Found({question.document_id: page})
        found = self.searched[question.key]
        if isinstance(found, ModelUnavailable):
            raise found
        # Built again and not kept, because 2,649 pages would fill much of the memory.
        pages = {document_id: self.read(document_id) for document_id in found.document_ids}
        return Found(pages, searched=True, calls=found.calls)


def search_first(
    settings: Settings, model: Gateway, method: Method, questions: list[Question]
) -> dict[str, Ranked | ModelUnavailable]:
    engine = create_db_engine(settings)
    searcher = Searcher(engine, model, settings.question_budget_usd, Reranker())

    def search(question: Question) -> Ranked | ModelUnavailable:
        budget = Budget(settings.question_budget_usd)
        try:
            found = find_pages(engine, searcher, question.question, Scope(), budget, method)
        except ModelUnavailable as error:  # still counts as a question
            return error
        return Ranked(tuple(found.pages), found.calls)

    # The reranker uses four processor threads for each question.
    with ThreadPoolExecutor(2 if method == "reranked" else 4) as pool:
        found = list(pool.map(search, questions))
    return {question.key: each for question, each in zip(questions, found, strict=True)}


def estimate(
    model: Gateway, system: str, questions: list[Question], find: Callable[[Question], Found]
) -> tuple[Decimal, int]:
    """The expected price, and how many questions still have to be asked.

    A second plan is not included. The run stops at its limit in any case.
    """
    request = plan_request if SYSTEMS[system].plans else direct_request
    reply = PlanReply if SYSTEMS[system].plans else DirectReply
    prices = []
    for question in questions:
        try:
            found = find(question)
        except ModelUnavailable:
            continue
        if found.pages:
            prompt, message = request(question.question, found)
            prices.append(model.expected_cost(prompt, message, reply, OUTPUT_TOKENS))
    return sum(prices, Decimal(0)), sum(price > 0 for price in prices)


def describe(settings: Settings, system: str, split: str, count: int) -> dict[str, Any]:
    price = price_of(settings.llm_model)
    return {
        "experiment": SYSTEMS[system].about,
        "split": split,
        "questions": count,
        "model": settings.llm_model,
        "effort": settings.llm_effort,
        "service_tier": settings.llm_service_tier,
        "max_output_tokens": settings.llm_max_output_tokens,
        "question_budget_usd": str(settings.question_budget_usd),
        "system_version": VERSION,
        "prompt_version": prompt_of(system),
        "usd_per_million_tokens": {name: str(value) for name, value in vars(price).items()},
        "tolerance": str(TOLERANCE),
        "finqa_commit": COMMIT,
    }


def prompt_of(system: str) -> str:
    setup = SYSTEMS[system]
    if setup.plans:
        return PAGES_PROMPT if setup.search else PLAN_PROMPT
    return BASELINE_PAGES_PROMPT if setup.search else BASELINE_PROMPT


def write(
    path: Path,
    summary: dict[str, Any],
    predictions: list[Prediction],
    categories: Any,
    details: Mapping[str, dict[str, Any]],
) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    lines = [
        json.dumps(
            {
                "key": each.question.key,
                "prediction": plain(each.value),
                "category": categories[each.question.key].value,
                "sources": each.sources,
                "outcome": each.calls[-1].outcome.value if each.calls else "not made",
            }
            | ({"reason": each.reason} if each.reason else {})
            | ({"warnings": each.warnings} if each.warnings else {})
            | details.get(each.question.key, {}),
            ensure_ascii=False,
        )
        for each in predictions
    ]
    path.with_suffix(".jsonl").write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
    path.write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8", newline="\n")


def describe_answers(
    system: str, predictions: list[Prediction], pages: Pages
) -> dict[str, dict[str, Any]]:
    """The pages that were found, and the program in FinQA's form."""
    details: dict[str, dict[str, Any]] = {}
    for each in predictions:
        row = details.setdefault(each.question.key, {})
        found = pages.searched.get(each.question.key)
        if isinstance(found, Ranked):
            row["pages"] = found.document_ids
        if SYSTEMS[system].plans:
            cited = {source.partition("#")[0] for source in each.sources}
            evidence = [unit for document_id in cited for unit in pages.read(document_id)]
            row["program"] = tokens(each.answer, evidence)
    return details


def official(split: str, details: Mapping[str, dict[str, Any]]) -> dict[str, Any]:
    """FinQA's own two scores, by its unchanged script. Not comparable with answer match."""
    programs = {key.removeprefix(f"{split}:"): row["program"] for key, row in details.items()}
    results = score(RAW, split, programs).questions.values()
    counts = {
        "execution_accuracy": sum(each.execution for each in results),
        "program_accuracy": sum(each.program for each in results),
    }
    return {
        name: {
            "correct": correct,
            "share": round(correct / len(results), 4),
            "interval_95": [round(end, 4) for end in interval(correct, len(results))],
        }
        for name, correct in counts.items()
    }


def build(name: str, model: Gateway, find: Callable[[Question], Found]) -> System:
    setup = SYSTEMS[name]
    if not setup.plans:
        return baseline(model, find)

    def graph(asked: Question, budget: Budget) -> Answer:
        tools = Tools(model, lambda: find(asked), budget, most_plans=setup.plans)
        return run_graph(asked.question, tools)

    return workflow(graph)


def file_name(system: str, settings: Settings, count: int) -> str:
    prefix = BASELINE_PROMPT if system == "baseline" else f"{system}.{VERSION}"
    return f"{prefix}-{settings.llm_model}-{settings.llm_effort}-{count}"


def stored_categories(path: Path) -> dict[str, str]:
    lines = path.read_text(encoding="utf-8").splitlines()
    return {row["key"]: row["category"] for row in map(json.loads, lines)}


def without_reply(summary: dict[str, Any]) -> int:
    calls = summary["calls"]
    count: int = calls["outcomes"].get("error", 0) + calls["not_made"]
    return count


def store(
    path: Path,
    summary: dict[str, Any],
    predictions: list[Prediction],
    categories: dict[str, Category],
    details: Mapping[str, dict[str, Any]],
) -> str:
    """Write the result once. Only a run with fewer unanswered calls may replace it, and says so."""
    if path.exists():
        stored = json.loads(path.read_text(encoding="utf-8"))
        if without_reply(summary) >= without_reply(stored):
            return compare(path, stored, summary, categories)
        summary = {**summary, "replaces_run": stored["run_id"]}
    write(path, summary, predictions, categories, details)
    return f"Stored in {path}"


def compare(
    path: Path, stored: dict[str, Any], summary: dict[str, Any], categories: dict[str, Category]
) -> str:
    """Whether this run gave the same result as the stored one, question by question."""
    before = stored_categories(path.with_suffix(".jsonl"))
    now = {key: category.value for key, category in categories.items()}
    changed = [key for key in before if before[key] != now.get(key)]
    same = not changed and stored["answer_match"] == summary["answer_match"]
    verdict = "the same result for every question" if same else f"{len(changed)} questions differ"
    return f"Compared with the stored run {stored['run_id']}: {verdict}. It was not replaced."


def show(summary: dict[str, Any]) -> None:
    match, calls = summary["answer_match"], summary["calls"]
    low, high = match["interval_95"]
    print(
        f"\nAnswer match: {match['correct']} of {match['questions']} = {match['share']:.1%} "
        f"(95% interval {low:.1%} to {high:.1%})"
    )
    for name in ("categories", "with_a_warning", "by_steps", "by_evidence"):
        print(f"{name}: {summary[name]}")
    for name, found in summary.get("official", {}).items():
        print(f"official {name}: {found}")
    print(f"calls: {calls}")


def main() -> int:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("--system", choices=tuple(SYSTEMS), default="baseline")
    amount = parser.add_mutually_exclusive_group(required=True)
    amount.add_argument("--questions", type=int, choices=(10, 100, ALL), help="from dev")
    amount.add_argument("--final-test", action="store_true", help="all of test, once")
    parser.add_argument("--tier", choices=("default", "flex"), default="default")
    parser.add_argument("--approve-usd", type=Decimal, help="the price that the owner agreed to")
    parser.add_argument("--estimate-only", action="store_true", help="show the price and stop")
    options = parser.parse_args()
    try:
        return evaluate(options)
    except (SettingsError, DatasetError, ApprovalNeeded, UnknownModel) as error:
        print(error, file=sys.stderr)
    except (IndexNotReady, RerankerNotReady):
        print("Search is not ready. Run embed.py and download_reranker.py.", file=sys.stderr)
    except SQLAlchemyError as error:
        print(f"The run was not stored: {getattr(error, 'orig', None) or error}", file=sys.stderr)
        print("The replies are in data/cache/, so running it again is free.", file=sys.stderr)
    return 1


def evaluate(options: argparse.Namespace) -> int:
    configure_logging("WARNING")
    settings = load_settings().model_copy(update={"llm_service_tier": options.tier})
    if options.tier == "flex":
        settings = settings.model_copy(update={"llm_timeout_seconds": FLEX_TIMEOUT})
    if settings.openai_api_key is None:
        raise SettingsError("Experiments need OPENAI_API_KEY in .env.")
    changes = git("status", "--porcelain")
    commit = git("rev-parse", "HEAD") + (" with uncommitted changes" if changes else "")
    everything = options.final_test or options.questions == ALL
    if everything and changes and not options.estimate_only:
        raise SettingsError("Commit your changes first, so the run can name the code it used.")

    finqa = load_finqa(RAW)
    split = "test" if options.final_test else "dev"
    questions = (
        [each for each in finqa.questions.values() if each.split == "test"]
        if options.final_test
        else choose(list(finqa.questions.values()), options.questions)
    )
    folder = RESULTS / "test" if options.final_test else RESULTS
    path = folder / f"{file_name(options.system, settings, len(questions))}.json"
    if options.final_test:
        refuse_second_test(path)
    owner = create_owner_engine(load_owner_settings())
    owner.connect().close()  # a missing database should show before money is spent
    model = Gateway(settings, cache=CACHE)
    setup = SYSTEMS[options.system]
    searched = search_first(settings, model, setup.search, questions) if setup.search else {}
    pages = Pages(finqa, options.system, searched)
    price, new = estimate(model, options.system, questions, pages.find)
    print(
        f"{len(questions)} {split} questions, {new} of them not in the cache. "
        f"{settings.llm_model}, effort {settings.llm_effort}, tier {settings.llm_service_tier}. "
        f"Expected price: ${price:.4f}"
    )
    limit = check_price(price, options.approve_usd)
    if options.estimate_only:
        return 0
    done = iter(range(1, len(questions) + 1))

    def progress() -> None:
        if (number := next(done)) % 50 == 0:
            print(f"  {number} done", flush=True)

    system = build(options.system, model, pages.find)
    predictions = run_questions(
        system, questions, Budget(limit), settings.question_budget_usd, progress
    )
    scores, categories = summarise(predictions, labels_of(split))
    config = describe(settings, options.system, split, len(questions))
    checksum = next(file.sha256 for file in FINQA_FILES if file.name == f"{split}.json")
    with owner.begin() as connection:
        run_id = save_run(
            connection,
            config=config,
            git_commit=commit,
            dataset_checksum=checksum,
            predictions=predictions,
            categories=categories,
        )
    details = describe_answers(options.system, predictions, pages)
    summary = {
        "run_id": str(run_id),
        "git_commit": commit,
        "dataset_checksum": checksum,
        "config": config,
        **scores,
        **({"official": official(split, details)} if setup.plans else {}),
        "caveat": CAVEAT,
    }
    other = setup.compared_with
    if (
        other
        and (stored := folder / f"{file_name(other, settings, len(questions))}.jsonl").exists()
    ):
        summary[f"minus_{other}"] = against(stored_categories(stored), categories)
        print(f"minus {other}: {summary[f'minus_{other}']}")
    show(summary)
    print(f"\n{store(path, summary, predictions, categories, details)}")
    if failed := without_reply(summary):
        print(f"{failed} questions got no reply. Run the command again to repeat only those.")
    return 0


def refuse_second_test(path: Path) -> None:
    """Only missing replies may be repeated. Everything else would be tuning on test."""
    if path.exists() and not without_reply(json.loads(path.read_text(encoding="utf-8"))):
        raise DatasetError(f"The test run is done and complete, in {path}")


if __name__ == "__main__":
    sys.exit(main())
