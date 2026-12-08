"""Problem boards across all runs: signal score, amplitude/RMS, baseline and coherent noise vs
neighbouring boards, and a good/bad timeline per board.

Usage: python3 ped_timeline.py <outdir> [run ...]   (default: every run on persistent with both
wvf_stats_run<run>.root and ped_run<run>.root)

Per run and problem block (all ratios are to the 4 blocks on each side in the same plane; channels
on the 29 Oct 2026 not-active list are left out, except for the block's own baseline/coherent noise):
  score  signal score = hit occupancy / neighbours (block_response.py, results/blocks_all_excl.csv)
  amp    99th-percentile peak |ADC| / neighbours (amp_vs_rms.py definition)
  rms    truncated RMS / neighbours
  dbase  median baseline - neighbours' median (ADC); baseline = -GetPedestal() of the RAW digit
  coh    coherent noise sqrt(sigRaw^2 - sigFilt^2) / neighbours (n/a on DB-masked blocks)
Outputs: board_scores.txt (the note's tables, one column per run), ped_neighbors.csv,
ped_neighbors.png (baseline profiles), board_timeline.png (DB status vs data per run).
"""
import csv
import datetime as dt
import glob
import os
import re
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
WHOLE_BLOCK_LISTED = {50080}  # whole block on the not-active list: use scores without the exclusion

# DB timeline facts (from the DB file and the release notes worked out earlier)
IOV_START = {9: dt.datetime(1970, 1, 1), 10: dt.datetime(2022, 12, 20), 11: dt.datetime(2024, 10, 21),
             12: dt.datetime(2024, 12, 10)}
V4R0_CREATED = dt.datetime(2025, 11, 11)
PROD_V4R0 = dt.datetime(2026, 7, 3)        # first release (v10_20_09p01) using v4r0
LIST_DATE = dt.datetime(2026, 10, 29)      # not-active wires list
# DAQ software changes seen in the raw-file metadata (first physics run on each version)
DAQ_CHANGES = [(dt.datetime(2026, 3, 19), "DAQ v2_0_00\ntrial"), (dt.datetime(2026, 4, 16), "DAQ v2_01_00"),
               (dt.datetime(2026, 6, 30), "DAQ v2_02_00"), (dt.datetime(2026, 10, 1), "Run 6\nDAQ v2_3_1")]
T0, T1 = dt.datetime(2025, 9, 15), dt.datetime(2026, 11, 30)

# Status colours (dataviz reference status palette); text marks carry the meaning too
C_GOOD, C_WARN, C_SERIOUS, C_CRIT, C_NODATA = "#0ca30c", "#fab219", "#ec835a", "#d03b3b", "#9a9991"
INK, INK2, GRID = "#0b0b0b", "#5f5e58", "#e1e0d9"


def find_runs(requested):
    have = sorted({int(re.search(r"run(\d+)\.root", p).group(1))
                   for p in glob.glob(f"{TOP}/wvfcheck_run*/ped_run*.root")
                   if os.path.exists(p.replace("ped_run", "wvf_stats_run"))})
    return [r for r in (requested or have) if r in have]


def run_meta(run):
    """(stream, DAQ version) from the input file path in the decode log."""
    for log in ("decode.log", "decode_all.log"):
        f = f"{TOP}/wvfcheck_run{run}/{log}"
        if os.path.exists(f):
            m = re.search(r"/raw/\w+/(v[\d_]+)/.*fstrm(\w+?)_\d{8}T", open(f).read())
            if m:
                s = m.group(2)
                s = ("MBcal" if "CALIB" in s else "MB" if "MINBIAS" in s else "MJ") + ("" if "OffBeam" in s else "-on")
                return s, m.group(1)
    return "?", "?"


def plane_map():
    cm = np.loadtxt(f"{HERE}/geo/chan_plane.txt", dtype=int)
    return dict(zip(cm[:, 0], cm[:, 2]))


def listed_channels():
    with open(f"{HERE}/geo/inactive_channels_20261029.csv") as f:
        return {int(r["channel"]) for r in csv.DictReader(f)}


def db_status():
    """{iov: {channel: status}} for the v4r0 IOVs, and the v3r4 status (IOV 7)."""
    con = sqlite3.connect(f"file:{DB}?mode=ro", uri=True)
    return {iov: dict(con.execute("select channel, status from tpc_channelstatus_data_data where __iov_id = ?",
                                  (iov,))) for iov in (7, 9, 10, 11, 12)}


def per_channel(arr, ch):
    """Median over events of arr per channel -> dict."""
    order = np.argsort(ch, kind="stable")
    u, start = np.unique(ch[order], return_index=True)
    return dict(zip(u, [np.median(g) for g in np.split(arr[order], start[1:])]))


def neighbours(first, plane_of):
    p = plane_of[first]
    return [first + 32 * k for k in range(-4, 5) if k and plane_of.get(first + 32 * k, -1) == p]


def signal_scores(run):
    """Signal score per block from block_response.py output (with / without the exclusion)."""
    out = {}
    for name, key in (("blocks_all_excl.csv", "excl"), ("blocks_all.csv", "all")):
        f = f"{TOP}/wvfcheck_run{run}/results/{name}"
        if os.path.exists(f):
            out[key] = {int(r["first"]): float(r["occ_ratio"]) for r in csv.DictReader(open(f))}
    return out


def main():
    outdir = sys.argv[1]
    os.makedirs(outdir, exist_ok=True)
    runs = find_runs([int(r) for r in sys.argv[2:]])
    plane_of, listed, dbs = plane_map(), listed_channels(), db_status()

    res, profiles, dates, meta = {}, {}, {}, {}
    for run in runs:
        p = uproot.open(f"{TOP}/wvfcheck_run{run}/ped_run{run}.root")["ped"].arrays(
            ["channel", "ped", "sigRaw", "sigFilt", "timeSec"], library="np")
        dates[run] = dt.datetime.utcfromtimestamp(int(np.median(p["timeSec"])))
        meta[run] = run_meta(run)
        ch = p["channel"]
        base = per_channel(-p["ped"], ch)
        coh = per_channel(np.sqrt(np.clip(p["sigRaw"] ** 2 - np.clip(p["sigFilt"], 0, None) ** 2, 0, None)), ch)
        profiles[run] = base
        del p

        w = uproot.open(f"{TOP}/wvfcheck_run{run}/wvf_stats_run{run}.root")["wvf"].arrays(
            ["channel", "raw", "maxAbs", "rmsTrunc"], library="np")
        r = w["raw"] == 1
        wc = w["channel"][r]
        order = np.argsort(wc, kind="stable")
        u, start = np.unique(wc[order], return_index=True)
        mx = dict(zip(u, np.split(w["maxAbs"][r][order], start[1:])))
        rms = per_channel(w["rmsTrunc"][r], wc)
        del w
        sc = signal_scores(run)

        def chans(first, own):
            pl = plane_of[first]
            return [c for c in range(first, first + 32)
                    if c in base and plane_of.get(c, -1) == pl and (own or c not in listed)]

        out = {}
        for first in BLOCKS:
            own = chans(first, True)
            nb = [c for n in neighbours(first, plane_of) for c in chans(n, False)]
            d = {"nlisted": sum(c in listed for c in range(first, first + 32)),
                 "dbgood": all(dbs[12].get(c, 4) == 4 for c in range(first, first + 32) if plane_of.get(c) == plane_of[first]),
                 "missing": not own}
            src = "all" if first in WHOLE_BLOCK_LISTED else "excl"
            d["score"] = sc.get(src, {}).get(first, np.nan)
            if own and nb:
                nb_base = np.median([base[c] for c in nb])
                d.update(dbase=np.median([base[c] for c in own]) - nb_base,
                         spread=np.std([base[c] for c in own]), nb_spread=np.std([base[c] for c in nb]),
                         coh=np.mean([coh[c] for c in own]) / np.mean([coh[c] for c in nb]))
            else:
                d.update(dbase=np.nan, spread=np.nan, nb_spread=np.nan, coh=np.nan)
            # amplitude and RMS ratios as in amp_vs_rms.py (listed channels excluded, except whole-block cases)
            ownx = [c for c in own if (c not in listed or first in WHOLE_BLOCK_LISTED) and c in mx]
            nbx = {n: [c for c in chans(n, False) if c in mx] for n in neighbours(first, plane_of)}
            if ownx and any(nbx.values()):
                a = np.percentile(np.concatenate([mx[c] for c in ownx]), 99)
                na = np.nanmean([np.percentile(np.concatenate([mx[c] for c in v]), 99) for v in nbx.values() if v])
                s = np.mean([rms[c] for c in ownx])
                ns = np.nanmean([np.mean([rms[c] for c in v]) for v in nbx.values() if v])
                d["amp"], d["rms"] = a / na, s / ns
            else:
                d["amp"] = d["rms"] = np.nan
            out[first] = d
        res[run] = out
        del mx, rms
        print(f"run {run}: {dates[run]:%Y-%m-%d} {meta[run][0]} {meta[run][1]}", flush=True)

    write_tables(outdir, res, dates, meta)
    plot_profiles(outdir, profiles, plane_of, listed, dates)
    plot_timeline(outdir, res, dates, meta, dbs, listed)


def fmt(v, f="{:.2f}", na="  - "):
    return na if v is None or (isinstance(v, float) and np.isnan(v)) else f.format(v)


def write_tables(outdir, res, dates, meta):
    runs = list(res)
    head = f"{'board half':<22}" + "".join(f"{r:>9}" for r in runs)
    sub = f"{'':<22}" + "".join(f"{dates[r]:%y-%m-%d}".rjust(9) for r in runs)
    strm = f"{'':<22}" + "".join(f"{meta[r][0]:>9}" for r in runs)
    name = {f: f"{b} {p}" for f, (b, p) in BLOCKS.items()}

    def table(title, key, f="{:.2f}", note=""):
        lines = [title, head, sub, strm, "-" * len(head)]
        for first in BLOCKS:
            row = f"{name[first]:<22}"
            for r in runs:
                d = res[r][first]
                v = "nodata" if d["missing"] else fmt(d[key], f)
                if key == "coh" and not d["dbgood"]:
                    v = "n/a"
                row += f"{v:>9}"
            lines.append(row)
        return "\n".join(lines) + ("\n" + note if note else "") + "\n\n"

    with open(f"{outdir}/board_scores.txt", "w") as fh:
        fh.write("Problem boards, all runs. Every number is relative to the 4 blocks on each side in the same plane.\n"
                 "Listed not-active channels (29 Oct 2026) excluded; WW01B/0 without the exclusion (whole block listed).\n"
                 "nodata = no waveforms for that block in the file (readout gap).\n"
                 "Stream: MB = off-beam min-bias, MJ = off-beam majority, MBcal = off-beam min-bias calib, -on = on-beam.\n\n")
        fh.write(table("1) Signal score = hit occupancy / neighbours (1.0 = normal, -> 0 = no signal)", "score"))
        fh.write(table("2) Peak amplitude / neighbours (99th percentile of |max|; ~0.25 = noise only)", "amp"))
        fh.write(table("3) Truncated RMS / neighbours", "rms"))
        fh.write(table("4) Baseline - neighbours' median (ADC)", "dbase", "{:+.1f}"))
        fh.write(table("5) Coherent noise / neighbours (n/a: DB-masked, the filter zeroes it)", "coh"))
    with open(f"{outdir}/ped_neighbors.csv", "w", newline="") as fc:
        cw = csv.writer(fc)
        cw.writerow(["first", "board", "plane", "run", "date", "stream", "daq", "score", "amp", "rms", "dbase",
                     "spread", "nb_spread", "coh", "db_good", "nlisted", "missing"])
        for first, (board, plane) in BLOCKS.items():
            for r in runs:
                d = res[r][first]
                cw.writerow([first, board, plane, r, f"{dates[r]:%Y-%m-%d}", meta[r][0], meta[r][1],
                             fmt(d["score"], "{:.3f}", ""), fmt(d["amp"], "{:.3f}", ""), fmt(d["rms"], "{:.3f}", ""),
                             fmt(d["dbase"], "{:.2f}", ""), fmt(d["spread"], "{:.2f}", ""),
                             fmt(d["nb_spread"], "{:.2f}", ""), fmt(d["coh"], "{:.3f}", "") if d["dbgood"] else "",
                             int(d["dbgood"]), d["nlisted"], int(d["missing"])])
    print(f"{outdir}/board_scores.txt")


def plot_profiles(outdir, profiles, plane_of, listed, dates):
    n = len(BLOCKS)
    ncol = 4
    nrow = (n + ncol - 1) // ncol
    cmap = plt.get_cmap("viridis")
    runs = list(profiles)
    fig, axs = plt.subplots(nrow, ncol, figsize=(4.2 * ncol, 2.3 * nrow), sharex=True)
    for ax, (first, (board, plane)) in zip(axs.flat, BLOCKS.items()):
        nb = [c for nbk in neighbours(first, plane_of) for c in range(nbk, nbk + 32) if c not in listed]
        x = np.arange(first - 128, first + 160)
        ax.axvspan(0, 31, color="#f3d9d9", lw=0)
        for b in range(-128, 160, 32):
            ax.axvline(b - 0.5, color=GRID, lw=0.6, zorder=0)
        for i, run in enumerate(runs):
            base = profiles[run]
            ref = np.median([base[c] for c in nb if c in base])
            y = np.array([base.get(c, np.nan) - ref if plane_of.get(c, -1) == plane_of[first] else np.nan for c in x])
            ax.plot(x - first, y, color=cmap(i / max(len(runs) - 1, 1)), lw=0.9,
                    label=f"{run} ({dates[run]:%b %Y})")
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
    fig.legend(h, l, loc="upper center", bbox_to_anchor=(0.5, 0.975), ncol=8, frameon=False, fontsize=8)
    fig.suptitle("Baseline of each problem block (shaded) and the 4 blocks on each side, relative to the neighbours' median "
                 "(colour = run date, dark = oldest)", y=0.995, fontsize=11, color=INK)
    fig.tight_layout(rect=(0, 0, 1, 0.94))
    fig.savefig(f"{outdir}/ped_neighbors.png", dpi=130)
    plt.close(fig)
    print(f"{outdir}/ped_neighbors.png")


def classify(d):
    """Data verdict for one block in one run -> (mark, colour, short text)."""
    if d["missing"]:
        return "?", C_NODATA, "no data"
    if np.isnan(d["amp"]) or d["rms"] < 0.15:
        return "x", C_CRIT, "flat"
    if d["rms"] > 1.3:
        return "N", C_SERIOUS, f"N{d['rms']:.1f}"
    if d["amp"] < 0.5:
        return "x", C_CRIT, f"{d['amp']:.2f}"
    if d["amp"] < 0.7:
        return "!", C_WARN, f"{d['amp']:.2f}"
    return "ok", C_GOOD, f"{d['amp']:.2f}"


def plot_timeline(outdir, res, dates, meta, dbs, listed):
    rows = list(BLOCKS.items())
    runs = list(res)
    fig, ax = plt.subplots(figsize=(19, 0.62 * len(rows) + 3.2))
    yl = []
    for i, (first, (board, plane)) in enumerate(rows):
        y = len(rows) - 1 - i
        yl.append((y, f"{board}  {plane}  ({first})"))
        chs = range(first, first + 32)

        # DB status per v4r0 IOV (majority of the block's channels)
        def st(iov):
            v = [dbs[iov].get(c, 4) for c in chs]
            return max(set(v), key=v.count)
        v3 = st(7)
        for a, b, s in [(IOV_START[10], IOV_START[11], st(10)), (IOV_START[11], IOV_START[12], st(11)),
                        (IOV_START[12], T1, st(12))]:
            a, b = max(a, T0), min(b, T1)
            if b <= a or s == 4:
                continue
            col = "#3a3a38" if s in (1, 2, 3) else "white"
            ax.barh(y, (b - a).days, left=a, height=0.5, color=col, edgecolor="#3a3a38", lw=0.8, zorder=1)
            # hatched where v4r0 says bad but production still used v3r4 (good)
            if s in (1, 2, 3) and v3 == 4:
                hb = min(b, PROD_V4R0)
                ax.barh(y, (hb - a).days, left=a, height=0.5, color="#bdbcb5", edgecolor="#3a3a38",
                        hatch="////", lw=0.8, zorder=1)
        if st(12) != 4:
            since = ("since start" if st(9) != 4 else "since 2022-12" if st(10) != 4
                     else "since 2024-10" if st(11) != 4 else "since 2024-12")
            ax.text(T0 + dt.timedelta(days=3), y, since, va="center", fontsize=7,
                    color="white" if st(12) != 0 else INK, zorder=3,
                    bbox=dict(boxstyle="square,pad=0.15", fc="#3a3a38" if st(12) != 0 else "white", ec="none"))
        nl = sum(c in listed for c in chs)
        ax.text(1.005, y, f"{nl} ch" if nl else "-", transform=ax.get_yaxis_transform(), va="center",
                fontsize=8, color=INK if nl else INK2)
        # our data: markers, value text alternating below / above so neighbouring runs don't collide
        for k, run in enumerate(runs):
            m, col, txt = classify(res[run][first])
            sym = {"x": "X", "!": "^", "ok": "o", "N": "s", "?": "o"}[m]
            ax.plot(dates[run], y, marker=sym, ms=8, color=col, mew=0.7, zorder=5,
                    mfc="white" if m == "?" else col, mec=C_NODATA if m == "?" else "white")
            ax.text(dates[run], y + (0.40 if k % 2 else -0.40), txt, ha="center", va="center", fontsize=5.8,
                    color=INK2, zorder=5)
    top = len(rows) - 0.2
    for x, lab in [(V4R0_CREATED, "v4r0 DB tag\ncreated"), (PROD_V4R0, "releases switch\nto v4r0"),
                   (LIST_DATE, "not-active\nlist")]:
        ax.axvline(x, color=INK2, lw=0.8, ls="--", zorder=0)
        ax.text(x, top, lab, ha="center", va="bottom", fontsize=7, color=INK2)
    for x, lab in DAQ_CHANGES:
        ax.axvline(x, color="#6250d6", lw=0.8, ls=":", zorder=0)
        ax.text(x, top + 1.25, lab, ha="center", va="bottom", fontsize=7, color="#6250d6")
    for k, run in enumerate(runs):
        ax.axvline(dates[run], color=GRID, lw=2.5, zorder=0)
        ax.text(dates[run], -0.9 - 1.15 * (k % 2), f"{run}\n{dates[run]:%b %d}\n{meta[run][0]}", ha="center",
                va="top", fontsize=6.5, color=INK2)
    ax.text(1.005, len(rows) - 0.3, "on not-active\nlist (29 Oct)", transform=ax.get_yaxis_transform(),
            va="bottom", fontsize=7, color=INK2)
    ax.set_yticks([y for y, _ in yl])
    ax.set_yticklabels([t for _, t in yl], fontsize=8, color=INK)
    ax.set_ylim(-3.6, len(rows) + 2.6)
    ax.set_xlim(T0, T1)
    ax.xaxis.set_major_locator(mdates.MonthLocator())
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
           Line2D([], [], marker="s", ls="", color=C_SERIOUS, ms=8, label="data: noisy (RMS/nbr > 1.3, 'N' = ratio)"),
           Line2D([], [], marker="o", ls="", mfc="white", mec=C_NODATA, ms=8, label="no waveforms in file (readout gap)"),
           Patch(facecolor="#3a3a38", label="DB v4r0: dead/low-noise (masked)"),
           Patch(facecolor="#bdbcb5", hatch="////", edgecolor="#3a3a38", label="DB v4r0 dead, but production used v3r4 (good)"),
           Patch(facecolor="white", edgecolor="#3a3a38", label="DB: disconnected (not masked)"),
           Line2D([], [], color="#6250d6", ls=":", label="DAQ software change")]
    ax.legend(handles=leg, loc="upper center", bbox_to_anchor=(0.5, -0.03), ncol=5, frameon=False, fontsize=7.5)
    ax.set_title(f"Problem boards: channel-status DB vs what our data shows, {len(runs)} runs "
                 "(number next to a marker = peak amplitude / neighbours)", fontsize=10, color=INK, loc="left", pad=28)
    fig.tight_layout()
    fig.savefig(f"{outdir}/board_timeline.png", dpi=140)
    plt.close(fig)
    print(f"{outdir}/board_timeline.png")


if __name__ == "__main__":
    main()
