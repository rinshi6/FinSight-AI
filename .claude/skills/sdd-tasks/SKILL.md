---
name: sdd-tasks
description: Break an approved FinSight AI phase plan into small, ordered, testable tasks. Use after a plan is approved, or when the user says "break it down" or "tasks for phase N".
argument-hint: "[phase number]"
---

# Break a plan into tasks

Phase: $ARGUMENTS.

1. Read the phase's `spec.md` and `plan.md`. Both must be `Approved`.
2. Write `tasks.md` from `specs/templates/tasks.md`.
3. Order the tasks so that the project runs after each one. Put the riskiest unknown first.
4. Size each task so the owner can review it in one sitting. Name its files, its first test and the criterion it serves.
5. Check coverage both ways: every criterion has a task, and every task serves a criterion. Delete tasks that serve none.
6. Set aside one self-contained task as the owner's assignment, with a hint and a way to check the result. Do not solve it unless asked.
7. List suggested commits in Conventional Commits form.

Finish by listing the tasks and suggesting `/sdd-implement` for the first one.
