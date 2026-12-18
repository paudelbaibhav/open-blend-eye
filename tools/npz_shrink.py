"""Shrink a trees npz for transfer: half-float vertices, delta-coded face corners.
python npz_shrink.py in.npz out.npz   (numpy only; Blender's Python works)"""
import sys
import numpy as np
d = np.load(sys.argv[1])
o = {}
for k in d.files:
    a = d[k]
    if k.endswith("_v"):
        o[k[:-2] + "_v16"] = a.astype(np.float16)
    elif k.endswith("_i"):
        o[k[:-2] + "_di"] = np.diff(a, prepend=0).astype(np.int32)
    else:
        o[k] = a
np.savez_compressed(sys.argv[2], **o)
