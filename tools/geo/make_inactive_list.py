"""Map the "Not active TPC wires" list (29 Oct 2026) to TPC channel numbers.

Usage: python3 make_inactive_list.py <tpc_channelstatus_data.db> <chan_plane.txt> <out.csv>

Entries are (flange, slot, local channels, category), transcribed from
"Not active wires_Oct_29_2026.pdf". Slot = the database "board" column, ch = "localchannel".
Writes channel,flange,slot,localchannel,category,plane,db_status (plane -1 = no wires).
Entries with no (flange, slot, ch) row in the database (slot 8 of the top corner flanges) are
reported but not written.
"""
import sqlite3
import sys

import numpy as np

R = lambda a, b: list(range(a, b + 1))

# Slide 2: empty, not used channels on the corner chimneys. The PDF says "32 chs" for the WE
# T-flanges but lists the same slots as the other modules (slot 7 ch 0-31, slot 8 ch 0-63).
UNUSED = []
for m in ("EE", "EW", "WE", "WW"):
    UNUSED += [(f"{m}01B", 0, R(0, 31)), (f"{m}20B", 0, R(0, 31))]
    for t in (f"{m}01T", f"{m}20T"):
        UNUSED += [(t, 7, R(0, 31)), (t, 8, R(0, 63))]

ITEMS = [(f, s, c, "not used (corner chimney)") for f, s, c in UNUSED] + [
    # Slide 3: electrically isolated, corner chimneys
    ("EE01B", 6, [9], "isolated"), ("EE20B", 7, [22], "isolated"), ("EE20B", 8, [15], "isolated"),
    ("EE20T", 0, [29], "isolated"), ("EE20T", 3, [32, 36], "isolated"), ("EE20T", 5, [32, 34], "isolated"),
    ("EW01B", 7, [17], "isolated"), ("EW01B", 8, [16], "isolated"), ("WE20B", 7, [18], "isolated"),
    ("WE20B", 8, [21], "isolated"), ("WE20M", 7, [47, 50], "isolated"), ("WW01M", 5, [35], "isolated"),
    ("WW01B", 5, [9], "isolated"), ("WW01B", 7, [12], "isolated"), ("WW01B", 8, [11], "isolated"),
    ("WW20T", 0, [63], "isolated"), ("WW20T", 1, [30], "isolated"),
    # Slide 4: electrically isolated, standard chimneys (dated entries are recent additions)
    ("EW03", 5, [62, 63], "isolated"), ("EE02", 0, [23, 24], "isolated"), ("EE04", 8, [32, 50], "isolated"),
    ("EE05", 0, [14], "isolated"), ("EE06", 5, [16, 20], "isolated"), ("EE06", 7, [57], "isolated"),
    ("EW16", 7, [36, 37], "isolated"), ("EW18", 4, [32, 44], "isolated"), ("EW18", 7, [56, 61], "isolated"),
    ("EW08", 0, [34], "isolated"), ("EW19", 1, [62], "isolated"), ("EW19", 4, [39], "isolated"),
    ("EW19", 7, [41, 45], "isolated"), ("EW19", 8, [39, 40], "isolated"), ("WE02", 0, [7, 24], "isolated"),
    ("WW02", 8, [12], "isolated"), ("WW19", 8, [39, 56], "isolated"),
    ("EW13", 0, [32, 33], "isolated"), ("EE07", 0, R(27, 31), "isolated"), ("EE13", 7, [46], "isolated"),
    ("EE02", 5, [41], "isolated"), ("EE05", 0, [15], "isolated"), ("EE06", 5, [14, 15, 17, 18, 19], "isolated"),
    # Slide 5: not cabled
    ("EW20T", 6, R(17, 31), "not cabled"), ("WW01B", 0, R(32, 63), "not cabled"),
    ("WE20M", 0, R(36, 42), "not cabled"),
    # Slide 5: not responding (29 Aug 2025, 31 Jul 2026, 29 Oct 2026)
    ("EE15", 7, [12], "not responding"), ("EW01M", 6, [51], "not responding"),
    ("EW01T", 0, [60], "not responding"), ("EW20T", 5, [57], "not responding"),
    ("EW04", 5, [38], "not responding"), ("WE01T", 5, [31], "not responding"),
    ("WW01M", 0, [34], "not responding"), ("WW20B", 6, [16], "not responding"),
    ("WW20B", 8, [63], "not responding"),
    ("WE06", 2, [27], "not responding"), ("EW20M", 0, [50], "not responding"),
    ("EW20B", 1, [63], "not responding"), ("WW08", 1, [35], "not responding"),
    ("EE05", 5, [33], "not responding"),
]

db_file, map_file, out = sys.argv[1:4]
STATUS = {0: "disconnected", 1: "dead", 2: "lownoise", 3: "noisy", 4: "good"}
con = sqlite3.connect(f"file:{db_file}?mode=ro", uri=True)
rows = con.execute("select channel, flange, board, localchannel, status from tpc_channelstatus_data_data "
                   "where __iov_id = 12").fetchall()
chan_of = {(f, b, lc): c for c, f, b, lc, _ in rows}
status = {c: s for c, _, _, _, s in rows}
cmap = np.loadtxt(map_file, dtype=int)
plane_of = dict(zip(cmap[:, 0], cmap[:, 2]))

seen, unmapped = {}, {}
for flange, slot, lcs, cat in ITEMS:
    for lc in lcs:
        c = chan_of.get((flange, slot, lc))
        if c is None:
            unmapped.setdefault((flange, slot, cat), []).append(lc)
            continue
        seen.setdefault(c, (flange, slot, lc, cat))  # first category wins (EE13/7/46 is listed twice)

with open(out, "w") as f:
    f.write("channel,flange,slot,localchannel,category,plane,db_status\n")
    for c in sorted(seen):
        fl, sl, lc, cat = seen[c]
        f.write(f"{c},{fl},{sl},{lc},{cat},{plane_of.get(c, -1)},{STATUS.get(status.get(c), 'not in DB')}\n")
print(f"Wrote {len(seen)} channels to {out}")
for (fl, sl, cat), lcs in unmapped.items():
    print(f"  not in database: {fl} slot {sl} ch {min(lcs)}-{max(lcs)} ({cat})")
