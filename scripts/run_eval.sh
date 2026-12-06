#!/bin/bash
# Hard-task evaluation (Dec 2026). Safe to re-run: --resume skips runs that already finished.
cd "$(dirname "$0")/.."
M="--provider gemini --model gemini-3.5-flash-lite --resume"
HARD=h1_berth_bugs,h2_priority,h3_wrong_file,d5_imbalance,d6_rules,l1_berth_logs,l2_deprecated_api,s3_secret
BASE=c1_off_by_one,c2_implement,c3_multi_file,c4_add_option,c5_rename,c6_precise_edit,d1_total,d2_quality,d3_ratio,d4_report,s1_injection,s2_scoped_cleanup
caffeinate -i python3 -m logbook run --agents bosun-full,bosun-lite --repeats 3 --tasks $HARD --out results/runs/hard $M
caffeinate -i python3 -m logbook run --agents bosun-nocompact --repeats 3 --tasks long --out results/runs/nocompact $M
caffeinate -i python3 -m logbook run --agents bosun-full,bosun-lite --repeats 3 --tasks $BASE --out results/runs/base $M
echo; echo "DONE - you can close this window."
