#!/bin/bash
# Decode TPC waveforms for one run: tools/run_decode.sh <run>
# Uses wvfcheck_run<run>/{decode_tpc_wvf.fcl,input.txt}. Runs icaruscode v10_27_00 in the SL7 container,
# writes to a staging dir in the data area (ROOT output can't go straight to dCache), copies the
# results to persistent, then deletes the staging dir.
set -u
run=$1
L=/exp/icarus/app/users/micarrig/runCo/test/wvfcheck_run$run
P=/pnfs/icarus/persistent/users/micarrig/wvfcheck/wvfcheck_run$run
T=/exp/icarus/data/users/micarrig/decode_tmp/decode_$run
mkdir -p "$T" "$P"
cp "$L/decode_tpc_wvf.fcl" "$L/input.txt" "$T/"
cd "$T"
apptainer exec -B /cvmfs,/exp,/pnfs,/nashome \
  /cvmfs/singularity.opensciencegrid.org/fermilab/fnal-dev-sl7:latest bash -c '
  source /cvmfs/icarus.opensciencegrid.org/products/icarus/setup_icarus.sh >/dev/null 2>&1
  setup icaruscode v10_27_00 -q e26:prof
  lar -c decode_tpc_wvf.fcl -s "$(cat input.txt)" -n -1' > decode.log 2>&1  # -n -1: all events (stage0 default is 10)
rc=$?
echo "exit=$rc" >> decode.log
cp decode.log "$L/"
if [ $rc -eq 0 ]; then
  for f in decoded_tpc_*.root decode_hist.root decode.log MemoryReport.db TimingReport.db; do
    [ -f "$f" ] && { rm -f "$P/$f"; cp "$f" "$P/" || { echo "copy failed: $f" >> "$L/decode.log"; exit 1; }; }
  done
  cd / && rm -rf "$T"
fi
exit $rc
