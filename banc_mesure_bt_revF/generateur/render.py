"""Aperçu PNG du placement : zones d'encombrement, pastilles, références, chevelu des signaux."""
import math, sys
import pcbnew
from PIL import Image, ImageDraw, ImageFont

pcb, png = sys.argv[1], sys.argv[2]
S = 10  # px per mm
b = pcbnew.LoadBoard(pcb)
X0, Y0, W, H = 96, 46, 138, 108
img = Image.new("RGB", (W * S, H * S), "white")
d = ImageDraw.Draw(img)
try:
    font = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", 11)
    fontb = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", 13)
except OSError:
    font = fontb = ImageFont.load_default()


def P(x, y):
    return ((x / 1e6 - X0) * S, (y / 1e6 - Y0) * S)


for z in b.Zones():
    ol = z.Outline()
    pts = [P(ol.CVertex(i).x, ol.CVertex(i).y) for i in range(ol.TotalVertices())]
    if z.GetIsRuleArea():
        d.polygon(pts, outline=(200, 0, 0), fill=(255, 225, 225))
    elif z.GetLayer() == pcbnew.In1_Cu and "ISO" in z.GetNetname():
        d.polygon(pts, outline=(120, 120, 120), fill=(236, 236, 236))
for dr in b.GetDrawings():
    if dr.GetLayer() == pcbnew.Edge_Cuts:
        d.line([P(dr.GetStart().x, dr.GetStart().y), P(dr.GetEnd().x, dr.GetEnd().y)], fill="black", width=3)

MEAS = ("VS_", "SH_", "SHA_", "VDIV_", "INA_IN", "INA_VBUS", "RS1", "RS2", "RS3", "RS4")
POWER = {"GND", "+3V3", "+5V", "+12V", "+3.3VA"}


def netcol(n):
    if any(k in n for k in MEAS):
        return (0, 110, 220)
    if "ISO" in n or "CAN_H" in n or "CAN_L" in n:
        return (120, 0, 160)
    if n in POWER:
        return (200, 120, 0)
    return (230, 60, 60)


for fp in b.GetFootprints():
    xs, ys = [], []
    for g in fp.GraphicalItems():
        if g.GetLayer() == pcbnew.F_CrtYd:
            bb = g.GetBoundingBox()
            xs += [bb.GetLeft(), bb.GetRight()]; ys += [bb.GetTop(), bb.GetBottom()]
    if xs:
        d.rectangle([P(min(xs), min(ys)), P(max(xs), max(ys))], outline=(150, 150, 150))
    for pad in fp.Pads():
        bb = pad.GetBoundingBox()
        n = pad.GetNetname()
        col = (205, 175, 90) if not n else (netcol(n) if n not in POWER else (225, 200, 140))
        if n == "GND":
            col = (170, 170, 170)
        d.rectangle([P(bb.GetLeft(), bb.GetTop()), P(bb.GetRight(), bb.GetBottom())], fill=col)
    c = fp.GetPosition()
    if xs:
        cx, cy = (min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2
    else:
        cx, cy = c.x, c.y
    ref = fp.GetReference()
    f = fontb if ref[0] in "UJK" else font
    tw = d.textlength(ref, font=f)
    px, py = P(cx, cy)
    d.text((px - tw / 2, py - 7), ref, fill="black", font=f)

# ratsnest (minimum spanning tree per signal net)
pads_by_net = {}
for fp in b.GetFootprints():
    for pad in fp.Pads():
        n = pad.GetNetname()
        if n and n not in POWER and "GND_ISO" not in n and "VISO" not in n:
            q = pad.GetPosition()
            pads_by_net.setdefault(n, []).append((q.x, q.y))
total = 0.0
for n, pts in pads_by_net.items():
    if len(pts) < 2:
        continue
    inn, rest = [pts[0]], pts[1:]
    while rest:
        best = min(((math.dist(a, r), a, r) for a in inn for r in rest))
        total += best[0] / 1e6
        d.line([P(*best[1]), P(*best[2])], fill=netcol(n), width=1)
        inn.append(best[2]); rest.remove(best[2])
img.save(png)
print("chevelu des signaux (mm):", round(total))
