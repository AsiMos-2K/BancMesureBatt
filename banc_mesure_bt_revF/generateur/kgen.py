"""Minimal KiCad 7 schematic generator: symbols placed on a grid, every pin
connected by a short wire stub to a net label, power symbol or no-connect flag."""
import re, uuid, math
import sexpdata
from sexpdata import Symbol as S

LIBDIR = "/usr/share/kicad/symbols"
_libcache = {}
CUSTOM = {}  # name -> sexp (custom library "banc")
NS = uuid.UUID("6f1c2b1e-9a51-4c0e-8d1e-0b4a7c1d2e3f")


def uid(*parts):
    return str(uuid.uuid5(NS, "/".join(str(p) for p in parts)))


def _lib(lib):
    if lib not in _libcache:
        _libcache[lib] = sexpdata.loads(open(f"{LIBDIR}/{lib}.kicad_sym").read())
    return _libcache[lib]


def _find(tree, name):
    for e in tree[1:]:
        if isinstance(e, list) and e and e[0] == S("symbol") and e[1] == name:
            return e
    raise KeyError(name)


def _is(e, tag):
    return isinstance(e, list) and e and e[0] == S(tag)


def flat_symbol(lib_id):
    """Return symbol sexp with extends flattened, named 'Lib:Name'."""
    if lib_id in LIB_ALIAS:
        sym = flat_symbol(LIB_ALIAS[lib_id])
        return [sym[0], lib_id] + sym[2:]
    lib, name = lib_id.split(":")
    if lib == "banc":
        sym = CUSTOM[name]
    else:
        tree = _lib(lib)
        sym = _find(tree, name)
        ext = [x for x in sym if _is(x, "extends")]
        if ext:
            parent = flat_symbol(f"{lib}:{ext[0][1]}")
            pname = parent[1].split(":", 1)[1]
            child_props = [x for x in sym if _is(x, "property")]
            new = [S("symbol"), name]
            inserted = False
            for x in parent[2:]:
                if _is(x, "property"):
                    if not inserted:
                        new.extend(child_props)
                        inserted = True
                    continue
                if _is(x, "symbol"):
                    x = [x[0], x[1].replace(pname + "_", name + "_", 1)] + x[2:]
                new.append(x)
            sym = new
    out = [sym[0], f"{lib}:{name}"] + sym[2:]
    return out


def sym_pins(lib_id):
    """List of dict(unit, number, name, type, x, y, angle) (library coords, y up)."""
    sym = flat_symbol(lib_id)
    name = sym[1].split(":", 1)[1]
    pins = []

    def walk(e, unit):
        for x in e:
            if _is(x, "symbol"):
                m = re.search(r"_(\d+)_(\d+)$", x[1])
                walk(x, int(m.group(1)) if m else unit)
            elif _is(x, "pin"):
                at = [y for y in x if _is(y, "at")][0]
                nm = [y for y in x if _is(y, "name")][0][1]
                nb = [y for y in x if _is(y, "number")][0][1]
                hidden = any(y == S("hide") for y in x)
                pins.append(dict(unit=unit, number=str(nb), name=nm, type=str(x[1]),
                                 x=float(at[1]), y=float(at[2]), angle=int(at[3]) % 360, hidden=hidden))
    walk(sym, 0)
    return pins


def unit_count(lib_id):
    return max([p["unit"] for p in sym_pins(lib_id)] + [1])


def custom_symbol(name, ref, footprint, datasheet, left=(), right=(), top=(), bottom=(), width=20.32, description=""):
    """Build a rectangular symbol. Each side: list of (number, name, type)."""
    rows = max(len(left), len(right), 1)
    h = (rows + 1) * 2.54
    h = max(h, 2.54 * (max(len(top), len(bottom)) + 1))
    h = math.ceil(h / 2.54) * 2.54
    w = width
    y_top = h / 2
    y_top = round(y_top / 2.54) * 2.54
    pins = []

    def pin(num, nm, typ, x, y, ang):
        return [S("pin"), S(typ), S("line"), [S("at"), x, y, ang], [S("length"), 2.54],
                [S("name"), nm, [S("effects"), [S("font"), [S("size"), 1.27, 1.27]]]],
                [S("number"), num, [S("effects"), [S("font"), [S("size"), 1.27, 1.27]]]]]
    for i, (num, nm, typ) in enumerate(left):
        pins.append(pin(num, nm, typ, -w / 2 - 2.54, y_top - 2.54 * (i + 1), 0))
    for i, (num, nm, typ) in enumerate(right):
        pins.append(pin(num, nm, typ, w / 2 + 2.54, y_top - 2.54 * (i + 1), 180))
    for i, (num, nm, typ) in enumerate(top):
        x = 5.08 * (i - (len(top) - 1) / 2)
        pins.append(pin(num, nm, typ, x, y_top + 2.54, 270))
    yb = y_top - h
    for i, (num, nm, typ) in enumerate(bottom):
        x = 5.08 * (i - (len(bottom) - 1) / 2)
        pins.append(pin(num, nm, typ, x, yb - 2.54, 90))

    def prop(k, v, y, hide=False):
        eff = [S("effects"), [S("font"), [S("size"), 1.27, 1.27]]]
        if hide:
            eff.append(S("hide"))
        return [S("property"), k, v, [S("at"), 0, y, 0], eff]
    sym = [S("symbol"), name, [S("pin_names"), [S("offset"), 1.016]], [S("in_bom"), S("yes")], [S("on_board"), S("yes")],
           prop("Reference", ref, y_top + 5.08), prop("Value", name, yb - 5.08),
           prop("Footprint", footprint, yb - 7.62, True), prop("Datasheet", datasheet, yb - 10.16, True),
           prop("ki_description", description, 0, True),
           [S("symbol"), f"{name}_0_1", [S("rectangle"), [S("start"), -w / 2, y_top], [S("end"), w / 2, yb],
                                          [S("stroke"), [S("width"), 0.254], [S("type"), S("default")]],
                                          [S("fill"), [S("type"), S("background")]]]],
           [S("symbol"), f"{name}_1_1"] + pins]
    CUSTOM[name] = sym
    return sym


# ---------------------------------------------------------------- writer

def fmt(e, indent=0):
    if isinstance(e, list):
        if not e:
            return "()"
        inner = [fmt(x, indent + 1) for x in e]
        flat = "(" + " ".join(inner) + ")"
        if len(flat) < 100 and "\n" not in flat:
            return flat
        head = "(" + inner[0]
        parts = [head]
        i = 1
        # keep atoms right after head on the same line
        while i < len(e) and not isinstance(e[i], list):
            parts[0] += " " + inner[i]
            i += 1
        for x in inner[i:]:
            parts.append("  " * (indent + 1) + x)
        return "\n".join(parts) + ")"
    if isinstance(e, S):
        return e.value()
    if isinstance(e, bool):
        return "yes" if e else "no"
    if isinstance(e, int):
        return str(e)
    if isinstance(e, float):
        s = f"{e:.4f}".rstrip("0").rstrip(".")
        return "0" if s in ("-0", "") else s
    if isinstance(e, str):
        return '"' + e.replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n") + '"'
    raise TypeError(type(e))


def font(size=1.27):
    return [S("font"), [S("size"), size, size]]


def stroke():
    return [S("stroke"), [S("width"), 0], [S("type"), S("default")]]


# Symbols renamed between the local KiCad 7 library and KiCad 10: written under the new name
LIB_ALIAS = {"Converter_DCDC:R-78E5.0-1.0": "Regulator_Switching:R-78E5.0-1.0"}

POWER = {"GND": "power:GND", "+3V3": "power:+3V3", "+5V": "power:+5V", "+12V": "power:+12V",
         "+3.3VA": "power:+3.3VA"}
GRID = 2.54


def snap(v, g=GRID):
    return round(v / g) * g


class Part:
    def __init__(self, ref, lib_id, value, footprint, pins, datasheet="~", dnp=False):
        self.ref, self.lib_id, self.value, self.footprint = ref, lib_id, value, footprint
        self.pinmap = {str(k): v for k, v in pins.items()}
        self.datasheet = datasheet
        self.dnp = dnp
        libpins = sym_pins(lib_id)
        numbers = {p["number"] for p in libpins if p["type"] != "no_connect" or True}
        missing = numbers - set(self.pinmap)
        extra = set(self.pinmap) - numbers
        if extra:
            raise ValueError(f"{ref}: unknown pins {extra}")
        for m in missing:
            t = [p for p in libpins if p["number"] == m][0]
            if t["type"] == "no_connect" or t["hidden"]:
                self.pinmap[m] = "NC"
            else:
                raise ValueError(f"{ref} ({lib_id}): pin {m} ({t['name']}) not assigned")


class RowBreak:
    ref = "#ROW"
    pinmap = {}
    lib_id = None


class Sheet:
    def __init__(self, name, filename, title, paper="A3"):
        self.name, self.filename, self.title, self.paper = name, filename, title, paper
        self.parts = []
        self.notes = []  # (text, size)

    def add(self, part):
        self.parts.append(part)
        return part

    def row(self):
        self.parts.append(RowBreak())

    def note(self, text, size=1.8):
        self.notes.append((text, size))


PAPER = {"A4": (297, 210), "A3": (420, 297), "A2": (594, 420), "A1": (841, 594)}


def _label_len(net):
    return len(net) * 1.05 + 4


def unit_box(p, unit):
    libpins = sym_pins(p.lib_id)
    upins = [q for q in libpins if q["unit"] in (0, unit)]
    if not upins:
        return None
    xs = [q["x"] for q in upins]
    ys = [-q["y"] for q in upins]
    minx, maxx, miny, maxy = min(xs + [-2.54]), max(xs + [2.54]), min(ys + [-2.54]), max(ys + [2.54])
    ml = mr = mt = mb = 3.0
    for q in upins:
        net = p.pinmap[q["number"]]
        L = 6.0 if net in POWER else (1.5 if net == "NC" else _label_len(net) + 3)
        a = q["angle"]
        if a == 0: ml = max(ml, L)
        elif a == 180: mr = max(mr, L)
        elif a == 90: mb = max(mb, L)
        else: mt = max(mt, L)
    mt = max(mt, 5.0); mb = max(mb, 5.0)
    return dict(minx=minx, maxx=maxx, miny=miny, maxy=maxy, ml=ml, mr=mr, mt=mt, mb=mb,
                bw=(maxx - minx) + ml + mr + 5.08, bh=(maxy - miny) + mt + mb + 5.08)


def pack(sh, x0, ytop, W):
    """Groups (separated by RowBreak) are laid out on one line each when possible and
    packed side by side into bands. Returns {(id(part), unit): (sx, sy)} and bottom y."""
    groups, cur = [], []
    for p in sh.parts:
        if isinstance(p, RowBreak):
            if cur:
                groups.append(cur)
            cur = []
            continue
        for unit in range(1, unit_count(p.lib_id) + 1):
            b = unit_box(p, unit)
            if b:
                cur.append((p, unit, b))
    if cur:
        groups.append(cur)
    xmax = W - 20
    pos = {}
    bx, by, band_h = x0, ytop, 0.0
    gap = 7.62
    for g in groups:
        gw = sum(b["bw"] for _, _, b in g)
        if gw <= xmax - x0:
            if bx + gw > xmax and bx > x0:
                bx, by, band_h = x0, by + band_h + gap, 0.0
            cx = bx
            for p, unit, b in g:
                pos[(id(p), unit)] = (snap(cx + b["ml"] - b["minx"]), snap(by + b["mt"] - b["miny"]))
                cx += b["bw"]
            gh = max(b["bh"] for _, _, b in g)
            bx = cx + gap
            band_h = max(band_h, gh)
        else:  # group wider than page: flow on its own band(s)
            if bx > x0:
                bx, by, band_h = x0, by + band_h + gap, 0.0
            cx, row_h = x0, 0.0
            for p, unit, b in g:
                if cx + b["bw"] > xmax and cx > x0:
                    cx, by, row_h = x0, by + row_h, 0.0
                pos[(id(p), unit)] = (snap(cx + b["ml"] - b["minx"]), snap(by + b["mt"] - b["miny"]))
                cx += b["bw"]
                row_h = max(row_h, b["bh"])
            bx, band_h = xmax + 1, row_h
    return pos, by + band_h


def layout_and_write(project, sheets, outdir, root_title, company, date, rev, root_notes=""):
    root_uuid = uid(project, "root")
    netsheets = {}
    for sh in sheets:
        for p in sh.parts:
            for n in p.pinmap.values():
                if n != "NC" and n not in POWER:
                    netsheets.setdefault(n, set()).add(sh.name)
    global_nets = {n for n, s in netsheets.items() if len(s) > 1}
    pwr_count = [0]
    used_libs = {}

    for si, sh in enumerate(sheets):
        order = ["A3", "A2", "A1"]
        pwr_saved = pwr_count[0]
        for paper in order[order.index(sh.paper):]:
            pwr_count[0] = pwr_saved
            used_libs = {}
            sheet_uuid = uid(project, "sheet", sh.name)
            items = []
            W, H = PAPER[paper]
            x0, y0 = 20.32, 33.02
            # notes block height
            note_lines = sum(t.count("\n") + 1 for t, _ in sh.notes)
            note_h = note_lines * 3.0 + (8 if sh.notes else 0)
            cx, cy, row_h = x0, y0 + note_h, 0
            ny = y0
            for t, size in sh.notes:
                items.append([S("text"), t, [S("at"), x0, ny, 0],
                              [S("effects"), font(size), [S("justify"), S("left"), S("top")]], [S("uuid"), uid(project, sh.name, "note", t[:40])]])
                ny += (t.count("\n") + 1) * 3.0 + 2
            POS, end_y = pack(sh, x0, y0 + note_h, W)
            cy, row_h = end_y, 0
            for p in sh.parts:
                if isinstance(p, RowBreak):
                    continue
                used_libs[p.lib_id] = flat_symbol(p.lib_id)
                libpins = sym_pins(p.lib_id)
                nunits = unit_count(p.lib_id)
                for unit in range(1, nunits + 1):
                    upins = [q for q in libpins if q["unit"] in (0, unit)]
                    if not upins:
                        continue
                    xs = [q["x"] for q in upins]
                    ys = [-q["y"] for q in upins]
                    minx, maxx, miny, maxy = min(xs + [-2.54]), max(xs + [2.54]), min(ys + [-2.54]), max(ys + [2.54])
                    # margins for labels
                    ml = mr = mt = mb = 3.0
                    for q in upins:
                        net = p.pinmap[q["number"]]
                        L = 6.0 if net in POWER else (1.5 if net == "NC" else _label_len(net) + 3)
                        a = q["angle"]
                        if a == 0: ml = max(ml, L)
                        elif a == 180: mr = max(mr, L)
                        elif a == 90: mb = max(mb, L)
                        else: mt = max(mt, L)
                    mt = max(mt, 5.0); mb = max(mb, 5.0)
                    bw = (maxx - minx) + ml + mr + 5.08
                    bh = (maxy - miny) + mt + mb + 5.08
                    sx, sy = POS[(id(p), unit)]
                    # symbol instance
                    sym_uuid = uid(project, p.ref, unit)
                    props = [
                        [S("property"), "Reference", p.ref, [S("at"), sx + maxx + 1.27, sy + miny - 1.27, 0], [S("effects"), font(), [S("justify"), S("left")]]],
                        [S("property"), "Value", p.value, [S("at"), sx + maxx + 1.27, sy + maxy + 2.54, 0], [S("effects"), font(), [S("justify"), S("left")]]],
                        [S("property"), "Footprint", p.footprint, [S("at"), sx, sy, 0], [S("effects"), font(), S("hide")]],
                        [S("property"), "Datasheet", p.datasheet, [S("at"), sx, sy, 0], [S("effects"), font(), S("hide")]],
                    ]
                    pin_entries = [[S("pin"), q["number"], [S("uuid"), uid(project, p.ref, "pin", q["number"])]] for q in upins]
                    inst = [S("instances"), [S("project"), project, [S("path"), f"/{root_uuid}/{sheet_uuid}", [S("reference"), p.ref], [S("unit"), unit]]]]
                    items.append([S("symbol"), [S("lib_id"), p.lib_id], [S("at"), sx, sy, 0], [S("unit"), unit],
                                  [S("in_bom"), S("yes")], [S("on_board"), S("yes")], [S("dnp"), S("yes") if p.dnp else S("no")],
                                  [S("uuid"), sym_uuid]] + props + pin_entries + [inst])
                    # connections
                    done = set()
                    for q in upins:
                        px, py = sx + q["x"], sy - q["y"]
                        key = (round(px, 2), round(py, 2))
                        net = p.pinmap[q["number"]]
                        if key in done:
                            continue
                        done.add(key)
                        if net == "NC":
                            items.append([S("no_connect"), [S("at"), px, py], [S("uuid"), uid(project, p.ref, unit, q["number"], "nc")]])
                            continue
                        a = q["angle"]
                        d = {0: (-1, 0), 180: (1, 0), 90: (0, 1), 270: (0, -1)}[a]
                        L = 2.54
                        ex, ey = px + d[0] * L, py + d[1] * L
                        items.append([S("wire"), [S("pts"), [S("xy"), px, py], [S("xy"), ex, ey]], stroke(), [S("uuid"), uid(project, p.ref, unit, q["number"], "w")]])
                        if net in POWER:
                            pwr_count[0] += 1
                            lid = POWER[net]
                            used_libs[lid] = flat_symbol(lid)
                            is_gnd = net == "GND"
                            if is_gnd:
                                rot = {(0, 1): 0, (0, -1): 180, (1, 0): 90, (-1, 0): 270}[d]
                            else:
                                rot = {(0, -1): 0, (0, 1): 180, (-1, 0): 90, (1, 0): 270}[d]
                            pref = f"#PWR{pwr_count[0]:03d}"
                            items.append([S("symbol"), [S("lib_id"), lid], [S("at"), ex, ey, rot], [S("unit"), 1],
                                          [S("in_bom"), S("yes")], [S("on_board"), S("yes")], [S("dnp"), S("no")],
                                          [S("uuid"), uid(project, pref)],
                                          [S("property"), "Reference", pref, [S("at"), ex, ey, 0], [S("effects"), font(), S("hide")]],
                                          ([S("property"), "Value", net, [S("at"), ex, ey + (-3.2 if d == (0, -1) else 3.2), 90], [S("effects"), font(1.0), [S("justify"), S("left") if d == (0, -1) else S("right")]]] if d[0] == 0 else
                                       [S("property"), "Value", net, [S("at"), ex + (3.2 if d[0] > 0 else -3.2), ey - 1.3, 0], [S("effects"), font(1.0), [S("justify"), S("left") if d[0] > 0 else S("right")]]]),
                                          [S("property"), "Footprint", "", [S("at"), ex, ey, 0], [S("effects"), font(), S("hide")]],
                                          [S("property"), "Datasheet", "", [S("at"), ex, ey, 0], [S("effects"), font(), S("hide")]],
                                          [S("pin"), "1", [S("uuid"), uid(project, pref, "pin")]],
                                          [S("instances"), [S("project"), project, [S("path"), f"/{root_uuid}/{sheet_uuid}", [S("reference"), pref], [S("unit"), 1]]]]])
                        else:
                            ang = {(-1, 0): 180, (1, 0): 0, (0, -1): 90, (0, 1): 270}[d]
                            just = S("left") if ang in (0, 90) else S("right")
                            if net in global_nets:
                                items.append([S("global_label"), net, [S("shape"), S("bidirectional")], [S("at"), ex, ey, ang], [S("fields_autoplaced")],
                                              [S("effects"), font(), [S("justify"), just]], [S("uuid"), uid(project, p.ref, unit, q["number"], "gl")],
                                              [S("property"), "Intersheetrefs", "${INTERSHEET_REFS}", [S("at"), ex, ey, 0], [S("effects"), font(), S("hide")]]])
                            else:
                                items.append([S("label"), net, [S("at"), ex, ey, ang], [S("fields_autoplaced")],
                                              [S("effects"), font(), [S("justify"), just, S("bottom")]], [S("uuid"), uid(project, p.ref, unit, q["number"], "l")]])
            if cy + row_h + 20 <= H:
                break
        sh.paper_used = paper
        libsyms = [used_libs[k] for k in sorted(used_libs)]
        doc = [S("kicad_sch"), [S("version"), 20230121], [S("generator"), S("eeschema")], [S("uuid"), sheet_uuid],
               [S("paper"), paper],
               [S("title_block"), [S("title"), sh.title], [S("date"), date], [S("rev"), rev], [S("company"), company]],
               [S("lib_symbols")] + libsyms] + items
        open(f"{outdir}/{sh.filename}", "w").write(fmt(doc) + "\n")
        used_libs = {}

    # root sheet with sheet symbols
    items = []
    if root_notes:
        items.append([S("text"), root_notes, [S("at"), 20.32, 30.48, 0],
                      [S("effects"), font(1.5), [S("justify"), S("left"), S("top")]], [S("uuid"), uid(project, "rootnote")]])
    for i, sh in enumerate(sheets):
        x, y = 25 + (i % 3) * 95, 95 + (i // 3) * 55
        su = uid(project, "sheet", sh.name)
        items.append([S("sheet"), [S("at"), x, y], [S("size"), 80, 30], [S("fields_autoplaced")],
                      [S("stroke"), [S("width"), 0.1524], [S("type"), S("solid")]], [S("fill"), [S("color"), 0, 0, 0, 0.0]],
                      [S("uuid"), su],
                      [S("property"), "Sheetname", sh.name, [S("at"), x, y - 0.7, 0], [S("effects"), font(), [S("justify"), S("left"), S("bottom")]]],
                      [S("property"), "Sheetfile", sh.filename, [S("at"), x, y + 30.6, 0], [S("effects"), font(), [S("justify"), S("left"), S("top")]]],
                      [S("instances"), [S("project"), project, [S("path"), f"/{root_uuid}", [S("page"), str(i + 2)]]]]])
    doc = [S("kicad_sch"), [S("version"), 20230121], [S("generator"), S("eeschema")], [S("uuid"), root_uuid],
           [S("paper"), "A3"],
           [S("title_block"), [S("title"), root_title], [S("date"), date], [S("rev"), rev], [S("company"), company]],
           [S("lib_symbols")]] + items + [[S("sheet_instances"), [S("path"), "/", [S("page"), "1"]]]]
    open(f"{outdir}/{project}.kicad_sch", "w").write(fmt(doc) + "\n")
    return global_nets


def write_custom_lib(path):
    doc = [S("kicad_symbol_lib"), [S("version"), 20220914], [S("generator"), S("kicad_symbol_editor")]] + list(CUSTOM.values())
    open(path, "w").write(fmt(doc) + "\n")
