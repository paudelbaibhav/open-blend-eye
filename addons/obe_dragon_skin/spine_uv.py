"""Spine UV: a UV map that runs along a creature's bones, so scales sit in rows.

U is the distance along the bone chain (in metres, nose to tail on the spine, shoulder to toe on a
leg), V is the distance around it (the angle around the bone times the chain's local radius, in
metres). The seam where V wraps runs down the middle of the belly on the spine and down the back
of each limb, wing finger or whisker. Each chain (the spine, each leg, each wing, each whisker)
is its own island, placed side by side, so nothing overlaps.

Because U follows the tail and V goes around the body, a scale pattern laid out on this map points
the same way everywhere: every scale's tip toward the tail, rows wrapping around the body, scales
that shrink on the thin neck and legs. Blender's own unwraps (Smart Project, Minimum Stretch) give
clean, low-stretch islands but turn each island freely, so a pattern with a direction (overlapping
scales) would point every which way; that is why this map exists. We keep both: this one for the
pattern, Blender's for painting and baking.

It also writes per-point attributes the skin shader and the fur use:

- ``dorsal``: 1 on the middle of the back, 0 on the flanks, -1 on the middle of the belly (spine only;
  on limbs, 1 at the front of the limb);
- ``belly``: 0..1, how far into the belly band a point is (spine only);
- ``spine_dir``: the direction toward the tail (or toward the toes), in the mesh's rest space;
- ``spine_u``: the U value per point, so masks can fade along the body;
- ``lateral``: the sideways distance from the belly (or back) midline in metres, signed, for chevrons;
- ``rref``: the local skin radius of the chain in metres (the scale size follows it).

Pure numpy, so it runs inside Blender with no extra packages. Rigs are read by bone names; the chain
lists below match the OpenBlendEye dragons, and ``chains_for`` can be given other lists.
"""

import math

import numpy as np

# chains: (name, [(bone, reverse)]) in the order U grows; reverse=True walks a bone tail -> head
WINGED_SPINE = [("Head", True), ("Neck4", True), ("Neck3", True), ("Neck2", True), ("Neck1", True),
                ("Chest", True), ("Hips", False)] + [(f"Tail{i}", False) for i in range(1, 8)] + [("Spade", False)]
LONG_SPINE = [("Head", True)] + [(f"S{i:02d}", False) for i in range(28)] + [("Tuft", False)]
FRONT_LEG = ["Front_Upper", "Front_Fore", "Front_Wrist", "Front_Foot", "Front_Toes"]
HIND_LEG = ["Hind_Thigh", "Hind_Shin", "Hind_Hock", "Hind_Foot", "Hind_Toes"]
ALIAS = {"Jaw": "Head"}          # bones whose points are laid out on another bone


def chains_for(bone_names, kind):
    """The chains of a rig: a list of (chain name, [(bone, reverse, parent bone or None)])."""
    have = set(bone_names)
    out = []
    spine = WINGED_SPINE if kind == "winged" else LONG_SPINE
    out.append(("spine", [(b, r, None) for b, r in spine if b in have]))
    for side in ("L", "R"):
        for nm, lst in (("front_leg", FRONT_LEG), ("hind_leg", HIND_LEG)):
            ch = [(f"{b}.{side}", False, None) for b in lst if f"{b}.{side}" in have]
            if ch:
                out.append((f"{nm}.{side}", ch))
        wing = [b for b in bone_names if b.startswith("Wing_") and b.endswith("." + side)]
        if wing:
            # branching: fingers hang off the forearm; parents are named so U starts where the parent ends
            ch = []
            for b in wing:
                base = b[:-2]
                par = None
                if base == "Wing_Fore":
                    par = f"Wing_Arm.{side}"
                elif base.endswith("b"):
                    par = f"{base[:-1]}a.{side}"
                elif base != "Wing_Arm":
                    par = f"Wing_Fore.{side}"
                ch.append((b, False, par))
            out.append((f"wing.{side}", ch))
        wh = [f"Whisker{i}.{side}" for i in range(1, 6) if f"Whisker{i}.{side}" in have]
        if wh:
            out.append((f"whisker.{side}", [(b, False, None) for b in wh]))
    return out


def _segments(chain, heads, tails):
    """Per bone of a chain: start a, unit direction d, length L, U at its start."""
    seg = []
    u0s = {}
    run = 0.0
    for b, rev, par in chain:
        a, c = (tails[b], heads[b]) if rev else (heads[b], tails[b])
        L = float(np.linalg.norm(c - a))
        if par is not None and par in u0s:
            u0 = u0s[par][0] + u0s[par][1]
        else:
            u0 = run
        u0s[b] = (u0, L)
        run = max(run, u0 + L) if par is None else run
        seg.append((b, a, (c - a) / max(L, 1e-9), L, u0))
    return seg


def _dorsal_ref(d, chain_name):
    """The direction that counts as 'up' around a bone: the back on the spine (X cross tail-ward
    tangent, the dragons' own rule), the front on limbs, up on wings and whiskers."""
    if chain_name == "spine":
        ref = np.cross([1.0, 0.0, 0.0], d)
    elif "leg" in chain_name:
        ref = np.array([0.0, -1.0, 0.0])
    else:
        ref = np.array([0.0, 0.0, 1.0])
    ref = ref - d * (ref @ d)
    n = np.linalg.norm(ref)
    if n < 1e-6:
        ref = np.array([0.0, 0.0, 1.0]) - d * d[2]
        n = np.linalg.norm(ref)
    return ref / n


def project(X, seg, chain_name, extend_ends=True):
    """Project points X (n,3) on a chain's bones: nearest bone, U, angle, radius, the bone's tail-ward
    direction."""
    n = len(X)
    best = np.full(n, np.inf)
    U = np.zeros(n)
    TH = np.zeros(n)
    R = np.zeros(n)
    DIR = np.zeros((n, 3))
    SEG = np.zeros(n, np.int32)
    last = len(seg) - 1
    for i, (b, a, d, L, u0) in enumerate(seg):
        s = (X - a) @ d
        lo = -np.inf if (extend_ends and i == 0) else 0.0
        hi = np.inf if (extend_ends and i == last) else L
        sc = np.clip(s, lo, hi)
        foot = a + np.outer(sc, d)
        r = X - foot
        dist = np.linalg.norm(r, axis=1)
        take = dist < best
        if not take.any():
            continue
        D = _dorsal_ref(d, chain_name)
        S = np.cross(d, D)
        best[take] = dist[take]
        U[take] = u0 + sc[take]
        rr = r[take]
        TH[take] = np.arctan2(rr @ S, rr @ D)
        R[take] = dist[take]
        DIR[take] = d
        SEG[take] = i
    return U, TH, R, DIR, SEG


def _smooth(vals, e0, e1, n, iters, lam=0.5, fixed=None):
    """Jacobi smoothing over the edges (e0, e1) of n items; vals (n,) or (n,k)."""
    from scipy import sparse

    v = vals.astype(np.float64).copy()
    deg = np.bincount(e0, minlength=n) + np.bincount(e1, minlength=n)
    has = deg > 0
    w = np.ones(len(e0) * 2)
    A = sparse.csr_matrix((w, (np.r_[e0, e1], np.r_[e1, e0])), shape=(n, n))
    inv = np.zeros(n)
    inv[has] = 1.0 / deg[has]
    Dinv = sparse.diags(inv)
    P = (Dinv @ A).tocsr()
    keep = ~has if fixed is None else (~has | fixed)
    for _ in range(iters):
        avg = P @ v
        nv = v + lam * (avg - v)
        nv[keep] = v[keep]
        v = nv
    return v


def smoothstep(e0, e1, x):
    t = np.clip((x - e0) / (e1 - e0), 0.0, 1.0)
    return t * t * (3 - 2 * t)


def compute(V, loops_v, loop_start, loop_total, edges, vgroup_bone, bone_names, heads, tails, kind,
            fur_mask=None, smooth_iters=12, u_iters=200, island_gap=1.0, log=print):
    """Spine UV for one mesh in rest space.

    V (n,3) rest points; loops_v (corner -> point), loop_start/loop_total per face; edges (m,2);
    vgroup_bone: main bone name per point; heads/tails: bone name -> rest point (mesh space).
    fur_mask: bool per point for fur parts (their radius doesn't set the body radius).
    Returns dict: uv (corners,2), dorsal, belly, spine_dir, spine_u (per point), chain per face.
    """
    n = len(V)
    chains = chains_for(bone_names, kind)
    bone_chain = {}
    for ci, (cn, ch) in enumerate(chains):
        for b, _, _ in ch:
            bone_chain[b] = ci
    vb = np.array([ALIAS.get(b, b) for b in vgroup_bone])
    vchain = np.array([bone_chain.get(b, 0) for b in vb], np.int32)
    nf = len(loop_start)
    face_of_loop = np.repeat(np.arange(nf), loop_total)
    # face chain = the most common chain of its corners
    nch = len(chains)
    cnt = np.zeros((nf, nch), np.int32)
    np.add.at(cnt, (face_of_loop, vchain[loops_v]), 1)
    fchain = cnt.argmax(1)
    lchain = fchain[face_of_loop]
    # (point, chain) pairs actually used by some corner
    key = loops_v.astype(np.int64) * nch + lchain
    ukeys, loop_pair = np.unique(key, return_inverse=True)
    pv = (ukeys // nch).astype(np.int64)
    pc = (ukeys % nch).astype(np.int32)
    npair = len(ukeys)
    log(f"  spine UV: {n} points, {nf} faces, {nch} chains, {npair} point-chain pairs")
    PU = np.zeros(npair)
    PTH = np.zeros(npair)
    PR = np.zeros(npair)
    PDIR = np.zeros((npair, 3))
    PRREF = np.zeros(npair)
    offset_v = 0.0
    chain_vofs = np.zeros(nch)
    chain_uofs = np.zeros(nch)
    fur_p = fur_mask[pv] if fur_mask is not None else np.zeros(npair, bool)
    # edges between pairs of the same chain
    pair_index = {}
    for ci, (cn, ch) in enumerate(chains):
        sel = np.where(pc == ci)[0]
        if len(sel) == 0 or len(ch) == 0:
            continue
        seg = _segments(ch, heads, tails)
        U, TH, R, DIR, SEG = project(V[pv[sel]], seg, cn)
        # each bone's skin radius: the median distance of its non-fur points
        rref = np.zeros(len(seg))
        for si in range(len(seg)):
            m = (SEG == si) & ~fur_p[sel]
            rref[si] = np.median(R[m]) if m.sum() > 8 else np.nan
        good = ~np.isnan(rref)
        if not good.any():
            rref[:] = 0.1
        else:
            idx = np.arange(len(seg))
            rref = np.interp(idx, idx[good], rref[good])
        PU[sel] = U
        PTH[sel] = TH
        PR[sel] = R
        PDIR[sel] = DIR
        PRREF[sel] = rref[SEG]
        pair_index[ci] = sel
    # smoothing over pair edges: an edge (a,b) joins pairs of a and b in the same chain
    pk = {}
    lookup = np.full(n * nch, -1, np.int64)
    lookup[ukeys] = np.arange(npair)
    ea, eb = edges[:, 0].astype(np.int64), edges[:, 1].astype(np.int64)
    E0, E1 = [], []
    for ci in range(nch):
        a = lookup[ea * nch + ci]
        b = lookup[eb * nch + ci]
        ok = (a >= 0) & (b >= 0)
        E0.append(a[ok])
        E1.append(b[ok])
    E0 = np.concatenate(E0)
    E1 = np.concatenate(E1)
    PU = _smooth(PU, E0, E1, npair, u_iters)
    Z = np.stack([np.cos(PTH), np.sin(PTH)], 1)
    Z = _smooth(Z, E0, E1, npair, smooth_iters)
    PTH = np.arctan2(Z[:, 1], Z[:, 0])
    PRREF = _smooth(PRREF, E0, E1, npair, smooth_iters * 3)
    PDIR = _smooth(PDIR, E0, E1, npair, smooth_iters)
    PDIR /= np.maximum(np.linalg.norm(PDIR, axis=1, keepdims=True), 1e-9)
    # corners: unwrap the angle per face so no face spans the seam
    th = PTH[loop_pair]
    tmin = np.full(nf, np.inf)
    tmax = np.full(nf, -np.inf)
    np.minimum.at(tmin, face_of_loop, th)
    np.maximum.at(tmax, face_of_loop, th)
    wrap = (tmax - tmin) > math.pi
    lw = wrap[face_of_loop] & (th < 0)
    th = th + 2 * math.pi * lw
    rr = PRREF[loop_pair]           # smoothed per point, so shared points agree and only real cuts split
    uvv = th * rr
    uvu = PU[loop_pair]
    # islands side by side: shift each chain so its box starts after the last
    x0 = 0.0
    for ci in range(nch):
        m = lchain == ci
        if not m.any():
            continue
        umin, umax = uvu[m].min(), uvu[m].max()
        vmin = uvv[m].min()
        uvu[m] += x0 - umin
        uvv[m] -= vmin
        chain_uofs[ci] = x0 - umin
        x0 += (umax - umin) + island_gap
    uv = np.stack([uvu, uvv], 1).astype(np.float32)
    # per point (its main chain's pair)
    mk = np.arange(n, dtype=np.int64) * nch + vchain
    pidx = lookup[mk]
    miss = pidx < 0
    if miss.any():   # a point only used by faces of another chain: take any of its pairs
        any_pair = np.full(n, -1, np.int64)
        any_pair[pv] = np.arange(npair)
        pidx[miss] = any_pair[miss]
    dors = np.cos(PTH[pidx])
    is_spine = pc[pidx] == 0
    belly = np.where(is_spine, smoothstep(-0.55, -0.85, dors), 0.0)
    lateral = np.sin(PTH[pidx]) * PRREF[pidx]
    out = dict(uv=uv, dorsal=dors.astype(np.float32), lateral=lateral.astype(np.float32), belly=belly.astype(np.float32),
               spine_dir=PDIR[pidx].astype(np.float32), spine_u=PU[pidx].astype(np.float32),
               radius=PR[pidx].astype(np.float32), rref=PRREF[pidx].astype(np.float32),
               face_chain=fchain.astype(np.int32), chains=[c[0] for c in chains])
    log(f"  spine UV islands: " + ", ".join(f"{c[0]}" for c in chains))
    return out


def apply_to_object(ob, arm, name="ScaleUV", fur_parts=(), log=print):
    """Compute the spine UV for a rigged mesh object (rest pose) and store it with its attributes."""
    me = ob.data
    n = len(me.vertices)
    V = np.empty(n * 3)
    me.vertices.foreach_get("co", V)
    V = V.reshape(-1, 3)
    nl = len(me.loops)
    lv = np.empty(nl, np.int64)
    me.loops.foreach_get("vertex_index", lv)
    nf = len(me.polygons)
    ls = np.empty(nf, np.int64)
    lt = np.empty(nf, np.int64)
    me.polygons.foreach_get("loop_start", ls)
    me.polygons.foreach_get("loop_total", lt)
    ed = np.empty(len(me.edges) * 2, np.int64)
    me.edges.foreach_get("vertices", ed)
    ed = ed.reshape(-1, 2)
    names = list(arm["bone_names"])
    mb = np.empty(n, np.int32)
    me.attributes["main_bone"].data.foreach_get("value", mb)
    vbone = [names[i] for i in mb]
    heads = {b.name: np.array(b.head_local) for b in arm.data.bones}
    tails = {b.name: np.array(b.tail_local) for b in arm.data.bones}
    # mesh and armature share a space when the mesh is parented with an identity inverse
    M = np.array(ob.matrix_parent_inverse)
    if not np.allclose(M, np.eye(4), atol=1e-6):
        Vh = np.c_[V, np.ones(n)] @ M.T
        V = Vh[:, :3]
    fur = None
    if fur_parts and "part" in me.attributes:
        pn = list(arm["part_names"])
        pa = np.empty(n, np.int32)
        me.attributes["part"].data.foreach_get("value", pa)
        fur = np.isin(pa, [pn.index(p) for p in fur_parts if p in pn])
    r = compute(V, lv, ls, lt, ed, vbone, names, heads, tails, arm.get("kind", "long"), fur_mask=fur, log=log)
    uvl = me.uv_layers.get(name) or me.uv_layers.new(name=name)
    uvl.data.foreach_set("uv", r["uv"].ravel())
    for k in ("dorsal", "belly", "spine_u", "lateral", "rref"):
        a = me.attributes.get(k) or me.attributes.new(k, "FLOAT", "POINT")
        a.data.foreach_set("value", r[k])
    a = me.attributes.get("spine_dir") or me.attributes.new("spine_dir", "FLOAT_VECTOR", "POINT")
    a.data.foreach_set("vector", r["spine_dir"].ravel())
    return r
