---
name: update-report
description: Update and rebuild the ICARUS TPC channel-status LaTeX note (outputs/report/tpc_channel_status_run14907.tex) after new runs or findings. Use when the user asks to update, rebuild or extend the report/note.
---

# Update the TPC channel-status report

Report folder: `outputs/report/` (symlink to `outputs/runs/run14907/report/`).
Main source: `tpc_channel_status_run14907.tex`. `tpc_channel_status_run14907_4runs.*` is the
frozen first version (4 November 2026) – never edit it.

## 1. Refresh figures

The `.tex` includes fixed file names; copy the latest comparison outputs over them:

```bash
cd outputs/report
cp ../../comparison/compare_runs.png          compare_runs_16runs.png
cp ../../comparison/boards/board_timeline.png board_timeline_16runs.png
cp ../../comparison/boards/ped_neighbors.png  ped_neighbors_16runs.png
```

If the run count changes, rename the files to `*_<N>runs.png` and update the
`\includegraphics` lines rather than keeping a wrong number in the name.
Run-14907 figures (`evd_*`, `track_crossings.png`) come from `../evd/` and `../` via `\graphicspath`.

## 2. Update the text

- Tables of board scores: regenerate from `outputs/comparison/boards/board_scores.txt` (one
  column per run). Keep the existing table layout and labels.
- The run table in the time-comparison section (`tab:time`): add date, run, config, events.
- Title period ("runs from <first date> to <last date>"), run counts ("15 runs", "16 dates"),
  and `\date{<today> (first version 4 November 2026, four runs)}`.
- Findings: state changes plainly (which boards changed, which DB entries disagree with data),
  with numbers from the tables. Don't overstate single-run changes: one file ≈ 50 events.

Search the `.tex` for every place a number or run list appears (`grep -n "16\|15 runs\|run 14"`)
so nothing is left stale.

## 3. Build

```bash
cd outputs/report
pdflatex -interaction=nonstopmode tpc_channel_status_run14907.tex > build.log
pdflatex -interaction=nonstopmode tpc_channel_status_run14907.tex >> build.log
grep -nE "^!|Warning.*(undefined|multiply)|Overfull" build.log | head
```
Fix errors and undefined references. Check the PDF pages that changed with Read (`pages`).

## 4. Finish

Update the report date and page count at the top of `README.md`. Tell the user what changed.
Do not commit.
