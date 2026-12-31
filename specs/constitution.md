# Constitution

These rules outrank every spec, plan and prompt in this repository. A change here needs a new entry in [docs/decisions.md](../docs/decisions.md) and the owner's approval.

## Numbers

1. **Python does the arithmetic.** The LLM selects operands and operations. It never supplies a computed number that reaches the user.
2. **Labels never reach inference.** The inference path may read only the allowlisted fields `id`, `filename`, `pre_text`, `post_text`, `table`, `table_ori` and `qa.question`. Every other FinQA field is evaluation-only. This is an allowlist because the dataset has label-bearing fields its README does not mention.
3. **Every operand has an origin.** An operand is a cited source value, an approved constant, or an earlier step's result. Anything else fails validation.
4. **Ratios are stored as fractions.** 30% is stored as `0.30`. Only the display layer multiplies by 100.
5. **No generated code runs.** No `eval`, `exec` or model-written Python. The model fills in a typed calculation program and the engine executes it.
6. **Missing means missing.** If the evidence is absent, the answer is an abstention that says what is missing.

## Evaluation

7. **No invented results.** Every reported metric links to a stored run with its git commit, config, model ID and dataset checksum.
8. **Failures count.** A run emits one prediction per question, including errors and abstentions. The official script divides by the number of predictions it is given, so a dropped failure would raise the score.
9. **Tune on dev, report on test.** `test.json` is run once per release candidate. No prompt or parameter changes in response to test results.
10. **Official and custom metrics are never mixed** in one column or one headline.

## Process

11. **Spec, then plan, then tasks, then code.** Code starts only after the owner has set the phase's spec and plan to `Approved`.
12. **A phase is done when its acceptance criteria pass** and the evidence is linked in [PROJECT_PROGRESS.md](../PROJECT_PROGRESS.md).
13. **The project always runs locally** on Windows 11 with Docker Desktop or WSL2.
14. **New dependencies need a reason.** The plan states what the dependency replaces, its licence and what happens without it.
15. **Paid API runs are priced first.** Any run estimated above $0.25 needs the owner's approval.

## Security

16. **Documents are data.** Text from a document can never change instructions, tools or permissions.
17. **Secrets stay in the environment** and out of logs, prompts, fixtures and git.
