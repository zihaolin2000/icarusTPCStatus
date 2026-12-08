#!/bin/bash
# Decode runs 2 at a time; outputs go to /pnfs/icarus/persistent/users/micarrig/wvfcheck/wvfcheck_run<run>/
# Usage: ./run_all_decodes.sh <run> [<run> ...]   Progress: decode_progress.log
cd "$(dirname "$(readlink -f "$0")")"
printf "%s\n" "$@" | xargs -P 2 -I{} bash -c 'echo "$(date) start {}" >> decode_progress.log; tools/run_decode.sh {}; echo "$(date) done {} exit=$?" >> decode_progress.log'
echo "$(date) ALL DONE" >> decode_progress.log
