---
name: sdd-plan
description: Turn an approved FinSight AI phase spec into a technical plan with interfaces, dependencies and test strategy. Use after a spec is approved, or when the user says "plan phase N".
argument-hint: "[phase number]"
---

# Plan a phase

Phase: $ARGUMENTS.

1. Read the phase's `spec.md`. If its status is not `Approved`, stop and ask for approval.
2. Read `ARCHITECTURE.md`, `docs/decisions.md` and the existing code the phase touches.
3. For each new dependency, check the current version, its Python 3.12 support and its licence on PyPI or in its docs. Follow constitution rule 14.
4. Write `plan.md` from `specs/templates/plan.md`. Start with the concepts the owner needs, in plain language.
5. Choose the simplest design that meets the criteria. Do not add layers, options or tables that no criterion needs.
6. Map every acceptance criterion to a test.
7. If the plan changes the architecture or reverses a decision, add an entry to `docs/decisions.md` and update `ARCHITECTURE.md`.

Then stop. Give the main trade-off and your recommendation, and ask the owner to approve the plan. Do not write application code in this step.
