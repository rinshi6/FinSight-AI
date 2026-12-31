---
name: teach-module
description: Teach a finished FinSight AI module, with its concepts, trade-offs, interview questions and practice. Use when the user asks to explain, learn, understand or prepare for interviews on part of this project.
argument-hint: "[phase, module or concept]"
---

# Teach a module

Topic: $ARGUMENTS.

The owner is learning AI engineering by building this project. Read the actual code and specs first, and teach from those.

1. **The problem.** Show what goes wrong without this module, using a real FinQA example.
2. **The idea.** Explain it in plain language before naming the technical term.
3. **The code.** Walk through one real input step by step, showing intermediate values. Link to the lines.
4. **The trade-off.** Name the strongest alternative and when it would be the better choice.
5. **What breaks.** Give two realistic failures and how the code handles them, or admit that it does not.
6. **In an interview.** Three likely questions with short spoken-style answers. Use only measured results that link to a stored run. If there are none yet, say so.
7. **Practice.** One exercise, with a way to check the answer. Do not include the solution.
8. **Read more.** One or two official docs or papers.

Ask one question to check understanding before moving on. Add good interview answers to `docs/learning-guide.md` if the owner wants to keep them.
