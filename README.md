# ICARUS TPC channel status across runs

Checks every TPC channel in raw data against the channel-status database
(`tpc_channelstatus_data`, tag `v4r0`), finds channels and 32-channel blocks whose behaviour
does not match the database (dead, quiet, noisy, or "normal noise but no signal"), and follows
the problem boards over a year of runs.

## The report

**[`outputs/report/tpc_channel_status_run14907.pdf`](outputs/report/tpc_channel_status_run14907.pdf)**
(LaTeX source `tpc_channel_status_run14907.tex` next to it)

- *ICARUS TPC channel status: analysis of runs from 2 November 2025 to 3 November 2026*
- Current version **6 November 2026**, 16 runs (21 pages).
- First version **4 November 2026**, 4 runs: `tpc_channel_status_run14907_4runs.pdf`.

`outputs/report` is a symlink to `outputs/runs/run14907/report/`. The main results use run 14907
(BNB MAJORITY, 50 events); the time comparison adds 15 OffBeamBNB MINBIAS runs, one raw file
each (50 events; 25 for run 14311).

## Where things live

| Place | Contents |
|---|---|
| this repo (`/exp/icarus/app/users/micarrig/runCo/test`) | scripts, per-run inputs, small outputs |
| `/pnfs/icarus/persistent/users/micarrig/wvfcheck/wvfcheck_run<run>/` | decoded ROOT files, stats ROOT files, logs, `results/` (the big files; not in git) |
| `/exp/icarus/data/users/micarrig/decode_tmp/` | staging area; ROOT can't write straight to dCache. Deleted after a successful copy |

Repo layout:

- `wvfcheck_run<run>/` – inputs for one run:
  - `input.txt` – full `/pnfs/icarus/archive/...` path of one raw file
  - `decode_tpc_wvf.fcl` – decode fcl (copy of `tools/fcl/decode_tpc_wvf.fcl`)
  - `README.txt` – run date, DAQ version, run config, component counts, input file and stream
  - `run_decode.sh` – one-liner calling `tools/run_decode.sh <run>`
  - `decode.log` – copied back after decoding
- `tools/` – all analysis code (described below)
- `outputs/` – copies of the small results:
  - `runs/run<run>/` – each run's `results/` folder from persistent (run14907 also has
    `pedestal/`, `evd/`, `titus_annotated/`, `report/`)
  - `comparison/` – `compare_runs.*` (whole-detector metrics per run) and `boards/`
    (`board_scores.txt`, `board_timeline.png`, `ped_neighbors.*` from `tools/ped_timeline.py`)
  - `report` → `runs/run14907/report`
- `run_survey_nov2025_nov2026.tsv` – every physics run Nov 2025–Nov 2026: status, DAQ version,
  config, TPC/PMT/CRT component counts, date, number of `offbeambnbminbias` files. Used to pick runs.
- `decode_progress.log`, `stats_progress.log` – written by the two batch scripts (not tracked)

Processed so far (16 runs): 13821 13878 13967 14003 14082 14156 14190 14206 14256 14286 14311
14368 14404 14843 14888 14907. `wvfcheck_run9943` and `wvfcheck_run13159` have only an fcl so far.

## Processing a new run

All heavy steps run icaruscode **v10_27_00** (`e26:prof`) inside the SL7 container
(`fnal-dev-sl7`) via `apptainer`, so they work from an AL9 gpvm. The python steps use the
host `python3` with `numpy`, `uproot`, `matplotlib`.

### 1. Set up the run folder

There is no script for this; it is done by hand.

1. Pick a run from `run_survey_nov2025_nov2026.tsv` (full physics run, all 96 TPC components,
   `n_offbeambnbminbias_files > 0`).
2. Find one raw file of the `offbeambnbminbias` stream. The archive path pattern is
   ```
   /pnfs/icarus/archive/sbn/sbn_fd/data/raw/offbeambnbminbias/<daq>/icarus_daq_<daq>/daq/00/01/<RR>/<RR>/data_run<run>_EventBuilder*_fstrmOffBeamBNBMINBIAS_*.root
   ```
   e.g. run 14156 → `.../v2_0_00/icarus_daq_v2_0_00/daq/00/01/41/56/`.
   (`samweb list-files "run_number <run> and data_stream offbeambnbminbias"` + `samweb locate-file` also works.)
3. Create the folder:
   ```bash
   r=14999
   mkdir wvfcheck_run$r
   echo "<full raw file path>" > wvfcheck_run$r/input.txt
   cp tools/fcl/decode_tpc_wvf.fcl wvfcheck_run$r/
   printf '#!/bin/bash\nexec %s/tools/run_decode.sh %s\n' "$PWD" $r > wvfcheck_run$r/run_decode.sh
   chmod +x wvfcheck_run$r/run_decode.sh
   # README.txt: copy the survey line: run, date, DAQ version, config, components, input file name
   ```

### 2. Decode

```bash
./run_all_decodes.sh 14156 14190 14206   # 2 runs in parallel, progress in decode_progress.log
tools/run_decode.sh 14156                # one run, foreground
```

`tools/run_decode.sh <run>`:
1. copies `decode_tpc_wvf.fcl` and `input.txt` to `decode_tmp/decode_<run>/`;
2. runs `lar -c decode_tpc_wvf.fcl -s <raw file> -n -1` in the container (all events; a raw file
   is ~50 events, ~1 min/event, ~3 GB RSS);
3. on success copies `decoded_tpc_<run>.root`, `decode_hist.root`, `decode.log`, timing/memory DBs
   to persistent and deletes the staging folder. `decode.log` is always copied back to `wvfcheck_run<run>/`.

`decode_tpc_wvf.fcl` is standard stage0 (`stage0_icarus_driver_common.fcl`) cut down to the
TPC decoder only (`daqTPCROI`) with `OutputRawWaveform: true`, so each event keeps two
`raw::RawDigit` collections per TPC (EE, EW, WE, WW):
- `daqTPCROI:PHYSCRATEDATATPCxxRAW` – pedestal-subtracted only: **no noise filter, no
  channel-status masking**. This is what the analysis mostly uses.
- `daqTPCROI:PHYSCRATEDATATPCxx` – after the coherent-noise filter (what reconstruction sees).

Everything else is dropped from the output.

### 3. Statistics and per-run summaries

```bash
./run_all_stats.sh 14156 14190 14206     # 3 runs in parallel, progress in stats_progress.log
tools/run_stats.sh 14156                 # one run
```

`tools/run_stats.sh <run>` reads `decoded_tpc_<run>.root` from persistent, works in
`decode_tmp/stats_<run>/`, and runs:

| Step | Program | What it does | Output |
|---|---|---|---|
| a | `tools/wvf_stats` (C++/gallery) | Loops over every waveform (raw and filtered, every channel, every event). Per waveform: mean, RMS, **truncated RMS** (drop ticks with \|x−median\| > 3σ, σ from MAD → noise without signals), max/min ADC and max \|ADC\| relative to the median, and the ticks of the extremes. | `wvf_stats_run<run>.root`, tree `wvf`, one entry per event × channel × raw/filtered |
| b | `tools/ped_stats` (C++/gallery) | Reads only what the decoder stored on each RawDigit (no waveform loop): `GetPedestal()` (baseline from the decoder's fit) and `GetSigma()` for raw and filtered. | `ped_run<run>.root`, tree `ped` |
| c | `tools/summarize.py` | Per-channel medians; flags dead (trunc RMS < 0.5 ADC), noisy (> 2× TPC/plane median) and saturating (> 2000 ADC) channels; RMS / max-amplitude plots vs channel and distributions. | `results/summary.txt`, `flagged_channels.csv`, `rms_*.png`, `maxamp_*.png`, `rmsall_vs_channel.png` |
| d | `tools/bad_channels.py` | Compares each channel with the DB (`tools/tpc_channelstatus_data.db`, tag v4r0, latest active IOV). Reference = median trunc RMS of DB-good channels in the same TPC/plane; *quiet* < 0.3×, *noisy* > 2×. **known** = DB not good; **new** = DB good but quiet/noisy. | `results/bad_channels.csv`, `bad_channels.txt` (grouped ranges) |
| e | `tools/block_response.py` | Works on 32-channel blocks (= half a readout board). Per channel: noise = median trunc RMS, signal occupancy = fraction of events with max \|ADC\| > k × noise (k = 8 collection, 5 induction). Each block is compared to the 4 blocks on each side in the same plane. Flags *signal/neighbours < 0.35* — and marks "normal noise, no signal" when RMS/neighbours > 0.7 (board alive but not seeing wires) — and DB-bad blocks that look alive. | `results/block_response.txt`, `blocks_all.csv` (every block's ratios) |
| f | same, `--exclude=tools/geo/inactive_channels_20261029.csv` | As (e) but leaving out channels on the 29 Oct 2026 "not active wires" list from every average. | `results/block_response_excl.txt`, `blocks_all_excl.csv` |

ROOT files, logs and `results/` are copied to persistent and the staging folder is deleted.

### 4. Copy the small results into the repo

```bash
mkdir -p outputs/runs/run$r
cp /pnfs/icarus/persistent/users/micarrig/wvfcheck/wvfcheck_run$r/results/* outputs/runs/run$r/
```

### 5. Cross-run comparisons

```bash
python3 tools/compare_runs.py outputs/comparison            # all runs with wvf_stats on persistent
/usr/bin/python3 tools/ped_timeline.py outputs/comparison/boards   # all runs with wvf_stats + ped_stats
```
Both take an optional list of runs after the output folder.

- `compare_runs.py` – per run and TPC/plane: median trunc RMS (noise), median full RMS,
  excess = RMS − trunc RMS (activity), pulse occupancy, dead/noisy counts, median pedestal and
  sigma from `ped_stats`. Run date/stream/config come from each run's `README.txt`.
  → `compare_runs.txt/.csv/.png`.
- `ped_timeline.py` – for a fixed list of problem blocks (`BLOCKS`, every block flagged by the
  DB or the not-active list in any run), each run, relative to the 4+4 neighbouring blocks:
  signal score (from `blocks_all_excl.csv`), 99th-percentile amplitude, trunc RMS, baseline offset
  (raw `GetPedestal()`), coherent noise √(σ²raw − σ²filt). Classifies each block per run as
  working / not and plots it against the DB status.
  → `board_scores.txt` (the report's tables), `board_timeline.png`, `ped_neighbors.csv/.png`.
  Add a new block to `BLOCKS` if a new problem board shows up.

### 6. Rebuild the report

Copy the new comparison plots into the report folder under the names the `.tex` uses, edit
the text/tables, and build:

```bash
cd outputs/report
cp ../../comparison/compare_runs.png        compare_runs_16runs.png
cp ../../comparison/boards/board_timeline.png board_timeline_16runs.png
cp ../../comparison/boards/ped_neighbors.png  ped_neighbors_16runs.png
pdflatex tpc_channel_status_run14907.tex && pdflatex tpc_channel_status_run14907.tex
```
`\graphicspath{{../evd/}{../}}` picks up the run-14907 plots from the parent folder.

## Other tools (used for the run-14907 deep dive)

| Tool | Use |
|---|---|
| `tools/dump_event` (`dump_event.cc`) | `dump_event <out.root> <event> <raw\|filtered> <decoded files>` – full waveforms of one event (tree `wf`) for event displays |
| `tools/event_display.py` | channel × tick image per TPC/plane from a `dump_event` file, with known-bad (red) and new-bad (white) channel boxes from `bad_channels.csv` → `evd/evd_<event>_*.png` |
| `tools/zoom_blocks.py`, `tools/track_crossings.py` | close-ups of tracks crossing the suspect blocks; per-channel peak inside vs outside the block (block list hard-coded) |
| `tools/amp_vs_rms.py` | 99th-percentile amplitude vs noise RMS per problem block, relative to neighbours, across several runs |
| `tools/ped_timeline_4runs.py` | older 4-run version of `ped_timeline.py` (first report version) |
| `tools/geo/make_inactive_list.py` | turns the "Not active wires, 29 Oct 2026" slides (transcribed in the script) into `inactive_channels_20261029.csv` via the DB's flange/slot/channel columns |
| `tools/geo/titus_overlay.py` | draws DB-masked / newly-bad / DB-dead-but-working blocks onto a Titus event-display screenshot |
| `tools/fcl/stage0_run2_raw_icarus_*.fcl` | full stage0 with raw waveforms kept, current DB tag or the older `v3r4` tag; `skim_events.fcl` picks single events |

### Reference files
- `tools/geo/chan_plane.txt` – `channel tpc plane` for all 55,296 channels (plane −1 = no wire)
- `tools/geo/icarus_channelmap.txt` – full channel → wire map (used by `titus_overlay.py`)
- `tools/tpc_channelstatus_data.db` – local copy of the channel-status DB (`ped_timeline.py` and
  `titus_overlay.py` read the cvmfs copy from `icarus_data v10_21_00` instead)

### Rebuilding the C++ tools
Inside the container with icaruscode set up (same `setup` lines as `tools/run_decode.sh`):
```bash
cd tools && bash build.sh && bash build_ped.sh && bash build_dump.sh
```

## Known caveats
- Paths (`/exp/.../micarrig/...`, `/pnfs/.../micarrig/...`) are hard-coded in the shell scripts,
  `compare_runs.py` and `ped_timeline.py`; change them if someone else runs this.
- `block_response.py` reads DB IOV 12 directly, while `bad_channels.py` takes the latest active
  v4r0 IOV. They agree for the runs here, but a new DB IOV would need `block_response.py` updated.
- One file (≈50 events) per run: per-block signal scores for a single run are noisy; trust trends
  over several runs.
