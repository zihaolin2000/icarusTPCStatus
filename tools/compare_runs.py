"""Compare waveform noise, activity and pedestals across runs.

Usage: python3 compare_runs.py <outdir> [run ...]   (default: every run with wvf_stats on persistent)

Per run and TPC/plane (raw, pedestal-subtracted waveforms):
  trRMS   median truncated RMS (noise; should not depend on trigger stream)
  RMS     median full RMS (includes signals)
  excess  median (RMS - trRMS): signal activity
  occ     mean fraction of channels per event with |max| > 5 x their trunc RMS (pulse occupancy)
  dead / noisy counts as in summarize.py
plus median pedestal and pedestal-subtracted sigma from ped_stats.
Writes compare_runs.txt, compare_runs.csv and compare_runs.png.
"""
import csv
import glob
import os
import re
import sys
from datetime import datetime

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import uproot

TOP = "/pnfs/icarus/persistent/users/micarrig/wvfcheck"
HERE = os.path.dirname(os.path.abspath(__file__))
TPCS = ["EE", "EW", "WE", "WW"]
PLANES = ["Ind1", "Ind2", "Coll"]

outdir = sys.argv[1]
os.makedirs(outdir, exist_ok=True)
runs = [int(r) for r in sys.argv[2:]] or sorted({
    int(re.search(r"run(\d+)", p).group(1)) for p in glob.glob(f"{TOP}/wvfcheck_run*/wvf_stats_run*.root")})

cmap = np.loadtxt(f"{HERE}/geo/chan_plane.txt", dtype=int)
plane_of = np.full(cmap[:, 0].max() + 1, -1)
plane_of[cmap[:, 0]] = cmap[:, 2]


def run_info(run):
    """Trigger stream and file date from the decoded input file name."""
    d = f"{TOP}/wvfcheck_run{run}"
    for log in ("decode.log", "decode_all.log"):
        if os.path.exists(f"{d}/{log}"):
            m = re.search(r"fstrm(\w+?)_(\d{8})T", open(f"{d}/{log}").read())
            if m:
                return m.group(1), datetime.strptime(m.group(2), "%Y%m%d")
    return "?", None


rows = []
for run in runs:
    stream, date = run_info(run)
    f = f"{TOP}/wvfcheck_run{run}/wvf_stats_run{run}.root"
    d = uproot.open(f)["wvf"].arrays(["event", "tpc", "raw", "channel", "rms", "rmsTrunc", "maxAbs"], library="np")
    sel = d["raw"] == 1
    d = {k: v[sel] for k, v in d.items()}
    plane = plane_of[d["channel"]]
    ped = {}
    pf = f"{TOP}/wvfcheck_run{run}/ped_run{run}.root"
    if os.path.exists(pf):
        p = uproot.open(pf)["ped"].arrays(["channel", "ped", "sigRaw"], library="np")
        ped = dict(ch=p["channel"], ped=p["ped"], sig=p["sigRaw"], plane=plane_of[p["channel"]])
    for t in range(4):
        for pl in range(3):
            m = (d["tpc"] == t) & (plane == pl)
            if not m.any():
                continue
            ch, ev = d["channel"][m], d["event"][m]
            rms, tr, mx = d["rms"][m], d["rmsTrunc"][m], d["maxAbs"][m]
            uch, inv = np.unique(ch, return_inverse=True)
            # per-channel medians over events
            order = np.argsort(inv, kind="stable")
            starts = np.r_[0, np.flatnonzero(np.diff(inv[order])) + 1]
            chmed = lambda v: np.array([np.median(g) for g in np.split(v[order], starts[1:])])
            tr_c, rms_c = chmed(tr), chmed(rms)
            good = tr_c >= 0.5
            plane_med = np.median(tr_c[good]) if good.any() else np.nan
            hit = (mx > 5 * np.maximum(tr, 0.5))
            occ = np.mean([hit[ev == e].mean() for e in np.unique(ev)])
            row = dict(run=run, date=date.strftime("%Y-%m-%d") if date else "", stream=stream,
                       tpc=TPCS[t], plane=PLANES[pl], nch=len(uch),
                       trRMS=np.median(tr_c), RMS=np.median(rms_c), excess=np.median(rms_c - tr_c),
                       occ=occ, dead=int((~good).sum()), noisy=int((tr_c > 2 * plane_med).sum()))
            if ped:
                pm = np.isin(ped["ch"], uch)
                row["ped"] = np.median(ped["ped"][pm])
                row["pedSig"] = np.median(ped["sig"][pm])
            rows.append(row)
    del d, ped, plane
    print(f"run {run} ({stream}, {date:%Y-%m-%d}) done" if date else f"run {run} done", flush=True)

keys = ["run", "date", "stream", "tpc", "plane", "nch", "trRMS", "RMS", "excess", "occ", "dead", "noisy", "ped", "pedSig"]
with open(f"{outdir}/compare_runs.csv", "w", newline="") as fh:
    w = csv.DictWriter(fh, fieldnames=keys)
    w.writeheader()
    for r in rows:
        w.writerow({k: (f"{r[k]:.4f}" if isinstance(r.get(k), float) else r.get(k, "")) for k in keys})

# Text table: one line per run, collection + Ind2 averaged over TPCs, plus per-run dead/noisy totals
with open(f"{outdir}/compare_runs.txt", "w") as fh:
    hdr = (f"{'run':>6} {'date':<11}{'stream':<20}"
           f"{'trRMS Coll':>11}{'trRMS Ind2':>11}{'trRMS Ind1':>11}"
           f"{'excess Coll':>12}{'occ Coll':>9}{'dead':>6}{'noisy':>6}{'ped Coll':>9}{'pedSig':>8}")
    fh.write(hdr + "\n" + "-" * len(hdr) + "\n")
    for run in runs:
        rr = [r for r in rows if r["run"] == run]
        if not rr:
            continue
        avg = lambda pl, k: np.mean([r[k] for r in rr if r["plane"] == pl and k in r]) if any(
            k in r for r in rr) else np.nan
        fh.write(f"{run:>6} {rr[0]['date']:<11}{rr[0]['stream']:<20}"
                 f"{avg('Coll','trRMS'):>11.3f}{avg('Ind2','trRMS'):>11.3f}{avg('Ind1','trRMS'):>11.3f}"
                 f"{avg('Coll','excess'):>12.3f}{avg('Coll','occ'):>9.4f}"
                 f"{sum(r['dead'] for r in rr):>6}{sum(r['noisy'] for r in rr):>6}"
                 f"{avg('Coll','ped'):>9.1f}{avg('Coll','pedSig'):>8.3f}\n")
    fh.write("\ntrRMS = median truncated RMS (ADC); excess = median(RMS - trRMS); occ = fraction of channels with "
             "|max| > 5 x trRMS per event; values averaged over the 4 TPCs. dead/noisy summed over all planes.\n")

# Plot: metric vs date, marker by stream
metrics = [("trRMS", "trunc RMS [ADC]"), ("excess", "RMS - trunc RMS [ADC]"), ("occ", "pulse occupancy"),
           ("pedSig", "pedestal sigma [ADC]")]
streams = sorted({r["stream"] for r in rows})
markers = dict(zip(streams, ["o", "s", "^", "D", "v"]))
colors = ["#2a78d6", "#eb6834", "#1baf7a"]
fig, axes = plt.subplots(len(metrics), 1, figsize=(11, 3 * len(metrics)), sharex=True)
for ax, (k, lab) in zip(axes, metrics):
    for pi, pl in enumerate(PLANES):
        for s in streams:
            pts = {}
            for r in rows:
                if r["plane"] == pl and r["stream"] == s and k in r and r["date"]:
                    pts.setdefault(r["run"], (r["date"], []))[1].append(r[k])
            if not pts:
                continue
            x = [datetime.strptime(v[0], "%Y-%m-%d") for v in pts.values()]
            y = [np.mean(v[1]) for v in pts.values()]
            ax.scatter(x, y, marker=markers[s], color=colors[pi], s=40,
                       label=f"{pl} {s}" if ax is axes[0] else None, edgecolor="k", linewidth=0.4)
    ax.set_ylabel(lab)
    ax.grid(alpha=0.3)
axes[0].legend(fontsize=7, ncol=3)
axes[-1].set_xlabel("run date")
fig.suptitle("TPC waveform metrics per run (averaged over TPCs)")
fig.tight_layout()
fig.savefig(f"{outdir}/compare_runs.png", dpi=120)
print(f"{outdir}/compare_runs.txt")
