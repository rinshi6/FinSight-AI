---
name: sdd-implement
description: Implement the next task of a FinSight AI phase, test first, and explain it. Use when the user says "implement", "next task", "continue", or names a task such as T3.
argument-hint: "[phase number] [task id]"
---

# Implement one task

Target: $ARGUMENTS. If it is empty, take the first unticked task of the current phase.

1. Read the task, its criterion and the matching part of `plan.md`. Spec and plan must be `Approved`.
2. Load the domain skill that applies: `finqa-dataset`, `calculation-engine`, `openai-api` or `evaluation-protocol`.
3. Before the code, explain the idea in a short paragraph: what problem it solves and why this approach.
4. Write the test and watch it fail for the expected reason. Then write the smallest code that passes.
5. Run the affected tests, then the linter and type checker. Report real output. If something fails and you cannot fix it, say so.
6. Tick the task in `tasks.md`.

**If the spec or plan turns out to be wrong, stop.** Say what you found and propose an edit to the document. Never let code and spec drift apart silently.

Do one task at a time unless the owner asks for more. Do not commit unless asked.

Close with:
- what changed, with file links
- how to run it, in PowerShell, and in WSL2 where the command differs
- the expected output and the most likely error
- the suggested commit message
