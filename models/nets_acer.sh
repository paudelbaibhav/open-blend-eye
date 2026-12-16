#!/bin/bash
# On the Acer: fetch BRANCH and run the look nets (DreamSim + DISTS, torch lives there) on each pairs folder
# given as a repo path; prints each net.json as one NETJSON line, to be written back to the folder in the cloud.
#   bash models/nets_acer.sh BRANCH examples/fire_body/pairs/NAME [examples/fire_head/pairs/NAME ...]
cd /home/incri/obe_lookalike/repo || exit 1
B=$1; shift
git fetch -q origin "$B" && git checkout -qf FETCH_HEAD
for p in "$@"; do
  ../venv/bin/python -m openblendeye.look_alike_net "$p" > /tmp/net_$(basename "$p").log 2>&1
  python3 -c "import json;d=json.load(open('$p/net.json'));print('NETJSON $p',json.dumps(d))"
done
echo RUN_DONE
