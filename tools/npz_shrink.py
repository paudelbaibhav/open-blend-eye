"""Shrink a trees npz for transfer: half-float vertices, delta-coded face corners.
python npz_shrink.py in.npz out.npz   (numpy only; Blender's Python works)"""
import sys
import numpy as np
A = sys.argv[sys.argv.index('--') + 1:] if '--' in sys.argv else sys.argv[1:]
d = np.load(A[0])
o = {}
for k in d.files:
    a = d[k]
    if k.endswith("_v"):
        o[k[:-2] + "_v16"] = a.astype(np.float16)
    elif k.endswith("_i"):
        o[k[:-2] + "_di"] = np.diff(a, prepend=0).astype(np.int32)
    else:
        o[k] = a
np.savez_compressed(A[1], **o)
