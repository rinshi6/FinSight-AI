# How well tables are read from PDFs

Status on 1 January 2027: **the goal is not met.** AC-1 of [Phase 11](../specs/11-pdf-sec/spec.md) asks for 95% of the cells. On reports it had never seen, our reader got about half of them fully right.

## Method

A cell counts as right only if its value, its row label and its column header all match the page. Pages were drawn at random from annual reports. Pages without amounts, such as lists of names, were skipped. I copied each table from the image of the page before the reader ran on it, and committed the rules and the copies before measuring.

After each round, the tables were used to improve the reader. They then count as development tables, and the next round needs new companies.

## Results on unseen reports

| Round | Companies | Cells fully right | Numbers read at all | Tables fully right | Stored run |
| --- | --- | --- | --- | --- | --- |
| 1 | Entra, Nvidia, Pfizer, P&G, Walmart | 346 of 558 (62.0%) | 538 (96.4%) | 11 of 21 | [round 1](../evaluation/pdf_tables/results_round1.json) |
| 2 | ExxonMobil, Home Depot, Johnson & Johnson, Novo Nordisk, Union Pacific | 353 of 658 (53.6%) | 599 (91.0%) | 8 of 17 | [round 2](../evaluation/pdf_tables/results_round2.json) |
| 3 | Equinor, Ford, Merck | 250 of 520 (48.1%) | 429 (82.5%) | 6 of 11 | [round 3](../evaluation/pdf_tables/results_round3.json) |

In round 3, I had copied Equinor's long dashes as short ones. That made the result look worse than it was. The copies are corrected, and the table shows the result as it was first measured.

On the tables used for development, the reader gets 1,924 of 1,927 cells right. The gap to the unseen reports shows why development results alone would mislead.

## What goes wrong

- **Numbers are mostly read. Headers and labels are the problem.** Each publisher places them differently.
- **Most mistakes can be seen.** In round 3, the two tables that failed completely came back without any column header. No number stood under the header of another column.
- **The layout decides.** In round 3, Merck and Ford had 201 of 209 cells right, and Equinor 49 of 311. Equinor puts two tables side by side and leaves much space below the header.

## Known limits

- A range such as `3.6 - 4.2%` can be cut, because its dash looks like a minus sign.
- A table with a single row is often not found.
- A table that goes on from the page before has no headers on its own page.
- Charts with numbers can be read as tables without headers.

## Run it again

```powershell
uv run python scripts/pdf_tables.py
```

It downloads the reports into `data/pdf`, which is never committed, and costs nothing.
