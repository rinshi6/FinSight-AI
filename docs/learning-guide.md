# Learning guide

What to learn, when you need it, and how to practise. You do not need all of this before starting: study each block just before its phase.

## Before Phase 2

You should be comfortable with Python functions, classes and type hints, basic SQL joins, Git commits and branches, and the terminal. If one is shaky, start there.

## Concepts by phase

| Phase | Learn | Start with |
| --- | --- | --- |
| 2 | Virtual environments, containers, CI | [uv docs](https://docs.astral.sh/uv/), [Docker get started](https://docs.docker.com/get-started/) |
| 3 | Data leakage, train/dev/test discipline, revenue, margin and operating income | [FinQA paper](https://arxiv.org/abs/2109.00122) |
| 4 | REST design, migrations, indexes, transactions | [FastAPI tutorial](https://fastapi.tiangolo.com/tutorial/), [SQLAlchemy tutorial](https://docs.sqlalchemy.org/en/latest/tutorial/) |
| 5 | Floating point versus decimal, parsing, property-based tests | [Python decimal](https://docs.python.org/3/library/decimal.html), [Hypothesis](https://hypothesis.readthedocs.io/) |
| 6 | Tokens, structured outputs, prompt versions | [Structured Outputs guide](https://developers.openai.com/api/docs/guides/structured-outputs) |
| 7–8 | Embeddings, BM25, rank fusion, cross-encoders, Recall@K, MRR | [RAG paper](https://arxiv.org/abs/2005.11401), [pgvector](https://github.com/pgvector/pgvector) |
| 9 | State machines, retries, budgets | [LangGraph docs](https://docs.langchain.com/oss/python/langgraph/overview), [ReAct paper](https://arxiv.org/abs/2210.03629) |
| 10 | Verification, abstention, precision versus recall | [Program of Thoughts paper](https://arxiv.org/abs/2211.12588) |
| 13 | Confidence intervals, paired comparison, error taxonomies | Bootstrap resampling in any statistics text |

## Five ideas that carry the project

1. **Separate choosing from calculating.** Language models are good at finding which numbers matter and unreliable at arithmetic. A program is the contract between the two.
2. **A verified answer can still be wrong.** Code can prove that 650 came from the cited cell. It cannot prove that cell was the one the question meant.
3. **A baseline is what makes a result mean something.** "72% accuracy" says little. "Four points above sending the full page, at 60% of the cost" is a finding. (Those numbers are made up to show the shape of a good claim.)
4. **Leakage looks like success.** Suspect any sudden jump in accuracy before you celebrate it.
5. **Refusing is a feature.** In finance, a wrong number costs more than "I could not find this".

## Phase 1 assignments

Do these without help first, then ask Claude to review your answers.

1. **Find a scale error.** Choose three dev questions whose `answer` contains `%`. Compare it with `exe_ans` and explain any difference.
2. **Be the model.** For five dev questions, write the program by hand before looking at the gold one. Note where you hesitated; those are likely model failures too.
3. **Attack the design.** Write down one way a wrong answer could pass all six verification checks in [ARCHITECTURE.md](../ARCHITECTURE.md), section 5.

## Phase 1 interview questions

**Why not let the LLM do the calculation?**
Its arithmetic is unreliable and leaves nothing to audit. Here it outputs a typed program, Python executes it, and each operand points to a source cell.

**How did you prevent data leakage?**
I profiled the raw files before designing anything. A field the README never mentions, `model_input`, already contained all the gold evidence for 81% of dev questions. I switched to an allowlist and put the labels in a database schema the application cannot read.

**Why aren't there ten agents?**
Most of those roles have an exact implementation in code. I use a model where language needs interpreting, and any extra call has to beat the simpler version on dev.

**When is RAG the wrong choice?**
When the context is already small. FinQA pages average 875 tokens, so the full page is the baseline RAG has to beat. RAG becomes necessary when searching across the whole corpus.

**What does your system still get wrong?**
Verification covers sourcing and arithmetic, not whether the right row was chosen. That is why the evaluation classifies wrong-evidence failures separately.

## Phase 2 interview questions

**How do you know your setup works on another machine?**
I tested it as a stranger would: a fresh clone, on Windows and Linux, using only the README. CI repeats the checks on a clean machine at every push. The evidence is in the [Phase 2 verification](../specs/02-setup/verification.md).

**Tell me about a bug you found.**
My health check had a two-second timeout but could still hang. The timeout only covered connecting, and the connection pool was reusing an open connection. I reproduced it with a proxy that goes silent, then made the check open a new connection each time.

**How do you keep secrets out of logs?**
In layers. Secrets have a type that prints as asterisks, validation errors hide the input, and tracebacks leave out local variables. Tests use fake secrets to prove it, and CI scans each push.

## Phase 3 interview questions

**How did you prevent data leakage?**
Two layers. The loader copies named fields only, so an unknown field can't get through. And the build fails if application code imports the labels. I needed both, because one harmless-looking field held all the gold evidence for every training question.

**How do you know your parser is correct?**
I compared it with every number the gold programs use. On the test split it missed none and matched 95.9% exactly. The rest differ because the programs drop a sign or a percent mark, or use conversion constants. I also broke the parser on purpose: the exact score barely moved, but the missed count jumped from zero to eight. So I track missed numbers, not only accuracy. The figures are in the [operand report](operand-exceptions.md).

**How did you use your test set?**
Once, after the rules were final. The command refuses a second run and stores totals only, so I can't tune to individual test questions.

## Phase 4 interview questions

**How do you stop test answers from leaking into your system?**
In layers. Application code can't import the labels, or the build fails. The API's database login has no rights on their schema, so even a wrong SQL query is refused. And the test labels aren't in the database at all. I found that our first login was a superuser, which skips every permission check, so rules alone would have protected nothing.

**How do you know your data survived the move into the database?**
I read all 2,789 pages back and compared them with the originals, down to the last decimal place. I compared them as text, because in Python 650.10 equals 650.1, and a lost digit would have passed.

**Tell me about a bug that your tests missed.**
A test simulated a stopped database and passed on Windows. On Linux, the connection stayed open, so the "stopped" database kept answering. CI and a fresh Linux setup both caught it. The API was right and my test was wrong. Now I check on the system where the code will run.
