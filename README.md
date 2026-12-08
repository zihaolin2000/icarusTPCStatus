# TPC waveform checks across runs

Scripts live here; data lives on persistent dCache:
`/pnfs/icarus/persistent/users/micarrig/wvfcheck/wvfcheck_run<run>/`
(decoded ROOT files, wvf/ped stats, stage0 outputs, results/ plots).

## Layout
- `wvfcheck_run<run>/` – per-run inputs: `decode_tpc_wvf.fcl`, `input.txt` (raw file path), `README.txt` (date, DAQ version, config), `run_decode.sh`
- `tools/` – analysis code moved from `wvfcheck_run14907`: `wvf_stats`, `ped_stats`, `dump_event` (+ `.cc` and `build*.sh`), python plotting/summary scripts, `geo/` channel maps, `fcl/` stage0 + decode fcls, `tpc_channelstatus_data.db`
- `outputs/` – copies of the results (small; the big ROOT files stay on persistent):
  - `report/` – the TPC channel-status note (`.tex`, `.pdf`); a link to `runs/run14907/report/`
  - `runs/run<run>/` – each run's `results/` (summary, bad channels, block response, plots; run14907 also has `pedestal/`, `evd/`, `titus_annotated/`)
  - `comparison/` – 16-run comparisons: `compare_runs.*` (whole-detector metrics, MINBIAS vs MAJORITY) and `boards/` (problem-board tables `board_scores.txt` and `board_timeline.png` from `tools/ped_timeline.py`)
- `run_survey_nov2025_nov2026.tsv` – all full physics runs Nov 2025–Nov 2026 with DAQ version, config, component counts
- `decode_progress.log` – log written by `run_all_decodes.sh`

## Decoding
```bash
./run_all_decodes.sh 14156 14190 14206   # 2 at a time, in background-friendly form
tools/run_decode.sh 14156                # one run
```
Runs icaruscode v10_27_00 in the SL7 container, stages output in
`/exp/icarus/data/users/micarrig/decode_tmp/`, copies to persistent, then deletes the staging copy.
