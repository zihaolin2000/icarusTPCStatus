---
name: add-run
description: Set up wvfcheck_run<run>/ for a new ICARUS run (pick a raw OffBeamBNB MINBIAS file, write input.txt, decode fcl, README.txt, run_decode.sh). Use when the user asks to add, pick or prepare a run for the TPC channel-status check.
---

# Add a run to the TPC channel-status check

Repo root: `/exp/icarus/app/users/micarrig/runCo/test`. Do this for each requested run, then
hand over to the `process-runs` skill.

## 1. Choose the run

- If the user gave run numbers, look each up in `run_survey_nov2025_nov2026.tsv`
  (tab-separated: `run status daq_version config tpc pmt crt date n_offbeambnbminbias_files`).
- If they asked for "a run around <date>" or "fill a gap", choose rows with `status = physics`,
  `tpc = 96` (all TPC components in the run), `n_offbeambnbminbias_files > 0`, and prefer the
  usual config (`Overlays_MINBIAS_*` / `Physics_*`) so runs stay comparable.
- Runs outside the survey period: get the same info from the run database / samweb metadata and
  tell the user it is not in the survey.
- Skip runs that already have `outputs/runs/run<run>/` unless the user wants a redo.

## 2. Find one raw file

Path pattern (run zero-padded to 8 digits, split in pairs: 14156 → `00/01/41/56`):

```
/pnfs/icarus/archive/sbn/sbn_fd/data/raw/offbeambnbminbias/<daq>/icarus_daq_<daq>/daq/00/01/<ab>/<cd>/
```

`ls` that folder and take one `data_run<run>_EventBuilder*_fstrmOffBeamBNBMINBIAS_*.root`.
If the folder is not there, try samweb:
`samweb list-files "run_number <run> and data_stream offbeambnbminbias"` then `samweb locate-file <name>`.
A file is normally 50 events. Check the file is not empty (`ls -l`).

## 3. Write the folder

```bash
cd /exp/icarus/app/users/micarrig/runCo/test
r=<run>
mkdir -p wvfcheck_run$r
echo "<full raw path>" > wvfcheck_run$r/input.txt
cp tools/fcl/decode_tpc_wvf.fcl wvfcheck_run$r/
printf '#!/bin/bash\nexec /exp/icarus/app/users/micarrig/runCo/test/tools/run_decode.sh %s\n' $r > wvfcheck_run$r/run_decode.sh
chmod +x wvfcheck_run$r/run_decode.sh
```

`README.txt` – exactly three lines, same format as the existing runs (`compare_runs.py` and
`ped_timeline.py` parse the date, DAQ version and config from it):

```
run 14156  date 2026-03-23  DAQ v2_0_00  config Overlays_MINBIAS_4Hz_Run5_00002
components: tpc=96 pmt=24 crt=24
input: <raw file name>  (stream offbeambnbminbias)
```

## 4. Report back

List each run with its date, config and input file, and say any that were skipped and why.
Do not start decoding unless the user asked for it; if they did, continue with `process-runs`.
