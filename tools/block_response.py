"""Find 32-channel blocks with normal noise but missing signal response (vs neighbouring blocks).

Usage: python3 block_response.py <stats.root> <chan_plane.txt> <db> <out.txt> [all_blocks.csv] [--exclude=list.csv]
--exclude: CSV with a "channel" column (e.g. geo/inactive_channels_20261029.csv); those channels
are left out of every block average, including the neighbours'.
"""
import csv, sqlite3, sys
from collections import Counter
import numpy as np, uproot

excl_args = [a for a in sys.argv[1:] if a.startswith("--exclude=")]
args = [a for a in sys.argv[1:] if not a.startswith("--exclude=")]
stats, mapf, db, out = args[0:4]
all_csv = args[4] if len(args) > 4 else None  # optional: every block's ratios
exclude = set()
for a in excl_args:
    with open(a.split("=", 1)[1]) as f:
        exclude |= {int(r["channel"]) for r in csv.DictReader(f)}
cm = np.loadtxt(mapf, dtype=int); plane = cm[:, 2]
st = dict(sqlite3.connect(f"file:{db}?mode=ro", uri=True).execute(
    "select channel,status from tpc_channelstatus_data_data where __iov_id=12"))
status = np.array([st.get(c, -1) for c in range(len(plane))])
NAMES = {0: "disconnected", 1: "dead", 2: "lownoise", 4: "good"}

d = uproot.open(stats)["wvf"].arrays(["event", "channel", "raw", "rmsTrunc", "maxAbs"], library="np")
r = d["raw"] == 1
ch = d["channel"][r]; order = np.argsort(ch, kind="stable"); u, s0 = np.unique(ch[order], return_index=True)
tr = np.split(d["rmsTrunc"][r][order], s0[1:]); mx = np.split(d["maxAbs"][r][order], s0[1:])
rms = np.zeros(len(plane)); occ = np.zeros(len(plane))
for c, t, m in zip(u, tr, mx):
    rms[c] = np.median(t)
    k = 8 if plane[c] == 2 else 5      # signal threshold in units of the channel's own noise
    occ[c] = np.mean(m > k * rms[c]) if rms[c] > 0 else 0

TPCS = ["EE", "EW", "WE", "WW"]; P = ["Ind1", "Ind2", "Coll"]
blocks = []
for b in range(len(plane) // 32):
    c = np.arange(b * 32, b * 32 + 32); w = c[plane[c] >= 0]
    if len(w) < 16: continue
    p = Counter(plane[w]).most_common(1)[0][0]; w = w[plane[w] == p]
    u = w[~np.isin(w, list(exclude))]  # channels used in the averages
    blocks.append(dict(first=w[0], last=w[-1], plane=p, tpc=w[0] // 13824,
                       rms=rms[u].mean() if len(u) else np.nan, occ=occ[u].mean() if len(u) else np.nan,
                       db=NAMES[Counter(status[w]).most_common(1)[0][0]]))
lines = [f"{'tpc':<4}{'plane':<6}{'channels':<14}{'RMS/nbr':>8}{'signal/nbr':>11}  DB   (neighbours = 4 blocks each side, same plane)"]
for i, bl in enumerate(blocks):
    nb = [x for x in blocks[max(0, i - 4):i + 5] if x is not bl and x["plane"] == bl["plane"] and x["tpc"] == bl["tpc"]]
    if len(nb) < 6 or np.isnan(bl["occ"]): continue
    nb = [x for x in nb if not np.isnan(x["occ"])]  # fully excluded neighbours drop out
    with np.errstate(invalid="ignore", divide="ignore"):
        pass           # skip plane edges (short wires, few tracks)
    ro = bl["rms"] / np.median([x["rms"] for x in nb]); so = bl["occ"] / max(np.median([x["occ"] for x in nb]), 1e-6)
    bl.update(rms_ratio=ro, occ_ratio=so)
    if so < 0.35 or (bl["db"] != "good" and ro > 0.7):
        lines.append(f"{TPCS[bl['tpc']]:<4}{P[bl['plane']]:<6}{bl['first']}-{bl['last']:<8}{ro:>8.2f}{so:>11.2f}  {bl['db']}"
                     + ("   <-- normal noise, no signal" if so < 0.35 and ro > 0.7 else ""))
open(out, "w").write("\n".join(lines) + "\n"); print("\n".join(lines))
if all_csv:
    with open(all_csv, "w") as f:
        f.write("first,last,tpc,plane,db,rms_ratio,occ_ratio\n")
        for bl in blocks:
            f.write(f"{bl['first']},{bl['last']},{TPCS[bl['tpc']]},{P[bl['plane']]},{bl['db']},"
                    f"{bl.get('rms_ratio', float('nan')):.2f},{bl.get('occ_ratio', float('nan')):.2f}\n")
