#!/bin/bash
# Score a creature's head against its reference sheet (build log step 30).
#   models/head_score.sh NAME BLEND
# Renders the four head views, runs the look-alike check (DreamSim only, the fast part) and prints
# one line per head panel and "HEAD LIKENESS MEAN x". Settings (environment, fire defaults):
#   DRAGON  fire            which creature lookdev_preview frames
#   SHEET   the painted reference sheet         LAYOUT  its layout json
#   OTHER   a scored folder for the "other" creature (likeness = how much nearer ours is than it)
#   KEEP    folder of unchanged body renders copied in so the sheet's other panels have a pair
#   WORK    where the renders and scores go (WORK/NAME)
#   BLENDER a Blender program to render with (default: the bpy module of this python)
set -e
N=$1; B=$2
P=/mnt/project-files/open-blend-eye
DRAGON=${DRAGON:-fire}
SHEET=${SHEET:-$P/dragon_fire/closeup/fire_closeup_sheet.png}
LAYOUT=${LAYOUT:-openblendeye/sheet_layouts/fire_closeup.json}
OTHER=${OTHER:-/home/user/work/la_base/storm}
KEEP=${KEEP:-$P/look_alike/renders}
W=${WORK:-/home/user/work/it}/$N
mkdir -p $W/renders
cd "$(dirname "$0")/.."
ARGS="--blend $B --out $W/renders --transparent --dragons $DRAGON --only head_front,head_side,head_34,mouth_open $EXTRA"
if [ -n "$BLENDER" ]; then   # a Blender install instead of the bpy module (the Acer)
  $BLENDER -b --factory-startup --python models/lookdev_preview.py -- $ARGS > $W/render.log 2>&1
else
  python models/lookdev_preview.py $ARGS > $W/render.log 2>&1
fi
for v in head_front head_side head_34 mouth_open; do   # a head view that failed to render must not
  [ -e $W/renders/${DRAGON}_$v.png ] || { echo "render failed: $v (see $W/render.log)"; exit 1; }
done                                                  # be scored from an old picture
for f in $KEEP/${DRAGON}_*.png $KEEP/gray_${DRAGON}_*.png; do
  b=$(basename $f); [ -e $W/renders/$b ] || cp $f $W/renders/
done
python -m openblendeye.look_alike prepare --layout $LAYOUT --sheet $SHEET --renders $W/renders \
  --variant gray=gray_ --out $W/la > $W/la.log 2>&1
python -m openblendeye.look_alike other $W/la --from $OTHER >> $W/la.log 2>&1
python -m openblendeye.look_alike_net --only=dreamsim $W/la >> $W/la.log 2>&1
python -m openblendeye.look_alike score $W/la > $W/score.txt 2>&1
python - $W/la/look_alike.json <<'PY'
import json, sys
d = json.load(open(sys.argv[1]))
hs = []
for p in d["panels"]:
    if p["name"] in ("head_front", "head_side", "head_34", "mouth_open"):
        o = p["scores"]["ours"]
        hs.append(o["likeness"])
        print(f"{p['name']:11s} likeness {o['likeness']:5.1f}  look {o['look']} detail {o['detail']} colour {o['colour']}")
print("HEAD LIKENESS MEAN", round(sum(hs) / len(hs), 1))
PY
