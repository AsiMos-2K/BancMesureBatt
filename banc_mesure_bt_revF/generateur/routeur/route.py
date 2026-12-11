"""Negotiated-congestion grid router for the measurement board.

    python3 route2.py in.kicad_pcb out.kicad_pcb

Two signal layers (F.Cu, B.Cu); GND on In1 and +3V3 on In2 are reached by fan-out vias,
GND_ISO island on In1/In2. Exact clearance stamping and A* with 45 degree moves (rcore.c).
Routing: every net is routed with the copper of other signal nets as a cost (not a wall);
nets that still overlap are ripped up and routed again with a rising overlap cost and a
history cost on the contested cells (PathFinder), until no overlap remains.
"""
import sys, os, math, ctypes, time, json
import numpy as np
import pcbnew

HERE = os.path.dirname(os.path.abspath(__file__))
lib = ctypes.CDLL(os.path.join(HERE, "librcore.so"))
P_u8 = np.ctypeslib.ndpointer(np.uint8, flags="C_CONTIGUOUS")
P_i32 = np.ctypeslib.ndpointer(np.int32, flags="C_CONTIGUOUS")
P_f64 = np.ctypeslib.ndpointer(np.float64, flags="C_CONTIGUOUS")
lib.stamp.argtypes = [ctypes.c_int, ctypes.c_int, ctypes.c_double, ctypes.c_double, ctypes.c_double, ctypes.c_int,
                      P_i32, P_f64, P_i32, P_f64, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_uint8]
lib.astar2.argtypes = [ctypes.c_int, ctypes.c_int, P_u8, P_u8, P_u8, P_u8, ctypes.c_void_p, ctypes.c_void_p,
                       ctypes.c_double, ctypes.c_double, ctypes.c_int, P_i32, ctypes.c_int]
lib.astar2.restype = ctypes.c_int

G = 0.05            # grid, mm
MARGIN = 0.012      # extra clearance for rasterisation
BX0, BY0, BX1, BY1 = 100.0, 50.0, 230.0, 150.0
EDGE_CLR = 0.3
ISO_CLR = 4.0
ISLAND = (BX0, BY0, 131.0, 80.0)
VIA_COST = 45.0     # cells
TURN_COST = 0.6
MAXIT = int(os.environ.get("MAXIT", "40"))


def MM(v):
    return pcbnew.FromMM(float(v))


TOMM = pcbnew.ToMM

src, dst = sys.argv[1], sys.argv[2]
board = pcbnew.LoadBoard(src)
ns = board.GetDesignSettings().m_NetSettings
F, B = pcbnew.F_Cu, pcbnew.B_Cu

# ------------------------------------------------------------------ nets and classes
nets = {}
for name, ni in board.GetNetsByName().items():
    name = str(name)
    code = ni.GetNetCode()
    if code <= 0:
        continue
    nc = ns.GetEffectiveNetClass(name)
    nets[code] = dict(name=name, cls=nc.GetName(), w=TOMM(nc.GetTrackWidth()), clr=TOMM(nc.GetClearance()),
                      vd=TOMM(nc.GetViaDiameter()), vdrill=TOMM(nc.GetViaDrill()))
code_of = {v["name"]: k for k, v in nets.items()}
GND, P3V3 = code_of["GND"], code_of["+3V3"]
GNDISO = code_of["/MCU et CAN-FD/GND_ISO"]
PLANE = {GND, P3V3, GNDISO}
WIDE = {"+5V": 0.4, "+3.3VA": 0.3, "/MCU et CAN-FD/VISO": 0.4}
for n, w in WIDE.items():
    nets[code_of[n]]["w"] = w

MAXC = max(nets) + 1
NCLR = np.zeros(MAXC)
NISO = np.zeros(MAXC, bool)
for c, v in nets.items():
    NCLR[c] = v["clr"]
    NISO[c] = v["cls"] == "CAN_ISO"


def is_iso(code):
    return code > 0 and NISO[code]


def clr_vec(a, n, ex):
    """Required clearance between net a (being routed) and each obstacle (net n, exemption ex)."""
    ca = nets[a]["clr"]
    npos = np.clip(n, 0, MAXC - 1)
    out = np.maximum(ca, np.where(n > 0, NCLR[npos], 0.2))
    out = np.where((n > 0) & (NISO[npos] != NISO[a]) & (ex == 0), ISO_CLR, out)
    out = np.where(n == -4, max(ca, 0.2), out)
    out = np.where(n == -1, EDGE_CLR, out)
    out = np.where(n == -2, 0.0, out)
    out = np.where(n == -3, 0.3, out)
    return out


# ------------------------------------------------------------------ obstacles
# parallel lists: type (0 rrect, 1 capsule), params, layer mask, net, ISO exemption, kind, board item
#   net: >0 net code, -1 edge, -2 keep-out, -3 NPTH, -4 unconnected pad, -99 removed
#   kind: 0 fixed (pads, fan-outs), 1 signal track or via (soft for other nets), 2 plane THT pad
#   net <= GHOST: shield of a decoupling chain of net (GHOST - code); it blocks only that net (see chains)
GHOST = -1000
OT, OP, OL, ON, OX, OK_, OREF = [], [], [], [], [], [], []
VER = [0]
_cache = [None, -1]


def _add(t, p, lm, net, ref, ex, kind):
    OT.append(t); OP.append(p); OL.append(lm); ON.append(net); OREF.append(ref); OX.append(ex); OK_.append(kind)
    VER[0] += 1
    return len(OT) - 1


def add_rrect(cx, cy, hx, hy, ang, rr, lm, net, ref=None, ex=0, kind=0):
    c, s = math.cos(math.radians(ang)), math.sin(math.radians(ang))
    return _add(0, [cx, cy, hx, hy, c, s, rr, 0], lm, net, ref, ex, kind)


def add_seg(x1, y1, x2, y2, hw, lm, net, ref=None, kind=0):
    return _add(1, [x1, y1, x2, y2, hw, 0, 0, 0], lm, net, ref, 0, kind)


def arrays():
    if _cache[1] != VER[0]:
        _cache[0] = (np.array(OT, dtype=np.int32), np.ascontiguousarray(np.array(OP, dtype=np.float64)),
                     np.array(OL, dtype=np.int32), np.array(ON, dtype=np.int64), np.array(OX, dtype=np.int32),
                     np.array(OK_, dtype=np.int32))
        _cache[1] = VER[0]
    return _cache[0]


pads = {}
fine_fp = set()
for fp in board.GetFootprints():
    pl = list(fp.Pads())
    if len(pl) >= 8:
        pts = [(TOMM(p.GetPosition().x), TOMM(p.GetPosition().y)) for p in pl]
        mind = min(math.dist(a, c) for i, a in enumerate(pts) for c in pts[i + 1:])
        if mind <= 0.66:
            fine_fp.add(fp.GetReference())
    for pad in pl:
        pos = pad.GetPosition()
        cx, cy = TOMM(pos.x), TOMM(pos.y)
        sx, sy = TOMM(pad.GetSize().x), TOMM(pad.GetSize().y)
        ang = -pad.GetOrientation().AsDegrees()
        shape = pad.GetShape()
        if shape == pcbnew.PAD_SHAPE_CIRCLE:
            rr = sx / 2
        elif shape == pcbnew.PAD_SHAPE_OVAL:
            rr = min(sx, sy) / 2
        elif shape == pcbnew.PAD_SHAPE_ROUNDRECT:
            rr = TOMM(pad.GetRoundRectCornerRadius())
        else:
            rr = 0.0
        anchor = None
        if shape == pcbnew.PAD_SHAPE_CUSTOM:
            # obstacle: the bounding box; connection target: the anchor pad, inside the real copper
            anchor = (cx, cy, sx / 2, sy / 2, ang)
            bb = pad.GetBoundingBox()
            cx, cy = TOMM(bb.GetCenter().x), TOMM(bb.GetCenter().y)
            sx, sy = TOMM(bb.GetWidth()), TOMM(bb.GetHeight())
            ang, rr = 0.0, 0.0
        attr = pad.GetAttribute()
        code = pad.GetNetCode()
        if attr == pcbnew.PAD_ATTRIB_NPTH:
            d = TOMM(pad.GetDrillSize().x)
            add_rrect(cx, cy, d / 2, d / 2, 0, d / 2, 3, -3)
            continue
        lm = (1 if pad.IsOnLayer(F) else 0) | (2 if pad.IsOnLayer(B) else 0)
        if attr == pcbnew.PAD_ATTRIB_PTH:
            lm = 3
        if sx <= 0 or lm == 0:
            continue
        kind = 2 if (attr == pcbnew.PAD_ATTRIB_PTH and code > 0 and nets[code]["name"] in ("GND", "+3V3")) else 0
        oi = add_rrect(cx, cy, sx / 2, sy / 2, ang, rr, lm, code if code > 0 else -4, pad,
                       ex=1 if (fp.GetReference() == "U4" or code <= 0) else 0, kind=kind)
        if code > 0 and anchor:
            oi = add_rrect(anchor[0], anchor[1], anchor[2], anchor[3], anchor[4], 0.0, lm, code, None)
        if code > 0:
            pads.setdefault(code, []).append(dict(pad=pad, x=cx, y=cy, hx=sx / 2, hy=sy / 2, ang=ang, rr=rr, lm=lm,
                                                  smd=attr != pcbnew.PAD_ATTRIB_PTH, ref=fp.GetReference(),
                                                  fpx=TOMM(fp.GetPosition().x), fpy=TOMM(fp.GetPosition().y),
                                                  oi=oi))

for (x1, y1, x2, y2) in ((BX0, BY0, BX1, BY0), (BX1, BY0, BX1, BY1), (BX1, BY1, BX0, BY1), (BX0, BY1, BX0, BY0)):
    add_seg(x1, y1, x2, y2, 0.0, 3, -1)
for z in board.Zones():
    if z.GetIsRuleArea():
        bb = z.GetBoundingBox()
        x0, y0, x1, y1 = TOMM(bb.GetX()), TOMM(bb.GetY()), TOMM(bb.GetRight()), TOMM(bb.GetBottom())
        add_rrect((x0 + x1) / 2, (y0 + y1) / 2, (x1 - x0) / 2, (y1 - y0) / 2, 0, 0, 3, -2)

# ------------------------------------------------------------------ grid and costs
GW, GH = int(round((BX1 - BX0) / G)) + 1, int(round((BY1 - BY0) / G)) + 1
HIST = np.zeros((2, GH, GW), np.float32)
PRES = [float(os.environ.get("PRES0", "20"))]   # cost per cell of overlapping another net's copper
VMUL = 10.0                                     # a via inside another net's copper costs this many cells


def window(x0, y0, x1, y1, m):
    i0 = max(0, int((x0 - m - BX0) / G)); i1 = min(GW - 1, int((x1 + m - BX0) / G) + 1)
    j0 = max(0, int((y0 - m - BY0) / G)); j1 = min(GH - 1, int((y1 + m - BY0) / G) + 1)
    return i0, j0, i1 - i0 + 1, j1 - j0 + 1


def _stamp(win, r, val=1, both=True):
    i0, j0, W, H = win
    ox, oy = BX0 + i0 * G, BY0 + j0 * G
    t, p, l, n, ex, kind = arrays()
    out = np.zeros((2, H, W), np.uint8)
    lib.stamp(W, H, ox, oy, G, len(t), t, p, l, np.ascontiguousarray(r, dtype=np.float64),
              out[0].ctypes.data, out[1].ctypes.data, val)
    return out


def maps(net, win, hw, vr, soft=True):
    """Blocked cells (2,H,W), via-blocked cells (H,W), and with soft=True the float costs
    (2,H,W) and via costs (H,W) for routing `net` with half width hw and via radius vr."""
    i0, j0, W, H = win
    ox, oy = BX0 + i0 * G, BY0 + j0 * G
    t, p, l, n, ex, kind = arrays()
    clr = clr_vec(net, n, ex)
    own = n == net
    dead = n == -99
    ghost = n <= GHOST
    gown = ghost & ((GHOST - n) == net)
    softsel = (kind == 1) & ~own & ~dead
    r = np.where(own | dead, np.nan, hw + clr + MARGIN)
    r = np.where(ghost, np.where(gown, hw + 0.05 + MARGIN, np.nan), r)
    blk = _stamp(win, np.where(softsel, np.nan, r) if soft else r)
    vr_ = np.where(own | dead, np.nan, vr + clr + MARGIN)
    vr_ = np.where(own & (kind != 1) & (t == 0), vr + 0.05, vr_)      # no via in own pads
    vr_ = np.where(own & (kind == 1) & (t == 0), 0.30, vr_)           # hole spacing to own vias
    vr_ = np.where((kind == 2) & ~own, vr + 0.7, vr_)                 # keep plane thermals whole
    vr_ = np.where(ghost, np.where(gown, vr + 0.05 + MARGIN, np.nan), vr_)
    vb = _stamp(win, np.where(softsel, np.nan, vr_) if soft else vr_)
    vblk = vb[0] | vb[1]
    xs = ox + np.arange(W) * G
    ys = oy + np.arange(H) * G
    if is_iso(net):
        out = ~((xs[None, :] < ISLAND[2] - hw - 0.2) & (ys[:, None] < ISLAND[3] - hw - 0.2))
        blk[:, out] = 1
        vblk[~((xs[None, :] < ISLAND[2] - vr - 0.3) & (ys[:, None] < ISLAND[3] - vr - 0.3))] = 1
    else:
        near = (xs[None, :] < ISLAND[2] + 0.5 + hw) & (ys[:, None] < ISLAND[3] + 0.5 + hw)
        blk[:, near] = 1
        vblk[(xs[None, :] < ISLAND[2] + ISO_CLR + vr) & (ys[:, None] < ISLAND[3] + ISO_CLR + vr)] = 1
    if not soft:
        return blk, vblk, None, None
    occ = _stamp(win, np.where(softsel, r, np.nan))
    occv = _stamp(win, np.where(softsel, vr + clr + MARGIN, np.nan))
    hist = HIST[:, j0:j0 + H, i0:i0 + W]
    # present overlap cost, multiplied by the history of the cell (PathFinder), plus the history itself
    cost = np.ascontiguousarray(occ.astype(np.float32) * PRES[0] * (1.0 + hist) + hist)
    hv = np.maximum(hist[0], hist[1])
    vcost = np.ascontiguousarray((occv[0] | occv[1]).astype(np.float32) * PRES[0] * VMUL * (1.0 + hv) + hv * VMUL)
    return blk, vblk, cost, vcost


def own_mask(net, win, items):
    """Cells on own copper: pads and vias (inside), track centre lines."""
    t, p, l, n, ex, kind = arrays()
    r = np.full(len(t), np.nan)
    for k in items:
        r[k] = 0.6 * G - p[k][4] if t[k] == 1 else 0.0
    return _stamp(win, r)


# ------------------------------------------------------------------ board items
tracks = {}
via_count = [0]


def new_track(net, layer, x1, y1, x2, y2, w, kind=1):
    tr = pcbnew.PCB_TRACK(board)
    tr.SetStart(pcbnew.VECTOR2I(MM(x1), MM(y1)))
    tr.SetEnd(pcbnew.VECTOR2I(MM(x2), MM(y2)))
    tr.SetWidth(MM(w))
    tr.SetLayer(layer)
    tr.SetNetCode(net)
    board.Add(tr)
    k = add_seg(x1, y1, x2, y2, w / 2, 1 if layer == F else 2, net, tr, kind=kind)
    if kind == 1:
        tracks.setdefault(net, []).append(k)
    return k


def new_via(net, x, y, d, drill, kind=1):
    v = pcbnew.PCB_VIA(board)
    v.SetPosition(pcbnew.VECTOR2I(MM(x), MM(y)))
    v.SetWidth(MM(d))
    v.SetDrill(MM(drill))
    v.SetLayerPair(F, B)
    v.SetNetCode(net)
    board.Add(v)
    k = add_rrect(x, y, d / 2, d / 2, 0, d / 2, 3, net, v, kind=kind)
    if kind == 1:
        tracks.setdefault(net, []).append(k)
    via_count[0] += 1
    return k


def kill(k):
    it = OREF[k]
    if it is not None:
        board.Remove(it)
        OREF[k] = None
    ON[k] = -99
    OL[k] = 0
    VER[0] += 1


def remove_net_routing(net):
    for k in tracks.get(net, []):
        if ON[k] == net:
            kill(k)
    tracks[net] = []


def compact():
    """Drop removed obstacles and renumber."""
    global OT, OP, OL, ON, OX, OK_, OREF
    keep = [k for k in range(len(OT)) if ON[k] != -99]
    remap = {k: i for i, k in enumerate(keep)}
    OT = [OT[k] for k in keep]; OP = [OP[k] for k in keep]; OL = [OL[k] for k in keep]
    ON = [ON[k] for k in keep]; OX = [OX[k] for k in keep]; OK_ = [OK_[k] for k in keep]; OREF = [OREF[k] for k in keep]
    for net in tracks:
        tracks[net] = [remap[k] for k in tracks[net] if k in remap]
    for net in pads:
        for pd in pads[net]:
            pd["oi"] = remap[pd["oi"]]
    VER[0] += 1


# ------------------------------------------------------------------ fan-out vias for plane nets
def fanout(pd, net, avoid=None):
    vd, vdrill = nets[net]["vd"], nets[net]["vdrill"]
    vr = vd / 2
    inward = pd["ref"] in fine_fp
    for w in (0.3, 0.25, 0.2):
        hw = w / 2
        win = window(pd["x"] - 3.5, pd["y"] - 3.5, pd["x"] + 3.5, pd["y"] + 3.5, 0.5)
        blk, vblk, _, _ = maps(net, win, hw + 0.03, vr, soft=False)
        i0, j0, W, H = win
        ox, oy = BX0 + i0 * G, BY0 + j0 * G
        ownm = own_mask(net, win, [pd["oi"]])
        away = (pd["x"] - pd["fpx"], pd["y"] - pd["fpy"])
        an = math.hypot(*away) or 1.0
        best = None
        for k in range(16):
            a = k * math.pi / 8
            dx, dy = math.cos(a), math.sin(a)
            for dist in np.arange(0.4, 2.8, G):
                x, y = pd["x"] + dx * dist, pd["y"] + dy * dist
                ci, cj = int(round((x - ox) / G)), int(round((y - oy) / G))
                if not (0 <= ci < W and 0 <= cj < H):
                    break
                if vblk[cj, ci] or blk[0, cj, ci] or blk[1, cj, ci]:
                    continue
                ok = True
                steps = int(dist / (G / 2)) + 1
                for s in range(steps + 1):
                    px, py = pd["x"] + dx * dist * s / steps, pd["y"] + dy * dist * s / steps
                    qi, qj = int(round((px - ox) / G)), int(round((py - oy) / G))
                    if blk[0, qj, qi] and not ownm[0, qj, qi]:
                        ok = False
                        break
                if not ok:
                    break
                dot = (dx * away[0] + dy * away[1]) / an
                score = dist + (0.8 * dot if inward else -0.4 * dot)
                if avoid is not None:   # keep the plane via on the far side of a decoupling cap
                    ax, ay = avoid[0] - pd["x"], avoid[1] - pd["y"]
                    score += 1.5 * (dx * ax + dy * ay) / (math.hypot(ax, ay) or 1.0)
                if best is None or score < best[0]:
                    best = (score, ox + ci * G, oy + cj * G)
                break
        if best:
            _, x, y = best
            new_track(net, F, pd["x"], pd["y"], x, y, w, kind=0)
            new_via(net, x, y, vd, vdrill, kind=0)
            return True
    return False


# ------------------------------------------------------------------ routing one connection
def path_to_geometry(path, win):
    i0, j0, W, H = win
    ox, oy = BX0 + i0 * G, BY0 + j0 * G
    cells = []
    for idx in path[::-1]:
        l, rem = divmod(int(idx), W * H)
        y, x = divmod(rem, W)
        cells.append((l, x, y))
    runs, cur, vias = [], [cells[0]], []
    for c in cells[1:]:
        if c[0] != cur[-1][0]:
            runs.append(cur)
            vias.append(c)
            cur = [c]
        else:
            cur.append(c)
    runs.append(cur)
    segs = []
    for run in runs:
        l = run[0][0]
        pts = [(x, y) for _, x, y in run]
        out = [pts[0]]
        d0 = None
        for a, b in zip(pts, pts[1:]):
            d = (b[0] - a[0], b[1] - a[1])
            if d != d0 and d0 is not None:
                out.append(a)
            d0 = d
        out.append(pts[-1])
        for a, b in zip(out, out[1:]):
            if a != b:
                segs.append((l, ox + a[0] * G, oy + a[1] * G, ox + b[0] * G, oy + b[1] * G))
    return segs, [(ox + x * G, oy + y * G) for _, x, y in vias]


def snap_start(net, x, y, layer):
    """If (x, y) lies inside an own track (not at an end), split that track there (T-join)."""
    best = None
    for k in tracks.get(net, []):
        if OT[k] != 1 or ON[k] != net or OL[k] != (1 if layer == F else 2):
            continue
        x1, y1, x2, y2, hw = OP[k][:5]
        vx, vy = x2 - x1, y2 - y1
        L = vx * vx + vy * vy
        if L == 0:
            continue
        t = min(1, max(0, ((x - x1) * vx + (y - y1) * vy) / L))
        px, py = x1 + t * vx, y1 + t * vy
        d = math.hypot(px - x, py - y)
        if d < 0.75 * G and (best is None or d < best[0]):
            best = (d, k, px, py, t)
    if not best:
        return x, y
    d, k, px, py, t = best
    if 1e-6 < t < 1 - 1e-6:
        x1, y1, x2, y2, hw = OP[k][:5]
        kill(k)
        new_track(net, layer, x1, y1, px, py, hw * 2)
        new_track(net, layer, px, py, x2, y2, hw * 2)
    return px, py


def route_connection(net, items, tp, margin, soft=True, max_exp=8_000_000):
    w = nets[net]["w"]
    hw = w / 2
    vd, vdrill = nets[net]["vd"], nets[net]["vdrill"]
    xs, ys = [tp["x"]], [tp["y"]]
    for k in items:
        xs += [OP[k][0], OP[k][2] if OT[k] == 1 else OP[k][0]]
        ys += [OP[k][1], OP[k][3] if OT[k] == 1 else OP[k][1]]
    win = window(min(xs), min(ys), max(xs), max(ys), margin)
    for ahw in ((hw, 0.1) if hw > 0.1 else (hw,)):
        blk, vblk, cost, vcost = maps(net, win, ahw, vd / 2, soft=soft)
        srcm = own_mask(net, win, items) & (1 - blk)
        dstm = own_mask(net, win, [tp["oi"]]) & (1 - blk)
        if not srcm.any() or not dstm.any():
            continue
        path = np.zeros(4_000_000, np.int32)
        n = lib.astar2(win[2], win[3], np.ascontiguousarray(blk), np.ascontiguousarray(vblk),
                       np.ascontiguousarray(srcm), np.ascontiguousarray(dstm),
                       cost.ctypes.data if cost is not None else None,
                       vcost.ctypes.data if vcost is not None else None,
                       VIA_COST, TURN_COST, max_exp, path, len(path))
        if n == 0:
            continue
        segs, vias = path_to_geometry(path[:n], win)
        ww = ahw * 2
        if segs:
            l, x1, y1, x2, y2 = segs[0]
            sx, sy = snap_start(net, x1, y1, F if l == 0 else B)
            segs[0] = (l, sx, sy, x2, y2)
        for l, x1, y1, x2, y2 in segs:
            new_track(net, F if l == 0 else B, x1, y1, x2, y2, ww)
        for x, y in vias:
            new_via(net, x, y, vd, vdrill)
        return ww
    return None


PRIO = {"Puissance": 0, "Mesure": 1, "CAN_ISO": 2, "Default": 3}


def hpwl(net):
    ps = pads[net]
    return (max(p["x"] for p in ps) - min(p["x"] for p in ps)) + (max(p["y"] for p in ps) - min(p["y"] for p in ps))


failed = {}       # net -> list of pads not reached (hard block)
narrowed = {}


def route_net(net, soft=True, margins=(4.0, 15.0, 60.0)):
    remove_net_routing(net)
    failed.pop(net, None)
    narrowed.pop(net, None)
    ps = list(pads[net])
    done = [ps[0]]
    todo = ps[1:]
    while todo:
        todo.sort(key=lambda p: min(math.hypot(p["x"] - q["x"], p["y"] - q["y"]) for q in done))
        tp = todo.pop(0)
        ww = None
        for m in margins:
            items = [q["oi"] for q in done] + [k for k in tracks.get(net, []) if ON[k] == net]
            ww = route_connection(net, items, tp, m, soft=soft)
            if ww is not None:
                break
        if ww is None:
            failed.setdefault(net, []).append(tp)
        else:
            done.append(tp)
            if ww < nets[net]["w"] - 1e-6:
                narrowed.setdefault(net, []).append(tp["ref"])


def conflicts(net):
    """Cells where the net's tracks/vias violate clearance to other nets' tracks/vias.
    Returns list of (layer, gy, gx) global cells (empty if legal)."""
    items = [k for k in tracks.get(net, []) if ON[k] == net]
    if not items:
        return []
    t, p, l, n, ex, kind = arrays()
    xs = [p[k][0] for k in items] + [p[k][2] if t[k] == 1 else p[k][0] for k in items]
    ys = [p[k][1] for k in items] + [p[k][3] if t[k] == 1 else p[k][1] for k in items]
    win = window(min(xs), min(ys), max(xs), max(ys), 1.0)
    i0, j0, W, H = win
    clr = clr_vec(net, n, ex)
    others = (kind == 1) & (n != net) & (n != -99)
    out = []
    groups = {}
    for k in items:
        groups.setdefault((t[k], round(p[k][4] if t[k] == 1 else p[k][2], 4)), []).append(k)
    for (tt, h), ks in groups.items():
        r = np.where(others, h + clr + MARGIN, np.nan)
        occ = _stamp(win, r)
        mine = own_mask(net, win, ks) if tt == 1 else _stamp(win, np.where(np.isin(np.arange(len(t)), ks), 0.6 * G - h, np.nan))
        hit = np.argwhere((occ & mine) > 0)
        for L, y, x in hit:
            out.append((L, y + j0, x + i0))
    return out


# ------------------------------------------------------------------ decoupling chains
# Supply pin -> nearest cap -> next cap, on F.Cu, laid first. The supply (plane via or track) may only
# reach the chain at its last cap: the pin and the caps before it are shielded against their own net.
DECOUPLING = [  # condensateur, circuit, broche (same list as pcb.py placement)
    ("C10", "U3", 1), ("C11", "U3", 16), ("C12", "U3", 32), ("C15", "U3", 32), ("C13", "U3", 48), ("C14", "U3", 64),
    ("C16", "U3", 29), ("C17", "U3", 28),
    ("C23", "U4", 1), ("C21", "U4", 9), ("C22", "U4", 9), ("C26", "U4", 20), ("C24", "U4", 12), ("C25", "U4", 13),
    ("C32", "U6", 1), ("C31", "U6", 1), ("C33", "U6", 20), ("C29", "U5", 6), ("C46", "U7", 1), ("C47", "U7", 1),
    ("C54", "U10", 8), ("C61", "U13", 8), ("C49", "U8", 6), ("C52", "U9", 6), ("C56", "U11", 6), ("C59", "U12", 6),
    ("C3", "U1", 1), ("C2", "U1", 1), ("C4", "U1", 3), ("C5", "U2", 1), ("C6", "U2", 5), ("C7", "U2", 5),
    ("C62", "U14", 1),
]
CHAIN_MAX = 4.5     # mm, pin to cap: farther caps stay ordinary members of the net


def find_pd(ref, num=None, net=None):
    for c, ps in pads.items():
        for pd in ps:
            if pd["ref"] == ref and (num is None or pd["pad"].GetNumber() == str(num)) and (net is None or c == net):
                return c, pd
    return None, None


def route_link(net, a, b, allowed):
    """Track on F.Cu only, no via, from pad a to pad b; own copper other than `allowed` is a wall."""
    xs, ys = [a["x"], b["x"]], [a["y"], b["y"]]
    win = window(min(xs), min(ys), max(xs), max(ys), 2.5)
    t, p, l, n, ex, kind = arrays()
    for w in (0.3, 0.25, 0.2):
        hw = w / 2
        blk, vblk, _, _ = maps(net, win, hw, 0.3, soft=False)
        r = np.full(len(t), np.nan)
        for k in np.nonzero(n == net)[0]:
            if k not in allowed:
                r[k] = hw + nets[net]["clr"] + MARGIN
        blk = blk | _stamp(win, r)
        blk[1] = 1
        vblk = np.ones_like(vblk)
        srcm = own_mask(net, win, [a["oi"]]) & (1 - blk)
        dstm = own_mask(net, win, [b["oi"]]) & (1 - blk)
        if not srcm.any() or not dstm.any():
            continue
        path = np.zeros(2_000_000, np.int32)
        m = lib.astar2(win[2], win[3], np.ascontiguousarray(blk), np.ascontiguousarray(vblk),
                       np.ascontiguousarray(srcm), np.ascontiguousarray(dstm), None, None,
                       VIA_COST, TURN_COST, 2_000_000, path, len(path))
        if m == 0:
            continue
        segs, vias = path_to_geometry(path[:m], win)
        assert not vias
        return [new_track(net, F, x1, y1, x2, y2, w, kind=0) for _, x1, y1, x2, y2 in segs]
    return None


def shield_pad(pd, net):
    add_rrect(pd["x"], pd["y"], pd["hx"], pd["hy"], pd["ang"], pd["rr"], pd["lm"], GHOST - net)


def shield_track(k, net, keep_pad=None):
    """Shield a chain track, except the part lying on keep_pad (the last cap, where the supply joins)."""
    x1, y1, x2, y2, hw = OP[k][:5]
    L = math.hypot(x2 - x1, y2 - y1)
    nstep = max(1, int(L / 0.02))
    run = None
    pts = [(x1 + (x2 - x1) * i / nstep, y1 + (y2 - y1) * i / nstep) for i in range(nstep + 1)]
    for q in pts + [None]:
        out = q is not None and (keep_pad is None or not keep_pad.HitTest(pcbnew.VECTOR2I(MM(q[0]), MM(q[1]))))
        if out and run is None:
            run = [q, q]
        elif out:
            run[1] = q
        elif run is not None:
            add_seg(run[0][0], run[0][1], run[1][0], run[1][1], hw, 1, GHOST - net)
            run = None


chains, chain_fail = [], []
groups = {}
for cap, ic, num in DECOUPLING:
    net, pin = find_pd(ic, num)
    _, cpd = find_pd(cap, net=net)
    if pin is None or cpd is None:
        continue
    d = math.dist((pin["x"], pin["y"]), (cpd["x"], cpd["y"]))
    if d <= CHAIN_MAX:
        groups.setdefault((net, ic, num), [pin]).append((d, cpd))
for (net, ic, num), g in groups.items():
    pin, caps = g[0], [c for _, c in sorted(g[1:], key=lambda e: e[0])]
    seq = [pin] + caps
    links = []
    for a, b in zip(seq, seq[1:]):
        allowed = {a["oi"], b["oi"]} | {k for ks in links for k in ks}
        ks = route_link(net, a, b, allowed)
        if ks is None:
            break
        links.append(ks)
    if len(links) < len(caps):
        chain_fail.append((ic, num))
        for ks in links:
            for k in ks:
                kill(k)
        continue
    last = caps[-1]
    for pd in seq[:-1]:
        shield_pad(pd, net)
        pads[net].remove(pd)
    for i, ks in enumerate(links):
        for k in ks:
            shield_track(k, net, last["pad"] if i == len(links) - 1 else None)
    last["avoid"] = (seq[-2]["x"], seq[-2]["y"])
    chains.append(dict(net=net, ic=ic, pin=num, caps=[c["ref"] for c in caps]))
print(f"decoupling chains: {len(chains)} laid, failed {chain_fail}", flush=True)

# ------------------------------------------------------------------ main flow
t0 = time.time()
fail_fan = []
for net in sorted(PLANE):
    for pd in pads.get(net, []):
        if pd["smd"] and not fanout(pd, net, pd.get("avoid")):
            fail_fan.append((nets[net]["name"], pd["ref"]))
print(f"fan-out: {via_count[0]} vias, {len(fail_fan)} failed {fail_fan}  ({time.time() - t0:.0f}s)", flush=True)

order = [n for n in pads if n not in PLANE and len(pads[n]) > 1]
order.sort(key=lambda n: (PRIO.get(nets[n]["cls"], 3), hpwl(n)))

todo = list(order)
history = []
for it in range(MAXIT):
    for net in todo:
        route_net(net)
    conf = {}
    for net in order:
        c = conflicts(net)
        if c:
            conf[net] = c
    nf = sum(len(v) for v in failed.values())
    history.append((it, len(todo), len(conf), nf))
    print(f"iter {it}: routed {len(todo)}, overlapping nets {len(conf)}, hard failures {nf}, pres {PRES[0]:.0f} "
          f"({time.time() - t0:.0f}s)  {[nets[n]['name'] for n in list(conf)[:8]]}", flush=True)
    if not conf:
        break
    for net, cells in conf.items():
        c = np.array(cells)
        HIST[c[:, 0], c[:, 1], c[:, 2]] += 1.0
    PRES[0] = min(PRES[0] * 1.3, 2000.0)
    todo = [n for n in order if n in conf]
    if sum(1 for o in ON if o == -99) > 0.3 * len(ON):
        compact()

# legalise anything still overlapping: route it with other nets as walls
left = [n for n in order if conflicts(n)]
for net in left:
    route_net(net, soft=False)
nf = sum(len(v) for v in failed.values())
print(f"routing done: still overlapping before legalisation {len(left)}, hard failures {nf}, vias {via_count[0]} "
      f"({time.time() - t0:.0f}s)")
for net, tps in failed.items():
    for tp in tps:
        print("   FAIL", nets[net]["name"], tp["ref"], tp["pad"].GetNumber())
print("narrowed:", {nets[n]["name"]: v for n, v in narrowed.items()})
# J4 (2x05, 2.54 mm): an inner pin only reaches the +3V3 plane from the outside of the header.
# 45 deg spokes give it two spokes there; KiCad 10 uses 90 deg by default and leaves one (starved_thermal).
for pad in board.FindFootprintByReference("J4").Pads():
    if pad.GetNumber() == "8":
        pad.SetThermalSpokeAngleDegrees(45)
pcbnew.SaveBoard(dst, board)
json.dump(dict(failed=[(nets[n]["name"], tp["ref"], tp["pad"].GetNumber()) for n, tps in failed.items() for tp in tps],
               fanout_failed=fail_fan, narrowed={nets[n]["name"]: v for n, v in narrowed.items()},
               vias=via_count[0], history=history), open(dst + ".json", "w"), indent=1)
