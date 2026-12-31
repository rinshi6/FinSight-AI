# Plan: Phase 6

**Status:** Approved in advance by the owner on 31 December 2026, not yet reviewed · **Spec:** [spec.md](spec.md)

## Concepts first

**Token.** The unit a model reads and is paid by, about four characters of English. Reasoning tokens are the model's private notes. They are never shown, but they are billed as output.

**Structured output.** The API can force a reply to follow a JSON schema. This removes broken JSON. It does not make the content true.

**Gateway.** One module between our code and a paid service. Price, budget, retries, cache and records live there once, so no caller can forget them.

**Baseline.** The simplest thing that could work, measured first. Without it, nobody can say whether a clever design helps.

**Confidence interval.** With 100 questions, luck moves the score by several points. The interval says how far.

## Approach

```mermaid
flowchart LR
    chat["POST /chat"] --> plan["Plan: model writes a program"]
    exp["Experiment 1"] --> direct["Direct: model answers itself"]
    plan & direct --> gate
    subgraph gate["Gateway"]
        cache{"In the cache?"} -- no --> budget{"Within budget?"}
        budget -- yes --> call["Call with retries"]
    end
    call --> openai["OpenAI"]
    gate --> record["Record: tokens, price, latency"]
    plan --> engine["Calculation engine"]
    engine --> answer["Answer with citations"]
    direct --> score["Answer match"]
```

**Budget.** The highest possible price is known before a call: at most one input token per byte of the request, plus the full output limit. A timeout is booked at this price.

**Cache.** The key is a hash of the whole request. Any change to the model, prompt, schema or evidence gives a new key. Every reply is stored, also a refused or cut-off one, so that a repeated run gives the same metrics. Errors are not. The service tier is not part of the key, because it changes the price and not the answer. The files lie in `data/cache/`, which Git ignores.

**Prompts.** Each version is a file such as `plan_program.v1.md`. A test compares the files with stored checksums, so a prompt cannot change without a new version.

**Evidence in the prompt.** Every sentence and row starts with its short ID, and every cell carries its column number, so the model can cite `table_1_c2`. The code adds the document again.

**Records.** `query` and `llm_call` are written by the API, which may insert into them and not read or change them. `run` and `eval.result` belong to the experiments, which use the owner's login.

**Runs.** Eight questions run at the same time. A run that is interrupted continues from the cache.

## Files

| Path | Purpose |
| --- | --- |
| `backend/app/llm/prices.py` | Prices, with source and date |
| `backend/app/llm/gateway.py` | Cache, budget, retries, records |
| `backend/app/llm/prompts.py`, `backend/app/prompts/` | Versioned prompts |
| `backend/app/workflow/evidence_text.py` | A page as text for the model |
| `backend/app/workflow/answer.py` | Question, program, calculation, answer |
| `backend/app/workflow/tables.py`, `store.py` | `run`, `query`, `llm_call` |
| `backend/app/api/chat.py` | The endpoint |
| `backend/app/evaluation/baseline.py` | Experiment 1's prompt call |
| `backend/app/evaluation/metrics.py` | Answer match, categories, confidence interval |
| `backend/app/evaluation/official.py` | Wrapper around the official script |
| `backend/app/evaluation/experiment.py`, `scripts/evaluate.py` | Runs and summaries |
| `backend/migrations/versions/0002_runs_and_calls.py` | Four tables and two insert rights |
| `evaluation/results/` | Committed summaries and predictions |

## Interfaces

```python
class Gateway:
    def ask[T: BaseModel](
        self, prompt: Prompt, user_text: str, reply: type[T], budget: Budget
    ) -> Reply[T]: ...


@dataclass(frozen=True)
class CallRecord:
    model, prompt_version, outcome, attempts, from_cache
    input_tokens, cached_tokens, output_tokens, reasoning_tokens
    cost_usd, latency_ms, response


def answer_question(gateway, question, document, budget) -> Answer: ...
```

```powershell
uv run python scripts/evaluate.py --questions 10 --tier default
uv run python scripts/evaluate.py --questions 883 --tier flex
```

| Table | Columns |
| --- | --- |
| `run` | id, config, git_commit, dataset_checksum, started_at |
| `query` | id, run_id, question, document_id, status, answer, latency_ms, cost_usd, created_at |
| `llm_call` | id, query_id, model, prompt_version, outcome, attempts, from_cache, four token counts, cost_usd, latency_ms, response, created_at |
| `eval.result` | query_id, question_key, prediction, category |

The tables `answer`, `calculation_step` and `citation` from the architecture wait for Phase 10, which needs to search in them. Until then `query.answer` holds them as JSON.

## Alternatives rejected

| Option | Why not |
| --- | --- |
| The Batch API | Same price as Flex, up to 24 hours of waiting, and a second code path for upload, polling and results |
| The SDK's own retries | It does not tell us about attempts that may have been billed, so the budget would be wrong |
| A token counter such as tiktoken | The byte count is always at or above the token count, needs no package, and still fits the budget |
| Accepting answers "close enough" by a second model | Costs money and adds its own errors. Numbers can be compared by code |
| Runs only as files | The architecture's reports need them in the database, and the API's calls have no other place |

## Dependencies

| Package and version | Why | Licence | Checked against |
| --- | --- | --- | --- |
| openai 3.77.0 | The official client. Without it we would write authentication, types and error handling ourselves | Apache-2.0 | PyPI and a test installation on Python 3.12 |
| sympy 1.14.0, numpy 2.6.0, tqdm 4.70.2; development only | The official script imports them and must run unchanged | BSD, BSD-3-Clause and others, MPL-2.0 and MIT | The same |

SymPy evaluates text. The official script only gives it symbols that it made up itself (`a0 + a1`), never text from a model. The application cannot import it, because AC-4 of Phase 5 also forbids `sympify`, and these packages are not installed with the application.

## Test strategy

| Criterion | Proof |
| --- | --- |
| AC-2 | `test_stored_results.py`: 883 different dev keys, and the totals recalculated from the predictions |
| AC-3 | `test_official.py`: the script as its own process, and the wrapper |
| AC-4, AC-6, AC-7, AC-9 | `test_gateway.py` with the real SDK against a server on this machine that plays OpenAI: success, refusal, cut-off reply, rate limit, no credit, server error, timeout |
| AC-5 | A fixture for all tests fails the test when anything looks up an outside address, even if the code swallows the error |
| AC-8 | `test_chat_api.py` with planned replies; real calls in the verification |
| AC-10 | `test_evidence_text.py` |
| AC-11 | The latency in the stored 100-question run |

## API cost

Prices per million tokens at the Flex tier: $0.05 input, $0.25 output. Assumed per question: 1,570 input and 500 output tokens.

| Step | Tier | Estimate |
| --- | --- | --- |
| 10 questions | standard | $0.004 |
| 100 questions | standard, to measure latency | $0.04 |
| 883 questions | Flex | $0.18 |
| About 20 real questions to `/chat` | standard | $0.01 |

The last run is estimated again from the measured tokens of the 100. If that gives more than $0.25, the owner decides.

## Constitution check

- **Rule 1:** `/chat` returns only values from the engine. The baseline calculates in the model, and its results never leave the evaluation.
- **Rule 2:** the experiment hands the question and page to the model, and loads labels only for scoring.
- **Rule 7:** a run on all questions needs a clean git state, so the commit describes the code that ran.
- **Rule 9:** the command has no option for test.
- **Rule 10:** answer match is labelled as custom everywhere. Experiment 1 gets no official score.
- **Rules 16 and 17:** see AC-9, and statement 12 of the spec.
