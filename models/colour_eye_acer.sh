#!/bin/bash
# The colour eye's nets on the Acer (torch lives there): fetch the working branch (step 35), run DreamSim and DISTS on
# each named pairs folder examples/fire_head/pairs/NAME, print each net.json as one NETJSON line.
#   bash models/colour_eye_acer.sh NAME [NAME ...]
cd /home/incri/obe_lookalike/repo
git fetch -q origin claude/project-thread-lpsjdv && git checkout -q -f FETCH_HEAD
for s in "$@"; do
  ../venv/bin/python -m openblendeye.look_alike_net examples/fire_head/pairs/$s > /tmp/net_$s.log 2>&1
  python3 -c "import json;d=json.load(open('examples/fire_head/pairs/$s/net.json'));print('NETJSON $s',json.dumps(d))"
done
echo RUN_DONE
