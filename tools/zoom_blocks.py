"""Zoomed raw-waveform views around channel blocks, several events side by side."""
import sys
import matplotlib; matplotlib.use("Agg")
import matplotlib.pyplot as plt, numpy as np, uproot
from matplotlib.patches import Rectangle

out = sys.argv[1]; files = sys.argv[2:]
# (label, first, last) of the block under test; view spans +-160 channels
BLOCKS = [("EE Ind2 4288-4319 (DB dead)", 4288, 4319), ("EW Ind2 20960-20991 (DB good)", 20960, 20991),
          ("WE Coll 40448-40479 (DB good)", 40448, 40479), ("WE Ind2 35264-35295 (DB good)", 35264, 35295),
          ("EW Ind2 16544-16575 (DB dead, responds)", 16544, 16575)]
cmap = matplotlib.colormaps["viridis"].copy(); cmap.set_bad("#00008b")
evs = [uproot.open(f)["wf"].arrays(["event", "channel", "adc"], library="np") for f in files]
fig, axes = plt.subplots(len(BLOCKS), len(evs), figsize=(5 * len(evs), 3.6 * len(BLOCKS)), layout="constrained")
for i, (lab, a, b) in enumerate(BLOCKS):
    lo, hi = a - 160, b + 160
    for j, d in enumerate(evs):
        img = np.full((4096, hi - lo + 1), np.nan, np.float32)
        for c, w in zip(d["channel"], d["adc"]):
            if lo <= c <= hi: img[:, c - lo] = w
        ax = axes[i, j]
        im = ax.imshow(img, origin="lower", aspect="auto", cmap=cmap, vmin=-25, vmax=25, extent=(lo - .5, hi + .5, -.5, 4095.5))
        ax.add_patch(Rectangle((a - .5, 0), b - a + 1, 4095, fill=False, ec="#ff2a2a", lw=1.5))
        ax.set_title(f"{lab}\nevent {int(d['event'][0])}", fontsize=9, loc="left")
fig.colorbar(im, ax=axes, shrink=0.3, label="ADC")
fig.savefig(out, dpi=80)
