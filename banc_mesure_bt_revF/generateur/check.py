import json, sys, xml.etree.ElementTree as ET
t = ET.parse(sys.argv[1]).getroot()
intended = {k: set(map(tuple, v)) for k, v in json.load(open(sys.argv[2])).items()}
exported = {}
for net in t.find("nets"):
    nodes = {(n.get("ref"), n.get("pin")) for n in net.findall("node") if not n.get("ref").startswith("#")}
    exported[net.get("name")] = nodes
# map nodes -> exported net
node2net = {}
for name, nodes in exported.items():
    for nd in nodes:
        node2net[nd] = name
errors = 0
for net, nodes in intended.items():
    got = {node2net.get(nd) for nd in nodes}
    if len(got) != 1 or None in got:
        print("SPLIT/MISSING", net, got); errors += 1; continue
    g = got.pop()
    if exported[g] != nodes:
        print("MERGED", net, "->", g, "extra:", sorted(exported[g] - nodes)[:6]); errors += 1
single = [n for n, nodes in intended.items() if len(nodes) < 2]
print("single-node nets:", single)
comps = t.find("components")
print("components:", len(comps), "intended nets:", len(intended), "exported nets:", len(exported), "errors:", errors)
inter = {n for nodes in intended.values() for n in nodes}
for name, nodes in exported.items():
    if not (nodes & inter):
        print("extra exported net:", name, sorted(nodes))
