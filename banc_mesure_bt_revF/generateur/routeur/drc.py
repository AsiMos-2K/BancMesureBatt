"""drc.py board.kicad_pcb : fill zones, save, run DRC, summarize"""
import sys, re, collections
import pcbnew
b = pcbnew.LoadBoard(sys.argv[1])
pcbnew.ZONE_FILLER(b).Fill(b.Zones())
pcbnew.SaveBoard(sys.argv[1], b)
rpt = sys.argv[1] + ".drc.rpt"
pcbnew.WriteDRCReport(b, rpt, pcbnew.EDA_UNITS_MILLIMETRES, True)
txt = open(rpt).read()
c = collections.Counter(re.findall(r"^\[(\w+)\]", txt, re.M))
print(dict(c))
m = re.search(r"\*\* Found (\d+) unconnected", txt); print(m.group(0) if m else "")
