"""Build the readable schematic project: python3 draw.py <outdir> [rev]"""
import sys, os, io, json, runpy, contextlib, shutil
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import kgen
from kgen import S, uid, font, fmt, POWER, RowBreak
from sch2 import Drawing
import layouts

OUT = sys.argv[1]
REV = sys.argv[2] if len(sys.argv) > 2 else "E"
os.makedirs(OUT, exist_ok=True)
tmp = OUT + "/_design"
os.makedirs(tmp, exist_ok=True)
sys.argv = ["design.py", tmp]
with contextlib.redirect_stdout(io.StringIO()):
    ns = runpy.run_path(os.path.join(os.path.dirname(os.path.abspath(__file__)), "design.py"))
sheets = ns["sheets"]
PROJECT = ns["PROJECT"]
# keep the custom lib, sym-lib-table and project file written by design.py
for f in ("banc.kicad_sym", "sym-lib-table", f"{PROJECT}.kicad_pro"):
    shutil.copy(f"{tmp}/{f}", f"{OUT}/{f}")
# intended.json is written by design.py next to _design
shutil.rmtree(tmp)

netsheets = {}
for sh in sheets:
    for p in sh.parts:
        for n in p.pinmap.values():
            if n != "NC" and n not in POWER:
                netsheets.setdefault(n, set()).add(sh.name)
global_nets = {n for n, s in netsheets.items() if len(s) > 1}

root_uuid = uid(PROJECT, "root")
DATE, COMPANY = os.environ.get("SCH_DATE", "2026-12-07"), "Devantay Corp."
pwr = [0]
only = os.environ.get("ONLY")
for sh in sheets:
    if only and only not in sh.name:
        shutil.copy(f"/tmp/pcbwork/p10/{sh.filename}", f"{OUT}/{sh.filename}")
        continue
    fn = layouts.SHEETS[sh.name]
    d = Drawing(PROJECT, sh, global_nets)
    fn(d)
    # sheet notes, top left
    y = 6.0
    for t, size in sh.notes:
        d.texts.append((15.24, 15.24 + (y - 6.0), t, 1.5, False))
        y += (t.count("\n") + 1) * 2.6 + 2
    d.build()
    tb = [S("title_block"), [S("title"), sh.title], [S("date"), DATE], [S("rev"), REV], [S("company"), COMPANY]]
    txt = d.emit(root_uuid, uid(PROJECT, "sheet", sh.name), pwr, tb)
    open(f"{OUT}/{sh.filename}", "w").write(txt)
    for w in d.warn:
        print(f"[{sh.name}] {w}")

# root sheet
root_notes = (ns["ROOT_NOTES"].replace("(rév. D, non routée)", f"(rév. {REV}, routée)")
              .replace("AVANT ROUTAGE :", "AVANT COMMANDE :"))
items = [[S("text"), root_notes, [S("at"), 20.32, 30.48, 0],
          [S("effects"), font(1.5), [S("justify"), S("left"), S("top")]], [S("uuid"), uid(PROJECT, "rootnote")]]]
for i, sh in enumerate(sheets):
    x, y = 25 + (i % 3) * 95, 95 + (i // 3) * 55
    su = uid(PROJECT, "sheet", sh.name)
    items.append([S("sheet"), [S("at"), x, y], [S("size"), 80, 30], [S("fields_autoplaced")],
                  [S("stroke"), [S("width"), 0.1524], [S("type"), S("solid")]], [S("fill"), [S("color"), 0, 0, 0, 0.0]],
                  [S("uuid"), su],
                  [S("property"), "Sheetname", sh.name, [S("at"), x, y - 0.7, 0], [S("effects"), font(), [S("justify"), S("left"), S("bottom")]]],
                  [S("property"), "Sheetfile", sh.filename, [S("at"), x, y + 30.6, 0], [S("effects"), font(), [S("justify"), S("left"), S("top")]]],
                  [S("instances"), [S("project"), PROJECT, [S("path"), f"/{root_uuid}", [S("page"), str(i + 2)]]]]])
doc = [S("kicad_sch"), [S("version"), 20230121], [S("generator"), S("eeschema")], [S("uuid"), root_uuid],
       [S("paper"), "A3"],
       [S("title_block"), [S("title"), "Banc de test batteries — carte de mesure et voie BT (phase 1)"], [S("date"), DATE], [S("rev"), REV], [S("company"), COMPANY]],
       [S("lib_symbols")]] + items + [[S("sheet_instances"), [S("path"), "/", [S("page"), "1"]]]]
open(f"{OUT}/{PROJECT}.kicad_sch", "w").write(fmt(doc) + "\n")
print("ok", pwr[0], "power symbols")
