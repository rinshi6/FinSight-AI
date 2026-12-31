"""Run Experiment 1 on dev questions: uv run python scripts/evaluate.py --questions 10

The model answers directly from the page, without our calculation engine. The command prints the
expected price first and stops if that is above $0.25. It stores the run in the database, and the
summary and predictions in evaluation/results/. A stored result is never replaced: running the
same experiment again takes the replies from data/cache/ and compares the scores.

There is no option for the test split. It is for the final system only.
"""

import argparse
import json
import subprocess
import sys
from decimal import Decimal
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "backend"))

from app.core.database import create_owner_engine
from app.core.logging import configure_logging
from app.core.settings import Settings, SettingsError, load_owner_settings, load_settings
from app.evaluation.baseline import BASELINE_PROMPT, DirectReply
from app.evaluation.experiment import (
    ApprovalNeeded,
    Prediction,
    check_price,
    plain,
    run_baseline,
    save_run,
    summarise,
)
from app.evaluation.labels import load_labels
from app.evaluation.metrics import TOLERANCE, Category
from app.ingestion.download import COMMIT, FINQA_FILES
from app.ingestion.finqa import DatasetError, Question, load_finqa
from app.llm.gateway import Budget, Gateway
from app.llm.prices import UnknownModel, price_of
from app.llm.prompts import load_prompt
from app.normalization.pages import Page, build_page
from app.workflow.evidence_text import user_message
from sqlalchemy.exc import SQLAlchemyError

ROOT = Path(__file__).resolve().parent.parent
RAW = ROOT / "data" / "raw"
CACHE = ROOT / "data" / "cache"
SAMPLE = ROOT / "evaluation" / "dev_sample_100.json"
RESULTS = ROOT / "evaluation" / "results"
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


def estimate(
    model: Gateway, questions: list[Question], pages: dict[str, Page]
) -> tuple[Decimal, int]:
    """The expected price, and how many questions still have to be asked."""
    prompt = load_prompt(BASELINE_PROMPT)
    prices = [
        model.expected_cost(
            prompt,
            user_message(question.question, pages[question.document_id].evidence),
            DirectReply,
            OUTPUT_TOKENS,
        )
        for question in questions
    ]
    return sum(prices, Decimal(0)), sum(price > 0 for price in prices)


def describe(settings: Settings, count: int) -> dict[str, Any]:
    price = price_of(settings.llm_model)
    return {
        "experiment": "1, baseline: the model answers directly from the gold page",
        "split": "dev",
        "questions": count,
        "model": settings.llm_model,
        "effort": settings.llm_effort,
        "service_tier": settings.llm_service_tier,
        "max_output_tokens": settings.llm_max_output_tokens,
        "prompt_version": BASELINE_PROMPT,
        "usd_per_million_tokens": {name: str(value) for name, value in vars(price).items()},
        "tolerance": str(TOLERANCE),
        "finqa_commit": COMMIT,
    }


def write(
    path: Path, summary: dict[str, Any], predictions: list[Prediction], categories: Any
) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    lines = [
        json.dumps(
            {
                "key": each.question.key,
                "prediction": plain(each.value),
                "category": categories[each.question.key].value,
                "sources": each.sources,
                "outcome": each.call.outcome.value if each.call else "not made",
            },
            ensure_ascii=False,
        )
        for each in predictions
    ]
    path.with_suffix(".jsonl").write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
    path.write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8", newline="\n")


def without_reply(summary: dict[str, Any]) -> int:
    calls = summary["calls"]
    count: int = calls["outcomes"].get("error", 0) + calls["not_made"]
    return count


def store(
    path: Path,
    summary: dict[str, Any],
    predictions: list[Prediction],
    categories: dict[str, Category],
) -> str:
    """Write the result once. Only a run with fewer unanswered calls may replace it, and says so."""
    if path.exists():
        stored = json.loads(path.read_text(encoding="utf-8"))
        if without_reply(summary) >= without_reply(stored):
            return compare(path, stored, summary, categories)
        summary = {**summary, "replaces_run": stored["run_id"]}
    write(path, summary, predictions, categories)
    return f"Stored in {path}"


def compare(
    path: Path, stored: dict[str, Any], summary: dict[str, Any], categories: dict[str, Category]
) -> str:
    """Whether this run gave the same result as the stored one, question by question."""
    lines = path.with_suffix(".jsonl").read_text(encoding="utf-8").splitlines()
    before = {row["key"]: row["category"] for row in map(json.loads, lines)}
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
    for name in ("categories", "by_steps", "by_evidence"):
        print(f"{name}: {summary[name]}")
    print(f"calls: {calls}")


def main() -> int:
    parser = argparse.ArgumentParser(description="Run Experiment 1 on dev questions.")
    parser.add_argument("--questions", type=int, choices=(10, 100, ALL), required=True)
    parser.add_argument("--tier", choices=("default", "flex"), default="default")
    parser.add_argument("--approve-usd", type=Decimal, help="the price that the owner agreed to")
    parser.add_argument("--estimate-only", action="store_true", help="show the price and stop")
    options = parser.parse_args()
    try:
        return evaluate(options)
    except (SettingsError, DatasetError, ApprovalNeeded, UnknownModel) as error:
        print(error, file=sys.stderr)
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
    if options.questions == ALL and changes and not options.estimate_only:
        raise SettingsError("Commit your changes first, so the run can name the code it used.")

    finqa = load_finqa(RAW)
    questions = choose(list(finqa.questions.values()), options.questions)
    needed = {question.document_id for question in questions}
    pages = {each: build_page(finqa.pages[each]) for each in needed}
    model = Gateway(settings, cache=CACHE)
    price, new = estimate(model, questions, pages)
    print(
        f"{len(questions)} questions, {new} of them not in the cache. "
        f"{settings.llm_model}, effort {settings.llm_effort}, tier {settings.llm_service_tier}. "
        f"Expected price: ${price:.4f}"
    )
    limit = check_price(price, options.approve_usd)
    if options.estimate_only:
        return 0

    engine = create_owner_engine(load_owner_settings())
    engine.connect().close()  # a missing database should show before money is spent
    done = iter(range(1, len(questions) + 1))

    def progress() -> None:
        if (number := next(done)) % 50 == 0:
            print(f"  {number} done", flush=True)

    predictions = run_baseline(
        model, questions, pages, Budget(limit), settings.question_budget_usd, progress
    )
    scores, categories = summarise(predictions, load_labels(RAW, "dev"))
    config = describe(settings, len(questions))
    commit = git("rev-parse", "HEAD") + (" with uncommitted changes" if changes else "")
    checksum = next(file.sha256 for file in FINQA_FILES if file.name == "dev.json")
    with engine.begin() as connection:
        run_id = save_run(
            connection,
            config=config,
            git_commit=commit,
            dataset_checksum=checksum,
            predictions=predictions,
            categories=categories,
        )
    summary = {
        "run_id": str(run_id),
        "git_commit": commit,
        "dataset_checksum": checksum,
        "config": config,
        **scores,
        "caveat": CAVEAT,
    }
    show(summary)
    name = f"{BASELINE_PROMPT}-{settings.llm_model}-{settings.llm_effort}-{len(questions)}.json"
    print(f"\n{store(RESULTS / name, summary, predictions, categories)}")
    if failed := without_reply(summary):
        print(f"{failed} questions got no reply. Run the command again to repeat only those.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
