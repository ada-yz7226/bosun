# Berth planner specification

plan(calls, n_berths) assigns vessel calls to berths 1..n_berths.

1. Process calls in order of arrival time (earliest first); ties broken by vessel name (A-Z).
2. Each call goes to the berth that becomes free earliest; ties go to the lowest berth number.
3. start = max(arrival, time the berth becomes free); end = start + hours.
   A berth is free again exactly at `end`.
4. wait = start - arrival.
5. Return one dict per call, in processing order:
   {"vessel", "berth", "start", "end", "wait"}.

total_wait(plan) returns the sum of all waits.
