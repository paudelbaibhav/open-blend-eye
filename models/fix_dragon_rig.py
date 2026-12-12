"""Fixes for the rigged dragons (step 22): a mouth that opens, and wings that fan open and fold.

    python models/fix_dragon_rig.py --example dragon_fire  --blend fire_rig.blend  --out fire_rig.blend
    python models/fix_dragon_rig.py --example dragon_storm --blend storm_rig.blend --out storm_rig.blend

Run it on rig_dragon.py's output. Both problems came from the one-piece skin (step 19's voxel
remesh), not from the bones (lessons 45-53):

The mouth. The remesh fused the skull and the lower jaw into one closed skin, so there was no
mouth: opening the jaw pulled the skin between them up to 7.6x. Here the skin is cut along the lip
line, the groove where the template's skull and jaw tubes meet, computed from dragon.head's own
formulas, from the mouth's corners (near the jaw's hinge) round the snout. The skin above the cut
follows Head, below it Jaw, and the slit opens in from its corners over a few centimetres; behind the
corners the two blend, so the cheeks bend instead of tearing. What the neck holds in the head's skin
is kept, and a beard hangs from the jaw without leaving the throat. A mouth lining joins the two
lips inside the head: each ring runs from the upper lip in toward the middle of the head, half way
back to the corners, and out to the lower lip, Head blending to Jaw along it, so when the jaw drops
the lining unfolds into an open mouth instead of stretching. The remesh leaves the cut as a
staircase of voxels, so the lip points are eased along the lip and put on the lip line.

The wings (fire dragon). The remesh had fused the 3 cm membrane into a slab two voxels thick, welded
to the finger bones and the flank, and bone heat weighted its two faces differently, so a spread
wing stretched it up to 6x and its two faces passed through each other (about 7,000 triangle pairs).
Here the fingers and membranes are cut out of the skin (the slits left on the arm and the flank are
zipped shut, and the finger bones' pull is taken off the body: bone heat had tied the hips to the last
finger) and built again from the template's own panels as clean pieces: each finger a tube that
follows its two bones, each membrane a single sheet with its thickness added on both faces. A sheet
point a share v of the way from one edge to the other takes (1 - v) of that edge's bones and v of
the other's, the same for both faces, so the faces move together and the membrane fans like a
hand's web. Along the flank it takes the weights of the body skin next to it, so the joint follows
the body.
"""

import json
import os
import sys
import time

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
sys.path.insert(0, HERE)

import rig_dragon as rd  # noqa: E402

T0 = time.perf_counter()
MOUTH_CORNER = 0.09     # the mouth's corners, as a share of the head's length from its back (just in front
                        # of the jaw's hinge, so the corners barely open: a crocodile's gape, not a lip's)
CORNER_RAMP = 0.06      # in front of the corners, the slit opens in over this share of the head's length
CHEEK = 0.16            # behind the corners, Head blends to Jaw over this share of the head's length
LINING_RINGS = 9        # points inside each ring of the mouth lining (odd, so one sits at the deepest point and
                        # no edge crosses the fold, where a shut mouth folds the lining flat)
WSTEPS = 10000          # weights are written in steps of 1/WSTEPS
MEMBRANE_T = 0.024      # metres: the rebuilt membrane's thickness
JOINT = 0.06            # metres: membrane and finger skin this close to the line it is fixed along is a joint


def arg(name, default):
    return sys.argv[sys.argv.index(name) + 1] if name in sys.argv else default


def smooth(x):
    x = np.clip(x, 0.0, 1.0)
    return x * x * (3 - 2 * x)


# ----------------------------------------------------------------------------- the skin as arrays

def read_skin(skin, names):
    me = skin.data
    n = len(me.vertices)
    V = np.empty(n * 3)
    me.vertices.foreach_get("co", V)
    ls = np.empty(len(me.polygons), int)
    lt = np.empty(len(me.polygons), int)
    me.polygons.foreach_get("loop_start", ls)
    me.polygons.foreach_get("loop_total", lt)
    lv = np.empty(len(me.loops), int)
    me.loops.foreach_get("vertex_index", lv)
    faces = [lv[s:s + t] for s, t in zip(ls, lt)]
    col = {g.index: names.index(g.name) for g in skin.vertex_groups if g.name in names}
    W = np.zeros((n, len(names)), np.float32)
    for v in me.vertices:
        for g in v.groups:
            if g.group in col:
                W[v.index, col[g.group]] = g.weight
    W /= np.maximum(W.sum(1, keepdims=True), 1e-9)
    part = np.empty(n, np.int32)
    me.attributes["part"].data.foreach_get("value", part)
    return V.reshape(-1, 3), faces, W, part


def write_skin(skin, arm, V, faces, W, part, names):
    import bpy
    me = bpy.data.meshes.new(skin.data.name)
    me.vertices.add(len(V))
    me.vertices.foreach_set("co", np.asarray(V, np.float32).ravel())
    sizes = np.array([len(f) for f in faces])
    me.loops.add(int(sizes.sum()))
    me.loops.foreach_set("vertex_index", np.concatenate(faces).astype(np.int32))
    me.polygons.add(len(faces))
    me.polygons.foreach_set("loop_start", np.r_[0, np.cumsum(sizes)[:-1]].astype(np.int32))
    me.update(calc_edges=True)
    me.validate()
    me.polygons.foreach_set("use_smooth", np.ones(len(faces), bool))
    old = skin.data
    skin.data = me
    bpy.data.meshes.remove(old)
    me.name = skin.name
    skin.vertex_groups.clear()
    deform = {b.name for b in arm.data.bones if b.use_deform}
    W = W / np.maximum(W.sum(1, keepdims=True), 1e-9)
    for j, nm in enumerate(names):
        if nm not in deform:
            continue
        vg = skin.vertex_groups.new(name=nm)
        nz = np.where(W[:, j] > 1e-4)[0]
        if not len(nz):
            continue
        # weights in steps of 1/10000: in 1/250 steps the long dragon's coil moved points blended
        # between far-apart bones by millimetres and its worst stretch rose from 3.4x to 4.1x
        q = np.clip(np.round(W[nz, j] * WSTEPS), 1, WSTEPS).astype(int)
        o = np.argsort(q, kind="stable")
        qs, ids = q[o], nz[o]
        cut = np.flatnonzero(np.diff(qs)) + 1
        for grp, u in zip(np.split(ids, cut), qs[np.r_[0, cut]]):
            vg.add(grp.tolist(), float(u) / WSTEPS, "REPLACE")
    me.attributes.new("main_bone", "INT", "POINT").data.foreach_set("value", W.argmax(1).astype(np.int32))
    me.attributes.new("part", "INT", "POINT").data.foreach_set("value", np.asarray(part, np.int32))


def face_edges(f):
    return [(min(f[k], f[(k + 1) % len(f)]), max(f[k], f[(k + 1) % len(f)])) for k in range(len(f))]


# ----------------------------------------------------------------------------- the mouth

def lip_line(T, P):
    """The lip line in the head's frame: for t (share of the head's length from its back), the height
    (along the head's up) of the groove where the skull's and the jaw's tubes meet on the side."""
    ts = np.linspace(0, 1, 16)
    kt = [0.0, 0.10, 0.30, 0.55, 0.82, 1.0]
    W_, H, sw, sh = P["head_w"], P["head_h"], P["snout_w"], P["snout_h"]
    w = np.interp(ts, kt, [0.70 * W_, W_, 0.92 * W_, 0.5 * (W_ + sw), sw, 0.55 * sw])
    h = np.interp(ts, kt, [0.75 * H, H, 0.95 * H, 0.5 * (H + sh), sh, 0.55 * sh])
    lift = np.interp(ts, kt, [0.0, 0.02, P["brow"], 0.0, 0.0, -0.01])
    tj = np.linspace(0.08, 0.92, 10)
    jw = np.interp(tj, kt, [0.65 * W_, 0.9 * W_, 0.8 * W_, 0.5 * (W_ + sw) * 0.85, sw * 0.85, sw * 0.6])
    jh = np.full(len(tj), P["jaw_h"]) * np.interp(tj, [0, 0.5, 1], [1.4, 1.0, 0.7])
    jc = -(np.interp(tj, ts, h) * 0.75 + P["jaw_drop"])
    zc = []
    for k, t in enumerate(tj):
        ws, hs, ls = np.interp(t, ts, w), np.interp(t, ts, h), np.interp(t, ts, lift)
        z = np.linspace(jc[k], ls, 400)
        xs = ws * np.sqrt(np.clip(1 - ((z - ls) / hs) ** 2, 0, None))
        xj = jw[k] * np.sqrt(np.clip(1 - ((z - jc[k]) / jh[k]) ** 2, 0, None))
        ok = (np.abs((z - ls) / hs) < 1) & (np.abs((z - jc[k]) / jh[k]) < 1)
        diff = np.where(ok, np.abs(xs - xj), 1e9)
        zc.append(z[int(np.argmin(diff))])
    return tj, np.array(zc)


def cut_mouth(T, P, V, faces, W, part, names, pnames, log=print):
    B, d, up = T.head_axes(P)
    L = P["head_len"]
    tj, zc = lip_line(T, P)
    head_parts = {pnames.index(p) for p in pnames if p in ("Head", "Beard")}
    whisk = {pnames.index(p) for p in pnames if p.startswith("Whisker")}
    hi, ji = names.index("Head"), names.index("Jaw")
    t_of = lambda X: ((X - B) @ d) / L          # noqa: E731
    z_of = lambda X: (X - B) @ up                # noqa: E731
    zline = lambda t: np.interp(t, tj, zc)      # noqa: E731
    # the head: skin labelled Head (or Beard), or held mostly by Head and Jaw (where the neck's skin runs
    # into the head's side, the part labels say Body, which broke the cut in two)
    inhead = np.isin(part, list(head_parts)) | (W[:, hi] + W[:, ji] > 0.5)
    inwh = np.isin(part, list(whisk))
    # each face in front of the corners: above the lip line (upper), below (lower); the rest: other
    cls = np.zeros(len(faces), np.int8)          # 0 other, 1 upper, 2 lower
    for k, f in enumerate(faces):
        if not inhead[f].all() and not (inhead[f] | inwh[f]).all():
            continue
        c = V[f].mean(0)
        t = t_of(c)
        if t <= MOUTH_CORNER:
            continue
        if inwh[f].any():
            cls[k] = 1
            continue
        cls[k] = 2 if z_of(c) < zline(t) else 1
    used = {1: set(), 2: set(), 0: set()}
    for k, f in enumerate(faces):
        used[int(cls[k])].update(int(i) for i in f)
    split = sorted((used[1] & used[2]) - used[0])
    faces_owner_flags = []
    for c_ in (1, 2, 0):
        fl = np.zeros(len(V), bool)
        fl[list(used[c_])] = True
        faces_owner_flags.append(fl)
    lower_of = {v: len(V) + k for k, v in enumerate(split)}
    log(f"  mouth: lip line from the corners round the snout, {len(split)} skin points cut in two")
    # the lip edges (between an upper and a lower face), before the cut
    e_up, e_lo = set(), set()
    for k, f in enumerate(faces):
        if cls[k] == 1:
            e_up.update(face_edges(f))
        elif cls[k] == 2:
            e_lo.update(face_edges(f))
    lip = sorted(e_up & e_lo)
    faces = [np.array([lower_of.get(int(i), int(i)) for i in f]) if cls[k] == 2 else f for k, f in enumerate(faces)]
    # the remesh's voxels leave the cut as a staircase: put the lip points on the lip line itself
    Xs = V[split]
    ts_ = t_of(Xs)
    V[split] = Xs + np.outer(zline(ts_) - z_of(Xs), up)
    # and it steps in and out across the head too: ease the lip points along the lip, then back onto
    # the line (they move a few millimetres; without it the lining pleats into ribs from each step)
    pos = {v: k for k, v in enumerate(split)}
    nbr = [[] for _ in split]
    for a_, b_ in lip:
        if a_ in pos and b_ in pos:
            nbr[pos[a_]].append(pos[b_])
            nbr[pos[b_]].append(pos[a_])
    Xs = V[split].copy()
    for _ in range(6):
        Xs = np.array([(Xs[k] + Xs[n].sum(0)) / (1 + len(n)) if n else Xs[k] for k, n in enumerate(nbr)])
    V[split] = Xs + np.outer(zline(t_of(Xs)) - z_of(Xs), up)
    V = np.vstack([V, V[split]])
    W = np.vstack([W, W[split]])
    part = np.r_[part, part[split]]
    nV0 = len(V)
    # weights round the head: in front of the corners Head above the cut, Jaw below; behind, a blend
    sel = np.where(np.r_[inhead, inhead[split]])[0]
    X = V[sel]
    t, z = t_of(X), z_of(X)
    below = z < zline(t)
    s_hj = W[sel, hi] + W[sel, ji]
    front = t > MOUTH_CORNER
    a = smooth((t - (MOUTH_CORNER - CHEEK)) / CHEEK)
    b = smooth((zline(t) - z) / 0.10 + 0.5)
    e = W[sel, ji] / np.maximum(s_hj, 1e-9)
    blend = a * b + (1 - a) * e
    # in front of the corners, each point goes with the faces that use it: the lower lip's copies and
    # points only on lower faces with the jaw, the upper lip and points only on upper faces with the
    # head; a point that also sits on the cheek's faces (at the corner) keeps the blend, or the edge from
    # it to its neighbour across the slit's end tears (7x at the corner in a roar)
    lower_ids = np.array(sorted(lower_of.values()), int)
    sv = np.where(sel < len(faces_owner_flags[0]), sel, 0)
    on_up, on_lo, on_other = (f[sv] & (sel < len(faces_owner_flags[0])) for f in faces_owner_flags)
    hard = np.where(np.isin(sel, lower_ids), 1.0,
           np.where(np.isin(sel, split), 0.0,
           np.where(on_other, blend,
           np.where(on_lo & ~on_up, 1.0,
           np.where(on_up & ~on_lo, 0.0, below.astype(float))))))
    # and the slit opens in from its ends over CORNER_RAMP of the head's length, not all at once
    g = smooth((t - MOUTH_CORNER) / CORNER_RAMP)
    share = np.where(front, g * hard + (1 - g) * blend, blend)
    tot = s_hj                    # what other bones (the neck) hold here is left as it was
    Wn = W[sel].copy()
    Wn[:, hi] = tot * (1 - share)
    Wn[:, ji] = tot * share
    W[sel] = Wn
    if "Beard" in pnames:
        bd = np.where(part == pnames.index("Beard"))[0]
        bd = bd[t_of(V[bd]) > MOUTH_CORNER]
        # the beard hangs from the jaw: what the head held there goes to the jaw, and what the neck
        # holds where the beard meets the throat stays (all of it on the jaw tore the throat 150x)
        W[bd, ji] += W[bd, hi]
        W[bd, hi] = 0.0
    # the mouth lining: a ring from each upper-lip point in toward the head's middle and out to its
    # lower-lip twin
    K = LINING_RINGS
    ring = {}
    newV, newW = [], []
    # each ring's deepest point: in toward the middle of the head and back toward the throat, so the
    # lining is long enough to open without stretching; smoothed along the lip, since the lip points
    # still step in and out a little (the remesh's voxels), and rings aimed from each step pleat the
    # lining into ribs
    Q = {}
    for v in split:
        Xv = V[v]
        # half way back to the corners: the further a lip point is from the hinge, the wider it opens
        # and the deeper its ring (a fixed depth clamped at the corners sent every ring near the corners
        # to one point, a fan of slivers that shaded as streaks)
        tq = MOUTH_CORNER + 0.5 * (t_of(Xv) - MOUTH_CORNER)
        q = B + d * (tq * L) + up * zline(tq)
        q[0] = 0.15 * Xv[0]
        Q[v] = q
    nb = {v: [] for v in split}
    for a_, b_ in lip:
        if a_ in nb and b_ in nb:
            nb[a_].append(b_)
            nb[b_].append(a_)
    for _ in range(12):
        Q = {v: (Q[v] + sum(Q[u] for u in nb[v])) / (1 + len(nb[v])) for v in split}
    for v in split:
        Xv = V[v]
        q = Q[v]
        c = Xv + 2.0 * (q - Xv)             # the ring reaches half way to c, so its deepest point is q
        sep = 0.10 * np.linalg.norm(q - Xv)
        idx = [v]
        # in toward the throat under the palate, and back out over the tongue; the points are spaced
        # evenly along the way (spaced evenly in s they bunch at the deepest point, where the lining
        # folds while the mouth is shut, and those millimetre edges read as 20x tears as it opens)
        sd = np.linspace(0.0, 1.0, 201)[:, None]
        path = Xv + 2 * sd * (1 - sd) * (c - Xv) + up * (0.5 - sd) * sep * 4 * sd * (1 - sd)
        arc = np.r_[0.0, np.cumsum(np.linalg.norm(np.diff(path, axis=0), axis=1))]
        for k in range(1, K + 1):
            s = float(np.interp(arc[-1] * k / (K + 1), arc, sd[:, 0]))
            p = Xv + 2 * s * (1 - s) * (c - Xv) + up * (0.5 - s) * sep * 4 * s * (1 - s)
            w = (1 - smooth(s)) * W[v] + smooth(s) * W[lower_of[v]]   # the lips' own weights, neck share included
            idx.append(nV0 + len(newV))
            newV.append(p)
            newW.append(w)
        idx.append(lower_of[v])
        ring[v] = idx
    # the lining's faces wind the same way as the upper lip's skin across their shared edge, or smooth
    # shading shows a dark stripe wherever the winding flips
    up_dir = set()
    for k, f in enumerate(faces):
        if cls[k] == 1:
            up_dir.update((int(f[i]), int(f[(i + 1) % len(f)])) for i in range(len(f)))
    lining = []
    for a_, b_ in lip:
        if (a_, b_) in up_dir:
            a_, b_ = b_, a_                  # the lining runs a_ -> b_ against the skin's b_ -> a_
        ra, rb = ring.get(a_), ring.get(b_)
        if ra and rb:
            for k in range(K + 1):
                lining.append(np.array([ra[k + 1], rb[k + 1], rb[k], ra[k]][::-1]))
        elif ra:                          # a mouth corner: close the ring onto the corner point
            for k in range(K + 1):
                lining.append(np.array([ra[k], b_, ra[k + 1]]))
        elif rb:
            for k in range(K + 1):
                lining.append(np.array([a_, rb[k], rb[k + 1]]))
    V = np.vstack([V, np.array(newV)])
    W = np.vstack([W, np.array(newW)])
    part = np.r_[part, np.full(len(newV), pnames.index("Head"), np.int32)]
    faces = faces + lining
    log(f"  mouth lining: {len(newV)} points, {len(lining)} faces")
    joint = np.zeros(len(V), bool)
    joint[nV0:] = True              # the lining sits inside the head: crossings with the skull's inside are its joint
    return V, faces, W, part, joint


# ----------------------------------------------------------------------------- the wings

def boundary_loops(faces):
    from collections import defaultdict
    cnt = defaultdict(int)
    for f in faces:
        for e in face_edges(f):
            cnt[e] += 1
    bnd = [e for e, c in cnt.items() if c == 1]
    adj = defaultdict(list)
    for a, b in bnd:
        adj[a].append(b)
        adj[b].append(a)
    seen_e, loops = set(), []
    for a, b in bnd:
        if (a, b) in seen_e:
            continue
        loop = [a]
        prev, cur = a, b
        seen_e.add((a, b))
        while cur != a and len(loop) < 200000:
            loop.append(cur)
            nxt = None
            for c in adj[cur]:
                e = (min(cur, c), max(cur, c))
                if e not in seen_e and c != prev:
                    nxt = c
                    break
            if nxt is None:
                break
            seen_e.add((min(cur, nxt), max(cur, nxt)))
            prev, cur = cur, nxt
        if len(loop) >= 3:
            loops.append(loop)
    return loops


def weld(V, F, W, tol=1e-6):
    """Merge points at the same place (the panels share their finger edges and meet at the knuckle)."""
    key = np.round(V / tol).astype(np.int64)
    _, first, inv = np.unique(key, axis=0, return_index=True, return_inverse=True)
    inv = inv.ravel()
    n = len(first)
    Vn = np.zeros((n, 3))
    Wn = np.zeros((n, W.shape[1]))
    cnt = np.zeros(n)
    np.add.at(Vn, inv, V)
    np.add.at(Wn, inv, W)
    np.add.at(cnt, inv, 1)
    Vn /= cnt[:, None]
    Wn /= cnt[:, None]
    Fn = []
    for f in F:
        g = []
        for i in inv[np.asarray(f)]:
            if i not in g:
                g.append(int(i))
        if len(g) >= 3:
            Fn.append(g)
    return Vn, Fn, Wn


def smooth_rows(Wr, passes=3):
    for _ in range(passes):
        Wr = np.vstack([Wr[:1], 0.25 * Wr[:-2] + 0.5 * Wr[1:-1] + 0.25 * Wr[2:], Wr[-1:]])
    return Wr


def wing_pieces(T, P, sgn, names, body_tree, body_W, n=29, m=17):
    """The fingers and the membrane of one wing, with their weights."""
    side = ".L" if sgn > 0 else ".R"
    mir = np.array([sgn, 1, 1.0])
    S, E, K = (np.array(P[k], float) * mir for k in ("w_sh", "w_el", "w_kn"))
    tips = [np.array(P[f"w_t{i}"], float) * mir for i in range(1, 5)]
    root = np.array(P["w_root"], float) * mir
    nb = len(names)

    def onehot(b):
        w = np.zeros(nb)
        w[names.index(b + side)] = 1.0
        return w

    fingers = [[K, K + (Tp - K) * 0.5, Tp] for Tp in tips]

    def finger_w(i, u):
        s = smooth((u - 0.42) / 0.16)
        return (1 - s)[:, None] * onehot(f"Wing_F{i}a") + s[:, None] * onehot(f"Wing_F{i}b")

    # finger tubes
    Vs, Fs, Ws = [], [], []
    off = 0
    for i, fp in enumerate(fingers, 1):
        Vt, Ft = rd.dragon._bone_chain(fp, P["w_finger"], P["w_finger"] * 0.35, True)
        Vt = np.asarray(Vt, float)
        if sgn < 0:
            Ft = [tuple(reversed(f)) for f in Ft]
        ax = fp[2] - K
        u = np.clip(((Vt - K) @ ax) / (ax @ ax), 0, 1)
        Vs.append(Vt)
        Fs += [np.asarray(f) + off for f in Ft]
        Ws.append(np.c_[finger_w(i, u), u * np.linalg.norm(ax) < JOINT])
        off += len(Vt)
    fing = (np.vstack(Vs), Fs, np.vstack(Ws))
    # the membrane sheet: the template's panels, with (u, v) kept for the weights
    body_edge = [K, E, S, root]
    us = np.linspace(0, 1, n)
    edges_pts, edges_w = [], []
    for i, fp in enumerate(fingers, 1):
        edges_pts.append(rd.dragon._sample(fp, n))
        edges_w.append(finger_w(i, us))
    be = rd.dragon._sample(body_edge, n)
    seg = np.r_[0, np.cumsum(np.linalg.norm(np.diff(np.array(body_edge), axis=0), axis=1))]
    arc_u = us * seg[-1]
    wb = np.zeros((n, nb))
    for k in range(n):
        if arc_u[k] <= seg[1]:
            wb[k] = onehot("Wing_Fore")
        elif arc_u[k] <= seg[2]:
            wb[k] = onehot("Wing_Arm")
        else:
            _, j = body_tree.query(be[k], k=6)
            wb[k] = body_W[j].mean(0)
    edges_pts.append(be)
    edges_w.append(smooth_rows(wb))
    Vm, Fm, Wm = [], [], []
    for p in range(4):
        A, Bc, WA, WB = edges_pts[p], edges_pts[p + 1], edges_w[p], edges_w[p + 1]
        sag = P["w_sag"] * (0.8 if p == 3 else 1.0)
        gap = np.linalg.norm(A[-1] - Bc[-1])
        base = len(Vm)
        for i in range(n):
            u = i / (n - 1)
            for j in range(m):
                v = j / (m - 1)
                q = A[i] * (1 - v) + Bc[i] * v
                q = q + rd.dragon.unit(K - q) * sag * gap * np.sin(np.pi * v) * u ** 3
                Vm.append(q)
                g = np.linalg.norm(A[i] - Bc[i])
                jt = min(v, 1 - v) * g < JOINT or u * np.linalg.norm(A[-1] - K) < JOINT
                Wm.append(np.r_[WA[i] * (1 - v) + WB[i] * v, float(jt)])
        for i in range(n - 1):
            for j in range(m - 1):
                f = [base + i * m + j, base + i * m + j + 1, base + (i + 1) * m + j + 1, base + (i + 1) * m + j]
                Fm.append(f[::-1] if sgn < 0 else f)
    Vm, Fm, Wm = weld(np.array(Vm), Fm, np.array(Wm))
    # thickness: the sheet's two faces, each MEMBRANE_T / 2 off the middle, and a rim round its edge
    N = np.zeros_like(Vm)
    for f in Fm:
        c = np.cross(Vm[f[1]] - Vm[f[0]], Vm[f[2]] - Vm[f[0]])
        for i in f:
            N[i] += c
    N /= np.maximum(np.linalg.norm(N, axis=1, keepdims=True), 1e-12)
    nv = len(Vm)
    V2 = np.vstack([Vm + N * MEMBRANE_T / 2, Vm - N * MEMBRANE_T / 2])
    W2 = np.vstack([Wm, Wm])
    F2 = [list(f) for f in Fm] + [[i + nv for i in reversed(f)] for f in Fm]
    from collections import Counter
    cnt = Counter(e for f in Fm for e in face_edges(f))
    for f in Fm:
        for k in range(len(f)):
            a, b = f[k], f[(k + 1) % len(f)]
            if cnt[(min(a, b), max(a, b))] == 1:
                F2.append([b, a, a + nv, b + nv])
    mem = (V2, [np.asarray(f) for f in F2], W2)
    return fing, mem     # the weights' last column marks the joints (1: sits into the finger, arm or body)


def rebuild_wings(T, P, V, faces, W, part, names, pnames, log=print, joint=None):
    from scipy.spatial import cKDTree
    fingers = [j for j, nm in enumerate(names) if nm.startswith("Wing_F")]
    memb = [pnames.index(p) for p in pnames if p.startswith("Membrane")]
    wingp = [pnames.index(p) for p in pnames if p.startswith("Wing_")]
    main = W.argmax(1)
    drop = np.isin(part, memb) | (np.isin(part, wingp) & np.isin(main, fingers))
    keep = np.where(~drop)[0]
    joint = joint[keep] if joint is not None else np.zeros(len(keep), bool)
    remap = -np.ones(len(V), int)
    remap[keep] = np.arange(len(keep))
    faces = [remap[f] for f in faces if not drop[f].any()]
    V, W, part = V[keep], W[keep], part[keep]
    log(f"  wings: cut {int(drop.sum())} skin points of fingers and membrane out of the skin")
    # the skin left behind keeps no pull from the fingers, and the body only a little from the arm
    # bones near the shoulder (bone heat had tied the flank and hips to the last finger, so a spread
    # wing dragged the hips along)
    wb = [j for j, nm in enumerate(names) if nm.startswith("Wing_")]
    fb = [j for j, nm in enumerate(names) if nm.startswith(("Wing_F", "Wing_Thumb"))]
    thumb = np.isin(W.argmax(1), [j for j, nm in enumerate(names) if nm.startswith("Wing_Thumb")])
    isw = np.isin(part, wingp)
    S = [np.array(P["w_sh"], float) * np.array([sg, 1, 1.0]) for sg in (1, -1)]
    dS = np.minimum(np.linalg.norm(V - S[0], axis=1), np.linalg.norm(V - S[1], axis=1))
    fade = smooth(1 - dS / 0.35)
    body_rows = np.where(~isw)[0]
    W[np.ix_(body_rows, wb)] *= fade[body_rows, None]
    arm_rows = np.where(isw & ~thumb)[0]
    W[np.ix_(np.r_[body_rows, arm_rows], fb)] = 0.0
    tot = W.sum(1)
    empty = tot < 1e-6
    if empty.any():
        ok = np.where(~empty)[0]
        _, j = cKDTree(V[ok]).query(V[empty])
        W[empty] = W[ok[j]]
    W /= np.maximum(W.sum(1, keepdims=True), 1e-9)
    log(f"  wings: finger weights taken off the rest of the skin ({int(empty.sum())} points refilled from a neighbour)")
    # close the holes by zipping their two sides together (each step adds the triangle with the shortest
    # new edge), so a long slit along the arm and the flank closes across, not into a web
    loops = boundary_loops(faces)
    add_F = []
    for lp in loops:
        lp = list(lp)
        while len(lp) > 3:
            P_ = V[lp]
            diag = np.linalg.norm(np.roll(P_, 1, 0) - np.roll(P_, -1, 0), axis=1)
            i = int(np.argmin(diag))
            add_F.append(np.array([lp[i - 1], lp[i], lp[(i + 1) % len(lp)]]))
            lp.pop(i)
        add_F.append(np.array(lp))
    faces = faces + add_F
    log(f"  wings: closed {len(loops)} holes left on the arms and the flanks "
        f"(sizes {sorted(len(lp) for lp in loops)[-6:]})")
    body = np.where(part == pnames.index("Body"))[0]
    tree = cKDTree(V[body])
    for sgn in (1, -1):
        s = "L" if sgn > 0 else "R"
        (Vf, Ff, Wf), (Vm, Fm, Wm) = wing_pieces(T, P, sgn, names, tree, W[body])
        for (Vx, Fx, Wx), pn in (((Vf, Ff, Wf), f"Wing_{s}"), ((Vm, Fm, Wm), f"Membrane_{s}")):
            o = len(V)
            V = np.vstack([V, Vx])
            W = np.vstack([W, Wx[:, :-1]])
            joint = np.r_[joint, Wx[:, -1] > 0]
            part = np.r_[part, np.full(len(Vx), pnames.index(pn), np.int32)]
            faces = faces + [np.asarray(f) + o for f in Fx]
        log(f"  wing {s}: fingers {len(Vf)} points, membrane {len(Vm)} points ({len(Fm)} faces)")
    return V, faces, W, part, joint


# ----------------------------------------------------------------------------- run

def fix(example, blend_in, blend_out, log=print):
    import bpy
    T, P, _ = rd.load(example)
    bpy.ops.wm.open_mainfile(filepath=blend_in)
    arm = [o for o in bpy.data.objects if o.type == "ARMATURE"][0]
    skin = [o for o in bpy.data.objects if o.type == "MESH" and o.name.endswith("_Dragon")][0]
    names, pnames = list(arm["bone_names"]), list(arm["part_names"])
    for pb in arm.pose.bones:
        pb.matrix_basis.identity()
    bpy.context.view_layer.update()
    t = time.perf_counter()
    V, faces, W, part = read_skin(skin, names)
    log(f"{skin.name}: {len(V)} points, {len(faces)} faces read ({time.perf_counter() - t:.0f} s)")
    V, faces, W, part, joint = cut_mouth(T, P, V, faces, W, part, names, pnames, log)
    if arm["kind"] == "winged":
        V, faces, W, part, joint = rebuild_wings(T, P, V, faces, W, part, names, pnames, log, joint)
    write_skin(skin, arm, V, faces, W, part, names)
    # where a piece sits into another on purpose; the skin check counts crossings there apart
    skin.data.attributes.new("joint", "BOOLEAN", "POINT").data.foreach_set("value", joint)
    bpy.context.view_layer.update()
    V1, _ = rd.mesh_arrays(skin, evaluated=True)
    err = np.linalg.norm(V1 - np.asarray(V, np.float32), axis=1)
    log(f"  rest pose vs the new skin: largest move {err.max() * 1000:.1f} mm; {len(V)} points, {len(faces)} faces")
    arm["fixed"] = "mouth" + (", wings" if arm["kind"] == "winged" else "")
    bpy.ops.wm.save_as_mainfile(filepath=blend_out, compress=True)
    log(f"saved {blend_out} ({time.perf_counter() - T0:.0f} s)")
    return dict(points=len(V), faces=len(faces), rest_err_mm=float(err.max() * 1000))


if __name__ == "__main__":
    print(json.dumps(fix(arg("--example", "dragon_fire"), arg("--blend", None), arg("--out", None))))
