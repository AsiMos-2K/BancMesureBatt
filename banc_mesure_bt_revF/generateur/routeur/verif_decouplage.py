"""verif_decouplage.py carte.kicad_pcb : pour chaque broche d'alimentation, le cuivre atteint depuis la broche
avant le dernier condensateur de sa chaîne ne doit contenir ni via ni autre pastille (plan -> condensateurs -> broche)."""
import sys, math, pcbnew
b = pcbnew.LoadBoard(sys.argv[1])
DEC = [("C10","U3",1),("C11","U3",16),("C12","U3",32),("C15","U3",32),("C13","U3",48),("C14","U3",64),("C16","U3",29),
("C17","U3",28),("C23","U4",1),("C21","U4",9),("C22","U4",9),("C26","U4",20),("C24","U4",12),("C25","U4",13),("C32","U6",1),
("C31","U6",1),("C33","U6",20),("C29","U5",6),("C46","U7",1),("C47","U7",1),("C54","U10",8),("C61","U13",8),("C49","U8",6),
("C52","U9",6),("C56","U11",6),("C59","U12",6),("C3","U1",1),("C2","U1",1),("C4","U1",3),("C5","U2",1),("C6","U2",5),
("C7","U2",5),("C62","U14",1)]
mm = lambda v: v / 1e6
def segd(p, a, c):
    vx, vy = c[0]-a[0], c[1]-a[1]; L = vx*vx+vy*vy
    t = 0 if L == 0 else max(0, min(1, ((p[0]-a[0])*vx+(p[1]-a[1])*vy)/L))
    return math.hypot(a[0]+t*vx-p[0], a[1]+t*vy-p[1])
def ssd(a1, a2, b1, b2):
    return min(segd(a1, b1, b2), segd(a2, b1, b2), segd(b1, a1, a2), segd(b2, a1, a2))
def pad_of(r, n):
    return [p for p in b.FindFootprintByReference(r).Pads() if p.GetNumber() == str(n)][0]
items_by_net = {}
for t in b.GetTracks():
    items_by_net.setdefault(t.GetNetCode(), []).append(t)
pads_by_net = {}
for fp in b.GetFootprints():
    for p in fp.Pads():
        pads_by_net.setdefault(p.GetNetCode(), []).append(p)
def key(o):
    if isinstance(o, pcbnew.PAD):
        return "P" + o.GetParent().Cast().GetReference() + "." + o.GetNumber()
    return "T" + o.m_Uuid.AsString()
def touches(x, y):
    """copper contact between two items (tracks, vias, pads)"""
    def geo(o):
        if isinstance(o, pcbnew.PAD):
            return ("pad", o)
        if o.GetClass() == "PCB_VIA":
            c = o.GetPosition(); return ("via", (mm(c.x), mm(c.y)), mm(o.GetWidth()) / 2)
        s, e = o.GetStart(), o.GetEnd()
        return ("trk", (mm(s.x), mm(s.y)), (mm(e.x), mm(e.y)), mm(o.GetWidth()) / 2, o.GetLayer())
    gx, gy = geo(x), geo(y)
    if gx[0] == "pad" and gy[0] == "pad":
        return False
    if gy[0] == "pad":
        gx, gy = gy, gx
    if gx[0] == "pad":
        p = gx[1]
        if gy[0] == "via":
            return p.HitTest(pcbnew.VECTOR2I(pcbnew.FromMM(gy[1][0]), pcbnew.FromMM(gy[1][1])), pcbnew.FromMM(gy[2]) - 1000)
        if not p.IsOnLayer(gy[4]):
            return False
        a, c = gy[1], gy[2]
        for i in range(21):
            q = (a[0]+(c[0]-a[0])*i/20, a[1]+(c[1]-a[1])*i/20)
            if p.HitTest(pcbnew.VECTOR2I(pcbnew.FromMM(q[0]), pcbnew.FromMM(q[1])), pcbnew.FromMM(gy[3]) - 1000):
                return True
        return False
    if gx[0] == "via" and gy[0] == "via":
        return math.dist(gx[1], gy[1]) < gx[2] + gy[2]
    if gy[0] == "via":
        gx, gy = gy, gx
    if gx[0] == "via":
        return segd(gx[1], gy[1], gy[2]) < gx[2] + gy[3] - 1e-4
    return gx[4] == gy[4] and ssd(gx[1], gx[2], gy[1], gy[2]) < gx[3] + gy[3] - 1e-4
groups = {}
for c, u, n in DEC:
    groups.setdefault((u, n), []).append(c)
bad = 0
for (u, n), caps in groups.items():
    pin = pad_of(u, n); net = pin.GetNetCode()
    capp = {c: [p for p in b.FindFootprintByReference(c).Pads() if p.GetNetCode() == net][0] for c in caps}
    order = sorted(capp.values(), key=lambda p: (p.GetPosition() - pin.GetPosition()).EuclideanNorm())
    order = [p for p in order if (p.GetPosition() - pin.GetPosition()).EuclideanNorm() <= pcbnew.FromMM(4.5)]
    first = order[-1]     # walk through the nearer caps, stop at the last one of the chain
    chain_keys = {key(p) for p in order}
    pool = items_by_net.get(net, []) + [p for p in pads_by_net[net] if key(p) != key(pin)]
    seen, todo, reached = {key(pin)}, [pin], []
    while todo:
        o = todo.pop()
        for q in pool:
            if key(q) in seen or not touches(o, q):
                continue
            seen.add(key(q))
            if key(q) == key(first):
                reached.append("cap " + first.GetParent().Cast().GetReference())
                continue          # do not walk through the first cap
            if key(q) in chain_keys:
                reached.append("cap " + q.GetParent().Cast().GetReference())
            elif isinstance(q, pcbnew.PAD):
                reached.append("PAD " + pcbnew.Cast_to_FOOTPRINT(q.GetParentFootprint()).GetReference() if False else q.GetParent().Cast().GetReference() + "." + q.GetNumber())
            elif q.GetClass() == "PCB_VIA":
                reached.append("VIA")
            todo.append(q)
    ok = reached and all(r.startswith("cap ") for r in reached)
    bad += not ok
    print(f"{'OK ' if ok else 'BAD'} {u}.{n:<3} {pin.GetNetname():24s} -> {sorted(set(reached))}")
print("pins with a problem:", bad)
