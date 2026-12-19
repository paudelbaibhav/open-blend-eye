#!/bin/bash
# render each clip's grey and depth frames; 3 at a time
R=${RENDER_DIR:-/tmp/vishnu_render}
mkdir -p $R
run() { c=$1; rm -rf $R/c$c; blender -b --factory-startup -P /home/claude/open-blend-eye/models/vishnu_reel/build.py -- --clip $c --render --out $R/c$c > $R/c$c.log 2>&1; echo "done $c $(ls $R/c$c/grey | wc -l)"; }
export -f run; export R
printf "%s\n" ${@:-01 02 03 04 05 06 07 08 09 10 11 s06} | xargs -P 3 -I{} bash -c 'run {}'
