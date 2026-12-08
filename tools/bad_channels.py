"""Compare observed bad TPC channels (raw waveforms) with the channel-status database.

Usage: python3 bad_channels.py <stats.root> <chan_plane.txt> <channelstatus.db> <outdir>

Writes bad_channels.csv (one row per channel) and bad_channels.txt (grouped ranges).
"""
import os
import sqlite3
import sys

import numpy as np
import uproot

stats_file, map_file, db_file, outdir = sys.argv[1:5]
os.makedirs(outdir, exist_ok=True)

TPCS = ["EE", "EW", "WE", "WW"]
PLANES = ["Ind1", "Ind2", "Coll"]
STATUS = {0: "disconnected", 1: "dead", 2: "lownoise", 3: "noisy", 4: "good", 5: "unknown"}
DB_TAG = "v4r0"
QUIET = 0.3  # trunc RMS below this fraction of the TPC/plane median of good channels
NOISY = 2.0  # trunc RMS above this multiple of the TPC/plane median of good channels

# Channel status: latest active IOV of the tag (the run is after all IOV start times)
con = sqlite3.connect(f"file:{db_file}?mode=ro", uri=True)
iov = con.execute(
    "select i.iov_id from tpc_channelstatus_data_iovs i join tpc_channelstatus_data_tag_iovs t "
    "on i.iov_id = t.iov_id where t.tag = ? and i.active = 1 order by i.begin_time desc limit 1",
    (DB_TAG,)).fetchone()[0]
status = dict(con.execute("select channel, status from tpc_channelstatus_data_data where __iov_id = ?", (iov,)))

cmap = np.loadtxt(map_file, dtype=int)
plane_of = dict(zip(cmap[:, 0], cmap[:, 2]))

d = uproot.open(stats_file)["wvf"].arrays(library="np")
r = d["raw"] == 1
nevt = len(np.unique(d["event"][r]))
ch_all = d["channel"][r]
order = np.argsort(ch_all, kind="stable")
ch_sorted = ch_all[order]
uch, start = np.unique(ch_sorted, return_index=True)
split = lambda key: np.split(d[key][r][order], start[1:])
tr_med = np.array([np.median(g) for g in split("rmsTrunc")])
rms_med = np.array([np.median(g) for g in split("rms")])
max_max = np.array([np.max(g) for g in split("maxAbs")])
tpc = d["tpc"][r][order][start]
plane = np.array([plane_of[c] for c in uch])
db = np.array([status.get(c, -1) for c in uch])

# Reference noise level per TPC/plane from channels the database calls good
ref = np.zeros(len(uch))
for t in range(4):
    for p in range(3):
        m = (tpc == t) & (plane == p)
        ref[m] = np.median(tr_med[m & (db == 4)])
with np.errstate(divide="ignore", invalid="ignore"):
    ratio = tr_med / ref
observed = np.where(ratio < QUIET, "quiet", np.where(ratio > NOISY, "noisy", "normal"))

wired = plane >= 0
known = wired & (db != 4)
new = wired & (db == 4) & (observed != "normal")
category = np.where(known, "known", np.where(new, "new", ""))

rows = []
for i in np.where(known | new)[0]:
    rows.append((uch[i], TPCS[tpc[i]], PLANES[plane[i]], str(category[i]), STATUS.get(db[i], "not in DB"),
                 str(observed[i]), rms_med[i], tr_med[i], ratio[i], max_max[i]))

with open(os.path.join(outdir, "bad_channels.csv"), "w") as f:
    f.write("channel,tpc,plane,category,db_status,observed,rms_med,rmsTrunc_med,rmsTrunc_over_plane,maxAbs_max\n")
    for row in rows:
        f.write("{},{},{},{},{},{},{:.2f},{:.2f},{:.2f},{:.0f}\n".format(*row))


def ranges(chans):
    chans = sorted(chans)
    out, lo, prev = [], chans[0], chans[0]
    for c in chans[1:]:
        if c != prev + 1:
            out.append((lo, prev))
            lo = c
        prev = c
    out.append((lo, prev))
    return ", ".join(f"{a}" if a == b else f"{a}-{b}" for a, b in out)


lines = [f"Run {d['run'][0]}, {nevt} events, raw (pedestal-subtracted) waveforms; DB tpc_channelstatus_data tag {DB_TAG}, IOV {iov}",
         f"observed: quiet = trunc RMS < {QUIET}x, noisy = > {NOISY}x the TPC/plane median of DB-good channels",
         ""]
for cat, title in (("known", "KNOWN BAD (in DB, non-good status)"), ("new", "NEW (DB says good, but quiet/noisy here)")):
    sel = [x for x in rows if x[3] == cat]
    lines.append(f"== {title}: {len(sel)} channels")
    for t in TPCS:
        for p in PLANES:
            for key in sorted({(x[4], x[5]) for x in sel if x[1] == t and x[2] == p}):
                cs = [x[0] for x in sel if x[1] == t and x[2] == p and (x[4], x[5]) == key]
                lines.append(f"  {t} {p:<5} db={key[0]:<12} observed={key[1]:<7} n={len(cs):<4} {ranges(cs)}")
    lines.append("")

from collections import Counter
lines.append("Known bad, DB status x observed: " + str(dict(Counter((x[4], x[5]) for x in rows if x[3] == "known"))))
lines.append("New, observed: " + str(dict(Counter(x[5] for x in rows if x[3] == "new"))))
text = "\n".join(lines) + "\n"
with open(os.path.join(outdir, "bad_channels.txt"), "w") as f:
    f.write(text)
print(text)
