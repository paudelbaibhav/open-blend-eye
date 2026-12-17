"""Car eye: the checks a car needs, so Claude looks at the right things before anyone else sees them
(build log step 52).

The dragon eyes judged a creature against its sheet and a fight the way an editor would. A car is a
different kind of thing to read as real: people know cars too well. Its eyes:

C1 proportion  measured from the built car (length, width, height, wheelbase, tracks, overhangs, tyre
               size, clearance, arch gap, how far the tyre sits inside the body, glass and body-side
               heights, roof width) as ratios held to the ranges of real coupes in the plan's 'reference'.
C2 silhouette  side, front and top outlines rasterised from the mesh: no holes, left equals right, and a
               calm top line (a toy or a blob shows up as a wobbling or lumpy outline).
C3 surface     the reflection-line test car studios use: every body panel becomes a mirror under a
               striped sky, and the stripes must flow (structure-tensor coherence along the stripe
               edges). Lumps, pinches and dents break the stripes.
C4 materials   a beauty render and an ID render of the same view: paint must carry clear-coat glints and
               a reflection gradient and keep its colour; glass darker than paint but reflective; tyres
               dark, grey and matte; chrome contrasty; trim and intakes darker than paint; lights lit.
C5 contact     (on the animation) every tyre's lowest point on the road, never floating or sunk.
C6 drift       (on the animation) speed, lateral g, slip angle, counter-steer, wheel spin and body roll
               inside what a real drift car does.
C7 camera      (on the animation) the car stays readable in frame and the camera keeps up with it.

Each check scores 0-100 and says in words what it saw. The eye does not decide: it points Claude at
what to look at.

    python -m openblendeye.car_eye car.blend plans/car_drift.json out_dir [--renders]
"""

import json
import math
import os
import sys

import bpy  # noqa: I001
import numpy as np
from mathutils import Vector

HERE = os.path.dirname(os.path.abspath(__file__))


def band(v, lo, hi, soft=None):
    soft = soft or max(1e-6, (hi - lo) * 0.75)
    if lo <= v <= hi:
        return 100.0
    d = lo - v if v < lo else v - hi
    return max(0.0, 100.0 * (1 - d / soft))


def world_verts(ob, dg=None):
    dg = dg or bpy.context.evaluated_depsgraph_get()
    ev = ob.evaluated_get(dg)
    me = ev.to_mesh()
    n = len(me.vertices)
    co = np.empty(n * 3)
    me.vertices.foreach_get("co", co)
    co = co.reshape(n, 3)
    M = np.array(ev.matrix_world)
    co = co @ M[:3, :3].T + M[:3, 3]
    tris = None
    me.calc_loop_triangles()
    nt = len(me.loop_triangles)
    if nt:
        tris = np.empty(nt * 3, dtype=np.int64)
        me.loop_triangles.foreach_get("vertices", tris)
        tris = tris.reshape(nt, 3)
    attrs = {}
    for a in me.attributes:
        if a.domain == "POINT" and a.data_type == "FLOAT" and not a.name.startswith("."):
            v = np.empty(n)
            a.data.foreach_get("value", v)
            attrs[a.name] = v
    ev.to_mesh_clear()
    return co, tris, attrs


def car_meshes(sc=None):
    sc = sc or bpy.context.scene
    return [o for o in sc.objects if o.type == "MESH" and o.name.startswith("Car_") and o.visible_get()]


# ------------------------------------------------------------------ C1 proportion

def measure(sc=None):
    sc = sc or bpy.context.scene
    dg = bpy.context.evaluated_depsgraph_get()
    shell = sc.objects["Car_Shell"]
    root = sc.objects["Car"]
    Minv = np.array(root.matrix_world.inverted())
    P, _, A = world_verts(shell, dg)
    P = P @ Minv[:3, :3].T + Minv[:3, 3]       # car space: +x forward, ground z = 0
    Mi = root.matrix_world.inverted()
    hubs = {t: np.array((Mi @ sc.objects[f"Wheel_{t}"].matrix_world).translation) for t in ("FL", "FR", "RL", "RR")}
    tyres = {}
    for t in hubs:
        Q, _, _ = world_verts(sc.objects[f"Car_Wheel_{t}"], dg)
        Q = Q @ Minv[:3, :3].T + Minv[:3, 3]
        tyres[t] = Q
    m = {}
    m["L"] = float(P[:, 0].max() - P[:, 0].min())
    m["W"] = float(2 * np.abs(P[:, 1]).max())
    m["H"] = float(P[:, 2].max())
    m["clearance"] = float(np.percentile(P[(P[:, 0] > hubs["RL"][0]) & (P[:, 0] < hubs["FL"][0]), 2], 0.5))
    fx, rx = 0.5 * (hubs["FL"][0] + hubs["FR"][0]), 0.5 * (hubs["RL"][0] + hubs["RR"][0])
    m["WB"] = float(fx - rx)
    m["track_f"] = float(hubs["FL"][1] - hubs["FR"][1])
    m["track_r"] = float(hubs["RL"][1] - hubs["RR"][1])
    m["front_oh"] = float(P[:, 0].max() - fx)
    m["rear_oh"] = float(rx - P[:, 0].min())
    m["tyre_d"] = float(tyres["FL"][:, 2].max() - tyres["FL"][:, 2].min())
    gaps, insets = [], []
    for t, Q in tyres.items():
        hx, hy = hubs[t][0], hubs[t][1]
        top = Q[:, 2].max()
        outer = np.abs(Q[:, 1]).max()
        near = P[(np.abs(P[:, 0] - hx) < 0.03) & (np.abs(P[:, 1]) > abs(hy) - 0.05) & (P[:, 2] > hubs[t][2])]
        if len(near):
            gaps.append(float(near[:, 2].min() - top))
        body = P[np.abs(P[:, 0] - hx) < 0.25]
        insets.append(float(np.abs(body[:, 1]).max() - outer))
    m["arch_gap"] = float(np.mean(gaps)) if gaps else 0.0
    m["arch_gaps"] = gaps
    m["tyre_inset"] = float(min(insets))
    m["tyre_insets"] = insets
    g = A.get("glass")
    if g is not None:
        sel = (g > 0) & (np.abs(P[:, 0] - 0.5 * (fx + rx) - 0.1) < 0.06) & (np.abs(P[:, 1]) > 0.45)
        if sel.any():
            m["glass_h"] = float(P[sel, 2].max() - P[sel, 2].min())
            m["belt_z"] = float(P[sel, 2].min())
    m["glass_over_H"] = m.get("glass_h", 0) / m["H"]
    m["body_side_over_H"] = (m.get("belt_z", 0) - m["clearance"]) / m["H"]
    roof = P[(np.abs(P[:, 0] - (0.5 * (fx + rx) - 0.1)) < 0.05) & (P[:, 2] > m["H"] - 0.05)]
    m["roof_w"] = float(2 * np.abs(roof[:, 1]).max()) if len(roof) else 0.0
    m["H_over_L"] = m["H"] / m["L"]
    m["WB_over_L"] = m["WB"] / m["L"]
    m["W_over_L"] = m["W"] / m["L"]
    m["tyre_d_over_H"] = m["tyre_d"] / m["H"]
    m["front_oh_over_WB"] = m["front_oh"] / m["WB"]
    m["rear_oh_over_WB"] = m["rear_oh"] / m["WB"]
    m["track_over_W"] = 0.5 * (m["track_f"] + m["track_r"]) / m["W"]
    m["roof_over_W"] = m["roof_w"] / m["W"]
    return m


WORDS = {
    "H_over_L": ("too tall for its length (a van or a toy)", "too low and long (a stretched toy)"),
    "WB_over_L": ("wheels too far apart for the body", "overhangs too long, wheels bunched in the middle"),
    "W_over_L": ("too wide for its length", "too narrow, reads tippy"),
    "tyre_d_over_H": ("wheels too big for the body (a toy or a lifted truck)", "wheels too small, reads like a budget car"),
    "front_oh_over_WB": ("long nose overhang", "nose too short, front wheels at the bumper"),
    "rear_oh_over_WB": ("long tail overhang", "tail chopped off behind the wheels"),
    "track_over_W": ("wheels poke out past the body", "wheels tucked in, narrow stance"),
    "clearance": ("riding high like an SUV", "scraping the ground"),
    "arch_gap": ("big gap over the tyres (a toy or an off-roader)", "tyre rubbing the arch"),
    "tyre_inset": ("wheels sunk deep inside the body", "tyres sticking out of the body"),
    "glass_over_H": ("tall glasshouse, reads like a sedan or a bus", "slit windows, reads like a toy or a show car"),
    "body_side_over_H": ("slab-sided, the body side is too tall", "thin body side under a tall cabin"),
    "roof_over_W": ("roof as wide as the body, no tumblehome", "roof pinched, cabin too narrow"),
}


def judge_proportion(m, bands):
    out = {}
    for k, (lo, hi) in bands.items():
        v = m.get(k)
        if v is None:
            continue
        s = band(v, lo, hi)
        note = "ok" if s >= 100 else (WORDS.get(k, ("high", "low"))[0] if v > hi else WORDS.get(k, ("high", "low"))[1])
        out[k] = {"value": round(v, 3), "band": [lo, hi], "score": round(s, 1), "note": note}
    return out


# ------------------------------------------------------------------ C2 silhouette

def raster(P, tris, axes, size=480, flip=False):
    from PIL import Image, ImageDraw
    a, b = P[:, axes[0]], P[:, axes[1]]
    lo_a, hi_a, lo_b, hi_b = a.min(), a.max(), b.min(), b.max()
    s = (size - 20) / max(hi_a - lo_a, hi_b - lo_b)
    u = (a - lo_a) * s + 10
    v = (hi_b - b) * s + 10 if not flip else (b - lo_b) * s + 10
    W = int((hi_a - lo_a) * s + 20)
    H = int((hi_b - lo_b) * s + 20)
    im = Image.new("L", (W, H), 0)
    d = ImageDraw.Draw(im)
    for t in tris:
        d.polygon([(u[t[0]], v[t[0]]), (u[t[1]], v[t[1]]), (u[t[2]], v[t[2]])], fill=255)
    return np.asarray(im) > 0, s


def holes(mask):
    from collections import deque
    H, W = mask.shape
    seen = mask.copy()
    q = deque()
    for x in range(W):
        for y in (0, H - 1):
            if not seen[y, x]:
                seen[y, x] = True
                q.append((y, x))
    for y in range(H):
        for x in (0, W - 1):
            if not seen[y, x]:
                seen[y, x] = True
                q.append((y, x))
    while q:
        y, x = q.popleft()
        for dy, dx in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            yy, xx = y + dy, x + dx
            if 0 <= yy < H and 0 <= xx < W and not seen[yy, xx]:
                seen[yy, xx] = True
                q.append((yy, xx))
    return int((~seen).sum())


def silhouette(sc, out_dir=None):
    from PIL import Image
    dg = bpy.context.evaluated_depsgraph_get()
    Ps, Ts, off = [], [], 0
    root = sc.objects["Car"]
    Minv = np.array(root.matrix_world.inverted())
    for o in car_meshes(sc):
        P, T, _ = world_verts(o, dg)
        if T is None:
            continue
        P = P @ Minv[:3, :3].T + Minv[:3, 3]
        Ps.append(P)
        Ts.append(T + off)
        off += len(P)
    P, T = np.concatenate(Ps), np.concatenate(Ts)
    side, s_side = raster(P, T, (0, 2))
    front, _ = raster(P, T, (1, 2))
    top, _ = raster(P, T, (0, 1))
    rep = {}
    # top line of the side view: rows from the top, column by column; second differences = wobble
    cols = np.where(side.any(axis=0))[0]
    topline = np.array([np.argmax(side[:, c]) for c in cols], dtype=float)
    d2 = np.abs(np.diff(topline, 2))
    wob = float(np.mean(d2 > 2.0))          # share of columns where the outline kinks by >2 px
    rep["side_top_kinks"] = round(wob, 4)
    rep["side_holes"] = holes(side)
    rep["front_symmetry"] = round(float((front & front[:, ::-1]).sum() / max(1, (front | front[:, ::-1]).sum())), 4)
    rep["top_symmetry"] = round(float((top & top[::-1, :]).sum() / max(1, (top | top[::-1, :]).sum())), 4)
    score = np.mean([band(wob, 0, 0.01, 0.05), 100.0 if rep["side_holes"] < 20 else 40.0,
                     band(rep["front_symmetry"], 0.985, 1.0, 0.05), band(rep["top_symmetry"], 0.985, 1.0, 0.05)])
    rep["score"] = round(float(score), 1)
    if out_dir:
        for nm, im in (("side", side), ("front", front), ("top", top)):
            Image.fromarray((im * 255).astype(np.uint8)).save(os.path.join(out_dir, f"sil_{nm}.png"))
    return rep


# ------------------------------------------------------------------ C3 surface (reflection lines)

def coherence(img, mask):
    """Mean structure-tensor coherence on stripe edges inside the mask (1 = calm parallel stripes)."""
    g = img.astype(np.float32)
    gx = np.zeros_like(g)
    gy = np.zeros_like(g)
    gx[:, 1:-1] = g[:, 2:] - g[:, :-2]
    gy[1:-1, :] = g[2:, :] - g[:-2, :]

    def blur(a, r=3):
        import cv2
        return cv2.blur(a.astype(np.float32), (2 * r + 1, 2 * r + 1))
    jxx, jyy, jxy = blur(gx * gx), blur(gy * gy), blur(gx * gy)
    tr = jxx + jyy
    det = np.sqrt((jxx - jyy) ** 2 + 4 * jxy ** 2)
    coh = np.where(tr > 1e-6, (det / np.maximum(tr, 1e-6)) ** 2, 0)
    edge = (np.hypot(gx, gy) > 0.25) & mask
    return float(coh[edge].mean()) if edge.any() else 0.0, int(edge.sum())


def judge_zebra(paths):
    from PIL import Image
    out = {}
    for p in paths:
        im = np.asarray(Image.open(p).convert("RGBA"), dtype=np.float32) / 255.0
        lum = im[..., :3].mean(axis=2)
        mask = im[..., 3] > 0.99
        # stay off the outline: erode the car mask
        er = mask.copy()
        for _ in range(4):
            er[1:, :] &= er[:-1, :]
            er[:-1, :] &= er[1:, :]
            er[:, 1:] &= er[:, :-1]
            er[:, :-1] &= er[:, 1:]
        c, n = coherence(lum, er)
        out[os.path.basename(p)] = {"coherence": round(c, 3), "edge_px": n, "score": round(band(c, 0.80, 1.0, 0.35), 1)}
    out["score"] = round(float(np.mean([v["score"] for v in out.values()])), 1) if out else 0.0
    return out


# ------------------------------------------------------------------ C4 materials

ID = {  # region: emission colour of the ID render
    "paint": (1, 1, 1), "glass": (0, 1, 0), "trim": (0, 0, 1), "black": (1, 0, 1), "head": (1, 1, 0),
    "tail": (1, 0, 0), "tyre": (0, 1, 1), "rim": (1, 0.5, 0), "chrome": (0.5, 0, 1), "liner": (0.5, 0.5, 0.5),
}


def id_materials():
    """Swap every car material for a flat emission ID (the body keeps its masks)."""
    from .car import NT
    swaps = {}

    def flat(name, col):
        m = bpy.data.materials.new("ID_" + name)
        t = NT(m)
        o = t.new("ShaderNodeOutputMaterial")
        e = t.new("ShaderNodeEmission")
        e.inputs["Color"].default_value = col + (1,)
        t.link(e.outputs[0], o.inputs["Surface"])
        return m
    body = bpy.data.materials.new("ID_body")
    t = NT(body)
    o = t.new("ShaderNodeOutputMaterial")
    col = t.new("ShaderNodeRGB")
    col.outputs[0].default_value = ID["paint"] + (1,)
    c = col.outputs[0]
    for nm, lo, hi, attr in (("black", -0.0015, 0.0015, "black"), ("trim", -0.020, -0.017, "glass"),
                             ("glass", -0.0015, 0.0015, "glass"), ("head", -0.0015, 0.0015, "head"),
                             ("tail", -0.0015, 0.0015, "tail")):
        c = t.mixc(t.step(t.attr(attr), lo, hi), c, ID[nm] + (1,))
    e = t.new("ShaderNodeEmission")
    t.link(c, e.inputs["Color"])
    t.link(e.outputs[0], o.inputs["Surface"])
    table = {"OBE_Car_Body": body, "OBE_Car_Liner": flat("liner", ID["liner"]), "OBE_Car_Tyre": flat("tyre", ID["tyre"]),
             "OBE_Car_Rim": flat("rim", ID["rim"]), "OBE_Car_Chrome": flat("chrome", ID["chrome"]),
             "OBE_Car_Disc": flat("rim", ID["rim"]), "OBE_Car_Caliper": flat("rim", ID["rim"]),
             "OBE_Car_Trim": flat("trim", ID["trim"]), "OBE_Car_Paint": flat("paint", ID["paint"]), "OBE_Car_MirrorGlass": flat("chrome", ID["chrome"])}
    for ob in car_meshes():
        for slot in ob.material_slots:
            if slot.material:
                base = slot.material.name.split(".")[0]
                if base in table:
                    swaps.setdefault(ob.name, []).append(slot.material)
                    slot.material = table[base]
    return swaps


def judge_materials(beauty, idimg):
    from PIL import Image
    B = np.asarray(Image.open(beauty).convert("RGB"), dtype=np.float32) / 255.0
    I = np.asarray(Image.open(idimg).convert("RGB"), dtype=np.float32) / 255.0
    lum = B @ np.array([0.2126, 0.7152, 0.0722])
    mx, mn = B.max(axis=2), B.min(axis=2)
    sat = np.where(mx > 1e-4, (mx - mn) / np.maximum(mx, 1e-4), 0)
    regions = {}
    for k, col in ID.items():
        d = np.abs(I - np.array(col)).max(axis=2)
        regions[k] = d < 0.12
    st = {}
    for k, m in regions.items():
        if m.sum() < 30:
            continue
        L = lum[m]
        st[k] = {"px": int(m.sum()), "median": float(np.median(L)), "p99": float(np.percentile(L, 99)),
                 "p05": float(np.percentile(L, 5)), "sat": float(np.median(sat[m]))}
    sc, notes = {}, []
    if "paint" in st:
        p = st["paint"]
        glint = p["p99"] / max(p["median"], 1e-3)
        spread = (np.percentile(lum[regions["paint"]], 90) - np.percentile(lum[regions["paint"]], 10))
        sc["paint_glints"] = band(glint, 2.2, 12, 2.0)
        sc["paint_gradient"] = band(spread, 0.10, 0.6, 0.1)
        sc["paint_colour"] = band(p["sat"], 0.30, 1.0, 0.25)
        if glint < 2.2:
            notes.append("paint shows no clear-coat glints (reads like plastic or clay)")
        if p["sat"] < 0.3:
            notes.append("paint colour washed out")
    if "glass" in st and "paint" in st:
        g = st["glass"]
        sc["glass_darker"] = band(g["median"] / max(st["paint"]["median"], 1e-3), 0.15, 0.85, 0.4)
        sc["glass_reflects"] = band(g["p99"] / max(g["median"], 1e-3), 2.0, 40, 1.5)
    if "tyre" in st:
        t = st["tyre"]
        sc["tyre_dark"] = band(t["median"], 0.01, 0.10, 0.08)
        sc["tyre_grey"] = band(t["sat"], 0.0, 0.25, 0.3)
    if "chrome" in st:
        c = st["chrome"]
        sc["chrome_contrast"] = band(c["p99"] - c["p05"], 0.35, 1.0, 0.3)
    for k in ("trim", "black"):
        if k in st and "paint" in st:
            sc[k + "_darker"] = band(st[k]["median"] / max(st["paint"]["median"], 1e-3), 0.0, 0.7, 0.4)
    if "tail" in st:
        sc["tail_lit"] = band(st["tail"]["sat"], 0.5, 1.0, 0.3)
    if "head" in st:
        sc["head_bright"] = band(st["head"]["p99"], 0.7, 1.0, 0.4)
    return {"regions": st, "scores": {k: round(v, 1) for k, v in sc.items()}, "notes": notes,
            "score": round(float(np.mean(list(sc.values()))), 1) if sc else 0.0}


def render_pair(out_dir, view="front34", size=480, samples=24):
    from . import car_look
    sc = bpy.context.scene
    car_look.studio()
    car_look.setup_render(size, samples)
    b = car_look.shoot(out_dir, [view])[0]
    swaps = id_materials()
    sc.cycles.samples = 4
    sc.cycles.use_denoising = False
    sc.view_settings.view_transform = "Standard"
    sc.view_settings.look = "None"
    sc.render.filter_size = 0.01
    sc.world.node_tree.nodes["Background"].inputs["Strength"].default_value = 0.0
    for o in sc.objects:
        if o.type == "LIGHT":
            o.hide_render = True
    sc.render.filepath = os.path.join(out_dir, f"id_{view}.png")
    bpy.ops.render.render(write_still=True)
    return b, sc.render.filepath


def main():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else sys.argv[1:]
    blend, plan_p, out_dir = argv[0], argv[1], argv[2]
    os.makedirs(out_dir, exist_ok=True)
    plan = json.load(open(plan_p))
    bpy.ops.wm.open_mainfile(filepath=blend)
    sc = bpy.context.scene
    rep = {}
    m = measure(sc)
    rep["measure"] = {k: (round(v, 4) if isinstance(v, float) else v) for k, v in m.items()}
    prop = judge_proportion(m, plan["reference"]["bands"])
    rep["C1_proportion"] = {"checks": prop, "score": round(float(np.mean([v["score"] for v in prop.values()])), 1)}
    rep["C2_silhouette"] = silhouette(sc, out_dir)
    zebra_dir = os.path.join(out_dir, "zebra")
    if "--renders" in argv:
        import subprocess
        os.makedirs(zebra_dir, exist_ok=True)
        py = sys.executable
        subprocess.run([py, "-m", "openblendeye.car_look", blend, zebra_dir, "--zebra", "--samples", "8"],
                       cwd=os.path.dirname(HERE), check=True, capture_output=True)
        zp = [os.path.join(zebra_dir, f) for f in sorted(os.listdir(zebra_dir)) if f.startswith("zebra_") and "sheet" not in f]
        rep["C3_surface"] = judge_zebra(zp)
        b, i = render_pair(out_dir)
        rep["C4_materials"] = judge_materials(b, i)
    keys = [k for k in rep if k.startswith("C")]
    rep["score"] = round(float(np.mean([rep[k]["score"] for k in keys])), 1)
    with open(os.path.join(out_dir, "car_eye.json"), "w") as f:
        json.dump(rep, f, indent=1)
    print(json.dumps({k: rep[k]["score"] for k in keys}), "total", rep["score"])
    for k, v in rep["C1_proportion"]["checks"].items():
        if v["score"] < 100:
            print("  C1", k, v["value"], v["band"], v["score"], v["note"])
    if "C4_materials" in rep:
        print("  C4", rep["C4_materials"]["scores"], rep["C4_materials"]["notes"])
    if "C3_surface" in rep:
        print("  C3", {k: v for k, v in rep["C3_surface"].items()})


if __name__ == "__main__":
    main()
