"""Close-up of single tracks crossing a channel block: image + per-channel peak |ADC| in the tick window."""
import sys
import matplotlib; matplotlib.use("Agg")
import matplotlib.pyplot as plt, numpy as np, uproot

out = sys.argv[1]
stats = sys.argv[2]
# per-channel median truncated RMS over all events (raw waveforms)
s = uproot.open(stats)["wvf"].arrays(["channel", "raw", "rmsTrunc"], library="np")
sel = s["raw"] == 1
order = np.argsort(s["channel"][sel], kind="stable")
uch, first = np.unique(s["channel"][sel][order], return_index=True)
rms_med = dict(zip(uch, [np.median(g) for g in np.split(s["rmsTrunc"][sel][order], first[1:])]))
# (label, block first, last, event file, tick lo, tick hi)
CASES = [("EE Ind2 4288-4319 (DB dead)", 4288, 4319, "evd_30348_raw.root", 700, 1900),
         ("EW Ind2 20960-20991 (DB good)", 20960, 20991, "evd_30105_raw.root", 3200, 3800),
         ("WE Coll 40448-40479 (DB good)", 40448, 40479, "evd_30600_raw.root", 3750, 4000),
         ("WE Ind2 35264-35295 (DB good)", 35264, 35295, "evd_30600_raw.root", 3750, 4050),
         ("EW Ind2 16544-16575 (DB dead)", 16544, 16575, "evd_30411_raw.root", 2700, 3300)]
cache = {}
fig, axes = plt.subplots(3, len(CASES), figsize=(5 * len(CASES), 10.5), layout="constrained",
                         gridspec_kw={"height_ratios": [2, 1, 1]}, sharex="col")
for j, (lab, a, b, f, t0, t1) in enumerate(CASES):
    d = cache.setdefault(f, uproot.open(f)["wf"].arrays(["event", "channel", "adc"], library="np"))
    lo, hi = a - 64, b + 64
    img = np.full((t1 - t0, hi - lo + 1), np.nan, np.float32)
    for c, w in zip(d["channel"], d["adc"]):
        if lo <= c <= hi: img[:, c - lo] = w[t0:t1] - np.median(w)
    ax = axes[0, j]
    ax.imshow(img, origin="lower", aspect="auto", cmap="viridis", vmin=-25, vmax=25, extent=(lo - .5, hi + .5, t0, t1),
              interpolation="nearest")
    ax.axvspan(a - .5, b + .5, fill=False, ec="#ff2a2a", lw=1.5)
    ax.set_title(f"{lab}\nevent {int(d['event'][0])}", fontsize=10, loc="left"); ax.set_ylabel("tick")
    peak = np.nanmax(np.abs(img), axis=0)
    ax = axes[1, j]
    ax.step(np.arange(lo, hi + 1), peak, where="mid", color="#2a78d6", lw=1)
    ax.axvspan(a - .5, b + .5, color="#ff2a2a", alpha=0.12)
    ax.set_ylabel("peak |ADC| in window"); ax.grid(alpha=.3)
    inside = (np.arange(lo, hi + 1) >= a) & (np.arange(lo, hi + 1) <= b)
    ax.text(0.02, 0.95, f"peak in block / outside: {np.nanmedian(peak[inside]) / np.nanmedian(peak[~inside]):.2f}",
            transform=ax.transAxes, va="top", fontsize=9)
    chans = np.arange(lo, hi + 1)
    rr = np.array([rms_med.get(c, np.nan) for c in chans])
    ax = axes[2, j]
    ax.step(chans, rr, where="mid", color="#eb6834", lw=1)
    ax.axvspan(a - .5, b + .5, color="#ff2a2a", alpha=0.12)
    ax.set_ylim(0, np.nanmax(rr) * 1.25)
    ax.text(0.02, 0.95, f"RMS in block / outside: {np.nanmedian(rr[inside]) / np.nanmedian(rr[~inside]):.2f}",
            transform=ax.transAxes, va="top", fontsize=9)
    ax.set_ylabel("noise RMS [ADC]\n(median of 50 events)"); ax.set_xlabel("channel"); ax.grid(alpha=.3)
fig.savefig(out, dpi=90)
