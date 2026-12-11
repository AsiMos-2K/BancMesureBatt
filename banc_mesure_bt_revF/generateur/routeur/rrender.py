"""rrender.py board.kicad_pcb out.png [x0 y0 x1 y1] : routed board preview (F red, B blue, vias, pads)"""
import sys
import pcbnew
from PIL import Image, ImageDraw, ImageFont
b = pcbnew.LoadBoard(sys.argv[1])
X0, Y0, X1, Y1 = (map(float, sys.argv[3:7]) if len(sys.argv) > 6 else (98, 48, 232, 152))
S = 12 if len(sys.argv) <= 6 else 40
W, H = int((X1 - X0) * S), int((Y1 - Y0) * S)
img = Image.new("RGB", (W, H), (250, 250, 245))
d = ImageDraw.Draw(img, "RGBA")
try:
    font = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", max(10, S))
except OSError:
    font = ImageFont.load_default()
def P(x, y): return ((x / 1e6 - X0) * S, (y / 1e6 - Y0) * S)
for z in b.Zones():
    if z.GetIsRuleArea():
        ol = z.Outline(); d.polygon([P(ol.CVertex(i).x, ol.CVertex(i).y) for i in range(ol.TotalVertices())], outline=(200, 0, 0), fill=(255, 220, 220, 90))
d.rectangle([P(100e6, 50e6), P(230e6, 150e6)], outline=(0, 0, 0), width=2)
d.rectangle([P(100e6, 50e6), P(131e6, 80e6)], outline=(150, 150, 150), width=1)
for fp in b.GetFootprints():
    for pad in fp.Pads():
        bb = pad.GetBoundingBox()
        col = (150, 150, 150, 255) if pad.IsOnLayer(pcbnew.B_Cu) else (200, 170, 80, 255)
        d.rectangle([P(bb.GetX(), bb.GetY()), P(bb.GetRight(), bb.GetBottom())], fill=col)
for t in b.GetTracks():
    if t.GetClass() == "PCB_VIA":
        x, y = P(t.GetPosition().x, t.GetPosition().y); r = t.GetWidth() / 2e6 * S
        d.ellipse([x - r, y - r, x + r, y + r], fill=(0, 140, 0, 230))
    else:
        col = (220, 30, 30, 200) if t.GetLayer() == pcbnew.F_Cu else (30, 80, 230, 170)
        d.line([P(t.GetStart().x, t.GetStart().y), P(t.GetEnd().x, t.GetEnd().y)], fill=col, width=max(1, int(t.GetWidth() / 1e6 * S)))
for fp in b.GetFootprints():
    x, y = P(fp.GetPosition().x, fp.GetPosition().y)
    d.text((x, y), fp.GetReference(), fill=(0, 0, 0), font=font, anchor="mm")
img.save(sys.argv[2])
