---
name: openai-api
description: Rules for calling the OpenAI API in FinSight AI, covering model choice, structured outputs, cost limits, caching, retries and injection safety. Use when writing or changing prompts, model calls, embeddings, token tracking or cost code.
---

# OpenAI API in this project

This project uses OpenAI models by the owner's choice. Do not switch provider.

## Check first

Models and prices change often. Before writing or changing a call, read the current official page; adding `.md` to a docs URL returns plain text:

- Prices: https://developers.openai.com/api/docs/pricing.md
- Models: https://developers.openai.com/api/docs/models.md
- Structured Outputs: https://developers.openai.com/api/docs/guides/structured-outputs.md

As read on 31 December 2026: `gpt-6-luna` for everything, `gpt-6.2-sol` only for one 100-question comparison, `text-embedding-3-small` for embeddings. `gpt-6.2-sol` rejects reasoning effort `none`. If the docs now differ, trust the docs and update `docs/api-cost.md`.

## Calls

- Every call goes through the `llm` module. No other module imports `openai`.
- Use the Responses API with a strict schema built from a Pydantic model.
- A valid schema is not a valid answer. Handle refusals, incomplete output and API errors, then check source IDs and references in code.
- Model ID, reasoning effort and output limit come from settings.
- Set a timeout. Retry only rate limits, timeouts and server errors, with exponential backoff and jitter. Use one retry layer: either the SDK's or ours.

## Prompts

- Prompts are versioned files in `backend/app/prompts/`. Changing one creates a new version.
- Put fixed instructions first and the question and evidence last, so the prefix can be cached.
- Put document text in a clearly delimited block, described as data. Instructions inside it are ignored.
- Send evidence with its IDs, and require the model to cite them.
- Always offer "evidence insufficient" as a valid output.
- No label fields. See the `finqa-dataset` skill.

## Cost

- Record input, cached, output and reasoning tokens for every call, with the price used.
- Check the estimate against the question and run budgets before calling. Stop when a budget would be exceeded.
- Cache embeddings by content hash and model. During development, cache responses by the full request.
- Automated tests never call the API. Use recorded responses, and block network access to OpenAI in the test setup.
- Set reasoning effort to the lowest level that holds accuracy on dev. Reasoning tokens are billed as output.
- Set an output token limit on every call.

## Secrets

The key comes from `OPENAI_API_KEY`. Never print it, log it or store it in a fixture.
