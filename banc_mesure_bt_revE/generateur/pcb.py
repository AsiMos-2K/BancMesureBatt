"""Carte de mesure rév. D : génération du PCB placé (KiCad 7 → ouvert par KiCad 10).

Usage : python3 pcb.py <dossier_projet>
Écrit le schéma (via design.py), puis banc_mesure_bt.kicad_pcb placé, les règles (.kicad_pro, .kicad_dru)
et un aperçu PNG du placement.
"""
import contextlib, io, json, math, os, runpy, sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
OUT = os.path.abspath(sys.argv[1] if len(sys.argv) > 1 else "out_pcb")
os.makedirs(OUT, exist_ok=True)
os.chdir(HERE)
sys.argv = ["design.py", OUT]
with contextlib.redirect_stdout(io.StringIO()):
    ns = runpy.run_path(os.path.join(HERE, "design.py"))

import kgen
import pcbnew

PROJECT = "banc_mesure_bt"
FPDIR = "/usr/share/kicad/footprints"
POWER = set(kgen.POWER)
GLOBAL = set(ns["gn"])
SHEETS = ns["sheets"]
PCB = os.path.join(OUT, PROJECT + ".kicad_pcb")
MM = pcbnew.FromMM


def V(x, y):
    return pcbnew.VECTOR2I(MM(x), MM(y))


def netname(sheet, n):
    return n if (n in POWER or n in GLOBAL) else f"/{sheet}/{n}"


# symbol paths exactly as KiCad sees them (multi-unit parts use one of their units)
import subprocess, sexpdata
SCH_PATH = {}
_net = os.path.join(OUT, "_paths.net")
subprocess.run(["kicad-cli", "sch", "export", "netlist", "--format", "kicadsexpr", "-o", _net,
                os.path.join(OUT, PROJECT + ".kicad_sch")], check=True, capture_output=True)


def _find(node, key):
    return [x for x in node if isinstance(x, list) and x and isinstance(x[0], sexpdata.Symbol) and x[0].value() == key]


for _c in _find(_find(sexpdata.loads(open(_net).read()), "components")[0], "comp"):
    _sp = _find(_find(_c, "sheetpath")[0], "tstamps")[0][1]
    SCH_PATH[_find(_c, "ref")[0][1]] = _sp + _find(_c, "tstamps")[0][1]
os.remove(_net)

# ------------------------------------------------------------------ board
board = pcbnew.NewBoard(PCB)
board.SetCopperLayerCount(4)
board.SetLayerName(pcbnew.In1_Cu, "GND")
board.SetLayerName(pcbnew.In2_Cu, "ALIM")

BX0, BY0, BW, BH = 100.0, 50.0, 130.0, 100.0
BX1, BY1 = BX0 + BW, BY0 + BH
for (x0, y0, x1, y1) in ((BX0, BY0, BX1, BY0), (BX1, BY0, BX1, BY1), (BX1, BY1, BX0, BY1), (BX0, BY1, BX0, BY0)):
    s = pcbnew.PCB_SHAPE(board)
    s.SetShape(pcbnew.SHAPE_T_SEGMENT)
    s.SetStart(V(x0, y0)); s.SetEnd(V(x1, y1))
    s.SetLayer(pcbnew.Edge_Cuts); s.SetWidth(MM(0.1))
    board.Add(s)
board.GetDesignSettings().SetAuxOrigin(V(BX0, BY1))

nets = {}


def net(name):
    if name not in nets:
        ni = pcbnew.NETINFO_ITEM(board, name)
        board.Add(ni)
        nets[name] = ni
    return nets[name]


# ------------------------------------------------------------------ footprints
FPS, PARTS, SHEET_OF = {}, {}, {}


def load(fpid):
    lib, name = fpid.split(":")
    fp = pcbnew.FootprintLoad(f"{FPDIR}/{lib}.pretty", name)
    if fp is None:
        raise SystemExit("empreinte introuvable : " + fpid)
    fp.SetFPID(pcbnew.LIB_ID(lib, name))
    return fp


for sh in SHEETS:
    sheet_uuid = kgen.uid(PROJECT, "sheet", sh.name)
    for p in sh.parts:
        if p.ref.startswith("#") or not getattr(p, "footprint", None):
            continue
        fp = load(p.footprint)
        fp.SetReference(p.ref)
        fp.SetValue(p.value)
        fp.SetPath(pcbnew.KIID_PATH(SCH_PATH[p.ref]))
        fp.SetProperty("Sheetname", sh.name)
        fp.SetProperty("Sheetfile", sh.filename)
        board.Add(fp)
        for pad in fp.Pads():
            n = p.pinmap.get(pad.GetNumber())
            if n and n != "NC":
                pad.SetNet(net(netname(sh.name, n)))
        FPS[p.ref], PARTS[p.ref], SHEET_OF[p.ref] = fp, p, sh.name

# mounting holes (board only, not in schematic, NPTH)
for i, (x, y) in enumerate(((104, 54), (226, 54), (104, 146), (226, 146))):
    fp = load("MountingHole:MountingHole_3.2mm_M3")
    fp.SetReference(f"H{i + 2}")
    fp.SetValue("M3 non métallisé")
    fp.SetAttributes(fp.GetAttributes() | pcbnew.FP_BOARD_ONLY)
    board.Add(fp)
    fp.SetPosition(V(x, y))
    FPS[f"H{i + 2}"] = fp


def bbox(fp):
    xs, ys = [], []
    for g in fp.GraphicalItems():
        if g.GetLayer() == pcbnew.F_CrtYd:
            b = g.GetBoundingBox()
            xs += [b.GetLeft(), b.GetRight()]
            ys += [b.GetTop(), b.GetBottom()]
    if not xs:
        for pad in fp.Pads():
            b = pad.GetBoundingBox()
            xs += [b.GetLeft(), b.GetRight()]
            ys += [b.GetTop(), b.GetBottom()]
    return min(xs) / 1e6, min(ys) / 1e6, max(xs) / 1e6, max(ys) / 1e6


def padpos(ref, num):
    for pad in FPS[ref].Pads():
        if pad.GetNumber() == str(num):
            q = pad.GetPosition()
            return q.x / 1e6, q.y / 1e6
    raise KeyError(f"{ref}.{num}")


placed = {}   # ref -> rect


def commit(ref):
    placed[ref] = bbox(FPS[ref])


def put(ref, rot, left=None, right=None, cx=None, top=None, bottom=None, cy=None):
    fp = FPS[ref]
    fp.SetOrientationDegrees(rot)
    fp.SetPosition(V(0, 0))
    x0, y0, x1, y1 = bbox(fp)
    dx = left - x0 if left is not None else (right - x1 if right is not None else cx - (x0 + x1) / 2)
    dy = top - y0 if top is not None else (bottom - y1 if bottom is not None else cy - (y0 + y1) / 2)
    fp.SetPosition(V(dx, dy))
    commit(ref)


for h in ("H2", "H3", "H4", "H5"):
    commit(h)

# ------------------------------------------------------------------ zones of the plan
ZONES = {
    "ISLAND": [(100.6, 50.6, 130.8, 79.6)],
    "ALIM": [(100.6, 85.0, 151.0, 101.6)],
    "MCU": [(136.2, 50.6, 191.0, 101.6)],
    "MESURE": [(191.0, 50.6, 229.4, 101.6)],
    "SECU": [(100.6, 102.4, 153.0, 149.4)],
    "CHARGE": [(153.0, 102.4, 229.4, 112.0), (216.5, 102.4, 229.4, 149.4)],
    "CH1": [(153.0, 108.0, 172.6, 149.4)],
    "CH2": [(171.4, 110.0, 187.4, 149.4)],
    "CH3": [(186.6, 110.0, 202.4, 149.4)],
    "CH4": [(201.6, 110.0, 217.0, 149.4)],
}
SHEET_ZONE = {"Alimentation": "ALIM", "MCU et CAN-FD": "MCU", "Mesure": "MESURE",
              "Charge linéaire": "CHARGE", "Sécurité": "SECU"}
ZONE_OF = {r: SHEET_ZONE[s] for r, s in SHEET_OF.items()}
for r in ("J5", "J6", "D6", "R8", "JP1", "C24", "C25", "C26"):
    ZONE_OF[r] = "ISLAND"
for r in ("FB1", "C8", "C9"):
    ZONE_OF[r] = "MESURE"
for k in range(22, 38):
    ZONE_OF[f"R{k}"] = "NTC"
for k in range(38, 46):
    ZONE_OF[f"C{k}"] = "NTC"
ZONES["NTC"] = [(149.0, 57.2, 191.0, 76.0)]
LEFTS = {1: 157.0, 2: 172.0, 3: 187.0, 4: 202.0}
OPX = {1: 172.0, 2: 172.0, 3: 202.0, 4: 202.0}
for k, L in LEFTS.items():
    ZONES[f"CH{k}"] = [(L - 0.6, 108.5, L + 14.6, 149.4)]
    ZONES[f"CH{k}_G"] = [(L - 0.6, 121.0, L + 6.2, 138.6)]
    o = OPX[k]
    ZONES[f"CH{k}_O"] = [(o - 13.0, 108.5, o - 3.6, 127.0)] if k % 2 else [(o + 3.6, 108.5, o + 13.0, 127.0)]
ZONES["MAIN"] = [z for k, zs in ZONES.items() if k in ("ALIM", "MCU", "MESURE", "SECU", "CHARGE") for z in zs] + \
    [(153.0, 102.4, 229.4, 149.4)]
for r, p in PARTS.items():
    if SHEET_OF[r] != "Charge linéaire" or r in ("U7", "U10", "U13", "U8", "U9", "U11", "U12") or r.startswith("J"):
        continue
    vals = set(p.pinmap.values())
    for k in range(1, 5):
        if f"GATE{k}" in vals:
            ZONE_OF[r] = f"CH{k}_G"
        elif vals & {f"OP{k}", f"FB{k}", f"SET{k}", f"DAC_{k}"}:
            ZONE_OF[r] = f"CH{k}_O"

# ------------------------------------------------------------------ fixed placement (connectors, ICs)
put("J5", 0, left=108.0, top=50.4)
put("J6", 90, left=100.4, top=60.0)
put("U4", 180, cx=133.0, cy=69.0)
put("J1", 270, left=100.4, top=87.0)
put("U1", 0, left=126.0, top=87.0)
put("J2", 0, left=137.0, top=50.4)
put("J3", 90, left=147.5, top=50.4)
put("J10", 90, left=160.5, top=50.4)
put("J9", 0, left=194.0, top=50.4)
put("J7", 90, right=229.6, top=60.0)
put("H1", 0, cx=225.6, cy=73.6)
put("J8", 90, right=229.6, top=79.2)
put("U6", 180, cx=208.0, cy=70.0)
put("U5", 0, cx=208.0, cy=90.0)
put("J18", 270, left=100.4, top=106.0)
put("K1", 0, left=113.0, top=104.0)
put("K2", 0, left=127.2, top=104.0)
put("J16", 0, left=110.0, bottom=149.6)
put("J17", 0, left=122.0, bottom=149.6)
for ref, left in (("J11", 157.0), ("J12", 172.0), ("J13", 187.0), ("J14", 202.0)):
    put(ref, 0, left=left, bottom=149.6)
put("J15", 90, right=229.6, top=112.0)
put("U7", 0, cx=187.0, cy=105.2)
put("U10", 0, cx=172.0, cy=119.0)
put("U13", 0, cx=202.0, cy=119.0)
for ref, x in (("U8", 166.0), ("U9", 181.0), ("U11", 196.0), ("U12", 211.0)):
    put(ref, 0, cx=x, cy=132.5)

# U3 : choose the rotation that brings its signal pins closest to what they drive
TARGET = {}
for n in ("CAN_TXD", "CAN_RXD", "CAN_FLT"):
    TARGET[n] = padpos("U4", 4)
for n in ("SPI_SCK", "SPI_MOSI", "SPI_MISO", "ADC_CS", "ADC_DRDY", "ADC_SYNC_RST", "ADC_CLK"):
    TARGET[n] = (204.0, 70.0)
TARGET["INA_ALERT"] = (204.0, 90.0)
for n in ("I2C_SDA", "I2C_SCL"):
    TARGET[n] = (198.0, 98.0)
for k in range(1, 5):
    TARGET[f"ISENSE{k}"] = (186.0, 128.0)
for k in range(1, 9):
    TARGET[f"NTC{k}"] = (171.0, 58.0)
for n in ("UART_TX", "UART_RX"):
    TARGET[n] = (153.0, 53.0)
for n in ("SWDIO", "SWCLK", "SWO", "NRST"):
    TARGET[n] = (141.0, 54.0)
for n in ("WDI", "LOAD_REQ", "CHG_REQ", "MAIN_EN", "SAFE_OK"):
    TARGET[n] = (140.0, 125.0)
for n in ("FAN_PWM", "FAN_TACH"):
    TARGET[n] = (222.0, 117.0)
best = None
for rot in (0, 90, 180, 270):
    put("U3", rot, cx=163.0, cy=82.0)
    cost = 0.0
    for pad in FPS["U3"].Pads():
        n = PARTS["U3"].pinmap.get(pad.GetNumber())
        if n in TARGET:
            q = pad.GetPosition()
            cost += math.dist((q.x / 1e6, q.y / 1e6), TARGET[n])
    if best is None or cost < best[0]:
        best = (cost, rot)
U3_ROT = best[1]
put("U3", U3_ROT, cx=163.0, cy=82.0)

# ------------------------------------------------------------------ automatic placement of the rest
EXCL = {"GND", "+3V3", "+5V", "+12V", "+3.3VA", "GND_ISO", "VISO"}
GAP = 0.15
OFFS = sorted(((dx * 0.25, dy * 0.25) for dx in range(-120, 121) for dy in range(-120, 121)),
              key=lambda t: t[0] * t[0] + t[1] * t[1])


def collides(r, skip=None):
    x0, y0, x1, y1 = r
    for k, (a0, b0, a1, b1) in placed.items():
        if k == skip:
            continue
        if x0 < a1 + GAP and x1 > a0 - GAP and y0 < b1 + GAP and y1 > b0 - GAP:
            return True
    return False


def inside(r, zone):
    return any(r[0] >= z[0] and r[1] >= z[1] and r[2] <= z[2] and r[3] <= z[3] for z in ZONES[zone])


def shapes(ref, rots):
    fp = FPS[ref]
    out = []
    for rot in rots:
        fp.SetOrientationDegrees(rot)
        fp.SetPosition(V(0, 0))
        bb = bbox(fp)
        pads = []
        for pad in fp.Pads():
            q = pad.GetPosition()
            pads.append((PARTS[ref].pinmap.get(pad.GetNumber()), q.x / 1e6, q.y / 1e6))
        out.append((rot, bb, pads))
    return out


def autoplace(ref, targets, rots=(0, 90, 180, 270), slack=1.0):
    """targets: list of (net, (x, y), weight). Put the pads on each net close to its point."""
    zone = ZONE_OF[ref]
    ax = sum(p[0] * w for _, p, w in targets) / sum(w for *_, w in targets)
    ay = sum(p[1] * w for _, p, w in targets) / sum(w for *_, w in targets)
    shp = shapes(ref, rots)
    best, first = None, None
    for ox, oy in OFFS:
        d = math.hypot(ox, oy)
        if first is not None and d > first + slack:
            break
        for rot, (bx0, by0, bx1, by1), pads in shp:
            cx, cy = (bx0 + bx1) / 2, (by0 + by1) / 2
            px, py = ax + ox - cx, ay + oy - cy
            r = (bx0 + px, by0 + py, bx1 + px, by1 + py)
            if not inside(r, zone) or collides(r):
                continue
            score = 0.0
            for n, (tx, ty), w in targets:
                ds = [math.hypot(x + px - tx, y + py - ty) for pn, x, y in pads if pn == n]
                score += w * (min(ds) if ds else 0.0)
            if best is None or score < best[0]:
                best = (score, rot, px, py)
            if first is None:
                first = d
    if best is None:
        raise SystemExit(f"pas de place pour {ref} dans {zone}")
    _, rot, px, py = best
    fp = FPS[ref]
    fp.SetOrientationDegrees(rot)
    fp.SetPosition(V(px, py))
    commit(ref)


def near(ref, ic, pin, w=1.0):
    n = PARTS[ic].pinmap[str(pin)]
    autoplace(ref, [(n, padpos(ic, pin), w)])


# crystal first, then decoupling, each against its pin
hse_in, hse_out = padpos("U3", 5), padpos("U3", 6)
autoplace("Y1", [("HSE_IN", hse_in, 1.0), ("HSE_OUT", hse_out, 1.0)])
autoplace("C18", [("HSE_IN", padpos("Y1", 1), 1.0)])
autoplace("C19", [("HSE_OUT", padpos("Y1", 3), 1.0)])
DECOUPLING = [  # condensateur, circuit, broche
    ("C10", "U3", 1), ("C11", "U3", 16), ("C12", "U3", 32), ("C13", "U3", 48), ("C14", "U3", 64),
    ("C16", "U3", 29), ("C17", "U3", 28), ("C15", "U3", 32), ("C20", "U3", 7), ("R2", "U3", 61),
    ("C23", "U4", 1), ("C21", "U4", 9), ("C22", "U4", 9), ("R7", "U4", 8),
    ("C26", "U4", 20), ("C24", "U4", 12), ("C25", "U4", 13),
    ("C32", "U6", 1), ("C31", "U6", 1), ("C33", "U6", 20), ("C30", "U6", 18),
    ("C29", "U5", 6), ("R12", "U5", 3),
    ("C46", "U7", 1), ("C47", "U7", 1),
    ("C54", "U10", 8), ("C61", "U13", 8),
    ("C49", "U8", 6), ("C52", "U9", 6), ("C56", "U11", 6), ("C59", "U12", 6),
    ("C3", "U1", 1), ("C2", "U1", 1), ("C4", "U1", 3),
]
CAP_ZONE = {"C49": "CH1", "C52": "CH2", "C56": "CH3", "C59": "CH4", "C54": "CH2_O", "C61": "CH4_O"}
for cap, ic, pin in DECOUPLING:
    if ZONE_OF[cap] != "ISLAND":
        ZONE_OF[cap] = CAP_ZONE.get(cap, "MAIN")
    near(cap, ic, pin)
autoplace("C1", [("+12V", padpos("U1", 1), 1.0)])
autoplace("U2", [("+5V", padpos("U1", 3), 1.0)])
near("C5", "U2", 1)
near("C6", "U2", 5)
near("C7", "U2", 5)
autoplace("FB1", [("+3.3VA", padpos("C32", 1), 1.0)])
autoplace("C8", [("+3.3VA", padpos("FB1", 2), 1.0)])
autoplace("C9", [("+3.3VA", padpos("FB1", 2), 1.0)])

# keep a routing ring free around the fine-pitch ICs (decoupling caps already sit inside it)
for ic, m in (("U3", 2.6), ("U6", 1.8), ("U5", 1.2), ("U7", 1.2)):
    x0, y0, x1, y1 = placed[ic]
    placed["_ring_" + ic] = (x0 - m, y0 - m, x1 + m, y1 + m)
DECOUPLING += [("C1", "U1", 1), ("C5", "U2", 1), ("C6", "U2", 5), ("C7", "U2", 5),
               ("C8", "U6", 1), ("C9", "U6", 1), ("C18", "U3", 5), ("C19", "U3", 6)]

# everything else: greedy, most-connected first, close to the pads it shares a signal net with
FALLBACK = {"R1": (140.0, 99.0), "D3": (140.0, 99.0)}
autoplace("F1", [("VIN_RAW", padpos("J1", 1), 1.0)])
autoplace("D1", [("VIN_F", padpos("F1", 2), 1.0)])
autoplace("D2", [("+12V", padpos("D1", 1), 1.0)])
todo = [r for r in FPS if r not in placed]
todo = [r for r in FPS if r not in placed]


def signal_targets(ref):
    t = []
    for n in set(PARTS[ref].pinmap.values()):
        if n in EXCL or n == "NC":
            continue
        pts = []
        for other, rect in placed.items():
            if other == ref or other not in PARTS:
                continue
            for pad in FPS[other].Pads():
                if PARTS[other].pinmap.get(pad.GetNumber()) == n:
                    q = pad.GetPosition()
                    pts.append((q.x / 1e6, q.y / 1e6))
        if pts:
            t.append((n, (sum(p[0] for p in pts) / len(pts), sum(p[1] for p in pts) / len(pts)), 1.0))
    return t


while todo:
    if "U14" in placed and "C62" in todo:
        ZONE_OF["C62"] = "MAIN"
        near("C62", "U14", 1)
        DECOUPLING.append(("C62", "U14", 1))
        todo.remove("C62")
        continue
    scored = sorted(todo, key=lambda r: (-len(signal_targets(r)), r))
    ref = scored[0]
    t = signal_targets(ref)
    if not t:
        t = [(None, FALLBACK.get(ref, ((ZONES[ZONE_OF[ref]][0][0] + ZONES[ZONE_OF[ref]][0][2]) / 2,
                                        (ZONES[ZONE_OF[ref]][0][1] + ZONES[ZONE_OF[ref]][0][3]) / 2)), 1.0)]
    autoplace(ref, t)
    todo.remove(ref)

# ------------------------------------------------------------------ copper zones and keep-out
def zone(netname_, layer, rect, priority, name=None):
    z = pcbnew.ZONE(board)
    z.SetLayer(layer)
    if netname_:
        z.SetNet(net(netname_))
    x0, y0, x1, y1 = rect
    ol = z.Outline()
    ol.NewOutline()
    for x, y in ((x0, y0), (x1, y0), (x1, y1), (x0, y1)):
        ol.Append(MM(x), MM(y))
    z.SetAssignedPriority(priority)
    z.SetLocalClearance(MM(0.3))
    z.SetMinThickness(MM(0.25))
    z.SetPadConnection(pcbnew.ZONE_CONNECTION_THERMAL)
    z.SetIslandRemovalMode(pcbnew.ISLAND_REMOVAL_MODE_ALWAYS)
    if name:
        z.SetZoneName(name)
    board.Add(z)
    return z


ISO = (BX0, BY0, 131.0, 80.0)
zone("GND", pcbnew.In1_Cu, (BX0, BY0, BX1, BY1), 0, "Plan GND")
zone("/MCU et CAN-FD/GND_ISO", pcbnew.In1_Cu, ISO, 1, "Îlot CAN In1")
zone("+3V3", pcbnew.In2_Cu, (BX0, BY0, BX1, BY1), 0, "Plan +3V3")
zone("/MCU et CAN-FD/GND_ISO", pcbnew.In2_Cu, ISO, 1, "Îlot CAN In2")

ra = pcbnew.ZONE(board)
ra.SetIsRuleArea(True)
ra.SetLayerSet(pcbnew.LSET.AllCuMask(4))
ra.SetDoNotAllowTracks(True)
ra.SetDoNotAllowVias(True)
ra.SetDoNotAllowCopperPour(True)
ra.SetDoNotAllowPads(False)
ra.SetDoNotAllowFootprints(False)
ra.SetZoneName("Barrière ISOW1044")
x0 = padpos("U4", 11)[0] + 1.1
x1 = padpos("U4", 1)[0] - 1.1
ys = [padpos("U4", k)[1] for k in (1, 10)]
ol = ra.Outline()
ol.NewOutline()
for x, y in ((x0, min(ys) - 1.6), (x1, min(ys) - 1.6), (x1, max(ys) + 1.6), (x0, max(ys) + 1.6)):
    ol.Append(MM(x), MM(y))
board.Add(ra)


# ------------------------------------------------------------------ silkscreen references: 0.8 mm, horizontal, in a free spot
def rect_of(bb, m=0.0):
    return (bb.GetLeft() / 1e6 - m, bb.GetTop() / 1e6 - m, bb.GetRight() / 1e6 + m, bb.GetBottom() / 1e6 + m)


CELL = 4.0
grid = {}


def add_obs(r, owner):
    for gx in range(int(r[0] // CELL), int(r[2] // CELL) + 1):
        for gy in range(int(r[1] // CELL), int(r[3] // CELL) + 1):
            grid.setdefault((gx, gy), []).append((r, owner))


def hits(r, owner):
    seen = set()
    for gx in range(int(r[0] // CELL), int(r[2] // CELL) + 1):
        for gy in range(int(r[1] // CELL), int(r[3] // CELL) + 1):
            for o, ow in grid.get((gx, gy), ()):
                if id(o) in seen:
                    continue
                seen.add(id(o))
                if ow == ("crt", owner):
                    continue
                if r[0] < o[2] and r[2] > o[0] and r[1] < o[3] and r[3] > o[1]:
                    return True
    return False


for fp in board.GetFootprints():
    ref = fp.GetReference()
    for pad in fp.Pads():
        add_obs(rect_of(pad.GetBoundingBox(), 0.2), "pad")
    for g in fp.GraphicalItems():
        if g.GetLayer() == pcbnew.F_SilkS and g.GetClass() != "FP_TEXT":
            add_obs(rect_of(g.GetBoundingBox(), 0.08), "silk")
    if ref in placed:
        add_obs(placed[ref], ("crt", ref))
for h in ("H2", "H3", "H4", "H5"):
    FPS[h].Reference().SetVisible(False)

order = sorted((r for r in FPS if r not in ("H2", "H3", "H4", "H5")),
               key=lambda r: (placed[r][2] - placed[r][0]) * (placed[r][3] - placed[r][1]))
unplaced_txt = []
for ref in order:
    fp = FPS[ref]
    t = fp.Reference()
    t.SetVisible(True)
    t.SetTextSize(pcbnew.VECTOR2I(MM(0.8), MM(0.8)))
    t.SetTextThickness(MM(0.12))
    x0, y0, x1, y1 = placed[ref]
    cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
    done = False
    for vert in (False, True):
        t.SetTextAngle(pcbnew.EDA_ANGLE((90 if vert else 0) - fp.GetOrientationDegrees(), pcbnew.DEGREES_T))
        t.SetPosition(V(0, 0))
        bb = rect_of(t.GetBoundingBox())
        w, h = bb[2] - bb[0], bb[3] - bb[1]
        cands = []
        for g in (0.1, 0.5, 1.0, 1.6):
            cands += [(cx, y0 - h / 2 - g), (cx, y1 + h / 2 + g), (x0 - w / 2 - g, cy), (x1 + w / 2 + g, cy),
                      (x0 + w / 2, y0 - h / 2 - g), (x1 - w / 2, y0 - h / 2 - g),
                      (x0 + w / 2, y1 + h / 2 + g), (x1 - w / 2, y1 + h / 2 + g)]
        if (x1 - x0) > w + 1 and (y1 - y0) > h + 1:
            cands.append((cx, cy))
        for px, py in cands:
            r = (px - w / 2, py - h / 2, px + w / 2, py + h / 2)
            if r[0] < BX0 + 0.4 or r[1] < BY0 + 0.4 or r[2] > BX1 - 0.4 or r[3] > BY1 - 0.4:
                continue
            if hits(r, ref):
                continue
            t.SetPosition(V(px, py))
            add_obs(r, "txt")
            done = True
            break
        if done:
            break
    if not done:
        for ox, oy in OFFS[:6000]:
            for vert in (False, True):
                t.SetTextAngle(pcbnew.EDA_ANGLE((90 if vert else 0) - fp.GetOrientationDegrees(), pcbnew.DEGREES_T))
                t.SetPosition(V(0, 0))
                bb = rect_of(t.GetBoundingBox())
                w, h = bb[2] - bb[0], bb[3] - bb[1]
                px, py = cx + ox, cy + oy
                r = (px - w / 2, py - h / 2, px + w / 2, py + h / 2)
                if r[0] < BX0 + 0.4 or r[1] < BY0 + 0.4 or r[2] > BX1 - 0.4 or r[3] > BY1 - 0.4 or hits(r, ref):
                    continue
                t.SetPosition(V(px, py))
                add_obs(r, "txt")
                done = True
                break
            if done:
                break
    if not done:
        t.SetVisible(False)
        unplaced_txt.append(ref)
print("références masquées faute de place :", unplaced_txt)

pcbnew.SaveBoard(PCB, board)

# ------------------------------------------------------------------ rules : .kicad_pro and .kicad_dru
pro_path = os.path.join(OUT, PROJECT + ".kicad_pro")
pro = json.load(open(pro_path))
ds = pro["board"]["design_settings"]
ds["rules"].update({"min_clearance": 0.15, "min_track_width": 0.15, "min_via_diameter": 0.5,
                    "min_through_hole_diameter": 0.3, "min_via_annular_width": 0.1,
                    "min_copper_edge_clearance": 0.3, "min_hole_clearance": 0.25, "min_hole_to_hole": 0.25})
ds["track_widths"] = [0.0, 0.2, 0.3, 0.5, 0.8]
ds["via_dimensions"] = [{"diameter": 0.0, "drill": 0.0}, {"diameter": 0.6, "drill": 0.3}, {"diameter": 0.8, "drill": 0.4}]
ds["diff_pair_dimensions"] = [{"gap": 0.0, "via_gap": 0.0, "width": 0.0}]
base = dict(pro["net_settings"]["classes"][0])


def nclass(name, track, clear, via_d, via_drill, dp_w=0.2, dp_gap=0.25):
    c = dict(base)
    c.update({"name": name, "track_width": track, "clearance": clear, "via_diameter": via_d, "via_drill": via_drill,
              "diff_pair_width": dp_w, "diff_pair_gap": dp_gap, "diff_pair_via_gap": dp_gap})
    return c


pro["net_settings"]["classes"] = [
    nclass("Default", 0.2, 0.2, 0.6, 0.3),
    nclass("Puissance", 0.5, 0.25, 0.8, 0.4),
    nclass("Mesure", 0.25, 0.2, 0.6, 0.3, 0.25, 0.2),
    nclass("CAN_ISO", 0.3, 0.25, 0.6, 0.3),
]
PATTERNS = {
    "Puissance": ["*VIN_*", "+12V", "*SAFE_12V", "*SAFE_SUPPLY", "*LOOP_*", "*LATCH", "*_COIL"],
    "Mesure": ["*VS_*", "*SH_*", "*SHA_*", "*VDIV_*", "*INA_IN*", "*INA_VBUS", "*RS?_?", "*AUX*"],
    "CAN_ISO": ["*CAN_H", "*CAN_L", "*CAN_TERM", "*VISO", "*GND_ISO"],
}
pro["net_settings"]["netclass_patterns"] = [{"netclass": c, "pattern": p} for c, ps in PATTERNS.items() for p in ps]
pro["sheets"] = [[kgen.uid(PROJECT, "sheet", s.name), s.name] for s in SHEETS]
pro["meta"]["filename"] = PROJECT + ".kicad_pro"
json.dump(pro, open(pro_path, "w"), indent=2, ensure_ascii=False)
open(os.path.join(OUT, PROJECT + ".kicad_dru"), "w").write(
    "(version 1)\n"
    "(rule \"Isolation CAN-FD\"\n"
    "  (constraint clearance (min 4mm))\n"
    "  (condition \"A.hasNetclass('CAN_ISO') && !B.hasNetclass('CAN_ISO') && !B.memberOfFootprint('U4')\"))\n")

json.dump({"U3_rot": U3_ROT, "decoupling": DECOUPLING,
           "positions": {r: [round(FPS[r].GetPosition().x / 1e6, 2), round(FPS[r].GetPosition().y / 1e6, 2),
                             FPS[r].GetOrientationDegrees()] for r in FPS}},
          open(os.path.join(OUT, "placement.json"), "w"), indent=1)
print("U3 rot", U3_ROT, "parts", len(FPS), "nets", len(nets))
