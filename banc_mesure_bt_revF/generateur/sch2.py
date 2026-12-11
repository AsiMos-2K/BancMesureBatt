import re
"""Readable schematic drawing: hand placement of symbols, orthogonal auto-wiring.

Each sheet is drawn by a layout script that places every symbol (positions in units
of 2.54 mm) and says which pins are wired together. Pins of the same signal net that
belong to the same block are wired; power nets are wired only where asked. Every
wired cluster gets a net label (so net names stay identical to the netlist) or a
power symbol. Wires never touch pins or wires of another cluster, and only cross
them straight through, so the drawn connectivity equals the netlist.
"""
import heapq
from kgen import S, uid, flat_symbol, sym_pins, unit_count, fmt, font, stroke, POWER, RowBreak

G = 1.27            # routing grid, mm
U = 2.54            # placement unit, mm
OPP = {(1, 0): (-1, 0), (-1, 0): (1, 0), (0, 1): (0, -1), (0, -1): (0, 1)}
ORI = {(1, 0): "H", (-1, 0): "H", (0, 1): "V", (0, -1): "V"}
DIR4 = ((1, 0), (-1, 0), (0, 1), (0, -1))


def tf(px, py, rot, mirror):
    """Library point (y up) to sheet offset (y down) for a symbol rotation/mirror."""
    x, y = px, -py
    for _ in range((rot % 360) // 90):
        x, y = y, -x
    if mirror == "x":
        y = -y
    if mirror == "y":
        x = -x
    return x, y


def tdir(d, rot, mirror):
    x, y = d
    for _ in range((rot % 360) // 90):
        x, y = y, -x
    if mirror == "x":
        y = -y
    if mirror == "y":
        x = -x
    return (int(round(x)), int(round(y)))


def gi(v):
    return int(round(v / G))


def tw(s, size=1.27):
    """Rough text width in mm for KiCad's stroke font."""
    return max(1, len(s)) * 0.92 * size + 0.3


def _pts(e, out):
    if not isinstance(e, list) or not e:
        return
    tag = e[0]
    if tag == S("xy") or tag == S("start") or tag == S("end") or tag == S("mid"):
        out.append((float(e[1]), float(e[2])))
        return
    if tag == S("circle"):
        c = [x for x in e if isinstance(x, list) and x and x[0] == S("center")][0]
        r = [x for x in e if isinstance(x, list) and x and x[0] == S("radius")][0]
        cx, cy, rr = float(c[1]), float(c[2]), float(r[1])
        out += [(cx - rr, cy - rr), (cx + rr, cy + rr)]
        return
    if tag in (S("text"), S("pin"), S("property")):
        return
    for x in e[1:]:
        _pts(x, out)


_bodycache = {}


def body_box(lib_id, unit):
    key = (lib_id, unit)
    if key not in _bodycache:
        sym = flat_symbol(lib_id)
        pts = []
        for sub in sym:
            if isinstance(sub, list) and sub and sub[0] == S("symbol"):
                nm = str(sub[1])
                parts = nm.rsplit("_", 2)
                u, st = int(parts[-2]), int(parts[-1])
                if u in (0, unit) and st in (0, 1):
                    for x in sub[2:]:
                        _pts(x, pts)
        if not pts:
            pts = [(0, 0)]
        xs = [p[0] for p in pts]
        ys = [p[1] for p in pts]
        _bodycache[key] = (min(xs), max(xs), min(ys), max(ys))
    return _bodycache[key]


class Drawing:
    def __init__(self, project, sheet, global_nets, W=420, H=297):
        self.project, self.sheet = project, sheet
        self.global_nets = global_nets
        self.W, self.H = W, H
        self.parts = {p.ref: p for p in sheet.parts if not isinstance(p, RowBreak)}
        self.pl = {}            # (ref, unit) -> (x_mm, y_mm, rot, mirror, fieldopts)
        self.blocks = []        # (refs, power nets)
        self.groups = []        # (net, [pinrefs]) explicit wired clusters
        self.texts = []
        self.stublen = {}       # pinref -> stub cells
        self.no_label = set()
        self.label_hint = {}    # net -> preferred pinref for the label
        self.warn = []
        self.pwr_style = {}     # pinref -> 'side' to allow sideways power symbol

    # ------------------------------------------------------------ layout API
    def put(self, ref, x, y, rot=0, mirror=None, unit=1, f=None):
        if ref not in self.parts:
            raise KeyError(f"{self.sheet.name}: unknown ref {ref}")
        self.pl[(ref, unit)] = (round(x * U / G) * G, round(y * U / G) * G, rot, mirror, f or {})

    def block(self, *refs, power=()):
        self.blocks.append((set(refs), set(power)))

    def stub(self, n, *pinrefs):
        for pr in pinrefs:
            self.stublen[pr] = n

    def group(self, *pinrefs):
        self.groups.append(list(pinrefs))

    def text(self, x, y, s, size=2.0, bold=True):
        self.texts.append((x * U, y * U, s, size, bold))

    # ------------------------------------------------------------ geometry
    def _cells_rect(self, x0, y0, x1, y1):
        """Cells whose centre lies in the mm rectangle."""
        i0, i1 = int(-(-min(x0, x1) // G)), int(max(x0, x1) // G)
        j0, j1 = int(-(-min(y0, y1) // G)), int(max(y0, y1) // G)
        return [(i, j) for i in range(i0, i1 + 1) for j in range(j0, j1 + 1)]

    def build(self):
        self.blocked = set()
        self.lblzone = set()    # cells next to global labels: no wires, other labels allowed
        self.wires = {}         # cell -> {cid: set(H/V/P)}
        self.edges = {}         # cid -> set of (cellA, cellB) sorted
        self.pinat = {}         # cell -> pin index
        self.special = set()    # cells that must split wires (pins, label anchors, symbol anchors)
        self.items = []
        self.pins = []
        self.annot = []         # (kind, cid, cell, dir) for labels/power symbols
        missing = [r for r in self.parts if not any((r, u) in self.pl for u in range(1, unit_count(self.parts[r].lib_id) + 1))]
        if missing:
            raise ValueError(f"{self.sheet.name}: not placed: {missing}")
        # --- symbols and pins
        self.symbox = {}
        for (ref, unit), (x, y, rot, mir, fo) in self.pl.items():
            p = self.parts[ref]
            bx0, bx1, by0, by1 = body_box(p.lib_id, unit)
            corners = [tf(a, b, rot, mir) for a in (bx0, bx1) for b in (by0, by1)]
            pts = []
            seen = set()
            for q in sym_pins(p.lib_id):
                if q["unit"] not in (0, unit):
                    continue
                ox, oy = tf(q["x"], q["y"], rot, mir)
                cell = (gi(x + ox), gi(y + oy))
                if abs((x + ox) - cell[0] * G) > 0.01 or abs((y + oy) - cell[1] * G) > 0.01:
                    raise ValueError(f"{ref}.{q['number']} off grid")
                corners.append((ox, oy))
                if q["hidden"] or cell in seen:
                    continue
                seen.add(cell)
                lo = {0: (-1, 0), 180: (1, 0), 90: (0, 1), 270: (0, -1)}[q["angle"]]
                net = p.pinmap[q["number"]]
                self.pins.append(dict(ref=ref, unit=unit, num=q["number"], net=net, cell=cell,
                                      out=self._sheet_dir(lo, rot, mir), pr=f"{ref}.{q['number']}"))
            xs = [c[0] for c in corners]
            ys = [c[1] for c in corners]
            box = (x + min(xs), y + min(ys), x + max(xs), y + max(ys))
            self.symbox[(ref, unit)] = box
            for c in self._cells_rect(box[0] - 0.3, box[1] - 0.3, box[2] + 0.3, box[3] + 0.3):
                self.blocked.add(c)
        for i, pn in enumerate(self.pins):
            if pn["cell"] in self.pinat:
                raise ValueError(f"pins overlap at {pn['cell']}: {pn['pr']} and {self.pins[self.pinat[pn['cell']]]['pr']}")
            self.pinat[pn["cell"]] = i
            self.blocked.discard(pn["cell"])
        # --- free texts block routing
        for (tx, ty, t, size, bold) in self.texts:
            lines = t.split("\n")
            w = max(tw(l, size) for l in lines)
            h = len(lines) * size * 1.7
            self.blocked.update(self._cells_rect(tx - 0.5, ty - 0.5, tx + w + 0.5, ty + h + 0.5))
        # --- clusters
        self._clusters()
        # --- no-connects and stubs
        for i, pn in enumerate(self.pins):
            if pn["net"] == "NC":
                self.items.append([S("no_connect"), [S("at"), pn["cell"][0] * G, pn["cell"][1] * G],
                                   [S("uuid"), uid(self.project, pn["pr"], "nc")]])
                self.blocked.add(pn["cell"])
        for i, pn in enumerate(self.pins):
            if pn["net"] == "NC":
                continue
            self._stub(i)
        # --- fields (after stubs so they avoid them)
        self._place_fields()
        # --- singletons first (they reserve label space at their stub ends), then wired clusters
        order = sorted(range(len(self.clusters)), key=lambda k: (len(self.clusters[k]["pins"]) > 1, self._span(k)))
        for k in order:
            cl = self.clusters[k]
            if len(cl["pins"]) > 1:
                self._route_cluster(k)
            self._annotate(k)

    def _sheet_dir(self, lo, rot, mir):
        # lo is already in sheet orientation for rot 0 (y down); apply rotation/mirror like tf on a y-down vector
        x, y = lo
        for _ in range((rot % 360) // 90):
            x, y = y, -x
        if mir == "x":
            y = -y
        if mir == "y":
            x = -x
        return (x, y)

    def _span(self, k):
        cs = [self.pins[i]["cell"] for i in self.clusters[k]["pins"]]
        return (max(c[0] for c in cs) - min(c[0] for c in cs)) + (max(c[1] for c in cs) - min(c[1] for c in cs))

    # ------------------------------------------------------------ clusters
    def _clusters(self):
        byref = {}
        for i, pn in enumerate(self.pins):
            byref[pn["pr"]] = i
        assigned = {}
        self.clusters = []
        for g in self.groups:
            idx = []
            for pr in g:
                if pr not in byref:
                    raise KeyError(f"{self.sheet.name}: group pin {pr} unknown")
                idx.append(byref[pr])
            nets = {self.pins[i]["net"] for i in idx}
            if len(nets) != 1:
                raise ValueError(f"group {g} mixes nets {nets}")
            for i in idx:
                assigned[i] = len(self.clusters)
            self.clusters.append(dict(net=nets.pop(), pins=idx))
        for refs, power in self.blocks:
            bynet = {}
            for i, pn in enumerate(self.pins):
                if i in assigned or pn["net"] == "NC":
                    continue
                if pn["ref"] not in refs and f"{pn['ref']}:{pn['unit']}" not in refs:
                    continue
                if pn["net"] in POWER and pn["net"] not in power:
                    continue
                bynet.setdefault(pn["net"], []).append(i)
            for net, idx in bynet.items():
                for i in idx:
                    assigned[i] = len(self.clusters)
                self.clusters.append(dict(net=net, pins=idx))
        for i, pn in enumerate(self.pins):
            if i not in assigned and pn["net"] != "NC":
                assigned[i] = len(self.clusters)
                self.clusters.append(dict(net=pn["net"], pins=[i]))
        for k, cl in enumerate(self.clusters):
            cl["cid"] = k
            cl["tree"] = set()
            for i in cl["pins"]:
                self.pins[i]["cid"] = k

    # ------------------------------------------------------------ occupancy helpers
    def _free(self, c, cid=None):
        """Cell usable as a wire point (corner/end) by cluster cid."""
        if c in self.blocked or c in self.lblzone:
            return False
        if c in self.pinat and self.pins[self.pinat[c]].get("cid") != cid:
            return False
        w = self.wires.get(c)
        if w and any(k != cid for k in w):
            return False
        i, j = c
        return 2 <= i <= gi(self.W) - 2 and 2 <= j <= gi(self.H) - 2

    def _add_edge(self, cid, a, b):
        o = "H" if a[1] == b[1] else "V"
        for c in (a, b):
            self.wires.setdefault(c, {}).setdefault(cid, set()).add(o)
        self.edges.setdefault(cid, set()).add((min(a, b), max(a, b)))
        self.clusters[cid]["tree"].update((a, b))

    def _mark_point(self, cid, c):
        self.wires.setdefault(c, {}).setdefault(cid, set()).add("P")
        self.clusters[cid]["tree"].add(c)

    def _stub(self, i):
        pn = self.pins[i]
        cid = pn["cid"]
        c = pn["cell"]
        self._mark_point(cid, c)
        self.special.add(c)
        n = self.stublen.get(pn["pr"], 2)
        d = pn["out"]
        cur = c
        for _ in range(n):
            nxt = (cur[0] + d[0], cur[1] + d[1])
            if not self._free(nxt, cid):
                break
            self._add_edge(cid, cur, nxt)
            cur = nxt
        self._mark_point(cid, cur)
        pn["stub_end"] = cur

    # ------------------------------------------------------------ fields
    def _place_fields(self):
        self.fields = {}
        rays = set()
        for pn in self.pins:
            c, d = pn["cell"], pn["out"]
            for k in range(1, 7):
                rays.add((c[0] + d[0] * k, c[1] + d[1] * k))
        for (ref, unit), (x, y, rot, mir, fo) in self.pl.items():
            p = self.parts[ref]
            texts = []
            if not ref.startswith("#"):
                texts.append(("Reference", ref if unit_count(p.lib_id) == 1 else ref + "ABCDE"[unit - 1]))
            if not (unit_count(p.lib_id) > 1 and unit > 1 and ref.startswith("U") and "OPA" in p.lib_id and unit == 3) or True:
                texts.append(("Value", p.value))
            bx0, by0, bx1, by1 = self.symbox[(ref, unit)]
            npins = len([q for q in sym_pins(p.lib_id) if q["unit"] in (0, unit)])
            lb = body_box(p.lib_id, unit)
            gc = [tf(a, b, rot, mir) for a in (lb[0], lb[1]) for b in (lb[2], lb[3])]
            gx0, gx1 = x + min(c[0] for c in gc), x + max(c[0] for c in gc)
            gy0, gy1 = y + min(c[1] for c in gc), y + max(c[1] for c in gc)
            hs = 1.6  # line pitch
            cands = []
            wmax = max(tw(t) for _, t in texts)
            nt = len(texts)
            vertical2 = npins <= 3 and (gy1 - gy0) > (gx1 - gx0)
            if "side" in fo:
                sides = [fo["side"]]
            elif npins <= 3 and vertical2:
                sides = ["right", "left", "above", "below"]
            elif npins <= 3:
                sides = ["above", "below", "right", "left"]
            else:
                sides = ["tl", "tr", "bl", "br", "above", "below", "right", "left"]
            for side in sides:
                if side == "right":
                    lx, ty = gx1 + 0.8, (gy0 + gy1) / 2 - hs * nt / 2 + hs / 2
                elif side == "left":
                    lx, ty = gx0 - 0.8 - wmax, (gy0 + gy1) / 2 - hs * nt / 2 + hs / 2
                elif side == "above":
                    lx, ty = (gx0 + gx1) / 2 - wmax / 2, gy0 - 1.0 - hs * nt + hs / 2
                elif side == "below":
                    lx, ty = (gx0 + gx1) / 2 - wmax / 2, gy1 + 1.0 + hs / 2
                elif side == "tl":
                    lx, ty = gx0, by0 - 1.2 - hs * nt + hs / 2
                elif side == "tr":
                    lx, ty = gx1 - wmax, by0 - 1.2 - hs * nt + hs / 2
                elif side == "bl":
                    lx, ty = gx0, by1 + 1.2 + hs / 2
                else:
                    lx, ty = gx1 - wmax, by1 + 1.2 + hs / 2
                if "dx" in fo:
                    lx += fo["dx"] * U
                if "dy" in fo:
                    ty += fo["dy"] * U
                cells = set(self._cells_rect(lx - 0.3, ty - hs / 2 - 0.2, lx + wmax + 0.3, ty + hs * (nt - 1) + hs / 2 + 0.2))
                own = set(self._cells_rect(bx0 - 0.3, by0 - 0.3, bx1 + 0.3, by1 + 0.3))
                pen = sum(3 for c in cells if (c in self.blocked and c not in own) or c in self.pinat or c in self.wires)
                pen += sum(1 for c in cells if c in rays)
                cands.append((pen, sides.index(side), lx, ty, cells))
            pen, _, lx, ty, cells = min(cands, key=lambda t: (t[0], t[1]))
            if pen:
                self.warn.append(f"fields {ref}: overlap {pen}")
            pos = {}
            for k, (name, t) in enumerate(texts):
                pos[name] = (lx + tw(t) / 2, ty + k * hs)
            self.fields[(ref, unit)] = pos
            self.blocked.update(cells)

    # ------------------------------------------------------------ routing
    def _passable(self, c, cid, o):
        """Can a wire of cid pass through c with orientation o? returns (ok, crossing)."""
        if c in self.blocked or c in self.lblzone:
            return False, False
        if c in self.pinat:
            return (self.pins[self.pinat[c]]["cid"] == cid and False), False
        i, j = c
        if not (2 <= i <= gi(self.W) - 2 and 2 <= j <= gi(self.H) - 2):
            return False, False
        w = self.wires.get(c)
        cross = False
        if w:
            for k, us in w.items():
                if k == cid:
                    continue
                if "P" in us or o in us:
                    return False, False
                cross = True
        return True, cross

    def _route_cluster(self, k):
        cl = self.clusters[k]
        cid = cl["cid"]
        pins = list(cl["pins"])
        # connect in order of proximity to the growing tree
        done = [pins[0]]
        todo = pins[1:]
        while todo:
            tree = self._component(cid, [self.pins[j]["cell"] for j in done])
            best = None
            for i in todo:
                se = self.pins[i]["stub_end"]
                dmin = min(abs(se[0] - t[0]) + abs(se[1] - t[1]) for t in tree)
                if best is None or dmin < best[0]:
                    best = (dmin, i)
            i = best[1]
            todo.remove(i)
            pn = self.pins[i]
            if pn["stub_end"] in tree and self._connected(cid, pn["cell"], done):
                done.append(i)
                continue
            ok = self._astar(cid, i, done)
            if not ok:
                self.warn.append(f"route fail {cl['net']} {pn['pr']} -> label")
                # split off into its own cluster, labelled separately
                nk = len(self.clusters)
                self._split_pin(k, i)
            done.append(i)

    def _connected(self, cid, cell, done):
        # tree cells reachable from pin cell
        adj = {}
        for a, b in self.edges.get(cid, ()):
            adj.setdefault(a, []).append(b)
            adj.setdefault(b, []).append(a)
        seen = {cell}
        st = [cell]
        while st:
            c = st.pop()
            for n in adj.get(c, ()):
                if n not in seen:
                    seen.add(n)
                    st.append(n)
        return any(self.pins[j]["cell"] in seen for j in done)

    def _split_pin(self, k, i):
        cl = self.clusters[k]
        cl["pins"].remove(i)
        pn = self.pins[i]
        nk = len(self.clusters)
        # move this pin's stub to the new cluster id
        old = pn["cid"]
        stub_cells = {pn["cell"]}
        c = pn["cell"]
        d = pn["out"]
        while c != pn["stub_end"]:
            c2 = (c[0] + d[0], c[1] + d[1])
            stub_cells.add(c2)
            e = (min(c, c2), max(c, c2))
            self.edges[old].discard(e)
            self.edges.setdefault(nk, set()).add(e)
            c = c2
        for c in stub_cells:
            us = self.wires[c].pop(old)
            self.wires[c][nk] = us
            cl["tree"].discard(c)
        self.clusters.append(dict(net=cl["net"], pins=[i], cid=nk, tree=stub_cells))
        pn["cid"] = nk
        self._annotate(nk)

    def _component(self, cid, cells):
        adj = {}
        for a, b in self.edges.get(cid, ()):
            adj.setdefault(a, []).append(b)
            adj.setdefault(b, []).append(a)
        seen = set(cells)
        st = list(cells)
        while st:
            c = st.pop()
            for n in adj.get(c, ()):
                if n not in seen:
                    seen.add(n)
                    st.append(n)
        return seen

    def _astar(self, cid, i, done):
        pn = self.pins[i]
        cl = self.clusters[cid]
        tree = cl["tree"]
        comp = self._component(cid, [self.pins[j]["cell"] for j in done])
        targets = {c for c in comp if c not in self.pinat}
        if not targets:
            targets = set(comp)
        start = pn["stub_end"]
        d0 = pn["out"]
        tx0 = min(c[0] for c in targets); tx1 = max(c[0] for c in targets)
        ty0 = min(c[1] for c in targets); ty1 = max(c[1] for c in targets)
        m = 30
        wx0, wx1 = min(tx0, start[0]) - m, max(tx1, start[0]) + m
        wy0, wy1 = min(ty0, start[1]) - m, max(ty1, start[1]) + m

        def h(c):
            dx = 0 if tx0 <= c[0] <= tx1 else min(abs(c[0] - tx0), abs(c[0] - tx1))
            dy = 0 if ty0 <= c[1] <= ty1 else min(abs(c[1] - ty0), abs(c[1] - ty1))
            return dx + dy

        TURN, CROSS, NEAR = 3.0, 6.0, 0.6
        s0 = (start, d0, False)
        g = {s0: 0.0}
        prev = {s0: None}
        pq = [(h(start), 0.0, s0)]
        n_exp = 0
        goal = None
        while pq:
            f, gc, st = heapq.heappop(pq)
            if gc > g.get(st, 1e18):
                continue
            c, d, crossing = st
            if c in targets and c != start and not crossing:
                goal = st
                break
            n_exp += 1
            if n_exp > 150000:
                break
            for m2 in DIR4:
                if m2 == OPP[d]:
                    continue
                if crossing and m2 != d:
                    continue
                if c == start and m2 != d and False:
                    continue
                n = (c[0] + m2[0], c[1] + m2[1])
                if not (wx0 <= n[0] <= wx1 and wy0 <= n[1] <= wy1):
                    continue
                turn = m2 != d
                if turn:
                    # turning at c: c must not be shared with another cluster
                    w = self.wires.get(c)
                    if w and any(kk != cid for kk in w):
                        continue
                o = ORI[m2]
                if n in targets:
                    w = self.wires.get(n)
                    if w and any(kk != cid for kk in w):
                        continue
                    # joining our own tree: must not run along a tree segment of the same orientation (would overlap)
                    us = self.wires.get(n, {}).get(cid, set())
                    if o in us and not self._is_leaf(cid, n, m2):
                        continue
                    nc = gc + 1 + (TURN if turn else 0)
                    ns = (n, m2, False)
                    if nc < g.get(ns, 1e18):
                        g[ns] = nc
                        prev[ns] = st
                        heapq.heappush(pq, (nc, nc, ns))
                    continue
                if n in tree:
                    continue
                ok, cr = self._passable(n, cid, o)
                if not ok:
                    continue
                cost = 1 + (TURN if turn else 0) + (CROSS if cr else 0)
                for a in ((n[0] + m2[1], n[1] + m2[0]), (n[0] - m2[1], n[1] - m2[0])):
                    w = self.wires.get(a)
                    if w and any(kk != cid for kk in w):
                        cost += NEAR
                    if a in self.blocked:
                        cost += 0.15
                nc = gc + cost
                ns = (n, m2, cr)
                if nc < g.get(ns, 1e18):
                    g[ns] = nc
                    prev[ns] = st
                    heapq.heappush(pq, (nc + h(n), nc, ns))
        if goal is None:
            return False
        path = []
        st = goal
        while st is not None:
            path.append(st)
            st = prev[st]
        path.reverse()
        cells = [p[0] for p in path]
        for a, b in zip(cells, cells[1:]):
            self._add_edge(cid, a, b)
        # mark corners / ends as points
        self._mark_point(cid, cells[0])
        self._mark_point(cid, cells[-1])
        for a, b, c in zip(cells, cells[1:], cells[2:]):
            if (b[0] - a[0], b[1] - a[1]) != (c[0] - b[0], c[1] - b[1]):
                self._mark_point(cid, b)
        return True

    def _is_leaf(self, cid, n, m2):
        deg = sum(1 for e in self.edges.get(cid, ()) if n in e)
        return deg <= 1

    # ------------------------------------------------------------ annotations
    def _degree(self, cid, c):
        return sum(1 for e in self.edges.get(cid, ()) if c in e)

    def _leaf_dir(self, cid, c):
        for a, b in self.edges.get(cid, ()):
            if a == c:
                return (a[0] - b[0], a[1] - b[1])
            if b == c:
                return (b[0] - a[0], b[1] - a[1])
        return None

    def _area_free(self, cells, cid, allow=()):
        for c in cells:
            if c in allow:
                continue
            if c in self.blocked or c in self.pinat:
                return False
            if c in self.wires:
                return False
            i, j = c
            if not (1 <= i <= gi(self.W) - 1 and 1 <= j <= gi(self.H) - 1):
                return False
        return True

    def _label_zone(self, a, d, net):
        n = int(tw(net) / G) + 3
        if d[1] == 0:
            return [(a[0] + d[0] * k, a[1] + r) for k in range(1, n + 1) for r in (-1, 1)]
        return [(a[0] + r, a[1] + d[1] * k) for k in range(1, n + 1) for r in (-1, 1)]

    def _label_area(self, a, d, net, glob):
        n = int(tw(net) / G) + (3 if glob else 2)
        cells = []
        if d[1] == 0:
            rows = (0,) if glob else (-1, 0)
            for k in range(1, n + 1):
                for r in rows:
                    cells.append((a[0] + d[0] * k, a[1] + r))
            if not glob:
                cells.append((a[0], a[1] - 1))
        else:
            cols = (0,) if glob else (-1, 0)
            for k in range(1, n + 1):
                for r in cols:
                    cells.append((a[0] + r, a[1] + d[1] * k))
            if not glob:
                cells.append((a[0] - 1, a[1]))
        return cells

    def _power_area(self, a, net, up):
        w = max(1, int((tw(net) / 2 + 0.6) / G))
        if net == "GND":
            w = 2
        if up:
            return [(a[0] + dx, a[1] - dy) for dx in range(-w, w + 1) for dy in range(1, 5)]
        return [(a[0] + dx, a[1] + dy) for dx in range(-w, w + 1) for dy in range(1, 5)]

    def _annotate(self, k):
        cl = self.clusters[k]
        net, cid = cl["net"], cl["cid"]
        tree = sorted(cl["tree"])
        pin_cells = {self.pins[i]["cell"] for i in cl["pins"]}
        first = self.pins[cl["pins"][0]]["cell"]
        hint = self.label_hint.get(net)
        if hint:
            for i in cl["pins"]:
                if self.pins[i]["pr"] == hint:
                    first = self.pins[i]["cell"]
        cands = []
        if net in POWER:
            up = net != "GND"
            want = (0, -1) if up else (0, 1)
            for c in tree:
                if c in pin_cells:
                    continue
                w = self.wires.get(c, {})
                if any(kk != cid for kk in w):
                    continue
                deg = self._degree(cid, c)
                ld = self._leaf_dir(cid, c) if deg == 1 else None
                dist = abs(c[0] - first[0]) + abs(c[1] - first[1])
                for L in (0, 1, 2, 3):
                    if L == 0 and not (deg == 1 and ld == want):
                        continue
                    if L > 0 and deg >= 3:
                        continue
                    if L > 0 and deg == 2:
                        # only branch off a straight segment perpendicular to `want`
                        o = self.wires[c][cid]
                        if ("V" if want[1] else "H") in o:
                            continue
                    br = [(c[0] + want[0] * t, c[1] + want[1] * t) for t in range(1, L + 1)]
                    a = br[-1] if br else c
                    if not all(self._free(b, cid) and b not in self.wires for b in br):
                        continue
                    area = self._power_area(a, net, up)
                    if not self._area_free(area, cid) or any(z in self.lblzone for z in area):
                        continue
                    cands.append((L * 2 + dist * 0.05 + (0 if deg == 1 else 1), c, br, a, want))
                    break
            if not cands:
                # L-shaped branch: sideways h cells, then v cells toward `want`
                for c in tree:
                    if c in pin_cells or self._degree(cid, c) >= 3:
                        continue
                    w = self.wires.get(c, {})
                    if any(kk != cid for kk in w):
                        continue
                    dist = abs(c[0] - first[0]) + abs(c[1] - first[1])
                    for hd in ((1, 0), (-1, 0)):
                        if self._degree(cid, c) == 2 and "H" in self.wires[c][cid]:
                            continue
                        for h in range(1, 6):
                            br = [(c[0] + hd[0] * t, c[1]) for t in range(1, h + 1)]
                            if not all(self._free(b, cid) and b not in self.wires for b in br):
                                break
                            ok = False
                            for v in (1, 2):
                                br2 = br + [(br[-1][0], br[-1][1] + want[1] * t) for t in range(1, v + 1)]
                                if not all(self._free(b, cid) and b not in self.wires for b in br2[h:]):
                                    break
                                a = br2[-1]
                                area = self._power_area(a, net, up)
                                if self._area_free(area, cid) and not any(z in self.lblzone for z in area):
                                    cands.append((20 + h + v + dist * 0.05, c, br2, a, want))
                                    ok = True
                                    break
                            if ok:
                                break
            if not cands:
                # sideways: branch in any direction, symbol rotated to point along the branch
                for c in tree:
                    if c in pin_cells or self._degree(cid, c) >= 3:
                        continue
                    if any(kk != cid for kk in self.wires.get(c, {})):
                        continue
                    for dd in DIR4:
                        if self._degree(cid, c) == 2 and ORI[dd] in self.wires[c][cid]:
                            continue
                        ld = self._leaf_dir(cid, c) if self._degree(cid, c) == 1 else None
                        if ld is not None and ld == OPP[dd]:
                            continue
                        for Lb in (0, 1, 2, 3):
                            if Lb == 0 and ld != dd:
                                continue
                            br = [(c[0] + dd[0] * t, c[1] + dd[1] * t) for t in range(1, Lb + 1)]
                            if not all(self._free(b, cid) and b not in self.wires for b in br):
                                break
                            a = br[-1] if br else c
                            w = max(1, int((tw(net) / 2 + 0.6) / G))
                            area = [(a[0] + dd[0] * k + dd[1] * p, a[1] + dd[1] * k + dd[0] * p) for k in range(1, 5) for p in range(-1, 2)]
                            area += [(a[0] + dd[0] * (5 + k) + dd[1] * p, a[1] + dd[1] * (5 + k) + dd[0] * p) for k in range(0, int(tw(net) / G) + 1) for p in (-1, 0)] if dd[1] == 0 else []
                            if self._area_free(area, cid) and not any(z in self.lblzone for z in area):
                                cands.append((100 + Lb, c, br, a, dd))
                                break
                if not cands:
                    self.warn.append(f"FORCED power symbol {net} cluster {cid}")
                    for c in tree:
                        if c not in pin_cells:
                            cands.append((1000, c, [], c, self._leaf_dir(cid, c) or want))
                            break
            _, c, br, a, dd = min(cands, key=lambda t: t[0])
            prev = c
            for b in br:
                self._add_edge(cid, prev, b)
                prev = b
            self._mark_point(cid, a)
            self.special.add(a)
            if dd == want:
                area = self._power_area(a, net, up)
            else:
                area = [(a[0] + dd[0] * k + dd[1] * p, a[1] + dd[1] * k + dd[0] * p) for k in range(1, 5) for p in range(-1, 2)]
            self.blocked.update(area)
            self.annot.append(("power", cid, a, dd))
            return
        glob = net in self.global_nets
        for c in tree:
            if c in pin_cells:
                continue
            w = self.wires.get(c, {})
            if any(kk != cid for kk in w):
                continue
            deg = self._degree(cid, c)
            dist = abs(c[0] - first[0]) + abs(c[1] - first[1])
            ld = self._leaf_dir(cid, c) if deg == 1 else None
            for d in ((1, 0), (-1, 0), (0, -1), (0, 1)):
                horiz = d[1] == 0
                if deg == 1 and ld == d:
                    L = 0
                elif deg <= 2:
                    o = self.wires[c][cid]
                    if deg == 2 and ORI[d] in o and "P" not in o:
                        continue
                    if deg == 1 and ld == OPP[d]:
                        continue
                    L = 2
                else:
                    continue
                br = [(c[0] + d[0] * t, c[1] + d[1] * t) for t in range(1, L + 1)]
                if not all(self._free(b, cid) and b not in self.wires for b in br):
                    continue
                a = br[-1] if br else c
                area = self._label_area(a, d, net, glob)
                if not self._area_free(area, cid):
                    continue
                if glob and any(z in self.wires or z in self.pinat for z in self._label_zone(a, d, net)):
                    continue
                score = L * 3 + (0 if horiz else 6) + dist * 0.08
                cands.append((score, c, br, a, d))
            if not glob and deg == 2 and self.wires[c][cid] - {"P"} == {"H"}:
                # on-wire label above a horizontal run
                n = int(tw(net) / G) + 1
                run = [(c[0] + t, c[1]) for t in range(0, n + 1)]
                if all(r in cl["tree"] and r not in self.pinat and len(self.wires.get(r, {})) == 1
                       and self.wires[r].get(cid, set()) - {"P"} == {"H"} for r in run):
                    above = [(r[0], r[1] - 1) for r in run]
                    if self._area_free(above, cid):
                        cands.append((-1 + dist * 0.08, c, [], c, "onwire"))
        if not cands:
            self.warn.append(f"FORCED label {net} cluster {cid}")
            for c in tree:
                if c not in pin_cells and self._degree(cid, c) == 1:
                    cands.append((1000, c, [], c, self._leaf_dir(cid, c)))
            if not cands:
                c = [c for c in tree if c not in pin_cells][0]
                cands.append((1000, c, [], c, (1, 0)))
        _, c, br, a, d = min(cands, key=lambda t: t[0])
        prev = c
        for b in br:
            self._add_edge(cid, prev, b)
            prev = b
        self._mark_point(cid, a)
        self.special.add(a)
        if d == "onwire":
            n = int(tw(net) / G) + 1
            self.blocked.update((a[0] + t, a[1] - 1) for t in range(0, n + 1))
            self.annot.append(("label", cid, a, (1, 0)))
        else:
            self.blocked.update(self._label_area(a, d, net, glob))
            if glob:
                self.lblzone.update(self._label_zone(a, d, net))
            self.annot.append(("glabel" if glob else "label", cid, a, d))

    # ------------------------------------------------------------ output
    def emit(self, root_uuid, sheet_uuid, pwr_counter, title_block):
        P = self.project
        items = []
        used = {}
        path = f"/{root_uuid}/{sheet_uuid}"
        for (ref, unit), (x, y, rot, mir, fo) in sorted(self.pl.items()):
            p = self.parts[ref]
            used[p.lib_id] = flat_symbol(p.lib_id)
            fpos = self.fields[(ref, unit)]
            fang = 90 if rot in (90, 270) else 0
            props = []
            for name, val in (("Reference", ref), ("Value", p.value)):
                if name in fpos:
                    fx, fy = fpos[name]
                    props.append([S("property"), name, val, [S("at"), round(fx, 3), round(fy, 3), fang], [S("effects"), font()]])
                else:
                    props.append([S("property"), name, val, [S("at"), x, y, fang], [S("effects"), font(), S("hide")]])
            props.append([S("property"), "Footprint", p.footprint, [S("at"), x, y, 0], [S("effects"), font(), S("hide")]])
            props.append([S("property"), "Datasheet", p.datasheet, [S("at"), x, y, 0], [S("effects"), font(), S("hide")]])
            upins = [q for q in sym_pins(p.lib_id) if q["unit"] in (0, unit)]
            pin_entries = [[S("pin"), q["number"], [S("uuid"), uid(P, ref, "pin", q["number"])]] for q in upins]
            e = [S("symbol"), [S("lib_id"), p.lib_id], [S("at"), x, y, rot]]
            if mir:
                e.append([S("mirror"), S(mir)])
            e += [[S("unit"), unit], [S("in_bom"), S("no") if re.match(r"(JP|H)\d", ref) else S("yes")], [S("on_board"), S("yes")], [S("dnp"), S("yes") if p.dnp else S("no")],
                  [S("uuid"), uid(P, ref, unit)]] + props + pin_entries
            e.append([S("instances"), [S("project"), P, [S("path"), path, [S("reference"), ref], [S("unit"), unit]]]])
            items.append(e)
        # prune dangling spurs left when a route joined the middle of a stub
        for cid, es in self.edges.items():
            while True:
                deg = {}
                for a, b in es:
                    deg[a] = deg.get(a, 0) + 1
                    deg[b] = deg.get(b, 0) + 1
                dead = [e for e in es if (deg[e[0]] == 1 and e[0] not in self.special) or (deg[e[1]] == 1 and e[1] not in self.special)]
                if not dead:
                    break
                for e in dead:
                    es.discard(e)
        # wires
        for cid, es in sorted(self.edges.items()):
            adj = {}
            for a, b in es:
                adj.setdefault(a, set()).add(b)
                adj.setdefault(b, set()).add(a)
            brk = set()
            for c, ns in adj.items():
                if len(ns) != 2 or c in self.special:
                    brk.add(c)
                else:
                    a, b = list(ns)
                    if (a[0] - c[0], a[1] - c[1]) != (c[0] - b[0], c[1] - b[1]):
                        brk.add(c)
                if len(ns) >= 3:
                    items.append([S("junction"), [S("at"), c[0] * G, c[1] * G], [S("diameter"), 0], [S("color"), 0, 0, 0, 0],
                                  [S("uuid"), uid(P, self.sheet.name, "j", cid, c)]])
            seen = set()
            for c in sorted(brk):
                for n in sorted(adj[c]):
                    e0 = (min(c, n), max(c, n))
                    if e0 in seen:
                        continue
                    d = (n[0] - c[0], n[1] - c[1])
                    cur = c
                    while True:
                        nx = (cur[0] + d[0], cur[1] + d[1])
                        seen.add((min(cur, nx), max(cur, nx)))
                        cur = nx
                        if cur in brk:
                            break
                    items.append([S("wire"), [S("pts"), [S("xy"), c[0] * G, c[1] * G], [S("xy"), cur[0] * G, cur[1] * G]], stroke(),
                                  [S("uuid"), uid(P, self.sheet.name, "w", cid, c, cur)]])
        # labels and power symbols
        for kind, cid, a, d in self.annot:
            net = self.clusters[cid]["net"]
            ax, ay = a[0] * G, a[1] * G
            if kind == "power":
                pwr_counter[0] += 1
                pref = f"#PWR{pwr_counter[0]:03d}"
                lid = POWER[net]
                used[lid] = flat_symbol(lid)
                if net == "GND":
                    rot = {(0, 1): 0, (0, -1): 180, (1, 0): 90, (-1, 0): 270}[d]
                else:
                    rot = {(0, -1): 0, (0, 1): 180, (-1, 0): 90, (1, 0): 270}[d]
                if d[0] == 0:
                    vy = ay + (3.4 if d == (0, 1) else -3.4)
                    vprop = [S("property"), "Value", net, [S("at"), ax, vy, 0], [S("effects"), font()]]
                else:
                    vprop = [S("property"), "Value", net, [S("at"), ax + (3.0 + tw(net) / 2) * d[0], ay, 0], [S("effects"), font()]]
                items.append([S("symbol"), [S("lib_id"), lid], [S("at"), ax, ay, rot], [S("unit"), 1],
                              [S("in_bom"), S("yes")], [S("on_board"), S("yes")], [S("dnp"), S("no")],
                              [S("uuid"), uid(P, pref)],
                              [S("property"), "Reference", pref, [S("at"), ax, ay, 0], [S("effects"), font(), S("hide")]],
                              vprop,
                              [S("property"), "Footprint", "", [S("at"), ax, ay, 0], [S("effects"), font(), S("hide")]],
                              [S("property"), "Datasheet", "", [S("at"), ax, ay, 0], [S("effects"), font(), S("hide")]],
                              [S("pin"), "1", [S("uuid"), uid(P, pref, "pin")]],
                              [S("instances"), [S("project"), P, [S("path"), path, [S("reference"), pref], [S("unit"), 1]]]]])
                continue
            ang = {(1, 0): 0, (-1, 0): 180, (0, -1): 90, (0, 1): 270}[d]
            just = S("left") if ang in (0, 90) else S("right")
            if kind == "glabel":
                items.append([S("global_label"), net, [S("shape"), S("bidirectional")], [S("at"), ax, ay, ang], [S("fields_autoplaced")],
                              [S("effects"), font(), [S("justify"), just]], [S("uuid"), uid(P, self.sheet.name, "gl", cid, a)],
                              [S("property"), "Intersheetrefs", "${INTERSHEET_REFS}", [S("at"), ax, ay, 0], [S("effects"), font(), S("hide")]]])
            else:
                items.append([S("label"), net, [S("at"), ax, ay, ang], [S("fields_autoplaced")],
                              [S("effects"), font(), [S("justify"), just, S("bottom")]], [S("uuid"), uid(P, self.sheet.name, "l", cid, a)]])
        for k, (x, y, s, size, bold) in enumerate(self.texts):
            eff = [S("effects"), [S("font"), [S("size"), size, size]] + ([S("bold")] if bold else []), [S("justify"), S("left"), S("top")]]
            items.append([S("text"), s, [S("at"), x, y, 0], eff, [S("uuid"), uid(P, self.sheet.name, "txt", k)]])
        items += self.items
        libsyms = [used[k] for k in sorted(used)]
        doc = [S("kicad_sch"), [S("version"), 20230121], [S("generator"), S("eeschema")], [S("uuid"), sheet_uuid],
               [S("paper"), "A3"], title_block, [S("lib_symbols")] + libsyms] + items
        return fmt(doc) + "\n"
