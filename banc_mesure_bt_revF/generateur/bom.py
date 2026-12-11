import csv, sys, re, xml.etree.ElementTree as ET
t = ET.parse(sys.argv[1]).getroot()
groups = {}
for c in t.find("components"):
    ref = c.get("ref")
    if ref.startswith("#"): continue
    val = c.findtext("value"); fp = c.findtext("footprint") or ""
    ls = c.find("libsource"); lib = f'{ls.get("lib")}:{ls.get("part")}'
    groups.setdefault((val, fp, lib), []).append(ref)
def key(r):
    m = re.match(r"([A-Z#]+)(\d+)", r); return (m.group(1), int(m.group(2)))
rows = sorted(groups.items(), key=lambda kv: key(sorted(kv[1], key=key)[0]))
with open(sys.argv[2], "w", newline="", encoding="utf-8") as f:
    w = csv.writer(f, delimiter=";")
    w.writerow(["Qté", "Références", "Valeur", "Symbole", "Empreinte proposée"])
    for (val, fp, lib), refs in rows:
        refs = sorted(refs, key=key)
        w.writerow([len(refs), ", ".join(refs), val, lib, fp])
print(len(rows), "lignes,", sum(len(r) for r in groups.values()), "composants")
