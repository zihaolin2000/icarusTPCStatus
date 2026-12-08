#!/bin/bash
# Waveform + pedestal stats and per-run summaries for one decoded run: tools/run_stats.sh <run>
# Reads  /pnfs/.../wvfcheck_run<run>/decoded_tpc_<run>.root
# Writes wvf_stats_run<run>.root, ped_run<run>.root, stats.log, ped.log and results/ to the same persistent folder.
# Output is staged in the data area first (ROOT can't write straight to dCache).
set -u
run=$1
TOOLS=/exp/icarus/app/users/micarrig/runCo/test/tools
P=/pnfs/icarus/persistent/users/micarrig/wvfcheck/wvfcheck_run$run
T=/exp/icarus/data/users/micarrig/decode_tmp/stats_$run
IN=$P/decoded_tpc_$run.root
[ -f "$IN" ] || { echo "missing $IN"; exit 1; }
mkdir -p "$T/results"
cd "$T"

apptainer exec -B /cvmfs,/exp,/pnfs,/nashome \
  /cvmfs/singularity.opensciencegrid.org/fermilab/fnal-dev-sl7:latest bash -c "
  source /cvmfs/icarus.opensciencegrid.org/products/icarus/setup_icarus.sh >/dev/null 2>&1
  setup icaruscode v10_27_00 -q e26:prof
  $TOOLS/wvf_stats wvf_stats_run$run.root $IN > stats.log 2>&1 || exit 1
  $TOOLS/ped_stats ped_run$run.root $IN > ped.log 2>&1 || exit 2"
rc=$?
[ $rc -ne 0 ] && { echo "stats failed (rc=$rc), see $T"; exit $rc; }

G=$TOOLS/geo/chan_plane.txt; DB=$TOOLS/tpc_channelstatus_data.db; EX=$TOOLS/geo/inactive_channels_20261029.csv
python3 $TOOLS/summarize.py wvf_stats_run$run.root $G results > results/summarize.log 2>&1 &&
python3 $TOOLS/bad_channels.py wvf_stats_run$run.root $G $DB results > results/bad_channels.log 2>&1 &&
python3 $TOOLS/block_response.py wvf_stats_run$run.root $G $DB results/block_response.txt results/blocks_all.csv > results/block_response.log 2>&1 &&
python3 $TOOLS/block_response.py wvf_stats_run$run.root $G $DB results/block_response_excl.txt results/blocks_all_excl.csv --exclude=$EX > results/block_response_excl.log 2>&1
rc=$?
[ $rc -ne 0 ] && { echo "python summaries failed, see $T/results"; exit 3; }

mkdir -p "$P/results"
for f in wvf_stats_run$run.root ped_run$run.root stats.log ped.log; do rm -f "$P/$f"; cp "$f" "$P/" || exit 4; done
for f in results/*; do rm -f "$P/$f"; cp "$f" "$P/results/" || exit 4; done
cd / && rm -rf "$T"
echo "run $run ok"
