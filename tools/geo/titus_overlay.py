"""Draw channel-status and analysis regions on a Titus screenshot of view U or V.

Usage: python3 titus_overlay.py <screenshot.png> <U|V> <out.png> [label]

Finds the 8 Titus panels (2 cryostats x 2 TPC rows x 2 halves) from the blue drawing area,
maps every channel to its Titus wire with geo/icarus_channelmap.txt and draws:
  red      DB (v4r0, IOV 12) dead/low-noise: masked, drawn as 0 by the noise filter
  white    DB dead, but our data shows the block working (still masked in Titus)
  magenta  bad in our data (run 14907) but DB "good": not masked, tracks fade
Single DB-bad channels are drawn as short red ticks on the panel's top edge.
Titus layout: per cryostat the top row is the west TPC (T2/T3), bottom the east TPC (T0/T1);
left panel = even TPC. View U: EE/WE Ind2, EW/WW Coll; view V: the other plane.
"""
import collections
import os
import re
import sqlite3
import sys

import numpy as np
from PIL import Image, ImageDraw, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
DB = ("/cvmfs/icarus.opensciencegrid.org/products/icarus/icarus_data/v10_21_00/"
      "icarus_data/database/tpc_channelstatus_data.db")
NWIRE = 3064
TPCNAME = {(0, 0): "EE", (0, 2): "EW", (1, 0): "WE", (1, 2): "WW"}  # (cryo, first TPC of pair)

# Blocks we label by hand (first channel of a 32-channel block)
WORKS = {16544: "EW03/4", 21568: "EW20B/8", 46432: "WW11/2", 52768: "WW11/2"}
NEW_BAD = {20960: "EW18/7", 27296: "EW18/7", 44768: "WW05/4", 51104: "WW05/4", 13600: "EE20B/3",
           35264: "WE18/4", 40448: "WE18/4", 48768: "WW19/3", 55104: "WW19/3", 21312: "EW20B/8"}
COL = {"db": (255, 40, 40), "works": (255, 255, 255), "new": (255, 0, 255)}


def font(sz):
    for p in ["/usr/share/fonts/dejavu-sans-fonts/DejaVuSans-Bold.ttf",
              "/usr/share/fonts/dejavu/DejaVuSans-Bold.ttf"]:
        try:
            return ImageFont.truetype(p, sz)
        except OSError:
            pass
    return ImageFont.load_default()


def groups(idx, gap=3):
    out, s, p = [], idx[0], idx[0]
    for c in idx[1:]:
        if c > p + gap:
            out.append((s, p))
            s = c
        p = c
    out.append((s, p))
    return out


def find_panels(a):
    """Return {(cryo, row, half): (x0, x1, y0, y1)}; row 0 = top (west TPC), half 0 = left."""
    blue = (a[:, :, 2] - a[:, :, 0]) > 60
    w = a.shape[1]
    rows = [r for r in groups(np.where(blue[:, w // 3: 2 * w // 3].mean(1) > 0.5)[0]) if r[1] - r[0] > 50]
    assert len(rows) == 4, f"expected 4 panel rows, found {rows}"
    pan = {}
    for i, (y0, y1) in enumerate(rows):
        cols = [c for c in groups(np.where(blue[y0:y1].mean(0) > 0.5)[0]) if c[1] - c[0] > 200]
        assert len(cols) == 2, f"expected 2 panels in row {i}, found {cols}"
        for h, (x0, x1) in enumerate(cols):
            pan[(i // 2, i % 2, h)] = (x0, x1 + 1, y0, y1 + 1)
    return pan


def main():
    shot, view, out = sys.argv[1:4]
    label = sys.argv[4] if len(sys.argv) > 4 else ""
    a = np.asarray(Image.open(shot).convert("RGB")).astype(int)
    pan = find_panels(a)

    con = sqlite3.connect(f"file:{DB}?mode=ro", uri=True)
    info = {c: (f, b, l, s) for c, f, b, l, s in con.execute(
        "select channel, flange, board, localchannel, status from tpc_channelstatus_data_data where __iov_id = 12")}
    wires = collections.defaultdict(list)  # channel -> [(cryo, tpc, plane, wire)]
    for line in open(os.path.join(HERE, "icarus_channelmap.txt")):
        m = re.match(r"\s*(\d+) -> (.*)", line)
        if m:
            for C, T, P, W in re.findall(r"C:(\d+) T:(\d+) P:(\d+) W:(\d+)", m.group(2)):
                wires[int(m.group(1))].append((int(C), int(T), int(P), int(W)))

    def plane_in_view(C, T):
        east = T < 2  # EE, WE
        return (1 if east else 2) if view == "U" else (2 if east else 1)

    def place(ch):
        """Yield (panel key, x) for every Titus position of a channel in this view."""
        for C, T, P, W in wires.get(ch, []):
            if P != plane_in_view(C, T):
                continue
            key = (C, 0 if T >= 2 else 1, T % 2)
            x0, x1, _, _ = pan[key]
            yield key, x0 + (W + 0.5) / NWIRE * (x1 - x0)

    # Collect regions: whole/partial blocks of DB-bad channels, and our hand-labelled blocks
    regions = []  # (category, first channel, channels, text)
    bad = sorted(c for c, (f, b, l, s) in info.items() if s in (1, 2) and wires.get(c))
    byblock = collections.defaultdict(list)
    for c in bad:
        byblock[c // 32 * 32].append(c)
    singles = []
    for b0, chs in byblock.items():
        f, b, l, _ = info[chs[0]]
        if len(chs) >= 8:
            cat = "works" if b0 in WORKS else "db"
            regions.append((cat, b0, chs, f"{f}/{b}"))
        else:
            singles += chs
    for b0, txt in NEW_BAD.items():
        regions.append(("new", b0, list(range(b0, b0 + 32)), txt))

    im = Image.open(shot).convert("RGB")
    d = ImageDraw.Draw(im)
    F, FL = font(13), font(14)
    for c in singles:  # short ticks on the top edge
        for key, x in place(c):
            y0 = pan[key][2]
            d.line([x, y0, x, y0 + 10], fill=COL["db"], width=2)
    for cat, b0, chs, txt in regions:
        xs = collections.defaultdict(list)
        for c in chs:
            for key, x in place(c):
                xs[key].append(x)
        for key, v in xs.items():
            x0, x1, y0, y1 = pan[key]
            lo, hi = min(v) - 2, max(v) + 2
            d.rectangle([lo, y0 + 1, hi, y1 - 2], outline=COL[cat], width=2)
            tw = d.textlength(txt, font=F)
            tx = hi + 3 if hi + 3 + tw < x1 else lo - 3 - tw
            ty = y0 + 14 if cat != "new" else y1 - 20
            d.rectangle([tx - 2, ty - 1, tx + tw + 2, ty + 15], fill=(0, 0, 0))
            d.text((tx, ty), txt, fill=COL[cat], font=F)

    # Legend under the panels
    ybot = max(p[3] for p in pan.values()) + 6
    x = pan[(1, 1, 0)][0]
    items = [("db", "DB dead: masked (zeroed)"),
             ("works", "DB dead, but works in our data"),
             ("new", "bad in our data, DB good"),
             ("db", "tick: single DB-dead channel")]
    if label:
        d.text((x, ybot), label, fill=(0, 0, 0), font=FL)
        x += d.textlength(label, font=FL) + 25
    for cat, txt in items:
        d.rectangle([x - 1, ybot + 1, x + 19, ybot + 17], outline=(0, 0, 0), width=1)
        d.rectangle([x, ybot + 2, x + 18, ybot + 16], fill=(30, 60, 160), outline=COL[cat], width=3)
        d.text((x + 24, ybot), txt, fill=(0, 0, 0), font=FL)
        x += 24 + d.textlength(txt, font=FL) + 25
    im.save(out)
    print(out)


if __name__ == "__main__":
    main()
