# Phase 8: Hybrid retrieval and reranking

**Status:** Done, 1 January 2027 (approved in advance by the owner, not yet reviewed) · **Requirements:** FR-07 (fusion), FR-10, NFR-01, NFR-04, NFR-10 · **Constitution:** 1, 2, 6 to 10, 14, 15

## Why

Keyword and semantic search miss different evidence: on 61 dev questions each, only one of them finds everything in five results. This phase combines them, tests whether a second look by a small local model helps, and picks the default by measurement.

It also repairs a fault found while preparing it: with four semantic searches across all pages at once, 14 of 16 failed, because the query moved every vector through PostgreSQL's shared memory.

## What the user gets

`POST /search` has two more methods, and `method` becomes optional.

- **hybrid:** both rankings, combined by position (Reciprocal Rank Fusion).
- **reranked:** a local model reads the question next to each of the best 30 candidates. Its ranking counts as a third vote. No extra paid call.

## Acceptance criteria

| ID | Criterion | Proof |
| --- | --- | --- |
| AC-1 | Eight semantic searches across all pages at once all succeed | Test on the real index |
| AC-2 | Hybrid follows the published formula, breaks ties the same way every time, respects every filter and makes one embedding call | Tests |
| AC-3 | The reranker runs locally from a file with a fixed revision and checksum. If it is missing or damaged, the API says so and does not fall back silently | Tests |
| AC-4 | All four methods are compared on the 883 dev questions within the page, with 95% intervals for hybrid and reranked against both single methods | Stored run |
| AC-5 | Results across all pages are reported separately: how often the question's own page is among the first 1, 3, 5 and 10 | Stored run |
| AC-6 | The default is chosen by the rule below and recorded as a decision | Decision 20, test of the default |
| AC-7 | Median and P95 time of each method are stored | Stored run |
| AC-8 | Labels stay out of the application, and calls stay within the budget | Existing guards, tests |

## How the default is chosen

Fixed before any dev result was seen. Start with keyword, the simplest. Then look at semantic, hybrid and reranked in this order. A method replaces the current choice if it is **clearly better** (its 95% interval is above zero) on Recall@5 within the page or on the own page among the first 5 across all pages, and not clearly worse on the other.

## Limits

- Across all pages, FinQA names one right page per question, and many questions do not name their company. Another page can hold the same fact, so this number is a lower bound, and it is about pages, not evidence.
- `/chat` still needs a document ID. Phase 9 connects search to answering.

## Not in this phase

Multi-query and agentic search (Phase 9), new embedding models, tuning on test.
