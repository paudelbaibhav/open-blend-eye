"""Skin check: how a skinned mesh holds up when it is posed. Works on any mesh with an Armature
(or any other deforming) modifier, not only dragons.

Compared with the rest pose, for one pose it measures:
- stretch and squash: every edge's length against its rest length (a ratio; 1 = unchanged).
  Edges over 1.6x read as skin tearing open, under 0.5x as skin crushed together;
- collapse: triangles whose area falls under 20% of their rest area (a pinch, a candy-wrapper
  twist or a fold flattening the skin);
- crossing itself: triangle pairs of the posed skin that pass through each other (a BVH overlap of
  the skin with itself; Blender leaves out triangles that share a corner, so the rest pose of a
  clean closed skin scores 0);
- for each problem, the bones that own the skin there (from a per-vertex owner list), so the fix
  can be aimed: "Wing_F3a.L crosses Wing_F4a.L, 212 triangles".

It also paints a heatmap colour attribute ("stretch": blue squashed, gray unchanged, red stretched,
magenta crossing) for a picture.

    from openblendeye import skin_check
    rest = skin_check.snapshot(ob)            # in the rest pose
    ... pose the rig ...
    report = skin_check.measure(ob, rest, owner=main_bone, owner_names=bone_names)
"""

import numpy as np

STRETCH_TEAR = 1.6
SQUASH = 0.5
COLLAPSE = 0.2


def arrays(ob, evaluated=True):
    """(vertices, triangles, edges) of the object's mesh, after its modifiers when evaluated."""
    import bpy
    if evaluated:
        dg = bpy.context.evaluated_depsgraph_get()
        eo = ob.evaluated_get(dg)
        me = eo.to_mesh()
    else:
        me = ob.data
    me.calc_loop_triangles()
    V = np.empty(len(me.vertices) * 3)
    me.vertices.foreach_get("co", V)
    T = np.empty(len(me.loop_triangles) * 3, int)
    me.loop_triangles.foreach_get("vertices", T)
    E = np.empty(len(me.edges) * 2, int)
    me.edges.foreach_get("vertices", E)
    if evaluated:
        eo.to_mesh_clear()
    return V.reshape(-1, 3), T.reshape(-1, 3), E.reshape(-1, 2)


def snapshot(ob):
    V, T, E = arrays(ob, evaluated=True)
    return dict(V=V, T=T, E=E, L=np.linalg.norm(V[E[:, 0]] - V[E[:, 1]], axis=1), A=tri_area(V, T))


def tri_area(V, T):
    return 0.5 * np.linalg.norm(np.cross(V[T[:, 1]] - V[T[:, 0]], V[T[:, 2]] - V[T[:, 0]]), axis=1)


def crossings(V, T):
    """Triangle pairs of the skin that pass through each other."""
    from mathutils.bvhtree import BVHTree
    tree = BVHTree.FromPolygons(V.tolist(), T.tolist(), all_triangles=True)
    pairs = tree.overlap(tree)
    if not pairs:
        return np.zeros((0, 2), int)
    p = np.array(pairs, int)
    p = np.sort(p, axis=1)
    p = np.unique(p, axis=0)
    shared = np.array([len(set(T[a]) & set(T[b])) > 0 for a, b in p]) if len(p) < 200000 else np.zeros(len(p), bool)
    return p[~shared]


def measure(ob, rest, owner=None, owner_names=None, with_crossing=True, paint=False):
    V, T, E = arrays(ob, evaluated=True)
    L = np.linalg.norm(V[E[:, 0]] - V[E[:, 1]], axis=1)
    r = L / np.maximum(rest["L"], 1e-9)
    A = tri_area(V, T)
    ar = A / np.maximum(rest["A"], 1e-12)
    rep = dict(edges=len(E), stretch_max=float(r.max()), squash_min=float(r.min()),
               tear_edges=int((r > STRETCH_TEAR).sum()), squash_edges=int((r < SQUASH).sum()),
               collapsed_tris=int((ar < COLLAPSE).sum()), tris=len(T))
    cross = crossings(V, T) if with_crossing else np.zeros((0, 2), int)
    rep["crossing_pairs"] = int(len(cross))

    def who(vidx):
        if owner is None or not len(vidx):
            return {}
        names, counts = np.unique(owner[vidx], return_counts=True)
        order = np.argsort(-counts)
        return {(owner_names[names[i]] if owner_names else int(names[i])): int(counts[i]) for i in order[:4]}

    rep["tear_owners"] = who(np.unique(E[r > STRETCH_TEAR].ravel()))
    rep["squash_owners"] = who(np.unique(E[r < SQUASH].ravel()))
    rep["collapse_owners"] = who(np.unique(T[ar < COLLAPSE].ravel()))
    if len(cross) and owner is not None:
        a = owner[T[cross[:, 0], 0]]
        b = owner[T[cross[:, 1], 0]]
        pairs, counts = np.unique(np.sort(np.stack([a, b], 1), axis=1), axis=0, return_counts=True)
        order = np.argsort(-counts)[:6]
        rep["crossing_owners"] = {f"{owner_names[pairs[i][0]]} x {owner_names[pairs[i][1]]}": int(counts[i])
                                  for i in order} if owner_names else {}
    if paint:
        paint_heatmap(ob, E, r, T, cross)
    return rep


def paint_heatmap(ob, E, r, T, cross):
    """A colour per vertex: the worst edge ratio around it (blue squashed, gray even, red stretched),
    magenta where the skin crosses itself."""
    n = len(ob.data.vertices)
    lo = np.ones(n)
    hi = np.ones(n)
    np.minimum.at(lo, E[:, 0], r)
    np.minimum.at(lo, E[:, 1], r)
    np.maximum.at(hi, E[:, 0], r)
    np.maximum.at(hi, E[:, 1], r)
    g = np.full((n, 4), 0.62)
    g[:, 3] = 1
    s = np.clip((hi - 1.15) / (STRETCH_TEAR - 1.15), 0, 1)
    q = np.clip((0.87 - lo) / (0.87 - SQUASH), 0, 1)
    g[:, 0] += (0.95 - 0.62) * s
    g[:, 1] -= 0.5 * s + 0.3 * q
    g[:, 2] -= 0.5 * s
    g[:, 0] -= 0.5 * q
    g[:, 2] += (0.95 - 0.62) * q
    if len(cross):
        v = np.unique(T[cross.ravel()].ravel())
        g[v] = (0.95, 0.1, 0.9, 1)
    me = ob.data
    if "stretch" in me.color_attributes:
        me.color_attributes.remove(me.color_attributes["stretch"])
    ca = me.color_attributes.new("stretch", "FLOAT_COLOR", "POINT")
    ca.data.foreach_set("color", np.clip(g, 0, 1).astype(np.float32).ravel())
    return ca


def summary(name, rep):
    s = (f"{name}: stretch up to {rep['stretch_max']:.2f}x ({rep['tear_edges']} edges over {STRETCH_TEAR}x), "
         f"squash down to {rep['squash_min']:.2f}x ({rep['squash_edges']} under {SQUASH}x), "
         f"{rep['collapsed_tris']} collapsed triangles, {rep['crossing_pairs']} crossing triangle pairs")
    for k, lab in (("tear_owners", "stretched at"), ("collapse_owners", "collapsed at"),
                   ("crossing_owners", "crossing")):
        if rep.get(k):
            s += f"\n    {lab}: " + ", ".join(f"{n} {c}" for n, c in rep[k].items())
    return s
