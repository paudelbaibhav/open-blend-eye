"""One call per creature: spine UV, paint atlas, masks, materials.

``dress(ob, arm, preset)`` runs every step on a rigged creature mesh in its rest pose and leaves
the motion alone (only the mesh's UVs, attributes and materials change).
"""

import time

import numpy as np

from . import atlas_uv, masks, materials, spine_uv

EYES = {
    "winged": dict(at_f=0.30, at_up=0.22, radii=(0.06, 0.035)),
    "long": dict(at_f=0.40, at_up=0.22, radii=(0.065, 0.04)),
}


def _mesh_arrays(ob):
    me = ob.data
    n = len(me.vertices)
    V = np.empty(n * 3)
    me.vertices.foreach_get("co", V)
    pa = np.empty(n, np.int32)
    me.attributes["part"].data.foreach_get("value", pa)
    return V.reshape(-1, 3), pa


def contact_tips(V, part, grow_idx, base_idx, reach=0.03):
    """0 where a part touches the body it grows from, 1 at its far end."""
    from scipy.spatial import cKDTree

    base = V[np.isin(part, base_idx)]
    tree = cKDTree(base)
    tip = np.zeros(len(V), np.float32)
    for k in grow_idx:
        m = part == k
        if m.sum() < 4:
            continue
        d, _ = tree.query(V[m], k=1)
        root = V[m][d < reach]
        if len(root) < 3:
            root = V[m][d <= np.percentile(d, 3)]
        tip[m] = masks.tip_from_root(V[m], np.zeros(m.sum(), np.int32), [0], root)
    return tip


def make_masks(ob, arm, preset, log=print):
    me = ob.data
    V, part = _mesh_arrays(ob)
    pn = list(arm["part_names"])
    idx = lambda names: [pn.index(p) for p in names if p in pn]
    body = idx(["Body", "Head"])
    grow = []
    for key in ("horn", "antler"):
        grow += idx(preset["slots"].get(key, []))
    grow += idx(preset.get("spike_parts", []))
    tip = contact_tips(V, part, grow, body)
    spike = np.isin(part, idx(preset.get("spike_parts", []))).astype(np.float32)
    legs = idx(["Leg_FL", "Leg_FR", "Leg_HL", "Leg_HR"])
    claw = masks.claws(V, part, legs, arm)
    e = EYES[arm.get("kind", "long")]
    eye = masks.eye_map(V, part, arm, idx(["Head"]), e["at_f"], e["at_up"], e["radii"])
    masks.store(me, "tip", tip)
    masks.store(me, "m_spike", spike)
    masks.store(me, "claw", claw)
    masks.store(me, "eye", eye)
    log(f"  masks: tip parts {len(grow)}, claw points {(claw > 0.5).sum()}, eye points {(eye[:, 2] > 0.5).sum()}")
    return dict(claw=int((claw > 0.5).sum()), eye=int((eye[:, 2] > 0.5).sum()))


def dress(ob, arm, preset, atlas=True, log=print):
    t = time.time()
    fur = tuple(preset.get("fur_parts", {}).keys())
    spine_uv.apply_to_object(ob, arm, name="ScaleUV", fur_parts=fur, log=log)
    log(f"  spine UV {time.time() - t:.1f}s")
    stats = {}
    if atlas:
        t = time.time()
        stats["atlas"] = atlas_uv.unwrap(ob, uv_name="UVMap", from_uv="ScaleUV")
        log(f"  atlas {time.time() - t:.1f}s {stats['atlas']}")
    stats["masks"] = make_masks(ob, arm, preset, log=log)
    mats = materials.build(preset)
    stats["faces"] = materials.assign(ob, arm, preset, mats)
    log(f"  materials {stats['faces']}")
    return stats, mats
