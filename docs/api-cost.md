# OpenAI API cost estimate

The prices are official, and Experiment 1 is measured. The other experiments are still estimates.

## Prices

US dollars per million tokens, standard tier, requests up to 272,000 input tokens. Read from the [official pricing page](https://developers.openai.com/api/docs/pricing) on 31 December 2026.

| Model | Input | Cached input | Output | Batch input | Batch output |
| --- | --- | --- | --- | --- | --- |
| `gpt-6-luna` | 0.10 | 0.01 | 0.50 | 0.05 | 0.25 |
| `gpt-6.1-terra` | 1.00 | 0.05 | 5.00 | 0.50 | 2.50 |
| `gpt-6.2-sol` | 2.00 | 0.10 | 10.00 | 1.00 | 5.00 |
| `gpt-6.3-astra` | 8.00 | 0.40 | 40.00 | 4.00 | 20.00 |
| `text-embedding-3-small` | 0.02 | | | | |

The Batch API halves the price and returns results within 24 hours. Flex processing costs the same and answers directly, so experiments use it ([decision 18](decisions.md)).

Writing to the prompt cache costs 1.25 times the input price, and caching is on by default from 1,024 tokens. Our fixed instructions are shorter than that, so it would never pay off. We switch it off.

## Measured in Phase 6

Experiment 1 on all 883 dev questions, with `gpt-6-luna` at low effort ([stored run](../evaluation/results/baseline_answer.v1-gpt-6-luna-low-883.json)):

| | Estimated | Measured |
| --- | --- | --- |
| Input tokens per question | 1,570 | 1,470 |
| Output tokens per question, reasoning included | 500 | 111 |
| Price per 1,000 questions, standard tier | $0.41 | $0.20 |

The model needs far fewer output tokens than assumed, so the plan below is probably too high by about half. It stays as it is until the other experiments are measured. Phases 5 and 6 cost $0.106 together. In Phase 7, the index cost $0.048 for 2.41 million tokens, and embedding the 883 dev questions $0.0004.

## Measured in Phase 9

With `gpt-6-luna` at low effort and the Flex price:

| | Input tokens per question | Output tokens per question | 883 questions |
| --- | --- | --- | --- |
| [Plain](../evaluation/results/plain.v2-gpt-6-luna-low-883.json) | 2,120 | 159 | $0.13 |
| [Graph](../evaluation/results/graph.v2-gpt-6-luna-low-883.json) | 2,249 | 177 | $0.14 |
| [Search](../evaluation/results/search.v3-gpt-6-luna-low-883.json), measured after Phase 10 | 4,960 | 165 | $0.26 |

These prices leave out our cache. With it, Phase 9 really cost $0.17, Phase 10 $0.02, and the full search run $0.23. The project had cost $0.57 by then.

## Measured in Phase 13

Three pages are read for each question, at the Flex price and without our cache:

| | Input tokens per question | Output tokens per question | 883 questions |
| --- | --- | --- | --- |
| [Semantic, model calculates](../evaluation/results/model-semantic.v4-gpt-6-luna-low-883.json) | 3,958 | 131 | $0.20 |
| [Hybrid, model calculates](../evaluation/results/model-hybrid.v4-gpt-6-luna-low-883.json) | 3,960 | 131 | $0.20 |
| [Hybrid, our engine](../evaluation/results/plain-hybrid.v4-gpt-6-luna-low-883.json) | 4,626 | 150 | $0.24 |
| [The same with a second plan](../evaluation/results/graph-hybrid.v4-gpt-6-luna-low-883.json) | 4,962 | 170 | $0.26 |

With our cache, the experiments on dev really cost $0.52, and the project had cost $1.09 by then.

The final run on all 1,147 test questions cost $0.33 for the [chosen system](../evaluation/results/test/search.v4-gpt-6-luna-low-1147.json) and $0.12 for the [baseline](../evaluation/results/test/baseline_answer.v1-gpt-6-luna-low-1147.json). The project has cost $1.54 so far.

## Assumptions

- A full page is 870 tokens, which is measured on dev and test.
- Instructions and schema take 700 tokens, and retrieved evidence takes 400.
- Output is 500 to 600 tokens including reasoning tokens, which are billed as output. Experiment 1 used 111. Higher reasoning effort could multiply it.
- Verification triggers a second call for 30% of questions.
- No cache discount is counted.

| Experiment | Input tokens | Output tokens | Luna, per 1,000 questions | Sol, per 1,000 questions |
| --- | --- | --- | --- | --- |
| 1. Full page | 1,570 | 500 | $0.41 | $8.14 |
| 2. Semantic RAG | 1,100 | 500 | $0.36 | $7.20 |
| 3. Hybrid RAG | 1,100 | 500 | $0.36 | $7.20 |
| 4. Hybrid with calculator | 1,300 | 600 | $0.43 | $8.60 |
| 5. Agentic with verification | 1,690 | 780 | $0.56 | $11.18 |
| 6. Agentic with local reranking | 1,690 | 780 | $0.56 | $11.18 |

Formula: `(input × input price + output × output price) / 1,000,000`, multiplied by the number of questions.

## MVP budget: lean plan

The owner asked for the lowest reasonable testing cost, so everything runs on Luna.

| Item | Cost |
| --- | --- |
| Automated tests, local and CI | $0.00 |
| Embed all 2.44 million page tokens once | $0.05 |
| 20 tuning runs on 100 dev questions, at $0.04 each | $0.86 |
| Experiments 1 to 4 on all dev questions, Batch API | $0.69 |
| Experiments 5 and 6 on all dev questions | $0.99 |
| Experiments 1 and 4 on test, Batch API | $0.48 |
| Experiment 6 on test | $0.64 |
| Sol on the 100-question sample, Batch API | $0.43 |
| **Total** | **about $4.14** |

**Hard limit: $10**, set in the OpenAI dashboard and in the application. The margin covers a wrong output-token assumption.

Nothing was spent before Phase 6. Phases 2 to 5 need no API key.

### What the savings cost

- **100 questions show only large differences.** At around 70% accuracy the margin is about ±9 points. Full dev runs, at about ±3 points, make the decisions.
- **Luna may be less accurate than Sol.** The small Sol comparison shows whether the gap looks large enough to justify spending more. That would be a new decision for the owner.
- **Batch results can take up to 24 hours.**

## How cost is kept down

1. Automated tests use recorded responses and cannot reach the API.
2. Runs grow in steps: 10 questions, then 100, then 883. A broken prompt fails at under one cent.
3. Identical requests are answered from a local cache.
4. Embeddings are cached by content hash, so unchanged text is never embedded twice.
5. Reasoning effort starts low, and every call has an output limit.
6. Fixed instructions come first in each prompt, so the provider can cache that prefix.
7. The budget guard stops a question at $0.01 and a run at its approved limit.
8. Every run prints its estimate first and needs approval above $0.25.
