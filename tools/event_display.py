"""2D TPC event display (channel vs tick) per TPC and plane, with bad-channel boxes.

Usage: python3 event_display.py <evd.root from dump_event> <chan_plane.txt> <bad_channels.csv> <outdir> [label] [run]
"""
import csv
import os
import sys

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import uproot
from matplotlib import patheffects
from matplotlib.lines import Line2D
from matplotlib.patches import Rectangle

evd_file, map_file, bad_file, outdir = sys.argv[1:5]
label = sys.argv[5] if len(sys.argv) > 5 else "raw (pedestal-subtracted)"
run = sys.argv[6] if len(sys.argv) > 6 else "14907"
os.makedirs(outdir, exist_ok=True)

TPCS = ["EE", "EW", "WE", "WW"]
PLANES = ["Ind1", "Ind2", "Coll"]
ADC_RANGE = 25          # symmetric color scale [ADC]
KNOWN_COLOR = "#ff2a2a"  # red: in the channel-status DB
NEW_COLOR = "#ffffff"    # white: newly observed bad
EMPTY_COLOR = "#00008b"  # dark blue: channels with no data (no wires)

CMAP = matplotlib.colormaps["viridis"].copy()
CMAP.set_bad(EMPTY_COLOR)

cmap = np.loadtxt(map_file, dtype=int)
plane_of = dict(zip(cmap[:, 0], cmap[:, 2]))

bad = {"known": set(), "new": set()}
with open(bad_file) as f:
    for row in csv.DictReader(f):
        bad[row["category"]].add(int(row["channel"]))

t = uproot.open(evd_file)["wf"]
d = t.arrays(["event", "tpc", "channel", "adc"], library="np")
event = int(d["event"][0])
nticks = len(d["adc"][0])


def groups(chans):
    """Consecutive channel runs as (first, last)."""
    chans = sorted(chans)
    if not chans:
        return []
    out, lo, prev = [], chans[0], chans[0]
    for c in chans[1:]:
        if c != prev + 1:
            out.append((lo, prev))
            lo = c
        prev = c
    out.append((lo, prev))
    return out


def draw_panel(ax, tpc, plane):
    sel = [i for i in range(len(d["channel"])) if d["tpc"][i] == tpc and plane_of.get(d["channel"][i], -1) == plane]
    chans = np.array([d["channel"][i] for i in sel])
    lo, hi = chans.min(), chans.max()
    img = np.full((nticks, hi - lo + 1), np.nan, dtype=np.float32)
    for i, c in zip(sel, chans):
        img[:, c - lo] = d["adc"][i]
    im = ax.imshow(img, origin="lower", aspect="auto", cmap=CMAP, vmin=-ADC_RANGE, vmax=ADC_RANGE,
                   extent=(lo - 0.5, hi + 0.5, -0.5, nticks - 0.5), interpolation="antialiased")
    in_panel = set(chans.tolist())
    for cat, color in (("known", KNOWN_COLOR), ("new", NEW_COLOR)):
        for a, b in groups(bad[cat] & in_panel):
            ax.add_patch(Rectangle((a - 0.5, 0), b - a + 1, nticks - 1, fill=False, ec=color, lw=1.2))
    ax.set_title(f"{TPCS[tpc]} {PLANES[plane]}", loc="left", fontsize=11)
    return im


def legend_handles():
    return [Line2D([], [], color=EMPTY_COLOR, lw=6, label="no data (no wires)"),
            Line2D([], [], color=KNOWN_COLOR, lw=2, label="known bad (channel-status DB)"),
            Line2D([], [], color=NEW_COLOR, lw=2, path_effects=[patheffects.withStroke(linewidth=4, foreground="#333333")], label="new bad (DB good; quiet/noisy in this run)")]


# Overview: rows = TPC, columns = plane
widths = [2208, 5600, 5600]
fig, axes = plt.subplots(4, 3, figsize=(32, 26), layout="constrained", gridspec_kw={"width_ratios": widths})
for tpc in range(4):
    for plane in range(3):
        im = draw_panel(axes[tpc, plane], tpc, plane)
        if plane == 0:
            axes[tpc, plane].set_ylabel("tick")
        if tpc == 3:
            axes[tpc, plane].set_xlabel("channel")
fig.colorbar(im, ax=axes, shrink=0.4, label="ADC")
fig.legend(handles=legend_handles(), loc="outside upper right", ncol=3, frameon=False, fontsize=12)
fig.suptitle(f"Run {run} event {event}, {label} waveforms", x=0.02, ha="left", fontsize=16)
fig.savefig(os.path.join(outdir, f"evd_{event}_all.png"), dpi=90, bbox_inches="tight")
plt.close(fig)

# One higher-resolution figure per TPC
for tpc in range(4):
    fig, axes = plt.subplots(3, 1, figsize=(26, 24), layout="constrained")
    for plane in range(3):
        im = draw_panel(axes[plane], tpc, plane)
        axes[plane].set_ylabel("tick")
    axes[-1].set_xlabel("channel")
    fig.colorbar(im, ax=axes, shrink=0.5, label="ADC")
    fig.legend(handles=legend_handles(), loc="outside upper right", ncol=3, frameon=False, fontsize=12)
    fig.suptitle(f"Run {run} event {event}, TPC {TPCS[tpc]}, {label} waveforms", x=0.02, ha="left", fontsize=16)
    fig.savefig(os.path.join(outdir, f"evd_{event}_{TPCS[tpc]}.png"), dpi=110, bbox_inches="tight")
    plt.close(fig)

print(f"Wrote event displays for event {event} to {outdir}")
