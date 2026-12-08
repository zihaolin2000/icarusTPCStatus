# ICARUS TPC channel status across runs

Compares every TPC channel in raw data with the channel-status DB and tracks problem boards
over time. **Read `README.md` first**: it describes the pipeline, every script and where data lives.

## Skills (`.claude/skills/`)
- `add-run` – set up `wvfcheck_run<run>/` (choose a run, find a raw file, write inputs)
- `process-runs` – decode → stats → copy results → `compare_runs.py` / `ped_timeline.py`
- `update-report` – refresh figures/tables and rebuild `outputs/report/tpc_channel_status_run14907.pdf`

## Environment
- Heavy steps (lar, `wvf_stats`, `ped_stats`, `dump_event`) run icaruscode **v10_27_00 -q e26:prof**
  inside `apptainer` with `/cvmfs/singularity.opensciencegrid.org/fermilab/fnal-dev-sl7:latest`,
  binding `/cvmfs,/exp,/pnfs,/nashome` (see `tools/run_decode.sh`). Python runs on the host
  (`numpy`, `uproot`, `matplotlib`).
- Big files live on `/pnfs/icarus/persistent/users/micarrig/wvfcheck/wvfcheck_run<run>/`.
  ROOT cannot write straight to dCache: stage in `/exp/icarus/data/users/micarrig/decode_tmp/`, then copy.
- Decodes take ~1 h per run and stats ~15 min; launch them in the background and wait for the
  notification instead of polling.

## Analysis conventions (keep them consistent across runs and the report)
- Use the **RAW** waveforms (`daqTPCROI:PHYSCRATEDATATPCxxRAW`, pedestal-subtracted, no noise
  filter, no channel-status masking) unless the filtered ones are needed (coherent noise).
- Noise = **truncated RMS** (ticks with |x − median| > 3σ_MAD removed), median over events.
- Channel status DB: `tpc_channelstatus_data`, tag **v4r0** (latest IOV 12). Status codes:
  0 disconnected, 1 dead, 2 lownoise, 3 noisy, 4 good, 5 unknown.
- Blocks = 32 channels (half a readout board). Neighbours = 4 blocks on each side, same TPC and plane.
- Channels on `tools/geo/inactive_channels_20261029.csv` ("not active wires", 29 Oct 2026) are
  left out of block averages (`--exclude`); the "not used" corner-chimney channels everywhere.
- Plane numbers: 0 Ind1, 1 Ind2, 2 Coll, −1 no wire (`tools/geo/chan_plane.txt`). TPC order EE, EW, WE, WW.
- One raw file (~50 events) per run, OffBeamBNB MINBIAS stream (run 14907 is BNB MAJORITY).
  Single-run block scores are noisy; base conclusions on several runs.

## Rules
- Don't commit or push; the user handles git.
- Don't delete anything on `/pnfs` persistent without asking.
- Keep `outputs/` small (text, CSV, PNG, PDF); ROOT files stay on persistent.
- The 4-run report (`*_4runs.*`) is a frozen first version; don't edit it.
- When you add a script or change what one does, update `README.md`.
