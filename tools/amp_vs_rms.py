"""Peak amplitude vs noise RMS for 32-channel blocks, relative to neighbouring blocks, across runs.

Usage: python3 amp_vs_rms.py [--exclude=list.csv] <chan_plane.txt> <label:stats.root> [<label:stats.root> ...]
--exclude: CSV with a "channel" column; those channels are left out of every block, including neighbours.
Amplitude = 99th percentile of max |ADC - median| (raw) pooled over the block's channels and events
(tracks hit a block in only a few percent of events, so lower percentiles measure noise).
RMS = median over events of truncated RMS (raw), block mean. Neighbours = 4 blocks each side, same plane.
"""
import csv
import sys

import numpy as np
import uproot

BLOCKS = {  # first channel: board half
    4288: "EE06/8 Ind2", 9472: "EE06/8 Coll", 20960: "EW18/7 Ind2", 27296: "EW18/7 Coll",
    21312: "EW20B/8 Ind2", 48768: "WW19/3 Ind2", 55104: "WW19/3 Coll", 33056: "WE10/7 Ind2",
    38240: "WE10/7 Coll", 35264: "WE18/4 Ind2", 40448: "WE18/4 Coll", 44768: "WW05/4 Ind2",
    51104: "WW05/4 Coll", 46432: "WW11/2 Ind2", 52768: "WW11/2 Coll", 13600: "EE20B/3 Coll",
    50080: "WW01B/0 Coll", 5024: "EE09/4 Ind2", 2464: "EE01B/4 Ind2", 8640: "EE04/0 Coll",
}

exclude = set()
for a in [a for a in sys.argv[1:] if a.startswith("--exclude=")]:
    with open(a.split("=", 1)[1]) as f:
        exclude |= {int(r["channel"]) for r in csv.DictReader(f)}
args = [a for a in sys.argv[1:] if not a.startswith("--exclude=")]
mapf, runs = args[0], [a.split(":", 1) for a in args[1:]]
cmap = np.loadtxt(mapf, dtype=int)
plane_of = dict(zip(cmap[:, 0], cmap[:, 2]))


def block_values(stats):
    d = uproot.open(stats)["wvf"].arrays(["channel", "raw", "maxAbs", "rmsTrunc"], library="np")
    r = d["raw"] == 1
    ch = d["channel"][r]
    order = np.argsort(ch, kind="stable")
    uch, start = np.unique(ch[order], return_index=True)
    mx_of = dict(zip(uch, np.split(d["maxAbs"][r][order], start[1:])))
    rms = np.array([np.median(g) for g in np.split(d["rmsTrunc"][r][order], start[1:])])
    rms_of = dict(zip(uch, rms))

    def blk(first):
        p = plane_of[first]
        cs = [c for c in range(first, first + 32) if c in rms_of and plane_of.get(c, -1) == p and c not in exclude]
        if not cs:
            return np.nan, np.nan
        return np.percentile(np.concatenate([mx_of[c] for c in cs]), 99), np.mean([rms_of[c] for c in cs])

    out = {}
    for first in BLOCKS:
        p = plane_of[first]
        nb = [first + 32 * k for k in range(-4, 5) if k and plane_of.get(first + 32 * k, -1) == p]
        a, s = blk(first)
        nv = np.array([blk(n) for n in nb])
        out[first] = (a / np.nanmean(nv[:, 0]), s / np.nanmean(nv[:, 1]))
    return out


res = [(lab, block_values(f)) for lab, f in runs]
print(f"{'block':<13}{'board half':<15}" + "".join(f"{lab + ' amp/RMS':>18}" for lab, _ in res))
for first, name in BLOCKS.items():
    print(f"{first:<13}{name:<15}" + "".join(f"{v[first][0]:>11.2f}/{v[first][1]:<6.2f}" for _, v in res))
