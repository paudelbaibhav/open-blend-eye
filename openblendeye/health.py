"""Mesh health: the faults a picture can't show but that break a model later.

For every mesh in a scene (after its modifiers, as it renders) it counts:

- pieces: separate islands, and crumbs (tiny pieces, often floating bits left by a boolean or a cut);
- open edges: edges with only one face (a hole in a skin that should be closed);
- non-manifold edges: edges shared by three or more faces (fins, doubled walls);
- loose points and loose edges: vertices or edges with no face;
- flipped faces: faces wound against their neighbours (shading seams, bad normals after a mirror);
- inside-out pieces: closed pieces whose faces all point inwards (negative volume);
- zero-area faces and doubled points (two vertices on the same spot, within 0.01 mm);
- the object itself: a scale that isn't applied, a mirrored (negative) scale, an origin far outside
  the mesh.

Each fault comes with a count, up to five world positions so a fix can be aimed, and a severity
(error: breaks sculpting, booleans, cloth, printing or export; warning: worth a look). Numpy only,
so it runs on million-point skins in a few seconds.

Idea from BlenderLens (pzalutski-pixel, Apache-2.0), whose check_asset finds broken geometry,
unapplied scale, a misplaced origin and parts passing through each other, each with the faces
concerned. This is our own code, built on numpy arrays instead of bmesh so it stays fast on our
scanned and carved skins, and it adds pieces, crumbs and inside-out pieces. Parts passing
through each other stay with openblendeye/collide (pairs of objects) and skin_check (a skin
crossing itself when posed).

    python -m openblendeye.health --blend model.blend [--out out/health] [--objects A,B]

    from openblendeye import health
    rep = health.check_scene(bpy.context.scene)
    print(health.words(rep))
"""

import json
import os
import sys
import time

import numpy as np

DOUBLE_M = 1e-5        # two points closer than this (0.01 mm) are doubled
ZERO_AREA_M2 = 1e-12   # faces smaller than this (1 square micrometre) have no area
CRUMB_SHARE = 0.001    # a piece with fewer than this share of the mesh's points is a crumb ...
CRUMB_M = 0.01         # ... or one smaller than 1 cm across
FAR_ORIGIN = 1.0       # an origin further than this many mesh sizes outside its box is "far"
EXAMPLES = 5


def mesh_data(ob, depsgraph):
    """World vertices, polygon loops and edges of an object's evaluated mesh."""
    ev = ob.evaluated_get(depsgraph)
    me = ev.to_mesh()
    try:
        nv, ne, nl, npoly = len(me.vertices), len(me.edges), len(me.loops), len(me.polygons)
        co = np.empty(nv * 3, np.float64)
        me.vertices.foreach_get("co", co)
        co = co.reshape(-1, 3)
        M = np.array(ev.matrix_world)
        V = co @ M[:3, :3].T + M[:3, 3]
        ed = np.empty(ne * 2, np.int64)
        me.edges.foreach_get("vertices", ed)
        ed = ed.reshape(-1, 2)
        lv = np.empty(nl, np.int64)
        le = np.empty(nl, np.int64)
        me.loops.foreach_get("vertex_index", lv)
        me.loops.foreach_get("edge_index", le)
        ls = np.empty(npoly, np.int64)
        lt = np.empty(npoly, np.int64)
        me.polygons.foreach_get("loop_start", ls)
        me.polygons.foreach_get("loop_total", lt)
        return {"V": V, "E": ed, "LV": lv, "LE": le, "LS": ls, "LT": lt, "det": float(np.linalg.det(M[:3, :3]))}
    finally:
        ev.to_mesh_clear()


def islands(n, edges):
    """Label of each vertex's connected piece (min-label spreading with pointer jumping)."""
    lab = np.arange(n)
    if len(edges) == 0:
        return lab
    a, b = edges[:, 0], edges[:, 1]
    while True:
        la, lb = lab[a], lab[b]
        m = np.minimum(la, lb)
        new = lab.copy()
        np.minimum.at(new, a, m)
        np.minimum.at(new, b, m)
        np.minimum.at(new, la, m)
        np.minimum.at(new, lb, m)
        while True:
            jumped = new[new]
            if np.array_equal(jumped, new):
                break
            new = jumped
        if np.array_equal(new, lab):
            return lab
        lab = new


def _examples(points):
    return [[round(float(x), 4) for x in p] for p in np.asarray(points)[:EXAMPLES]]


def check_mesh(d):
    """Health of one mesh (arrays from mesh_data). Returns a dict of findings."""
    V, E, LV, LE, LS, LT = d["V"], d["E"], d["LV"], d["LE"], d["LS"], d["LT"]
    nv, ne, nf = len(V), len(E), len(LS)
    out = {"points": nv, "edges": ne, "faces": nf, "faults": {}}
    if nv == 0:
        out["faults"]["empty"] = {"count": 1, "severity": "error", "say": "the mesh has no points"}
        return out
    size = float(np.linalg.norm(V.max(0) - V.min(0)))
    out["size_m"] = size
    faces_per_edge = np.bincount(LE, minlength=ne) if len(LE) else np.zeros(ne, np.int64)
    f = out["faults"]

    def add(key, idx_points, say, severity="error", count=None):
        c = int(len(idx_points) if count is None else count)
        if c:
            f[key] = {"count": c, "severity": severity, "say": say, "at": _examples(idx_points)}

    mid = (V[E[:, 0]] + V[E[:, 1]]) / 2 if ne else np.zeros((0, 3))
    add("open_edges", mid[faces_per_edge == 1], "edges with one face (holes in the skin)")
    add("non_manifold_edges", mid[faces_per_edge > 2], "edges shared by 3 or more faces")
    add("loose_edges", mid[faces_per_edge == 0], "edges with no face", "warning")
    used = np.zeros(nv, bool)
    if ne:
        used[E.ravel()] = True
    add("loose_points", V[~used], "points with no edge", "warning")

    # flipped faces: a manifold edge must run opposite ways in its two faces
    if nf:
        face_of_loop = np.repeat(np.arange(nf), LT)
        nxt = np.arange(len(LV)) + 1
        last = LS + LT - 1
        nxt[last] = LS
        start_v = LV
        two = np.nonzero(faces_per_edge == 2)[0]
        if len(two):
            order = np.argsort(LE, kind="stable")
            le_sorted = LE[order]
            first = np.searchsorted(le_sorted, two)
            l1, l2 = order[first], order[first + 1]
            same = start_v[l1] == start_v[l2]
            bad_faces = np.unique(np.concatenate([face_of_loop[l1[same]], face_of_loop[l2[same]]]))
            out["flip_edges"] = int(same.sum())
            if same.any():
                f["flipped"] = {"count": int(same.sum()), "severity": "error",
                                "say": "edges where two faces are wound against each other (a flipped patch)",
                                "faces": int(len(bad_faces)), "at": _examples(mid[two[same]])}
        # triangles (fan) for areas and volume
        k = LT - 2
        tri_face = np.repeat(np.arange(nf), np.maximum(k, 0))
        base = np.repeat(LS, np.maximum(k, 0))
        step = np.arange(len(tri_face)) - np.repeat(np.cumsum(np.maximum(k, 0)) - np.maximum(k, 0), np.maximum(k, 0))
        A = V[LV[base]]
        B = V[LV[base + step + 1]]
        C = V[LV[base + step + 2]]
        cr = np.cross(B - A, C - A)
        area_tri = 0.5 * np.linalg.norm(cr, axis=1)
        area = np.bincount(tri_face, area_tri, minlength=nf)
        cent = np.zeros((nf, 3))
        np.add.at(cent, tri_face, (A + B + C) / 3)
        cent /= np.maximum(k, 1)[:, None]
        add("zero_area_faces", cent[area < ZERO_AREA_M2], "faces with no area")
        out["area_m2"] = float(area.sum())

    # pieces, crumbs and inside-out pieces
    lab = islands(nv, E)
    lab_used = lab[used] if used.any() else lab
    pieces, counts = np.unique(lab_used, return_counts=True)
    out["pieces"] = int(len(pieces))
    crumbs = []
    if len(pieces) > 1:
        lo = np.full((len(pieces), 3), np.inf)
        hi = np.full((len(pieces), 3), -np.inf)
        pid = np.searchsorted(pieces, lab)
        np.minimum.at(lo, pid, V)
        np.maximum.at(hi, pid, V)
        span = np.linalg.norm(hi - lo, axis=1)
        small = (span < max(CRUMB_M, 0.02 * size)) | ((counts < CRUMB_SHARE * nv) & (counts < 50))
        small[np.argmax(span)] = False      # the main piece is never a crumb
        crumbs = list(((lo + hi) / 2)[small])
    if crumbs:
        f["crumbs"] = {"count": len(crumbs), "severity": "warning",
                       "say": "tiny separate pieces (often left over from a cut or a join)", "at": _examples(crumbs)}
    if nf:
        piece_of_tri = lab[LV[base]]
        # signed volume; a mirrored object's faces are turned round by Blender, so its sign is too
        vol = np.bincount(np.searchsorted(pieces, piece_of_tri), np.einsum("ij,ij->i", A, np.cross(B, C)) / 6.0,
                          minlength=len(pieces)) * (1.0 if d.get("det", 1.0) >= 0 else -1.0)
        open_v = np.zeros(nv, bool)
        if (faces_per_edge == 1).any():
            open_v[E[faces_per_edge == 1].ravel()] = True
        closed = ~np.isin(pieces, np.unique(lab[open_v]))
        inside_out = [V[lab == p].mean(0) for p, v, cl in zip(pieces, vol, closed) if cl and v < 0]
        if inside_out:
            f["inside_out"] = {"count": len(inside_out), "severity": "error",
                               "say": "closed pieces whose faces all point inwards", "at": _examples(inside_out)}
        out["closed_pieces"] = int(closed.sum())
        out["volume_m3"] = float(vol[closed].sum())
        if not closed.any() and "open_edges" in f:
            # nothing in it is closed: it may be an open sheet (ground, sky, a cloth) where an open
            # border is how it is made; the numbers can't tell that from a holed solid, so say so
            f["open_edges"]["say"] += ("; nothing in this mesh is closed, which is fine only if it is an "
                                       "open sheet such as ground, sky or cloth")

    # doubled points
    q = np.round(V / DOUBLE_M).astype(np.int64)
    _, first_idx, cnt = np.unique(q, axis=0, return_index=True, return_counts=True)
    dup = first_idx[cnt > 1]
    add("doubled_points", V[dup], "points sitting on another point (0.01 mm)", "warning",
        count=int((cnt[cnt > 1] - 1).sum()))
    return out


def check_object(ob, depsgraph):
    rep = {"name": ob.name, "faults": {}}
    d = mesh_data(ob, depsgraph)
    rep.update(check_mesh(d))
    f = rep["faults"]
    s = np.array(ob.matrix_world.to_scale())
    if np.linalg.det(np.array(ob.matrix_world)[:3, :3]) < 0:
        f["mirrored_scale"] = {"count": 1, "severity": "error",
                               "say": f"the object is mirrored by a negative scale {tuple(round(x, 3) for x in ob.scale)}"
                                      " (normals and modifiers flip)"}
    elif np.any(np.abs(np.array(ob.scale) - 1) > 1e-4):
        f["unapplied_scale"] = {"count": 1, "severity": "warning",
                                "say": f"scale {tuple(round(x, 3) for x in ob.scale)} is not applied "
                                       "(bevels, thickness and cloth come out wrong)"}
    if len(d["V"]):
        lo, hi = d["V"].min(0), d["V"].max(0)
        o = np.array(ob.matrix_world.translation)
        size = max(float(np.linalg.norm(hi - lo)), 1e-6)
        outside = np.linalg.norm(np.maximum(lo - o, 0) + np.maximum(o - hi, 0))
        if outside > FAR_ORIGIN * size:
            f["far_origin"] = {"count": 1, "severity": "warning",
                               "say": f"the origin is {outside:.2f} m outside the mesh's box "
                                      "(rotating or scaling it swings it away)", "at": _examples([o])}
    rep["scale"] = [float(x) for x in s]
    return rep


def check_scene(scene, names=None, log=None):
    import bpy
    dg = bpy.context.evaluated_depsgraph_get()
    obs = [ob for ob in scene.objects if ob.type == "MESH" and (names is None or ob.name in names)]
    rep = {"blender": bpy.app.version_string, "objects": [], "seconds": 0.0}
    t = time.perf_counter()
    for ob in obs:
        t1 = time.perf_counter()
        r = check_object(ob, dg)
        r["seconds"] = round(time.perf_counter() - t1, 2)
        rep["objects"].append(r)
        if log:
            log(words_one(r))
    rep["seconds"] = round(time.perf_counter() - t, 2)
    rep["errors"] = sum(1 for r in rep["objects"] for v in r["faults"].values() if v["severity"] == "error")
    rep["warnings"] = sum(1 for r in rep["objects"] for v in r["faults"].values() if v["severity"] == "warning")
    return rep


def words_one(r):
    head = (f"{r['name']}: {r['points']:,} points, {r['faces']:,} faces, {r.get('pieces', 0)} piece(s)"
            + (f", {r['closed_pieces']} closed" if "closed_pieces" in r else ""))
    if not any(v["severity"] != "note" for v in r["faults"].values()):
        head += ": healthy"
    if not r["faults"]:
        return head
    lines = [head]
    for k, v in sorted(r["faults"].items(), key=lambda kv: (["error", "warning", "note"].index(kv[1]["severity"]), -kv[1]["count"])):
        at = f" e.g. at {v['at'][0]}" if v.get("at") else ""
        lines.append(f"  {v['severity'].upper()}: {v['count']:,} {v['say']}{at}")
    return "\n".join(lines)


def words(rep):
    lines = [words_one(r) for r in rep["objects"]]
    lines.append(f"{len(rep['objects'])} mesh(es): {rep['errors']} error kind(s), {rep['warnings']} warning kind(s), "
                 f"{rep['seconds']:.1f} s")
    return "\n".join(lines)


def main(argv=None):
    import bpy
    argv = sys.argv[1:] if argv is None else argv

    def arg(name, default=None):
        return argv[argv.index(name) + 1] if name in argv else default
    blend = arg("--blend")
    out = arg("--out", os.path.join("out", "health"))
    names = arg("--objects")
    if blend:
        bpy.ops.wm.open_mainfile(filepath=blend)
    rep = check_scene(bpy.context.scene, names.split(",") if names else None)
    rep["file"] = blend
    os.makedirs(out, exist_ok=True)
    json.dump(rep, open(os.path.join(out, "health.json"), "w"), indent=1)
    text = words(rep)
    open(os.path.join(out, "health.txt"), "w").write(text + "\n")
    print(text)
    return rep


if __name__ == "__main__":
    main()
