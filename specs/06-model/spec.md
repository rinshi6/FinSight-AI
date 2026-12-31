# Phase 6: OpenAI integration and baseline

**Status:** Done, 31 December 2026. Approved in advance by the owner, not yet reviewed · **Requirements covered:** FR-06, FR-09 (first part), FR-10, FR-11, NFR-04, NFR-05, NFR-06, NFR-08, NFR-10

## Goal

The user can ask a question about one page through the API. The model picks the numbers and the operations, the engine from Phase 5 calculates, and the answer shows its sources and its price.

The project also gets its first measured result. Experiment 1 gives the model the whole page and lets it answer directly. Every later design has to beat this simple baseline.

## Verified facts

Checked on 31 December 2026. The links are the official pages as read on that day.

| Fact | Consequence |
| --- | --- |
| [`gpt-6-luna`](https://developers.openai.com/api/docs/models/gpt-6-luna) costs $0.10 per million input tokens, $0.01 cached and $0.50 output. It supports Structured Outputs, and reasoning effort from `none` to `max` | The plan from Phase 1 still holds |
| Writing to the [prompt cache](https://developers.openai.com/api/docs/guides/prompt-caching) costs 1.25 times the input price. It is on by default from 1,024 tokens | New since our estimate. Our fixed instructions are shorter, so caching would cost more and save nothing. It is switched off |
| [Flex processing](https://developers.openai.com/api/docs/guides/flex-processing) costs the same as the Batch API, half price, and answers directly. It is slower and can be refused when busy. OpenAI is winding it down | Experiments use it now, as a setting and not as a dependency |
| A request that times out [may still have been processed](https://developers.openai.com/api/docs/guides/error-codes) | A timeout counts as spent money |
| Errors about credit or spending limits arrive as 429, like rate limits, but retrying them is useless | The error code decides, not the status |
| Structured Outputs guarantees the form, not the content, and not when the model refuses or runs out of tokens | All three cases need handling |
| The official script gives 0.7000 and 0.6876 on `example_predictions.json`. It takes 25 seconds, and gives the same with our checked `test.json` | The second, slightly different `test.json` in its folder is not needed |
| On dev, 873 answers are numbers and 10 are yes or no | Answer match needs two rules |

## Behaviour

### Model calls

1. All calls go through one gateway. No other module imports `openai`.
2. Each call uses a strict schema, an output limit and a timeout. The model, reasoning effort, limits and service tier are settings.
3. Every call is recorded with its model, prompt version, input, cached, output and reasoning tokens, price, latency and outcome. This includes failed calls.
4. Identical requests are answered from a local cache. This costs nothing and is recorded as such.
5. Rate limits, timeouts and server errors are tried again, at most twice, with growing pauses. Errors about credit, keys or invalid requests are not.
6. Before each call, the gateway works out the highest possible price. If this would exceed the question's budget ($0.005) or the run's, the call is not made.
7. A model without a known price is refused.

### Asking a question

8. `POST /api/v1/chat` takes a question and one document ID. It returns the answer, exact value, formula, steps, citations, limitations, status and cost.
9. The model never calculates here. It returns a program or one cited number, and the engine does the rest.
10. The status is `answered` or `abstained`. An abstention says why: evidence missing, calculation refused, or no usable reply from the model.
11. An answer always says that the choice of numbers has not been verified. That comes in Phase 10.
12. Text in a document is data. The prompt marks it as such, and nothing in it can change what the system is able to do.
13. Without an API key, everything else works and `/chat` answers 503 with `model_not_configured`. If the model cannot be reached, it is `model_unavailable`, and a used-up budget is `budget_exceeded`.

### Experiment 1

14. One command runs the experiment on 10, 100 or all 883 dev questions. It prints an estimate first, and refuses to start above $0.25 without an explicit approval.
15. The model sees the whole page and the question, and returns a value. No label is within its reach.
16. There is exactly one prediction for each question. Errors and abstentions count as wrong.
17. **Answer match** is our own metric. A number matches if it is within 0.5% of FinQA's result, so `23.6%` matches 0.23577. Yes and no must be equal. An answer that is right except for a factor of 100 or 1,000, or except for its sign, is wrong and is counted separately.
18. A run is stored with its settings, git commit, dataset checksum, model, prompt version, prices and all raw responses. Its summary goes into the repository.
19. Test questions cannot be run.

### Official scoring

20. The official script is downloaded with a checksum and run without changes. Our wrapper uses its functions, adds the result of each question, and must give the same totals.

## Acceptance criteria

AC-1 to AC-7 come from the roadmap.

| ID | Criterion | Proof |
| --- | --- | --- |
| AC-1 | Model IDs, prices and features are checked against the official docs on the day of implementation | The table above and the date in `llm/prices.py` |
| AC-2 | Experiment 1 has one prediction for each of the 883 dev questions | Stored run, and a test of the stored summary |
| AC-3 | The official evaluator and our wrapper agree on `example_predictions.json`: execution 0.7000, program 0.6876 | Dataset test |
| AC-4 | Every call records tokens, cost, latency, model and prompt version | Unit test per outcome, and an integration test on the database |
| AC-5 | Unit and integration tests make no API calls, and a test fails if one tries | A guard in every test, with its own test |
| AC-6 | Repeating an identical run is served from the cache at no cost, with identical metrics | Test, and a second run of the real experiment |
| AC-7 | A question that would exceed its budget is stopped before the call | Unit test |
| AC-8 | `POST /chat` answers a real question with citations and a calculated value, and abstains when the page lacks the answer | Integration tests with recorded replies, and a few real calls |
| AC-9 | The key never appears in logs, errors, the cache or the database | Unit test |
| AC-10 | The model receives only allowlisted fields | Unit test on the request of a page with planted labels |
| AC-11 | The 95th percentile of latency is at most 15 seconds at the standard tier | Measured on the 100-question sample |

## Out of scope

- Checking the choice of numbers and trying again after a refusal (Phase 10)
- Search (Phases 7 and 8), conversations and streaming (Phase 12)
- Comparing models or reasoning efforts, and any run on test

## Choices made

- **Flex instead of the Batch API.** Same price, no waiting of up to 24 hours, and no second way of calling the model. **Cost:** a later phase needs a replacement when OpenAI removes it.
- **The baseline lets the model calculate.** This would break rule 1 for users, so it exists only inside the evaluation. It is needed to measure what the calculator adds.
- **`answered`, not `verified`.** The architecture's example says `verified`, but nothing verifies yet. Using the word now would be false.
- **A single cited number is allowed as an answer.** "What was revenue in 2015?" needs no calculation, and FinQA's ten operations cannot express it.

## Open questions

None that block the work. Any run estimated above $0.25 will be put to the owner first.
