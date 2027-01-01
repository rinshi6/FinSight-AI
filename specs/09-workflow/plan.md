# Plan: Phase 9

**Status:** Approved in advance by the owner on 31 December 2026, not yet reviewed

## Concepts

- **State graph.** Each step is a function that reads a shared state and returns its changes. Edges decide what comes next. This makes loops and stops visible in one place instead of hiding them in nested `if` statements.
- **When is a graph worth it?** For one call and one calculation it is not. It pays off with loops, and Phase 10 adds another check that can send the plan back.

## Design

```mermaid
flowchart LR
    start --> find["find evidence"] --> plan --> run["calculate"]
    plan -- "nothing usable, or evidence missing" --> finish
    run -- ok --> finish
    run -- "refused, first time, within time" --> plan
    run -- refused --> finish
```

- `workflow/graph.py`: the graph. It reuses the functions of `answer.py`, so the first call is the same as in the plain pipeline. Its replies come from the cache, and the comparison costs only the second calls.
- `workflow/answer.py`: stays as the plain pipeline for the comparison.
- `prompts/replan_program.v1.md` and `plan_from_pages.v1.md`: the first adds the refused plan and its reason. The second explains IDs such as `p2.table_1_c2`.
- `api/chat.py`: uses the graph, with an optional document.
- `scripts/evaluate.py`: `--system baseline`, `plain`, `graph` or `search`.

The time limit counts from the start of the question. A call that already runs is not stopped by it, because the gateway has its own limit of 60 seconds.

## Dependency

| Package | Version | Licence | Why |
| --- | --- | --- | --- |
| langgraph | 1.3.6 | MIT | Chosen in `docs/decisions.md`. Its price is about ten more packages, `langchain-core` among them. The graph is one file, so it can be replaced |

LangGraph can send traces to LangSmith, a paid service. That is off unless `LANGSMITH_TRACING` is set, and a test makes sure we never turn it on.

## Cost

About $0.10 for the first calls at the Flex price, a few cents for second plans, and up to $0.21 for the search run. Each run is priced first and stays below $0.25.
