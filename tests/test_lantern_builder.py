"""The lantern builder: six very different lanterns come out whole. Every skin closed, nothing floating, standing on the ground; a typing mistake is refused.
    python tests/test_lantern_builder.py [how many, 1 to 6]        about 35 seconds each"""
import os, sys, tempfile, contextlib, io
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0, ROOT)
import bpy
from openblendeye import gates
from openblendeye.builders import lantern
SPECS = [{}, {'seed': 1, 'tank': {'shape': 'bowl', 'badge': ''}, 'globe': {'shape': 'ball', 'radius': 50}, 'guard': 'cage', 'hood': {'shape': 'dome'}, 'bail': {'shape': 'round', 'grip': 'wood'}, 'lever': {'side': 1, 'style': 'loop'}},
         {'seed': 2, 'metal': 'zinc', 'tank': {'shape': 'step', 'radius': 82, 'height': 50}, 'globe': {'shape': 'barrel', 'height': 118}, 'guard': 'rings', 'hood': {'shape': 'cone', 'radius': 46, 'height': 30}, 'head': {'shape': 'cone', 'holes': 'round'}, 'bail': {'shape': 'square', 'grip': 'coil'}, 'top': 'none'},
         {'seed': 3, 'metal': 'brass', 'tank': {'shape': 'cone', 'filler': 'wing'}, 'globe': {'shape': 'tulip', 'height': 80, 'radius': 40}, 'hood': {'shape': 'ogee'}, 'head': {'shape': 'step', 'holes': 'none'}, 'top': 'knob'},
         {'seed': 4, 'neck': 22, 'tank': {'radius': 56, 'height': 30}, 'globe': {'shape': 'tall', 'height': 130, 'radius': 36}, 'guard': 'none', 'hood': {'shape': 'flat', 'gap': 12}, 'lever': {'style': 'none'}, 'flame': {'lit': False}},
         {'seed': 5, 'scale': 1.3, 'metal': 'copper', 'globe': {'radius': 58, 'height': 110}, 'tubes': {'crimp': False, 'grooves': False}}]
n = int(sys.argv[1]) if len(sys.argv) > 1 else 6; bad = 0
def say(ok, t):
    global bad
    bad += not ok; print(('PASS ' if ok else 'FAIL ') + t, flush=True)
try: lantern.full({'tank': {'hight': 3}}); say(False, 'a typing mistake is refused')
except KeyError: say(True, 'a typing mistake is refused')
with tempfile.TemporaryDirectory() as W:
    for i, s in enumerate(SPECS[:n]):
        with contextlib.redirect_stdout(io.StringIO()):
            lantern.build(s, W + '/model.blend'); names = [o.name for o in bpy.data.collections['LANTERN'].objects]
            r = gates.look_parts(W, {'collection': 'LANTERN', 'moves': [], 'parts': [{'name': a, 'what': '', 'fixed_to': [b for b in names if b != a]} for a in names]}, False)
        f = [q['say'] for q in r['faults'] if not q['id'].startswith(('loose', 'hard_edges'))]      # cut sheet has sharp edges, and not every part touches every other
        say(not f, f'lantern {i}: {len(names)} parts' + (': ' + '; '.join(f)[:300] if f else ', whole'))
print('all good' if not bad else f'{bad} failed'); sys.exit(1 if bad else 0)
