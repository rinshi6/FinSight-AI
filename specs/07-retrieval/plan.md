# Plan: Phase 7

**Status:** Approved in advance by the owner on 31 December 2026, not yet reviewed · **Spec:** [spec.md](spec.md)

## Concepts first

**Embedding.** A model turns a text into a list of numbers, here 1,536. Texts with a similar meaning get similar lists, even without a common word.

**Cosine distance.** How far two such lists point in different directions. 0 means the same direction.

**BM25.** The classic score for keyword search. A shared word counts more if it is rare in the corpus, and less if the text is long.

**Exact and approximate search.** Exact search compares the question with every text. An approximate index such as HNSW skips most of them, which is faster and sometimes misses the best one.

**Recall@K.** The share of the needed evidence that is among the first K results.

## Approach

```mermaid
flowchart LR
    load["database.py load"] --> text["Search text and its hash, for each unit"]
    text --> embed["embed.py: only texts without an embedding"]
    embed --> gate["Gateway: price, budget, retries"]
    gate --> store[("embedding: hash, model, vector")]
    question["Question"] --> kw["Keyword: BM25 in memory"]
    question --> sem["Semantic: distance in PostgreSQL"]
    store --> sem
    text --> kw
    kw & sem --> ranked["Ranked units"]
```

**Search text.** A row becomes `in millions | revenue | 2023: $ 650 | 2022: $ 500`: the title cell of the table, the row label, and each value after its column header. A scale that stands elsewhere on the page is added at the end. The text and its SHA-256 hash are columns of `evidence_unit`, filled by `load`.

**Embeddings.** The table's key is the hash and the model, so it does not refer to evidence units, and a reload leaves it alone. The vectors are stored as `halfvec`, with 16 bits per number instead of 32, which halves the space.

**Completeness.** The query joins the embeddings loosely and sorts missing ones first. If the first result has no distance, the index is incomplete, and the answer is `index_not_ready`. One query does both, so there is no gap between checking and searching.

**Keyword index.** The API builds it in memory on the first keyword search, in about 3 seconds. Each search first asks PostgreSQL for a fingerprint of the documents. If that changed, the index is built again, so a reload never leaves an old index behind. How rare a word is always comes from the whole corpus, also for a search within one page.

**Words.** Lower-case letters and whole numbers, without the usual stop words. No stemming at first. Train may show whether it helps.

**Recording calls.** `llm_call.query_id` becomes optional, because a search or an index build belongs to no question. Vectors are not stored in the record.

## Measured before the plan

In a throwaway container with 67,000 random vectors: exact search takes 53 to 77 ms after the first query, and the table needs 263 MB. An approximate index would save milliseconds and could hide errors.

## Files

| Path | Purpose |
| --- | --- |
| `backend/app/retrieval/search_text.py` | A unit as text for searching |
| `backend/app/retrieval/keyword.py` | BM25 index with scope filter |
| `backend/app/retrieval/semantic.py` | Distance query |
| `backend/app/retrieval/index.py` | Finds and embeds what is missing |
| `backend/app/retrieval/tables.py` | `embedding` |
| `backend/app/retrieval/search.py` | One entry point for both methods |
| `backend/app/llm/gateway.py` | `embed`, with the same budget and retries as `ask` |
| `backend/app/api/search.py` | The endpoint |
| `backend/app/evaluation/retrieval.py` | Recall, MRR and the paired interval |
| `scripts/embed.py`, `scripts/evaluate_retrieval.py` | The two commands |
| `backend/migrations/versions/0003_search.py` | The vector extension, one table, two columns, one right |

## Interfaces

```python
def search_text(unit: EvidenceUnit) -> str: ...


@dataclass(frozen=True)
class Scope:
    document_id: str | None = None
    ticker: str | None = None
    fiscal_year: int | None = None


@dataclass(frozen=True)
class Hit:
    unit_id: str
    document_id: str
    kind: str
    text: str  # the original, not the search text
    score: float


class Searcher:
    def search(self, question: str, method: str, scope: Scope, limit: int) -> SearchResult: ...
```

## Alternatives rejected

| Option | Why not |
| --- | --- |
| HNSW index | Exact search over the whole corpus takes under 0.1 seconds |
| PostgreSQL's full-text search | Its ranking is not BM25 (decision 8) |
| The keyword index as a file | A second copy that can be out of date. Building takes 3 seconds |
| Whole pages or groups of sentences | Gold evidence is labelled by sentence and row, and pages are short |
| An embedding column in `evidence_unit` | Every reload would delete paid embeddings |

## Dependencies

| Package and version | Why | Licence |
| --- | --- | --- |
| bm25s 0.3.18 | BM25 that is tested by others and fast on 81,000 texts. Without it, we would write the scoring ourselves | MIT |
| pgvector 0.5.1 | Teaches SQLAlchemy and Alembic the vector types. Without it, vectors would travel as hand-built text, and the comparison of code and database would not know the column | MIT |
| numpy 2.6.0 | Needed by bm25s. So far only a development dependency | BSD-3-Clause |

## Test strategy

| Criterion | Proof |
| --- | --- |
| AC-1 | `test_search_text.py`, and `test_search_text_on_real_files.py` for all rows |
| AC-2 | `test_index.py`: calls counted on the first, second and interrupted build, and after a reload |
| AC-3 | `test_retrieval_metrics.py` with results worked out by hand, and `test_stored_retrieval.py` |
| AC-4, AC-5 | `test_search_api.py` with planned embeddings: order, ties, filters, errors |
| AC-6 | `test_search_text.py` with planted labels, and `test_label_ban.py` |
| AC-7 | `test_gateway.py` against the local stand-in for OpenAI |
| AC-8 | `test_permissions.py` |
| AC-9 | `scripts/evaluate_retrieval.py` |

## API cost

| Step | Tokens | Price |
| --- | --- | --- |
| The index, once | 2.3 to 3.4 million | $0.05 to $0.07 |
| 883 dev questions, once | about 20,000 | under $0.001 |

## Constitution check

Nothing here changes the check in the spec. For rule 9, the word splitting is chosen on train, and dev is measured afterwards.
