---
name: process-runs
description: Decode, compute waveform/pedestal stats, copy results and refresh the cross-run comparisons for ICARUS runs in the TPC channel-status check. Use when the user asks to process, decode, run stats on, or update the comparison with runs.
---

# Process runs (decode → stats → outputs → comparisons)

Repo root: `/exp/icarus/app/users/micarrig/runCo/test`. README.md describes what each script
does. Every run needs `wvfcheck_run<run>/` with `input.txt`, `decode_tpc_wvf.fcl`, `README.txt`
(use the `add-run` skill first if missing).

Persistent area: `P=/pnfs/icarus/persistent/users/micarrig/wvfcheck/wvfcheck_run<run>`.

## 1. Decode (~1 h per run, 2 in parallel)

```bash
./run_all_decodes.sh <run> [<run> ...]
```
Run it with `run_in_background`; wait for the completion notification, don't poll.
Check each run:
- `tail -3 wvfcheck_run<run>/decode.log` ends with `exit=0` and
  `TrigReport Events total = N passed = N failed = 0`.
- `$P/decoded_tpc_<run>.root` exists.
On failure, the staging folder `/exp/icarus/data/users/micarrig/decode_tmp/decode_<run>/` is
kept; read `decode.log` there. Common causes: file not staged from tape, cvmfs/container hiccup,
disk quota in the data area.

## 2. Stats and per-run summaries (~15 min per run, 3 in parallel)

```bash
./run_all_stats.sh <run> [<run> ...]
```
Also background. Check `stats_progress.log` for `run <run> ok` and `done <run> exit=0`.
Exit codes from `tools/run_stats.sh`: 1 = wvf_stats, 2 = ped_stats, 3 = python summaries,
4 = copy to persistent. Staging folder `decode_tmp/stats_<run>/` is kept on failure.

## 3. Copy results into the repo

```bash
mkdir -p outputs/runs/run<run>
cp $P/results/* outputs/runs/run<run>/
```

## 4. Look at the per-run results before comparing

For each new run read `outputs/runs/run<run>/bad_channels.txt` and `block_response_excl.txt`,
and tell the user:
- counts of known/new bad channels vs. the previous run;
- blocks flagged "normal noise, no signal" or DB-bad blocks that look alive;
- any flagged block that is **not** in `BLOCKS` in `tools/ped_timeline.py`. Offer to add it
  (key = first channel of the 32-channel block, value = (board, plane); board names come from the
  DB `flange`/`board` columns, see `tools/geo/make_inactive_list.py`).

## 5. Cross-run comparisons

```bash
python3 tools/compare_runs.py outputs/comparison
/usr/bin/python3 tools/ped_timeline.py outputs/comparison/boards
```
With no run list both use every run on persistent that has the needed stats files.
Check the run count in `compare_runs.txt` / `board_scores.txt` header matches what you expect.

## 6. Summarise

Report: runs processed (date, config), failures, what changed in `board_scores.txt` /
`board_timeline.png` (boards changing working ↔ not working, new problem blocks, DB disagreements).
Show `outputs/comparison/boards/board_timeline.png` with Read if useful.
If the report should be updated, use the `update-report` skill. Do not commit; the user does that.
