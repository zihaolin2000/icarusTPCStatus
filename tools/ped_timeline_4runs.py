"""Pedestal of problem blocks vs neighbouring boards, and a good/bad timeline per board.

Usage: /usr/bin/python3 ped_timeline.py <outdir>
Inputs (fixed paths below): ped_run*.root (ped_stats), wvf_stats_run*.root (wvf_stats), the
channel-status DB, geo/chan_plane.txt and geo/inactive_channels_20261029.csv.

Baseline = -GetPedestal() of the RAW digit (the decoder's per-event fit), median over events.
Neighbours = 4 blocks of 32 channels on each side in the same plane, listed not-active channels left out.
Coherent noise = sqrt(sigRaw^2 - sigFilt^2), the part the coherent-noise filter removes.
Amplitude and RMS ratios use the same definition as amp_vs_rms.py.
"""
import csv
import datetime as dt
import os
import sqlite3
import sys

import matplotlib
matplotlib.use("Agg")
import matplotlib.dates as mdates
import matplotlib.pyplot as plt
import numpy as np
import uproot

TOP = "/pnfs/icarus/persistent/users/micarrig/wvfcheck"  # decoded data and stats files
HERE = "/exp/icarus/app/users/micarrig/runCo/test/tools"  # geo/ files
RUNS = [  # run, wvf_stats file, ped_stats file
    (13821, f"{TOP}/wvfcheck_run13821/wvf_stats_run13821.root", f"{TOP}/wvfcheck_run13821/ped_run13821.root"),
    (14286, f"{TOP}/wvfcheck_run14286/wvf_stats_run14286.root", f"{TOP}/wvfcheck_run14286/ped_run14286.root"),
    (14311, f"{TOP}/wvfcheck_run14311/wvf_stats_run14311.root", f"{TOP}/wvfcheck_run14311/ped_run14311.root"),
    (14907, f"{TOP}/wvfcheck_run14907/wvf_stats_run14907.root", f"{TOP}/wvfcheck_run14907/ped_run14907.root"),
]
DB = ("/cvmfs/icarus.opensciencegrid.org/products/icarus/icarus_data/v10_21_00/"
      "icarus_data/database/tpc_channelstatus_data.db")

# First channel of each 32-channel block -> board, plane. Every block flagged in any of our runs,
# by the DB or by the not-active list.
BLOCKS = {
    4288: ("EE06/8", "Ind2"), 9472: ("EE06/8", "Coll"),
    2464: ("EE01B/4", "Ind2"), 8640: ("EE04/0", "Coll"), 5024: ("EE09/4", "Ind2"),
    13600: ("EE20B/3", "Coll"),
    16544: ("EW03/4", "Ind2"),
    20960: ("EW18/7", "Ind2"), 27296: ("EW18/7", "Coll"),
    21312: ("EW20B/8 0-31", "Ind2"), 21568: ("EW20B/8 32-63", "Ind2"),
    30496: ("WE01B/8", "Ind2"),
    33056: ("WE10/7", "Ind2"), 38240: ("WE10/7", "Coll"),
    35264: ("WE18/4", "Ind2"), 40448: ("WE18/4", "Coll"),
    49792: ("WW01B/1", "Coll"), 50080: ("WW01B/0", "Coll"),
    44768: ("WW05/4", "Ind2"), 51104: ("WW05/4", "Coll"),
    46432: ("WW11/2", "Ind2"), 52768: ("WW11/2", "Coll"),
    48768: ("WW19/3", "Ind2"), 55104: ("WW19/3", "Coll"),
}
# DB timeline facts (from the DB file and the release notes worked out earlier)
IOV_START = {9: dt.datetime(1970, 1, 1), 10: dt.datetime(2022, 12, 20), 11: dt.datetime(2024, 10, 21),
             12: dt.datetime(2024, 12, 10)}
V4R0_CREATED = dt.datetime(2025, 11, 11)
PROD_V4R0 = dt.datetime(2026, 7, 3)        # first release (v10_20_09p01) using v4r0
LIST_DATE = dt.datetime(2026, 10, 29)      # not-active wires list
T0, T1 = dt.datetime(2025, 8, 1), dt.datetime(2026, 12, 15)

# Status colours (dataviz reference status palette); text marks carry the meaning too
C_GOOD, C_WARN, C_SERIOUS, C_CRIT = "#0ca30c", "#fab219", "#ec835a", "#d03b3b"
RUNCOL = ["#2a78d6", "#eb6834", "#1baf7a", "#6250d6"]  # categorical slots 1,2,3,7 (one per run)
INK, INK2, GRID = "#0b0b0b", "#5f5e58", "#e1e0d9"


def plane_map():
    cm = np.loadtxt(f"{HERE}/geo/chan_plane.txt", dtype=int)
    return dict(zip(cm[:, 0], cm[:, 2]))


def listed_channels():
    with open(f"{HERE}/geo/inactive_channels_20261029.csv") as f:
        return {int(r["channel"]) for r in csv.DictReader(f)}


def db_status():
    """{iov: {channel: status}} for the v4r0 IOVs, and the v3r4 status (IOV 7)."""
    con = sqlite3.connect(f"file:{DB}?mode=ro", uri=True)
    out = {}
    for iov in (7, 9, 10, 11, 12):
        out[iov] = dict(con.execute(
            "select channel, status from tpc_channelstatus_data_data where __iov_id = ?", (iov,)))
    return out


def per_channel(arr, ch):
    """Median over events of arr per channel -> dict."""
    order = np.argsort(ch, kind="stable")
    u, start = np.unique(ch[order], return_index=True)
    return dict(zip(u, [np.median(g) for g in np.split(arr[order], start[1:])]))


def neighbours(first, plane_of):
    p = plane_of[first]
    return [first + 32 * k for k in range(-4, 5) if k and plane_of.get(first + 32 * k, -1) == p]


def main():
    outdir = sys.argv[1]
    os.makedirs(outdir, exist_ok=True)
    plane_of, listed, dbs = plane_map(), listed_channels(), db_status()

    res = {}       # run -> {first: dict of numbers}
    profiles = {}  # run -> {channel: baseline}
    dates = {}
    for run, wvf, ped in RUNS:
        p = uproot.open(ped)["ped"].arrays(["channel", "ped", "sigRaw", "sigFilt", "timeSec"], library="np")
        dates[run] = dt.datetime.utcfromtimestamp(int(np.median(p["timeSec"])))
        ch = p["channel"]
        base = per_channel(-p["ped"], ch)
        coh = per_channel(np.sqrt(np.clip(p["sigRaw"] ** 2 - np.clip(p["sigFilt"], 0, None) ** 2, 0, None)), ch)
        profiles[run] = base

        w = uproot.open(wvf)["wvf"].arrays(["channel", "raw", "maxAbs", "rmsTrunc"], library="np")
        r = w["raw"] == 1
        wc = w["channel"][r]
        order = np.argsort(wc, kind="stable")
        u, start = np.unique(wc[order], return_index=True)
        mx = dict(zip(u, np.split(w["maxAbs"][r][order], start[1:])))
        rms = per_channel(w["rmsTrunc"][r], wc)

        def chans(first, own):
            pl = plane_of[first]
            return [c for c in range(first, first + 32)
                    if c in base and plane_of.get(c, -1) == pl and (own or c not in listed)]

        out = {}
        for first in BLOCKS:
            own = chans(first, True)
            nb = [c for n in neighbours(first, plane_of) for c in chans(n, False)]
            nb_base = np.median([base[c] for c in nb])
            d = {"dbase": np.median([base[c] for c in own]) - nb_base,
                 "spread": np.std([base[c] for c in own]),
                 "nb_spread": np.std([base[c] for c in nb]),
                 "coh": np.mean([coh[c] for c in own]) / np.mean([coh[c] for c in nb]),
                 "dbgood": all(dbs[12].get(c, 4) == 4 for c in own)}
            # amplitude and RMS ratios as in amp_vs_rms.py (listed channels excluded everywhere)
            ownx = [c for c in own if c not in listed and c in mx]
            nbx = {n: [c for c in chans(n, False) if c in mx] for n in neighbours(first, plane_of)}
            if ownx:
                a = np.percentile(np.concatenate([mx[c] for c in ownx]), 99)
                na = np.nanmean([np.percentile(np.concatenate([mx[c] for c in v]), 99) for v in nbx.values() if v])
                s = np.mean([rms[c] for c in ownx])
                ns = np.nanmean([np.mean([rms[c] for c in v]) for v in nbx.values() if v])
                d["amp"], d["rms"] = a / na, s / ns
            else:
                d["amp"] = d["rms"] = np.nan
            d["nlisted"] = sum(c in listed for c in range(first, first + 32))
            out[first] = d
        res[run] = out
        print(f"run {run}: {dates[run]:%Y-%m-%d}")

    write_table(outdir, res, dates)
    plot_profiles(outdir, profiles, plane_of, listed, dates)
    plot_timeline(outdir, res, dates, dbs)


def write_table(outdir, res, dates):
    runs = list(res)
    with open(f"{outdir}/ped_neighbors.txt", "w") as f:
        f.write("Baseline vs neighbouring boards (4 blocks each side, same plane).\n"
                "dBase = block median baseline - neighbour median (ADC); spread = std of channel baselines in the block\n"
                "(neighbour value in brackets); coh = coherent noise / neighbours (n/a: DB-masked, filter zeroes it);\n"
                "amp, rms = signal amplitude and noise RMS / neighbours (amp_vs_rms.py definition).\n\n")
        f.write(f"{'block':>6} {'board':<14}{'plane':<6}" + "".join(
            f"| {r} ({dates[r]:%Y-%m-%d})".ljust(44) for r in runs) + "\n")
        f.write(" " * 26 + "".join(f"| {'dBase':>6} {'spread':>11} {'coh':>5} {'amp':>5} {'rms':>5}    " for _ in runs) + "\n")
        with open(f"{outdir}/ped_neighbors.csv", "w", newline="") as fc:
            cw = csv.writer(fc)
            cw.writerow(["first", "board", "plane", "run", "date", "dbase", "spread", "nb_spread", "coh", "amp", "rms", "db_good", "nlisted"])
            for first, (board, plane) in BLOCKS.items():
                line = f"{first:>6} {board:<14}{plane:<6}"
                for r in runs:
                    d = res[r][first]
                    coh = f"{d['coh']:5.2f}" if d["dbgood"] else "  n/a"
                    line += (f"| {d['dbase']:+6.1f} {d['spread']:4.1f}({d['nb_spread']:4.1f}) {coh} "
                             f"{d['amp']:5.2f} {d['rms']:5.2f}    ")
                    cw.writerow([first, board, plane, r, f"{dates[r]:%Y-%m-%d}", f"{d['dbase']:.2f}", f"{d['spread']:.2f}",
                                 f"{d['nb_spread']:.2f}", f"{d['coh']:.3f}" if d["dbgood"] else "",
                                 f"{d['amp']:.3f}", f"{d['rms']:.3f}", int(d["dbgood"]), d["nlisted"]])
                f.write(line + "\n")
    print(f"{outdir}/ped_neighbors.txt")


def plot_profiles(outdir, profiles, plane_of, listed, dates):
    n = len(BLOCKS)
    ncol = 4
    nrow = (n + ncol - 1) // ncol
    fig, axs = plt.subplots(nrow, ncol, figsize=(4.2 * ncol, 2.3 * nrow), sharex=True)
    for ax, (first, (board, plane)) in zip(axs.flat, BLOCKS.items()):
        nb = [c for nbk in neighbours(first, plane_of) for c in range(nbk, nbk + 32) if c not in listed]
        x = np.arange(first - 128, first + 160)
        ax.axvspan(0, 31, color="#f3d9d9", lw=0)
        for b in range(-128, 160, 32):
            ax.axvline(b - 0.5, color=GRID, lw=0.6, zorder=0)
        for i, (run, base) in enumerate(profiles.items()):
            ref = np.median([base[c] for c in nb if c in base])
            y = np.array([base.get(c, np.nan) - ref if plane_of.get(c, -1) == plane_of[first] else np.nan for c in x])
            ax.plot(x - first, y, color=RUNCOL[i], lw=1.2, label=f"run {run} ({dates[run]:%b %Y})")
        ax.set_title(f"{board} {plane}  (ch {first}-{first + 31})", fontsize=9, color=INK)
        ax.tick_params(labelsize=7, colors=INK2)
        for s in ("top", "right"):
            ax.spines[s].set_visible(False)
        ax.set_ylim(-40, 40)
    for ax in axs.flat[n:]:
        ax.axis("off")
    for ax in axs[-1]:
        ax.set_xlabel("channel - first channel of block", fontsize=8, color=INK2)
    for ax in axs[:, 0]:
        ax.set_ylabel("baseline - nbr (ADC)", fontsize=8, color=INK2)
    h, l = axs.flat[0].get_legend_handles_labels()
    fig.legend(h, l, loc="upper center", bbox_to_anchor=(0.5, 0.975), ncol=4, frameon=False, fontsize=9)
    fig.suptitle("Baseline of each problem block (shaded) and the 4 blocks on each side, relative to the neighbours' median",
                 y=0.995, fontsize=11, color=INK)
    fig.tight_layout(rect=(0, 0, 1, 0.955))
    fig.savefig(f"{outdir}/ped_neighbors.png", dpi=130)
    print(f"{outdir}/ped_neighbors.png")


def classify(d):
    """Data verdict for one block in one run -> (mark, colour, short text)."""
    if np.isnan(d["amp"]):
        return "x", C_CRIT, "flat"
    if d["rms"] < 0.15:
        return "x", C_CRIT, "flat"
    if d["rms"] > 1.3:
        return "N", C_SERIOUS, f"RMS×{d['rms']:.1f}"
    if d["amp"] < 0.5:
        return "x", C_CRIT, f"{d['amp']:.2f}"
    if d["amp"] < 0.7:
        return "!", C_WARN, f"{d['amp']:.2f}"
    return "ok", C_GOOD, f"{d['amp']:.2f}"


def plot_timeline(outdir, res, dates, dbs):
    rows = list(BLOCKS.items())
    fig, ax = plt.subplots(figsize=(13, 0.5 * len(rows) + 2.2))
    yl = []
    for i, (first, (board, plane)) in enumerate(rows):
        y = len(rows) - 1 - i
        yl.append((y, f"{board}  {plane}  ({first})"))
        chs = range(first, first + 32)

        # DB status per v4r0 IOV (majority of the block's channels)
        def st(iov):
            v = [dbs[iov].get(c, 4) for c in chs]
            return max(set(v), key=v.count)
        segs = [(IOV_START[10], IOV_START[11], st(10)), (IOV_START[11], IOV_START[12], st(11)),
                (IOV_START[12], T1, st(12))]
        for a, b, s in segs:
            a, b = max(a, T0), min(b, T1)
            if b <= a:
                continue
            if s == 4:
                continue
            col = "#3a3a38" if s in (1, 2, 3) else "white"
            ax.barh(y, (b - a).days, left=a, height=0.5, color=col, edgecolor="#3a3a38", lw=0.8, zorder=1)
            # hatched where v4r0 says bad but production still used v3r4 (good)
            v3 = max(set([dbs[7].get(c, 4) for c in chs]), key=[dbs[7].get(c, 4) for c in chs].count)
            if s in (1, 2, 3) and v3 == 4:
                hb = min(b, PROD_V4R0)
                ax.barh(y, (hb - a).days, left=a, height=0.5, color="#bdbcb5", edgecolor="#3a3a38",
                        hatch="////", lw=0.8, zorder=1)
        if st(12) != 4:
            since = ("since start" if st(9) != 4 else "since 2022-12" if st(10) != 4
                     else "since 2024-10" if st(11) != 4 else "since 2024-12")
            ax.text(T0 + dt.timedelta(days=6), y, since, va="center", fontsize=7,
                    color="white" if st(12) != 0 else INK, zorder=3,
                    bbox=dict(boxstyle="square,pad=0.15", fc="#3a3a38" if st(12) != 0 else "white", ec="none"))
        # not-active list
        nl = sum(c in listed_set for c in chs)
        ax.text(1.01, y, f"{nl} ch" if nl else "-", transform=ax.get_yaxis_transform(), va="center",
                fontsize=8, color=INK if nl else INK2)
        # our data
        for k, run in enumerate(res):
            m, col, txt = classify(res[run][first])
            sym = {"x": "X", "!": "^", "ok": "o", "N": "s"}[m]
            ax.plot(dates[run], y, marker=sym, ms=9, color=col, mec="white", mew=0.8, zorder=5)
            ax.text(dates[run], y + (0.42 if k == 2 else -0.42), txt, ha="center", va="center", fontsize=6.5, color=INK2, zorder=5)
    for x, lab in [(V4R0_CREATED, "v4r0 DB tag created\n2025-11-11"), (PROD_V4R0, "releases switch\nto v4r0 2026-07-03"),
                   (LIST_DATE, "not-active\nlist")]:
        ax.axvline(x, color=INK2, lw=0.8, ls="--", zorder=0)
        ax.text(x, len(rows) - 0.2, lab, ha="center", va="bottom", fontsize=7.5, color=INK2)
    for k, run in enumerate(res):
        ax.axvline(dates[run], color=GRID, lw=3, zorder=0)
        ax.text(dates[run], -1.0, f"{run}\n{dates[run]:%b %d}", ha="right" if k == 1 else ("left" if k == 2 else "center"),
                va="top", fontsize=7.5, color=INK2)
    ax.text(1.01, len(rows) - 0.3, "on not-active\nlist (29 Oct)", transform=ax.get_yaxis_transform(),
            va="bottom", fontsize=7.5, color=INK2)
    ax.set_yticks([y for y, _ in yl])
    ax.set_yticklabels([t for _, t in yl], fontsize=8, color=INK)
    ax.set_ylim(-2.0, len(rows) + 0.9)
    ax.set_xlim(T0, T1)
    ax.xaxis.set_major_locator(mdates.MonthLocator(bymonth=(1, 3, 5, 7, 9, 11)))
    ax.xaxis.set_major_formatter(mdates.DateFormatter("%Y-%m"))
    ax.tick_params(axis="x", labelsize=8, colors=INK2)
    for s in ("top", "right", "left"):
        ax.spines[s].set_visible(False)
    ax.tick_params(axis="y", length=0)
    from matplotlib.lines import Line2D
    from matplotlib.patches import Patch
    leg = [Line2D([], [], marker="o", ls="", color=C_GOOD, ms=8, label="data: signal OK (amp/nbr >= 0.7)"),
           Line2D([], [], marker="^", ls="", color=C_WARN, ms=8, label="data: weak (0.5-0.7)"),
           Line2D([], [], marker="X", ls="", color=C_CRIT, ms=8, label="data: no signal (< 0.5) or flat"),
           Line2D([], [], marker="s", ls="", color=C_SERIOUS, ms=8, label="data: noisy (RMS/nbr > 1.3)"),
           Patch(facecolor="#3a3a38", label="DB v4r0: dead/low-noise (masked)"),
           Patch(facecolor="#bdbcb5", hatch="////", edgecolor="#3a3a38", label="DB v4r0 dead, but production used v3r4 (good)"),
           Patch(facecolor="white", edgecolor="#3a3a38", label="DB: disconnected (not masked)")]
    ax.legend(handles=leg, loc="upper center", bbox_to_anchor=(0.5, -0.06), ncol=4, frameon=False, fontsize=7.5)
    ax.set_title("Problem boards: channel-status DB vs what our data shows (number under a marker = signal amplitude / neighbours)",
                 fontsize=10, color=INK, loc="left")
    fig.tight_layout()
    fig.savefig(f"{outdir}/board_timeline.png", dpi=140)
    print(f"{outdir}/board_timeline.png")


listed_set = listed_channels()

if __name__ == "__main__":
    main()
