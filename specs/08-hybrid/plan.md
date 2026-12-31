# Plan: Phase 8

**Status:** Approved in advance by the owner on 31 December 2026, not yet reviewed

## Concepts

- **Reciprocal Rank Fusion.** Keyword scores and cosine similarities have different scales, so adding them makes no sense. RRF uses only positions: a unit gets 1 / (60 + rank) from each ranking. Being high in both beats being first in one.
- **Cross-encoder.** An embedding turns question and text into numbers separately. A cross-encoder reads both together, which is more precise and much slower, so it only sees the best candidates.

## Tried on train, without a stored run

500 training questions for fusion and 250 for reranking. These numbers explain choices and are not results.

| Choice | Observation |
| --- | --- |
| Constant 60, the published value | 5, 10, 20 and 60 differ by 0.1 points |
| The reranker is a third vote, not the final order | Recall@5 81.1% as a vote, 79.3% alone, hybrid 80.4% |
| `ms-marco-MiniLM-L6-v2` | 0.4 seconds per page on this processor. A larger model was too slow, and another one lacks its scoring layers in ONNX form |

## Design

- `retrieval/semantic.py`: calculate the distance first, then join. Within one document the old query stays, because it reads about 29 vectors.
- `retrieval/fusion.py`: `fuse(rankings)`, a pure function.
- `retrieval/rerank.py`: `Reranker(folder)` with `rank(question, texts)`, using `onnxruntime`. Loaded on first use.
- `retrieval/search.py`: `Searcher.search` with four methods and `DEFAULT_METHOD`.
- `scripts/download_reranker.py`: fetches two files of a fixed revision into `data/models/` and checks SHA-256.
- `scripts/evaluate_retrieval.py`: four methods, two scopes, stored in a new file. The Phase 7 run is kept.

## Dependencies

| Package | Version | Licence | Why |
| --- | --- | --- | --- |
| onnxruntime | 1.32.0 | MIT | Runs the model in 17 MB. `sentence-transformers` needs `torch`, which adds gigabytes of GPU packages on Linux |
| tokenizers | 1.0.1 | Apache-2.0 | The model's own word pieces |

The model is Apache-2.0 and 91 MB. It is downloaded, not committed.

## Risks

| Risk | Answer |
| --- | --- |
| Reranking brings nothing | The rule keeps the simpler method, and the result is reported |
| Another processor gives slightly different scores | Rankings are stored, and a repeat is compared with them |
