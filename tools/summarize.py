"""Summarize per-channel TPC waveform RMS / max amplitude from wvf_stats output.

Usage: python3 summarize.py <stats.root> <chan_plane.txt> <outdir>
"""
import os
import sys

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import uproot

stats_file, map_file, outdir = sys.argv[1:4]
os.makedirs(outdir, exist_ok=True)

TPCS = ["EE", "EW", "WE", "WW"]
PLANES = ["Ind1", "Ind2", "Coll"]
COLORS = ["#2a78d6", "#eb6834", "#1baf7a"]  # plane slots, fixed order
DEAD_RMS = 0.5       # ADC, truncated RMS on raw waveform
NOISY_FACTOR = 2.0   # x median truncated RMS of the same TPC/plane
BIG_AMP = 2000       # ADC from median, close to 12-bit range

cmap = np.loadtxt(map_file, dtype=int)
plane_of = np.full(cmap[:, 0].max() + 1, -1)
plane_of[cmap[:, 0]] = cmap[:, 2]

d = uproot.open(stats_file)["wvf"].arrays(library="np")
nevt = len(np.unique(d["event"]))
print(f"Events: {nevt}, run {np.unique(d['run'])}")

lines = []
flagged = []
per_chan = {}
for raw in (1, 0):
    sel = d["raw"] == raw
    ch = d["channel"][sel]
    order = np.argsort(ch, kind="stable")
    ch = ch[order]
    uch, start = np.unique(ch, return_index=True)
    agg = {}
    for key in ("rms", "rmsTrunc", "maxAbs"):
        v = d[key][sel][order]
        groups = np.split(v, start[1:])
        agg[key + "_med"] = np.array([np.median(g) for g in groups])
        agg[key + "_max"] = np.array([np.max(g) for g in groups])
    tpc = d["tpc"][sel][order][start]
    plane = plane_of[uch]
    per_chan[raw] = dict(channel=uch, tpc=tpc, plane=plane, **agg)

label = {1: "raw (pedestal-subtracted)", 0: "noise-filtered"}
hdr = f"{'waveform':<26}{'TPC':<5}{'plane':<6}{'nch':>6}{'medRMS':>8}{'medTrRMS':>9}{'medMax':>8}{'p99Max':>8}{'maxMax':>8}{'dead':>6}{'noisy':>7}{'big':>5}"
lines.append(hdr)
lines.append("-" * len(hdr))
for raw in (1, 0):
    c = per_chan[raw]
    for t in range(4):
        for p in range(3):
            m = (c["tpc"] == t) & (c["plane"] == p)
            if not m.any():
                continue
            tr = c["rmsTrunc_med"][m]
            ref = np.median(tr)
            dead = tr < DEAD_RMS
            noisy = tr > NOISY_FACTOR * ref
            big = c["maxAbs_max"][m] >= BIG_AMP
            lines.append(
                f"{label[raw]:<26}{TPCS[t]:<5}{PLANES[p]:<6}{m.sum():>6}"
                f"{np.median(c['rms_med'][m]):>8.2f}{ref:>9.2f}"
                f"{np.median(c['maxAbs_med'][m]):>8.1f}{np.percentile(c['maxAbs_max'][m], 99):>8.1f}"
                f"{c['maxAbs_max'][m].max():>8.0f}{dead.sum():>6}{noisy.sum():>7}{big.sum():>5}"
            )
            for i in np.where(m)[0][dead | noisy | big]:
                why = ",".join(n for n, f in (("dead", dead), ("noisy", noisy), ("big", big))
                               if f[np.where(m)[0] == i][0])
                flagged.append((label[raw], TPCS[t], PLANES[p], c["channel"][i],
                                c["rms_med"][i], c["rmsTrunc_med"][i], c["maxAbs_max"][i], why))
    lines.append("")

summary = "\n".join(lines)
summary += (f"\nPer-channel values are medians over {nevt} events (maxMax/p99Max/big use the max over events)."
            f"\nUnconnected channels (no wires) excluded. dead: trunc RMS < {DEAD_RMS} ADC;"
            f" noisy: trunc RMS > {NOISY_FACTOR}x TPC/plane median; big: |max| >= {BIG_AMP} ADC.\n")
print(summary)
with open(os.path.join(outdir, "summary.txt"), "w") as f:
    f.write(summary)
with open(os.path.join(outdir, "flagged_channels.csv"), "w") as f:
    f.write("waveform,tpc,plane,channel,rms_med,rmsTrunc_med,maxAbs_max,flags\n")
    for r in flagged:
        f.write(f"{r[0]},{r[1]},{r[2]},{r[3]},{r[4]:.2f},{r[5]:.2f},{r[6]:.0f},{r[7]}\n")


def vs_channel(key, ylabel, fname, logy=False):
    fig, axes = plt.subplots(2, 1, figsize=(14, 7), sharex=True)
    for ax, raw in zip(axes, (1, 0)):
        c = per_chan[raw]
        for p in range(3):
            m = c["plane"] == p
            # zeros are drawn at the floor so they stay visible on log axes
            ax.plot(c["channel"][m], np.maximum(c[key][m], 0.2), ".", ms=1.5, color=COLORS[p], label=PLANES[p], rasterized=True)
        for b in range(1, 4):
            ax.axvline(b * 13824, color="#999", lw=0.8)
        ax.set_ylabel(ylabel)
        ax.set_title(label[raw], loc="left", fontsize=10)
        if logy:
            ax.set_yscale("log")
        ax.grid(alpha=0.3, lw=0.5)
    axes[0].legend(markerscale=8, ncol=3, loc="upper right", frameon=False)
    for t in range(4):
        axes[1].text((t + 0.5) * 13824, -0.12, TPCS[t], transform=axes[1].get_xaxis_transform(), ha="center")
    axes[1].set_xlabel("channel", labelpad=14)
    fig.tight_layout()
    fig.savefig(os.path.join(outdir, fname), dpi=130)
    plt.close(fig)


vs_channel("rmsTrunc_med", "median truncated RMS [ADC]", "rms_vs_channel.png", logy=True)
vs_channel("rms_med", "median RMS (all ticks) [ADC]", "rmsall_vs_channel.png", logy=True)
vs_channel("maxAbs_max", "max |ADC - median| over events", "maxamp_vs_channel.png", logy=True)

for key, xl, fname, rng in (("rmsTrunc_med", "median truncated RMS [ADC]", "rms_dist.png", (0, 10)),
                            ("maxAbs_max", "max |ADC - median| over events [ADC]", "maxamp_dist.png", (0, 2100))):
    fig, axes = plt.subplots(1, 4, figsize=(16, 4), sharey=True)
    for t, ax in enumerate(axes):
        for raw, ls in ((1, "-"), (0, "--")):
            c = per_chan[raw]
            for p in range(3):
                m = (c["tpc"] == t) & (c["plane"] == p)
                ax.hist(np.clip(c[key][m], *rng), bins=100, range=rng, histtype="step", ls=ls, lw=1.5,
                        color=COLORS[p], label=f"{PLANES[p]} {'raw' if raw else 'filtered'}")
        ax.set_yscale("log")
        ax.set_title(f"TPC {TPCS[t]}")
        ax.set_xlabel(xl)
    axes[0].set_ylabel("channels")
    axes[-1].legend(fontsize=8, frameon=False)
    fig.tight_layout()
    fig.savefig(os.path.join(outdir, fname), dpi=130)
    plt.close(fig)

print(f"Wrote plots/tables to {outdir}; {len(flagged)} flagged channel entries")
