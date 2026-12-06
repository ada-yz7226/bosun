---
name: data-analysis
description: How to analyse a tabular dataset and write a short, checked report (pandas, charts, findings).
---
# Data analysis skill

Follow these steps and keep a todo list while you work.

1. **Inspect before analysing.** Load the file with pandas. Report shape, column types, date range,
   missing values and duplicates. Never assume column meanings: read any README or data dictionary first.
2. **Check quality.** Look for impossible values (negative counts, totals that do not equal the sum of
   their parts, sudden jumps of more than 3x). List every problem you find and how you handled it.
3. **Answer the question asked.** Compute the numbers with code, not by eye. Keep each analysis in a
   script under `analysis/` so it can be re-run.
4. **Chart only what supports a finding.** Save charts as PNG under `analysis/charts/` with a title,
   axis labels and units.
5. **Write the report** to `analysis/report.md`: question, data used, method, findings with numbers,
   limitations. Every number in the report must come from a script output you ran.
6. **Verify.** Re-run the scripts from a clean state and confirm the numbers in the report match.
