---
name: sdd-specify
description: Write or revise the spec for a FinSight AI phase (what and why, no code). Use when starting a phase, or when the user says "specify", "write the spec" or "start phase N".
argument-hint: "[phase number]"
---

# Specify a phase

Phase: $ARGUMENTS. If it is empty, take the next unfinished phase in `PROJECT_PROGRESS.md`.

1. Read `specs/constitution.md`, the phase's section in `specs/roadmap.md`, and the requirements it covers in `specs/00-platform/spec.md`.
2. Check that the previous phase is `Done`. If it is not, say what is open and ask whether to continue.
3. Verify the facts the phase depends on. Run a command, read the file, or read the official docs. Never rely on memory for versions, prices, model names or API behaviour.
4. Create `specs/NN-name/spec.md` from `specs/templates/spec.md`, with status `Draft`.
5. Make each acceptance criterion provable by a named test or command. Keep every roadmap criterion; you may add more or tighten them.
6. Put choices only the owner can make under open questions. Settle the rest yourself and say what you chose.
7. Check the draft against the constitution, rule by rule.

Then stop. Summarise the behaviour, the criteria and the open questions, and ask the owner to approve the spec. Only the owner's approval changes the status to `Approved`. Do not write a plan or code in this step.
