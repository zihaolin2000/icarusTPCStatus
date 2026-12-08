"""Mark the flat (zeroed) stripes in the Titus screenshots of run 14912 event 5664 with flange/slot/block.

Usage: python3 annotate_titus.py <viewU.png> <viewV.png> <outdir>
Stripe pixel positions were measured from the screenshots (columns with no pixel variation).
Wire -> channel uses geo/icarus_channelmap.txt; flange/slot/status from the channel-status DB (IOV 12).
"""
import sys
from PIL import Image, ImageDraw, ImageFont


def font(sz):
    for p in ["/usr/share/fonts/dejavu-sans-fonts/DejaVuSans-Bold.ttf",
              "/usr/share/fonts/dejavu/DejaVuSans-Bold.ttf",
              "/usr/share/fonts/liberation-sans/LiberationSans-Bold.ttf"]:
        try:
            return ImageFont.truetype(p, sz)
        except OSError:
            pass
    return ImageFont.load_default()


F, FS = font(22), font(19)
U, V, outdir = sys.argv[1:4]

# rows: (top, bottom, title); stripes: (top, bottom, col0, col1, label lines, label side, label y offset)
ANN = {
    "U": (U, [(110, 351, "EW (Cryo 0, west TPC)   U = Coll"), (360, 601, "EE (Cryo 0, east TPC)   U = Ind2"),
              (804, 1037, "WW (Cryo 1, west TPC)   U = Coll"), (1046, 1279, "WE (Cryo 1, east TPC)   U = Ind2")],
          [(360, 601, 1128, 1137, ["EE06 slot 8, Ind2", "ch 4288-4319", "DB dead"], "R", 70),
           (804, 1037, 694, 703, ["WW01B slot 0 ch 32-63, Coll", "ch 50080-50111", "DB dead, not cabled"], "R", 60),
           (804, 1037, 1690, 1699, ["WW11 slot 2, Coll", "ch 52768-52799", "DB dead, but WORKS"], "R", 60),
           (1046, 1279, 1464, 1473, ["WE10 slot 7, Ind2", "ch 33056-33087", "DB dead"], "L", 40),
           (1046, 1279, 1652, 1661, ["same WE10 slot 7 Ind2 channels", "(wire shared by both halves)", "DB dead"], "R", 130)]),
    "V": (V, [(108, 341, "EW (Cryo 0, west TPC)   V = Ind2"), (350, 583, "EE (Cryo 0, east TPC)   V = Coll"),
              (802, 1033, "WW (Cryo 1, west TPC)   V = Ind2"), (1040, 1271, "WE (Cryo 1, east TPC)   V = Coll")],
          [(108, 341, 672, 681, ["EW03 slot 4, Ind2", "ch 16544-16575", "DB dead"], "R", 60),
           (108, 341, 2370, 2379, ["EW20B slot 8 ch 32-63, Ind2", "ch 21568-21599", "DB dead"], "L", 60),
           (350, 583, 970, 979, ["EE06 slot 8, Coll", "ch 9472-9503", "DB dead"], "R", 70),
           (802, 1033, 1346, 1355, ["WW11 slot 2, Ind2", "ch 46432-46463", "DB dead, but WORKS"], "L", 30),
           (802, 1033, 1534, 1541, ["same WW11 slot 2 Ind2 channels", "(wire shared by both halves)", "DB dead, but WORKS"], "R", 130),
           (1040, 1271, 1308, 1315, ["WE10 slot 7, Coll", "ch 38240-38271", "DB dead"], "R", 70)]),
}

for view, (fn, rows, stripes) in ANN.items():
    im = Image.open(fn).convert("RGB")
    W = im.size[0]
    d = ImageDraw.Draw(im)
    for r0, r1, txt in rows:  # row titles in the right-hand panel, bottom-right corner
        tw = d.textlength(txt, font=FS)
        x, y = 2410 - tw, r1 - 34
        if (view, r0) == ("V", 108):   # EW20B stripe sits at the right edge: use the left of the panel
            x = 1540
        if (view, r0) == ("U", 1046):  # shared-wire label fills the bottom: use the top
            y = r0 + 8
        d.rectangle([x - 8, y - 2, x + tw + 8, y + 26], fill="white", outline="black")
        d.text((x, y), txt, fill="black", font=FS)
    for r0, r1, c0, c1, lines, side, yo in stripes:
        d.rectangle([c0 - 6, r0, c1 + 6, r1], outline="red", width=5)
        tw = max(d.textlength(s, font=F) for s in lines)
        x = c1 + 16 if side == "R" else c0 - 16 - tw
        y = r0 + yo
        d.rectangle([x - 6, y - 4, x + tw + 6, y + 3 * 27 + 2], fill=(255, 255, 220), outline="red", width=2)
        for i, s in enumerate(lines):
            d.text((x, y + i * 27), s, fill="darkred" if "WORKS" in s else "black", font=F)
    title = (f"Run 14912 event 5664, view {view}: every flat stripe is a block the channel-status DB "
             "marks dead (zeroed by the noise filter)")
    d.rectangle([380, 2, W - 10, 34], fill="white")
    d.text((390, 6), title, fill="black", font=FS)
    out = f"{outdir}/titus_view{view}_run14912_ev5664_annotated.png"
    im.save(out)
    print(out)
