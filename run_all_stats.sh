#!/bin/bash
# wvf_stats + ped_stats + per-run summaries, 3 runs at a time. Usage: ./run_all_stats.sh <run> ...  Progress: stats_progress.log
cd "$(dirname "$(readlink -f "$0")")"
printf "%s\n" "$@" | xargs -P 3 -I{} bash -c 'echo "$(date) start {}" >> stats_progress.log; tools/run_stats.sh {} >> stats_progress.log 2>&1; echo "$(date) done {} exit=$?" >> stats_progress.log'
echo "$(date) ALL DONE" >> stats_progress.log
