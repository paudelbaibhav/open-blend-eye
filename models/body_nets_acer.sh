#!/bin/bash
# On the Acer: fetch this branch and run the look nets on whole-body pairs; prints one short line per panel.
#   bash models/body_nets_acer.sh BRANCH NAME [NAME...]
cd /home/incri/obe_lookalike/repo || exit 1
B=$1; shift
git fetch -q origin "$B" && git checkout -qf FETCH_HEAD
for n in "$@"; do
  ../venv/bin/python -m openblendeye.look_alike_net examples/fire_body/pairs/$n > /tmp/net_$n.log 2>&1
  ../venv/bin/python -c "
import json,sys; d=json.load(open('examples/fire_body/pairs/$n/net.json'))
print('NET $n', ' '.join('%s:%.5f,%.5f'%(p,v['ours']['dreamsim'],v['ours']['dists']) for p,v in d.items() if not p.startswith('_')))"
done
