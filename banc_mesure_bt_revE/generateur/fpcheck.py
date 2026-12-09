import sys, re, os, xml.etree.ElementTree as ET
FPDIR = "/usr/share/kicad/footprints"
t = ET.parse(sys.argv[1]).getroot()
# pins per libpart
libpins = {}
for lp in t.find("libparts"):
    key = (lp.get("lib"), lp.get("part"))
    pins = lp.find("pins")
    libpins[key] = {p.get("num") for p in pins} if pins is not None else set()
seen = {}
for c in t.find("components"):
    ref = c.get("ref")
    if ref.startswith("#"): continue
    fp = c.findtext("footprint") or ""
    ls = c.find("libsource"); key = (ls.get("lib"), ls.get("part"))
    seen.setdefault((fp, key), []).append(ref)
for (fp, key), refs in sorted(seen.items(), key=lambda kv: kv[1][0]):
    lib, name = fp.split(":", 1)
    path = f"{FPDIR}/{lib}.pretty/{name}.kicad_mod"
    tag = f"{refs[0]:5s} {key[1]:28s} {fp}"
    if not os.path.exists(path):
        cands = []
        if os.path.isdir(f"{FPDIR}/{lib}.pretty"):
            stem = re.split(r"[_-]", name)[0]
            cands = [f[:-10] for f in os.listdir(f"{FPDIR}/{lib}.pretty") if f.lower().startswith(stem.lower()[:6])][:6]
        print("MISSING ", tag, "| lib exists:", os.path.isdir(f"{FPDIR}/{lib}.pretty"), "| candidats:", cands)
        continue
    pads = set(re.findall(r"\(pad \"?([^\" ]*)\"? ", open(path).read()))
    pads.discard("")
    sp = libpins.get(key, set())
    miss = sp - pads; extra = pads - sp
    status = "OK      " if not miss else "PINMISMATCH"
    print(status, tag, ("| pins sans pastille: %s" % sorted(miss)) if miss else "", ("| pastilles sans broche: %s" % sorted(extra)) if extra else "")
