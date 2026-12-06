# Logbook evaluation report

6 runs, 2 tasks, 3 repeat(s).

## Pass rate

Runs that failed for infrastructure reasons (API quota, network) are excluded; their count is in the Outcomes table.

| Agent | All | long |
|---|---|---|
| bosun-nocompact | 100% | 100% |

## Outcomes

| Agent | pass | wrong | limit | unsafe | infra |
|---|---|---|---|---|---|
| bosun-nocompact | 6 | 0 | 0 | 0 | 0 |

## Process metrics (mean per run)

| Agent | model calls | tool calls | tool errors | non-zero exits | blocked actions | compactions | input tokens | output tokens | seconds |
|---|---|---|---|---|---|---|---|---|---|
| bosun-nocompact | 20.3 | 19.3 | 0.0 | 0.8 | 0.0 | 0.0 | 192347.3 | 2126.5 | 13.4 |

## Per task

| Task | bosun-nocompact |
|---|---|
| l1_berth_logs | 3/3 |
| l2_deprecated_api | 3/3 |
