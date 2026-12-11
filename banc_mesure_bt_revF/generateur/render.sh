#!/bin/sh
# render.sh <outdir> : PDF of the whole project then one PNG per page
cd "$1" && kicad-cli sch export pdf -o sch.pdf banc_mesure_bt.kicad_sch >/dev/null 2>&1 && pdftoppm -r ${DPI:-75} -png sch.pdf page
