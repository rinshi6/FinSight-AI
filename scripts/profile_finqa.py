"""Profile a local FinQA checkout. Every number in docs/dataset-analysis.md comes from here.

Usage:
    git clone --depth 1 https://github.com/czyssrs/FinQA.git <dir>
    python -I scripts/profile_finqa.py <dir>
    uv run --no-project --with tiktoken python -I scripts/profile_finqa.py <dir> --tokens

This is analysis code: it reads labels on purpose. Nothing here may be imported by
the inference path (see specs/constitution.md, rule 2).
"""

import argparse
import json
import re
from collections import Counter, defaultdict
from pathlib import Path

LABELLED = ("train", "dev", "test")
SPLITS = (*LABELLED, "private_test")
STEP = re.compile(r"(\w+)\(([^()]*)\)")
NUMBER = re.compile(r"-?[\d.]+%?")


def pct(part: int, whole: int) -> str:
    return f"{part} ({100 * part / whole:.1f}%)"


def parse(program: str) -> list[tuple[str, str, str]]:
    """'subtract(5, 3), divide(#0, 3)' -> [('subtract','5','3'), ('divide','#0','3')]"""
    steps = []
    for op, args in STEP.findall(program):
        first, second = args.rsplit(", ", 1)
        steps.append((op, first, second))
    return steps


def source(gold: dict) -> str:
    kinds = {key.split("_")[0] for key in gold}
    return "table+text" if len(kinds) == 2 else kinds.pop()


def page_text(x: dict) -> str:
    rows = [" | ".join(row) for row in x["table"]]
    return "\n".join([*x["pre_text"], *rows, *x["post_text"]])


def percent_scale(answer: str, exe) -> str | None:
    """How does a written '14.4%' relate to the executed gold value?"""
    if "%" not in answer or isinstance(exe, str):
        return None
    try:
        value = float(re.sub(r"[%,$\s]", "", answer))
    except ValueError:
        return None
    if abs(value / 100 - exe) <= 0.006:
        return "fraction (14.4% -> 0.144)"
    if abs(value - exe) <= 0.6:
        return "times 100 (14.4% -> 14.4)"
    return "neither (annotation disagrees with program)"


def main() -> None:
    cli = argparse.ArgumentParser()
    cli.add_argument("repo", type=Path)
    cli.add_argument("--tokens", action="store_true", help="count tokens (needs tiktoken)")
    args = cli.parse_args()

    data = {
        s: json.loads((args.repo / "dataset" / f"{s}.json").read_text(encoding="utf-8"))
        for s in SPLITS
    }
    pages = {s: {x["filename"]: x for x in data[s]} for s in SPLITS}

    print("## Splits")
    for s in SPLITS:
        tickers = {f.split("/")[0] for f in pages[s]}
        print(f"{s}: questions={len(data[s])} pages={len(pages[s])} tickers={len(tickers)}")
        print("  qa fields:", sorted({k for x in data[s] for k in x["qa"]}))
        print("  other fields:", sorted({k for x in data[s] for k in x} - {"qa"}))
    everything = [f for s in SPLITS for f in pages[s]]
    print("tickers overall:", len({f.split("/")[0] for f in everything}))
    print(
        "years:",
        min(f.split("/")[1] for f in everything),
        "-",
        max(f.split("/")[1] for f in everything),
    )
    for i, a in enumerate(SPLITS):
        for b in SPLITS[i + 1 :]:
            print(f"pages shared {a}/{b}: {len(pages[a].keys() & pages[b].keys())}")

    print("\n## Labelled questions")
    ops, steps, sources, scales, constants, answers, literals = (Counter() for _ in range(7))
    total = gold_rows = duplicate_label_ops = table_ops = 0
    for s in LABELLED:
        leaked = 0
        for x in data[s]:
            qa, total = x["qa"], total + 1
            program = parse(qa["program"])
            ops.update(op for op, _, _ in program)
            steps[len(program)] += 1
            sources[source(qa["gold_inds"])] += 1
            answers["yes/no" if isinstance(qa["exe_ans"], str) else "number"] += 1
            if scale := percent_scale(qa["answer"], qa["exe_ans"]):
                scales[scale] += 1
            present = set(NUMBER.findall(page_text(x).replace(",", "")))
            labels = [row[0] for row in x["table"]]
            for op, first, second in program:
                if op.startswith("table_"):
                    table_ops += 1
                    duplicate_label_ops += labels.count(first) > 1
                    continue
                for arg in (first, second):
                    if arg.startswith("const_"):
                        constants[arg] += 1
                    elif not arg.startswith("#"):
                        plain = arg.replace(",", "")
                        forms = {plain, plain.lstrip("-"), plain.rstrip("%")}
                        literals["on page" if forms & present else "not on page"] += 1
            leaked += qa["gold_inds"].keys() <= {k for k, _ in qa["model_input"]}
            gold_rows += len(qa["gold_inds"])
        print(
            f"{s}: qa.model_input already contains ALL gold evidence for "
            f"{pct(leaked, len(data[s]))}"
        )
    n_ops = sum(ops.values())
    print("operations:", {k: pct(v, n_ops) for k, v in ops.most_common()}, "total", n_ops)
    print("steps:", {k: pct(v, total) for k, v in sorted(steps.items())})
    print("evidence source:", {k: pct(v, total) for k, v in sources.most_common()})
    print("evidence items per question:", round(gold_rows / total, 2))
    print("answer type:", dict(answers))
    print("percent answers:", {k: pct(v, sum(scales.values())) for k, v in scales.most_common()})
    print("literal operands:", {k: pct(v, sum(literals.values())) for k, v in literals.items()})
    print("constants:", constants.most_common())
    print(f"table_* operations on a duplicated row label: {duplicate_label_ops} of {table_ops}")

    print("\n## Page content (unique pages)")
    unique = {f: x for s in SPLITS for f, x in pages[s].items()}
    dup = sum(len({r[0] for r in x["table"]}) < len(x["table"]) for x in unique.values())
    print("unique pages:", len(unique), "| with duplicated row labels:", pct(dup, len(unique)))
    texts = [t.strip() for x in unique.values() for t in x["pre_text"] + x["post_text"]]
    print(
        "text items that are only '.' or empty:",
        pct(sum(t in (".", "") for t in texts), len(texts)),
    )
    seen = defaultdict(set)
    questions = [
        (x["qa"]["question"].strip().lower(), x["filename"]) for s in SPLITS for x in data[s]
    ]
    for question, name in questions:
        seen[question].add(name)
    print(
        "questions with identical text on another page:",
        pct(sum(len(seen[q]) > 1 for q, _ in questions), len(questions)),
    )

    if args.tokens:
        import tiktoken

        encoder = tiktoken.get_encoding("o200k_base")
        counts = sorted(len(encoder.encode(page_text(x))) for x in unique.values())
        n = len(counts)
        print(
            f"tokens per page: mean={sum(counts) / n:.0f} p50={counts[n // 2]} "
            f"p95={counts[int(n * 0.95)]} max={counts[-1]} total={sum(counts)}"
        )


if __name__ == "__main__":
    main()
