"""The creature runner: a whole creature from its turnaround sheet and a plan file (build log step 44).

The fire dragon was built by one script, models/clay_dragon.py, with its trace typed in by hand and its
head, wings and spikes written for it alone. This runner is the same studio steps as a pipeline any
creature can go through, driven by a plan (plans/storm.json is the first):

  1 measure    the sheet tracer reads the body's thickness and the fur's height along a centre line
               drawn as a few points on the side view (openblendeye/sheet_trace.py)
  2 block      the body as overlapping clay stations along that line, neck, torso and tail labelled
  3 kits       legs (anatomy kits), a head (head_kit), placed from joints and three head points
  4 trim       the clay shaved to the sheet's side and front outlines (the reference behind the model)
  5 sculpt     creases between muscle masses, muscle bellies, the Fill brush on the limbs
  6 skin       belly plates (shape and paint), big overlapping scales following the body and limbs
  7 parts      claws, eyes, teeth, ears, whiskers, antlers or horns
  8 fur        the mane along the back (heights from step 1), ruff, cheek tufts, beard, chest and tail tuft
  9 paint      the palette from the sheet, painted marks (lightning streaks)
 10 save       a .blend and a mesh dump for the eyes

Kits a creature does not have are simply absent from its plan (the storm dragon has no wings and no
spikes; the fire dragon's wing kit and crest spikes stay in clay_dragon.py until it is moved over).

    python -m openblendeye.creature plans/storm.json --out storm.blend [--overlay trace.png] [--set key=val]
"""

import json
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)


def load(path):
    plan = json.load(open(path))
    for k in ("layout", "other_layout"):
        if k in plan and not os.path.isabs(plan[k]):
            plan[k] = os.path.join(ROOT, plan[k])
    return plan


def srgb(h):
    h = h.lstrip("#")
    c = [int(h[i:i + 2], 16) / 255 for i in (0, 2, 4)]
    return tuple(((x + 0.055) / 1.055) ** 2.4 if x > 0.04045 else x / 12.92 for x in c)


def _u(v):
    v = np.asarray(v, float)
    return v / max(np.linalg.norm(v), 1e-12)


class Ruler:
    """Side-view pixels to metres: the creature faces -Y, stands on z = 0, its left is +X."""

    def __init__(self, r):
        self.sb, self.x0, self.y0 = r["sb"], r["x0"], r["y0"]

    def __call__(self, x, y, lat=0.0):
        return np.array((lat * self.sb, (x - self.x0) * self.sb, (self.y0 - y) * self.sb))

    def d(self, dx, dy, dlat=0.0):
        return np.array((dlat * self.sb, dx * self.sb, -dy * self.sb))


# ---------------------------------------------------------------- 1 measure
def measure(plan, overlay=None):
    from . import sheet_trace as ST
    tr = plan["trace"]
    rgb = ST.panel(plan["sheet"], plan["panels"]["side"])
    cls = ST.classes(rgb, tr["classes"])
    st = ST.stations(cls, tr["spine"], n=tr.get("n", 60), max_len=tr["max_len"], dorsal=tr["dorsal"])
    for k in ("r_back", "r_belly", "fur_back"):
        ST.smooth(st, k)
    if overlay:
        ST.overlay(rgb, cls, st, overlay, joints={k: [j[:2] for j in v] for k, v in plan["legs"]["joints"].items()})
    return st


def body_line(plan, st, R):
    """3D stations from the trace: centre, half height, half width, dorsal direction, label, fur height."""
    tr = plan["trace"]
    sp = np.asarray(tr["spine"], float)
    seg = tr["segments"]
    out = []
    n = len(st)
    for i, q in enumerate(st):
        c, nb = np.asarray(q["c"]), np.asarray(q["n_back"], float)
        rb, rv = q["r_back_s"], q["r_belly_s"]
        j = int(np.argmin(np.linalg.norm(sp - c, axis=1)))
        lab = [s[0] for s in seg if j >= s[1]][-1]
        cen = c + nb * (rb - rv) / 2
        hh = (rb + rv) / 2 * R.sb
        hh = float(np.clip(hh, tr["half_h_min"][lab], tr["half_h_max"][lab]))
        u = i / (n - 1)
        wr = np.interp(u, *zip(*tr["width"]))
        nb3 = _u(R.d(nb[0], nb[1]))
        out.append({"c": R(*cen), "hh": hh, "hw": hh * wr, "nb": nb3, "lab": lab, "u": u,
                    "fur": q["fur_back_s"] * R.sb})
    # tangents toward the tail
    C = np.array([o["c"] for o in out])
    T = np.gradient(C, axis=0)
    for o, t in zip(out, T):
        o["t"] = _u(t)
    return out


# ---------------------------------------------------------------- 2-3 block and kits
CHAINS = {}


def block(clay, plan, line):
    from .clay import catmull
    k = plan["trace"].get("k", 0.14)
    labs = [o["lab"] for o in line]
    for lab in dict.fromkeys(labs):
        idx = [i for i, l in enumerate(labs) if l == lab]
        idx = sorted(set(idx + [max(idx[0] - 1, 0), min(idx[-1] + 1, len(line) - 1)]))   # overlap the joins
        C = [line[i]["c"] for i in idx]
        clay.stations(lab, C, np.array([line[i]["hw"] for i in idx]), np.array([line[i]["hh"] for i in idx]), k=k)
    C = np.array([o["c"] for o in line])
    S = catmull(list(C), 400)
    T = np.gradient(S, axis=0)
    T /= np.linalg.norm(T, axis=1, keepdims=True)
    return S, T


def legs(clay, plan, R):
    from . import anatomy as AN
    L = plan["legs"]
    claws = []
    AN.SPURS.clear()
    AN.MELT = L.get("melt", 0.5)
    for nm, J in L["joints"].items():
        side = 1 if nm.endswith("L") else -1
        P = [R(*j) for j in J]
        CHAINS[nm] = (P, (side, 0.0, 0.0))
        Lk = dict(L, **L.get("by_kind", {}).get(nm[0], {}))   # "by_kind": {"F": {"mass": 2}} front only
        kit = dict(heavy=Lk["heavy"], knots=Lk["knots"], tendons=Lk["tendons"], spur=Lk["spur"],
                   toe_len=Lk["toe_len"], knuckles=bool(Lk["knuckles"]), taper=Lk["taper"])
        fn = AN.foreleg if L["kind"][nm[0]] == "foreleg" else AN.hindleg
        claws += fn(clay, nm, *P, side=side, s=Lk["s"], mass=Lk["mass"], bone=Lk["bone"], **kit)
    return claws


def head(clay, plan, R):
    from . import head_kit as HK
    h = plan["head"]
    F = HK.HeadFrame(R(*h["back"]), R(*h["nose"]))
    HK.head_clay(clay, F, h.get("shape", {}))
    return F


def trim(clay, plan, R):
    from . import sheet_outline as SO
    t = plan["trim"]
    m = SO.mask(plan["sheet"], tuple(t["backdrop"]), 30)
    fx0 = plan["panels"]["front"][0]
    sx0 = plan["panels"]["side"][0]
    sds = [SO.sdf(m, sx0, sx0 + 600, R.sb), SO.sdf(m, fx0, fx0 + 600, R.sb)]

    def proj(i, P):
        if i == 0:
            return np.c_[R.y0 - P[:, 2] / R.sb, R.x0 + P[:, 1] / R.sb]
        return np.c_[t["front_y0"] - P[:, 2] / R.sb, t["front_cx"] + P[:, 0] / R.sb]
    return clay.outline_trim(sds, proj, k=t["k"], margin=0.02, depth=t["depth"])


def skin_point(clay, start, direction, max_len=1.5):
    """March from a point inside the clay along a direction to the skin."""
    d = _u(direction)
    p = np.asarray(start, float)
    step = clay.h * 0.5
    for i in range(int(max_len / step)):
        q = p + d * step * i
        idx = np.round((q - clay.lo) / clay.h).astype(int)
        if np.any(idx < 0) or np.any(idx >= clay.n):
            return q
        if clay.d[tuple(idx)] > 0 and i > 0:
            return q
    return p + d * max_len


# ---------------------------------------------------------------- 8 fur
def fur(clay, plan, line, F, R):
    from . import fur as FU
    from . import head_kit as HK
    fp = plan["fur"]
    Lk = FU.Locks(srgb(fp["root"]), srgb(fp["tip"]))
    rng = np.random.default_rng(21)
    sk = lambda p, d: skin_point(clay, p, d)
    m = fp["mane"]
    sel = [o for o in line if m["start"] <= o["u"] <= m["end"]]
    C = np.array([o["c"] for o in sel])
    T = np.array([o["t"] for o in sel])
    NB = np.array([o["nb"] for o in sel])
    u = np.array([o["u"] for o in sel])
    H = np.maximum([o["fur"] for o in sel], np.interp(u, *zip(*m["floor"])))
    H = np.minimum(H, m["cap"]) * m.get("len_k", 1.0)   # heights are drawn heights; a swept lock is longer
    spread = np.interp(u, *zip(*m["spread"]))
    # the row is laid in stretches so the spread can change along the body
    for a, b in zip(range(0, len(sel), 4), list(range(4, len(sel), 4)) + [len(sel)]):
        b = min(b + 1, len(sel))
        FU.row_along(Lk, sk, C[a:b], T[a:b], NB[a:b], H[a:b], m["sweep"], spread=float(spread[a]),
                     per=m["per"], width=m["width"], step=m["step"], rng=rng)
    sh = plan["head"].get("shape", {})
    ruff, cheek, beard = HK.fur_roots(F, sh, n_ruff=fp["ruff"]["n"], n_beard=fp["beard"]["n"])
    L = F.L
    FU.ring(Lk, [p for p, _ in ruff], [d for _, d in ruff], -F.fwd, [fp["ruff"]["len"] * L] * len(ruff),
            fp["ruff"]["width"], rng=rng)
    FU.ring(Lk, [p for p, _ in cheek], [d for _, d in cheek], -F.fwd, [fp["cheek"]["len"] * L] * len(cheek),
            fp["cheek"]["width"], rng=rng)
    FU.hang(Lk, beard, (0, 0.15, -1.0), (0, 0.3, -1.0), [fp["beard"]["len"] * L] * len(beard),
            fp["beard"]["width"], rng=rng)
    # chest tuft: hanging between the front legs from the lowest chest stations
    tor = [o for o in line if o["lab"] == "torso"][:6]
    lo = min(tor, key=lambda o: o["c"][2] - o["hh"])
    roots = [skin_point(clay, lo["c"] + np.array((rng.uniform(-0.12, 0.12), rng.uniform(-0.2, 0.15), 0)), (0, -0.2, -1))
             for _ in range(fp["chest"]["n"])]
    FU.hang(Lk, roots, (0, -0.1, -1.0), (0, 0.2, -1.0), [fp["chest"]["len"]] * len(roots), fp["chest"]["width"], rng=rng)
    # tail tuft
    tf = fp["tuft"]
    tl = [o for o in line if o["u"] >= tf["from"]]
    FU.fan(Lk, np.array([o["c"] for o in tl]), np.array([o["t"] for o in tl]), np.array([o["hh"] for o in tl]),
           tf["len"], tf["width"], n=tf["n"], spread=tf.get("spread", 70.0), rng=rng,
           flat=tf.get("flat", 2.0))
    return Lk.mesh()


# ---------------------------------------------------------------- 9 painted marks
def streaks(V, spine, line, sp):
    """Lightning streaks on the flanks: branching zigzags drawn in the body's own (length, around)
    coordinates, so they wrap the body. Returns a 0..1 value per vertex."""
    from scipy.spatial import cKDTree
    S, T = spine
    tr = cKDTree(S)
    _, j = tr.query(V)
    ss = np.r_[0, np.cumsum(np.linalg.norm(np.diff(S, axis=0), axis=1))]
    s = ss[j] + np.einsum("ij,ij->i", V - S[j], T[j])
    # dorsal at each spine sample from the line
    Lc = np.array([o["c"] for o in line])
    nb_l = np.array([o["nb"] for o in line])
    k = cKDTree(Lc).query(S)[1]
    NB = nb_l[k]
    rel = V - S[j]
    rel -= T[j] * np.einsum("ij,ij->i", rel, T[j])[:, None]
    r = np.linalg.norm(rel, axis=1)
    side = np.cross(T[j], NB[j])
    ang = np.arctan2(np.einsum("ij,ij->i", rel, side), np.einsum("ij,ij->i", rel, NB[j]))
    Q = np.c_[s, ang * np.maximum(r, 0.05)]           # unrolled skin, metres
    rng = np.random.default_rng(sp["seed"])
    pts = []
    tot = ss[-1]
    for n in range(sp["n"]):
        s0 = rng.uniform(0.12, 0.85) * tot
        side_ = rng.choice((-1, 1))
        a0 = side_ * rng.uniform(0.5, 1.0) * 0.3        # metres round from the back line
        p = np.array((s0, a0))
        d = np.array((rng.uniform(0.6, 1.0) * rng.choice((-1, 1)), side_ * rng.uniform(0.4, 0.9)))
        L = rng.uniform(0.5, 1.0)
        walk = [p.copy()]
        for i in range(int(L / 0.04)):
            d = _u(d + rng.normal(size=2) * 0.6)
            p = p + _u(d + np.array((0, side_ * 0.25))) * 0.04
            walk.append(p.copy())
            if rng.uniform() < 0.12:                     # a branch
                q, e = p.copy(), _u(d + rng.normal(size=2))
                for _ in range(rng.integers(2, 6)):
                    e = _u(e + rng.normal(size=2) * 0.7)
                    q = q + e * 0.035
                    walk.append(q.copy())
        W = np.array(walk)
        # densify
        for a, b in zip(W[:-1], W[1:]):
            for f in np.linspace(0, 1, 6):
                pts.append(a + (b - a) * f)
    dist, _ = cKDTree(np.array(pts)).query(Q)
    core = np.clip(1 - dist / sp["width"], 0, 1)
    glow = np.clip(1 - dist / sp["glow"], 0, 1) * 0.35
    return np.maximum(core, glow)


# ---------------------------------------------------------------- the whole run
def build(plan, out_blend, overlay=None):
    import bpy
    from . import clay_paint as CP
    from . import parts as PT
    from .clay import Clay, to_blender
    sys.path.insert(0, os.path.join(ROOT, "models"))
    import clay_dragon as CD          # the generic paint attributes (cavity, belly, plate phase)

    R = Ruler(plan["ruler"])
    log = {}
    st = measure(plan, overlay)
    line = body_line(plan, st, R)
    log["stations"] = len(line)
    bpy.ops.wm.read_factory_settings(use_empty=True)
    coll = bpy.context.scene.collection
    clay = Clay(*plan["box"], voxel=plan["voxel"])
    F = head(clay, plan, R)
    spine = block(clay, plan, line)
    claws = legs(clay, plan, R)
    if plan["trim"].get("on"):
        log["trim_moved"] = trim(clay, plan, R)
    musc = [nm for nm in clay.names if nm[:2] in ("FL", "FR", "HL", "HR")
            and not nm.endswith(("toe", "wrist", "hock", "shin", "elbow", "spur", "tend")) and "_knot" not in nm]
    log["seams_moved"] = clay.seams(musc + ["torso", "neck"], depth=0.012, width=0.06,
                                    pairs=lambda a, b: (a[:2] in CHAINS) != (b[:2] in CHAINS))
    fur_mesh = fur(clay, plan, line, F, R)
    V, Fc, lab = clay.mesh()
    names = np.array(clay.names)[lab]
    sc = plan["sculpt"]
    from .sculpt import muscle_pass, fill_pass, smooth_field, plate_pass
    mus = [nm for nm in clay.names if nm[:2] in ("FL", "FR", "HL", "HR")
           and nm.endswith(("_bic", "_tri", "_delt", "_fore", "_flex", "_quad", "_ham", "_glute", "_calf", "_scap", "_ext", "_quad2"))]
    V = muscle_pass(V, Fc, names, mus, fibres=int(sc["fibres"]), depth=0.006 * sc["fibre_d"], bulge=0.012 * sc["muscle"])
    lim = np.array([nm[:2] in CHAINS and not nm.endswith(("toe", "claw")) for nm in names], float)
    near = smooth_field(np.isin(names, ["torso"]).astype(float), Fc, iters=12) > 0.02
    V = fill_pass(V, Fc, lim * ~near, radius=0.1, keep=0.004, strength=sc["fill"])
    scl = plan["scales"]
    CD.SUB_F = 1
    CD.K_BELLY_W = plan["paint"].get("belly_w", CD.K_BELLY_W)
    CD.K_DEEP = plan["paint"].get("belly_deep", CD.K_DEEP)
    for _ in range(int(scl["sub"])):
        from . import scales as SC
        V, Fc, names = SC.subdivide(V, Fc, names)
        CD.SUB_F *= 4
    attrs = CD.paint_attrs(V, Fc, names, spine)
    ph = (attrs["seg"] + np.abs(attrs["around"]) * CP.P["chev"]) / CP.P["plate"]
    V = plate_pass(V, Fc, attrs["belly"], ph, depth=0.012 * sc["plates"], across=attrs["around"] / 0.3)
    if scl["on"] > 0:
        from . import scales as SC
        S_, _ = spine
        tot = float(np.sum(np.linalg.norm(np.diff(S_, axis=0), axis=1)))
        sizes = [(0.0, scl["neck"] * 0.8), (tot * 0.2, scl["neck"]), (tot * 0.35, scl["body"]),
                 (tot * 0.7, scl["body"]), (tot, scl["tail"])]
        V, sat = SC.scale_pass(V, Fc, names, spine, CHAINS, ["torso", "neck", "tail"],
                               ("head", "snout", "jaw", "brow", "mouth", "nostril", "socket"),
                               belly=attrs["belly"], trunk_sizes=sizes, limb_size=scl["limb"], depth=0.004 * scl["on"])
        attrs.update(sat)
    if plan.get("streaks"):
        attrs["streak"] = streaks(V, spine, line, plan["streaks"]) * (attrs["belly"] < 0.3) * \
            np.isin(names, ["torso", "neck", "tail"])
    body = to_blender("Body_Clay", V, Fc, coll)
    me = body.data
    for k, a in attrs.items():
        at = me.attributes.new(k, "FLOAT", "POINT")
        at.data.foreach_set("value", np.asarray(a, np.float32))
    for zone, keys in (("is_head", ("head", "snout", "jaw", "brow", "socket", "mouth", "nostril")),
                       ("is_leg", ("FL", "FR", "HL", "HR"))):
        mm = np.array([any(nm.startswith(k) for k in keys) for nm in names], np.float32)
        at = me.attributes.new(zone, "FLOAT", "POINT")
        at.data.foreach_set("value", mm)
    pal = {k: srgb(v) for k, v in plan["paint"].items() if isinstance(v, str)}
    for k, v in plan["paint"].get("P", {}).items():
        CP.P[k] = v
    body.data.materials.append(CP.skin(pal, "OBE_Clay_Skin"))
    # 7 parts
    from . import head_kit as HK
    sh = dict(plan["head"].get("shape", {}))
    hp = HK.head_parts(F, sh)
    hp["Horns"] = []
    for a in plan["head"].get("antlers", []):
        for sd in (1, -1):
            base = R(*a["base_px"][:2], a["base_px"][2] * sd)
            beam = [R(x, y, l * sd) for x, y, l in a["beam_px"]]
            tines = [(tb, [R.d(dx, dy, dl * sd) for dx, dy, dl in ctrl], rs) for tb, ctrl, rs in a["tines_px"]]
            hp["Horns"] += PT.antler(base, beam, a["r0"], tines)
    hp["Claws"] = [PT.claw(tip, d, r * 1.1, r * 3.4 * plan["legs"].get("claw", 1.0), curl=0.55) for tip, d, r in claws]
    mats = {"Horns": CP.horn(pal), "Eyes": CP.eye(pal), "Pupils": CP.flat((0.0, 0.0, 0.0), "OBE_Pupil"),
            "Teeth": CP.flat(pal["teeth"], "OBE_Teeth", 0.35), "Claws": CP.flat(pal["claw"], "OBE_Claw", 0.25),
            "Ears": CP.flat(pal["mid"], "OBE_Ear", 0.5), "Whiskers": CP.flat(srgb(plan["fur"]["root"]), "OBE_Whisker", 0.4)}
    mats["Eyes"].node_tree.nodes["Principled BSDF"].inputs["Emission Strength"].default_value = 4.0
    for nm, lst in hp.items():
        if not lst:
            continue
        uvs = [p[2] for p in lst] if all(len(p) == 3 for p in lst) else None
        Vp, Fp = PT.merge([p[:2] for p in lst])
        ob = to_blender("Part_" + nm, Vp, Fp, coll, uv=np.vstack(uvs) if uvs is not None else None)
        ob.data.materials.append(mats[nm])
    Vf, Ff, Cf = fur_mesh
    if len(Vf):
        ob = to_blender("Fur_Locks", Vf, Ff, coll)
        a = ob.data.color_attributes.new("paint", "FLOAT_COLOR", "POINT")
        a.data.foreach_set("color", np.hstack([Cf, np.ones((len(Cf), 1))]).ravel())
        ob.data.materials.append(CP.vcol("OBE_Fur", 0.6))
    log["fur_locks_verts"] = int(len(Vf))
    # 10 save
    allv, allf, o = [], [], 0
    for ob in coll.objects:
        if ob.type != "MESH":
            continue
        co = np.empty(len(ob.data.vertices) * 3)
        ob.data.vertices.foreach_get("co", co)
        tri = np.array([p.vertices[:3] for p in ob.data.polygons])
        allv.append(co.reshape(-1, 3))
        allf.append(tri + o)
        o += len(co) // 3
    np.savez_compressed(out_blend.replace(".blend", "_mesh.npz"), V=np.vstack(allv), F=np.vstack(allf))
    bpy.ops.wm.save_as_mainfile(filepath=out_blend)
    log["verts"] = int(len(V))
    print("CREATURE", json.dumps(log))
    return log


def main():
    a = sys.argv[1:]
    plan = load(a[0])
    for s in [a[i + 1] for i, x in enumerate(a) if x == "--set"]:
        k, v = s.split("=", 1)
        d = plan
        ks = k.split(".")
        for kk in ks[:-1]:
            d = d[kk]
        d[ks[-1]] = json.loads(v)
    out = os.path.abspath(a[a.index("--out") + 1]) if "--out" in a else os.path.abspath(plan["name"] + ".blend")
    ov = a[a.index("--overlay") + 1] if "--overlay" in a else None
    build(plan, out, ov)


if __name__ == "__main__":
    main()
