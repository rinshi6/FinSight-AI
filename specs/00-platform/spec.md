# Platform specification

**Phase:** 1 · **Status:** Approved, 31 December 2026 · **Rules:** [constitution](../constitution.md)

This spec says what FinSight AI must do and why. [ARCHITECTURE.md](../../ARCHITECTURE.md) says how. [roadmap.md](../roadmap.md) says when.

## 1. Problem

An analyst who asks "how much did operating margin change?" has to find two rows in a long filing, check that they share a period and a unit, calculate, and record where each number came from. The search is slow and the last three steps are where errors enter.

A plain LLM chatbot makes this worse in one specific way: its wrong answers look like its right ones. It may pick the wrong year's column, read `(23,158)` as positive, slip a decimal place, or invent a figure, all in the same confident sentence.

FinSight AI separates the two jobs. The model decides **which** numbers and **which** operations. Ordinary code fetches those numbers from the source, calculates, and refuses to answer when a number cannot be traced.

**Success means** a user can check any figure in seconds, and we can state measured accuracy on a public benchmark.

## 2. Users and use cases

| User | Use case | What they need most |
| --- | --- | --- |
| Equity analyst | "What was the growth in net sales from 2013 to 2015?" | The formula and both source cells |
| Credit analyst | Debt-to-equity across periods | Refusal when periods or units do not match |
| Auditor or reviewer | Re-check a number in a draft report | A citation that opens at the right row |
| Business professional | Plain-language summary of a filing | Reported facts kept apart from interpretation |
| AI engineer (you) | Compare retrieval and agent designs | Reproducible runs with cost and latency |

## 3. Functional requirements

"MVP" marks requirements in the six-week scope.

| ID | Requirement | Phase | MVP |
| --- | --- | --- | --- |
| FR-01 | Download FinQA at a pinned commit and verify checksums | 3 | yes |
| FR-02 | Expose inference records that contain only allowlisted fields | 3 | yes |
| FR-03 | Parse table cells and text into values with sign, unit, currency and percent flag | 3 | yes |
| FR-04 | Execute typed calculation programs with the ten FinQA operations and step references | 5 | yes |
| FR-05 | Provide named financial formulas (growth, CAGR, margins, ratios) built on FR-04 | 5 | yes |
| FR-06 | Answer a question about one page, with evidence, formula and status | 6 | yes |
| FR-07 | Retrieve evidence by keyword, by meaning, and by a fusion of both | 7–8 | yes |
| FR-08 | Verify operands against their source, recalculate, and abstain or retry once | 10 | yes |
| FR-09 | Run evaluations that produce official and custom metrics by question category | 6, 13 | yes |
| FR-10 | Track tokens, cost and latency for every model call | 6 | yes |
| FR-11 | Serve questions, search, calculation and results over a documented REST API | 4, 6 | yes |
| FR-12 | Orchestrate steps as a stateful graph with budgets and timeouts | 9 | yes |
| FR-13 | Ingest PDFs with page numbers and tables | 11 | no |
| FR-14 | Upload, organise, delete and reprocess documents | 11 | no |
| FR-15 | Import structured company financials from SEC sources | 11 | no |
| FR-16 | Compare companies and years after checking compatibility | 11–12 | no |
| FR-17 | Detect trends and anomalies with statistics, then explain them from evidence | 12 | no |
| FR-18 | Generate cited reports and export PDF, Excel and JSON | 12 | no |
| FR-19 | Hold a conversation that keeps document references | 9, 12 | no |
| FR-20 | Web dashboard with split-screen source view | 12 | no |
| FR-21 | Users, organisations, roles and data isolation | 12 | no |
| FR-22 | Collect human feedback on answers | 12 | no |

### Why comparison, trends and reports come after the MVP

FinQA gives one page per document: some text and one table. It has no complete income statement, balance sheet or cash flow statement for any company. Multi-company comparison, trend detection and full reports built on it would be missing most of their inputs. Those features depend on SEC data (FR-15), so they follow it.

## 4. Non-functional requirements

Targets are goals to measure against, not results.

| ID | Requirement | How it is checked |
| --- | --- | --- |
| NFR-01 | No label field is reachable from the inference path | Automated test plus database permissions |
| NFR-02 | 100% of figures in an answer have a citation or a calculation | Schema validation on every response |
| NFR-03 | The calculator reproduces every gold result under official semantics | All 8,281 labelled programs |
| NFR-04 | The same config and cached responses give identical metrics | Run twice and compare |
| NFR-05 | P95 latency of 15 s or less for a single-page question | Evaluation report |
| NFR-06 | Hard cost cap per question, default $0.005 | Budget guard test |
| NFR-07 | Runs locally with one command after setup | Fresh-clone check on Windows and WSL2 |
| NFR-08 | No secrets in the repository or logs | Secret scan in CI and a redaction test |
| NFR-09 | At least 90% line coverage on calculation and verification code | Pytest coverage |
| NFR-10 | Model, prompt and retrieval settings change without code edits | Config review |

## 5. MVP

**In:** ask a question about a FinQA page through the API and get a verified, cited answer or an abstention. Six comparable experiments, a results report, and local Docker setup.

**Out:** web dashboard, PDF upload, accounts, SEC data, Databricks, cloud deployment.

The MVP has no web UI on purpose. FastAPI's generated docs page is enough to demonstrate it, and the measured experiments are the part an interviewer will probe.

## 6. Advanced scope

In dependency order: PDF ingestion → SEC data → comparison and trends → dashboard and reports → conversation (with ConvFinQA) → observability → deployment. Databricks is optional and mirrors the local Parquet pipeline.

## 7. Risks

| Risk | Consequence | Response |
| --- | --- | --- |
| Label leakage through undocumented fields | Impressive but false results | Field allowlist, separate `eval` database schema, automated test |
| Percent scale confusion | Right arithmetic, wrong answer by 100× | Fractions internally; scale errors are their own failure category |
| Annotation noise (6.2% of written percent answers disagree with the gold program) | A ceiling below 100% | Score against `exe_ans`; report the disagreement and do not "fix" labels |
| Models may have seen FinQA, public since 2021 | Absolute scores look too good | Emphasise differences between experiments; state the caveat in every report |
| RAG brings no gain on short pages (mean 875 tokens) | Weak story for the RAG work | Report it honestly; use the corpus-wide track, where retrieval is necessary |
| Agent steps add cost without accuracy | Slow, expensive system | Each added step must beat the simpler experiment on dev |
| Prompt injection from uploaded documents | Wrong or unsafe actions | Read-only tools, typed outputs, delimited document text |
| Model or price changes | Broken comparisons | Model ID and prices stored with each run |

## 8. Owner decisions

Answered on 31 December 2026.

1. **API budget:** keep testing cost as low as possible. The [lean plan](../../docs/api-cost.md) costs about $4, with a hard limit of $10.
2. **Pace:** 12–15 hours a week, six weeks.
3. **Licence:** MIT.
