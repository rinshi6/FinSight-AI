# Phase 9: LangGraph workflow

**Status:** Done on 1 January 2027. Approved in advance by the owner, not yet reviewed · **Requirements:** FR-08 to FR-11 where they concern `/chat`, NFR-04 to NFR-06 · **Constitution:** 1 to 3, 6 to 10, 14, 15

## Why

Today one mistake in the model's plan ends the question, even if the error message says exactly what is wrong. And `/chat` only works for someone who already knows the page. This phase puts the steps into a graph that can plan a second time and can search for the page first.

## What the user gets

- If the engine refuses a plan, the model sees the reason once and may correct it.
- `document_ids` becomes optional in `/chat`. Without it, the system searches with the default method from Phase 8, reads the best three pages, and names the page of each cited number. `ticker` and `fiscal_year` can limit the search.

## Acceptance criteria

| ID | Criterion | Proof |
| --- | --- | --- |
| AC-1 | A question that is answered at the first try makes one planning call, and no question makes more than two | Tests, and the count in the stored run |
| AC-2 | A refused plan is planned again with the reason. A second refusal ends in an abstention | Tests |
| AC-3 | No second plan starts after 30 seconds, or when the budget does not allow it. The user then gets the first result and not an error | Tests |
| AC-4 | The retries and time limit of a single model call have tests | Existing gateway tests, run again |
| AC-5 | Without a document ID, the three best pages are read, every citation names its page, and the filters work | Tests |
| AC-6 | One calculation never mixes two companies | Test |
| AC-7 | On 883 dev questions with the page given, the graph and the plain pipeline are compared with a paired 95% interval. The graph is as good or better, or the report explains why not | Stored runs |
| AC-8 | The whole way, with search, is measured on dev and reported separately | Stored run |
| AC-9 | Every call of a question is recorded with its price, also when the second one fails | Test |

## Limits

- A second plan can turn an honest abstention into a wrong answer. The comparison counts both directions.
- Many FinQA questions do not name their company. Without a page or a filter they can have several right answers, so AC-8 is a lower bound.
- Nothing is checked beyond Phase 6 yet: an answer still says that it is not verified.

## Not in this phase

Conversations (Phase 12), checking whether the right numbers were chosen (Phase 10), comparing companies (Phase 12).

## Added during the work

The first full run showed refusals that were our own fault, so the spec got two more criteria.

| ID | Criterion | Proof |
| --- | --- | --- |
| AC-10 | A division within one column takes a missing scale from the other cell and says so. Sums, other columns and other pages stay strict | Tests, and no different result on 7,134 FinQA programs |
| AC-11 | Harmless words around a cited number are ignored, and words that change it are refused | Tests |
