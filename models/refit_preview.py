"""Build the moving preview of the fight: the set (step 45), both locked dragons rigged again, and the
Dec 13 fight animation moved onto the new rigs (build log step 46).

    python models/refit_preview.py --env env.blend --old old_motion.npz --out preview.blend
        [--frames 1-480] [--plan plans/storm.json] [--fire_voxel 0.03] [--storm_voxel 0.03]
"""

import json
import os
import sys
import time

import bpy
import numpy as np
from mathutils import Matrix

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
from openblendeye import rig_refit as RR  # noqa: E402

T0 = time.time()


def log(*a):
    print(f"[{time.time() - T0:7.1f}s]", *a, flush=True)


def arg(k, d=None):
    a = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else sys.argv[1:]
    return a[a.index(k) + 1] if k in a else d


def kids(root):
    return [o for o in bpy.data.objects if o.parent == root]


def free(root):
    """Unparent a placed dragon's meshes (they are in the model's own space) and drop its empty."""
    obs = kids(root)
    for o in obs:
        o.parent = None
        o.matrix_world = Matrix.Identity(4)   # model space; the rig's root bone places the dragon
    bpy.data.objects.remove(root)
    return obs


def by_base(obs, base):
    for o in obs:
        if o.name.split(".")[0] == base:
            return o
    return None


def rig_fire(obs, voxel):
    sk = RR.fire_skeleton()
    rig = RR.build_armature("Fire_Rig", sk)
    body = by_base(obs, "Body_Clay")
    RR.fire_envelope(body, sk)
    px = body
    log("fire weights done", len(px.vertex_groups), "groups")
    jaw = {"Head_Teeth_Lower", "Head_Gums_Lower", "Head_Tongue", "Head_Spikes_Jaw"}
    head = {"Head_Eye_L", "Head_Eye_R", "Head_Gums_Upper", "Head_Horn_L", "Head_Horn_R", "Head_Mouth_Walls",
            "Head_Skull_Lids", "Head_Spikes", "Head_Teeth_Upper"}
    wing_bones = {sd: ["Wing_Fore" + sd, "Wing_Thumb" + sd] + [f"Wing_F{i}{ab}" + sd for i in range(1, 5) for ab in "ab"]
                  for sd in (".L", ".R")}
    for o in obs:
        base = o.name.split(".")[0]
        if o.type != "MESH":
            continue
        if base in jaw:
            RR.rigid(o, "Jaw")
        elif base in head:
            RR.rigid(o, "Head")
        elif base in ("Part_Membrane", "Part_Fingers", "Part_ThumbClaws"):
            # each side between its own finger bones (both faces of the membrane move together)
            P = RR.verts(o)
            for sd, bones in wing_bones.items():
                sel = P[:, 0] > 0 if sd == ".L" else P[:, 0] <= 0
                RR._vgroups(o, bones)
                D = np.stack([RR.seg_dist(P[sel], sk[n][0], sk[n][1]) for n in bones], 1) + 1e-3
                Wt = 1.0 / D ** 4
                c = -np.sort(-Wt, axis=1)[:, 1:2]
                Wt[Wt < c] = 0
                Wt /= Wt.sum(1, keepdims=True)
                ids = np.nonzero(sel)[0]
                for j, n in enumerate(bones):
                    g = o.vertex_groups[n]
                    for i in np.nonzero(Wt[:, j] > 1e-3)[0]:
                        g.add([int(ids[i])], float(Wt[i, j]), "REPLACE")
        elif o is not body:
            RR.transfer(px, o, log)
        RR.bind(rig, o)
    # the membrane's inner edge is glued to the flank: blend it toward the body weights there
    mem = by_base(obs, "Part_Membrane")
    if mem:
        flank_blend(mem, px, sk)
    return rig, sk


def flank_blend(mem, px, sk):
    """Points of the membrane near the body (its root edge on the flank and arm) take the body's
    weights, fading out over 0.35 m, so the membrane does not tear off the flank."""
    from mathutils.bvhtree import BVHTree
    dg = bpy.context.evaluated_depsgraph_get()
    tree = BVHTree.FromObject(px, dg)
    P = RR.verts(mem)
    dist = np.array([tree.find_nearest(p)[3] for p in P])
    w_body = np.clip(1 - dist / 0.35, 0, 1) ** 1.5
    pv = RR.verts(px)
    from scipy.spatial import cKDTree
    kd = cKDTree(pv)
    _, nn = kd.query(P)
    gnames = [g.name for g in px.vertex_groups]
    body_w = np.zeros((len(pv), len(gnames)))
    for v in px.data.vertices:
        for ge in v.groups:
            body_w[v.index, ge.group] = ge.weight
    names = sorted(set(gnames) | {g.name for g in mem.vertex_groups})
    RR._vgroups(mem, names)
    cur = np.zeros((len(P), len(names)))
    gi = {g.index: g.name for g in mem.vertex_groups}
    for v in mem.data.vertices:
        for ge in v.groups:
            cur[v.index, names.index(gi[ge.group])] = ge.weight
    bw = np.zeros_like(cur)
    for j, n in enumerate(gnames):
        bw[:, names.index(n)] = body_w[nn, j]
    s = bw.sum(1, keepdims=True)
    bw = np.where(s > 0, bw / np.maximum(s, 1e-9), cur)
    new = cur * (1 - w_body[:, None]) + bw * w_body[:, None]
    new /= np.maximum(new.sum(1, keepdims=True), 1e-9)
    for j, n in enumerate(names):
        g = mem.vertex_groups[n]
        col = new[:, j]
        on = np.nonzero(col > 1e-3)[0]
        off = np.nonzero(col <= 1e-3)[0]
        if len(off):
            g.remove(off.tolist())
        for i in on:
            g.add([int(i)], float(col[i]), "REPLACE")


def rig_storm(obs, plan, voxel):
    sk = RR.storm_skeleton(plan)
    rig = RR.build_armature("Storm_Rig", sk)
    body = by_base(obs, "Body_Clay")
    px = RR.proxy_heat(rig, body, voxel, log)
    log("storm heat done", len(px.vertex_groups), "groups")
    head = {"Part_Ears", "Part_Eyes", "Part_Horns", "Part_Pupils", "Part_Teeth"}
    for o in obs:
        base = o.name.split(".")[0]
        if o.type != "MESH":
            continue
        if base in head:
            RR.rigid(o, "Head")
        elif base == "Part_Whiskers":
            RR.segment_weights(o, sk, ["Head"] + [f"Whisker{i}{sd}" for i in (1, 2, 3) for sd in (".L", ".R")],
                               keep=2)
        else:
            RR.transfer(px, o, log)
        RR.bind(rig, o)
    bpy.data.objects.remove(px)
    return rig, sk


def storm_tint(obs, skin=(0.50, 0.66, 1.0), fur=(0.33, 0.50, 1.0), k_skin=0.65, k_fur=0.95, sat=1.25, val=0.95):
    """The storm dragon's pale parts (belly plates, mane, fur) read white or cream under the warm dusk
    sun. Pull every pale colour toward blue: the paler a colour, the more of the blue tint it takes,
    then lift the saturation a little, so the hide reads blue and the mane pale blue under the
    orange sun (tuned on shots 3 and 8). Colour only; the shape is not touched."""
    done = set()
    for o in obs:
        for sl in getattr(o, "material_slots", []):
            m = sl.material
            if not m or m.name in done or not m.use_nodes:
                continue
            base = o.name.split(".")[0]
            if base not in ("Body_Clay", "Fur_Locks"):
                continue
            done.add(m.name)
            nt = m.node_tree
            bsdf = next(n for n in nt.nodes if n.type == "BSDF_PRINCIPLED")
            inp = bsdf.inputs["Base Color"]
            if not inp.is_linked:
                continue
            src = inp.links[0].from_socket
            hsv = nt.nodes.new("ShaderNodeSeparateColor")
            hsv.mode = "HSV"
            nt.links.new(src, hsv.inputs[0])
            inv = nt.nodes.new("ShaderNodeMath")
            inv.operation = "SUBTRACT"
            inv.inputs[0].default_value = 1.0
            nt.links.new(hsv.outputs[1], inv.inputs[1])            # 1 - saturation = how pale
            amt = nt.nodes.new("ShaderNodeMath")
            amt.operation = "MULTIPLY"
            amt.use_clamp = True
            amt.inputs[1].default_value = k_fur if base == "Fur_Locks" else k_skin
            nt.links.new(inv.outputs[0], amt.inputs[0])
            mix = nt.nodes.new("ShaderNodeMix")
            mix.data_type = "RGBA"
            mix.blend_type = "MULTIPLY"
            mix.label = "OBE storm tint"
            nt.links.new(amt.outputs[0], mix.inputs[0])
            nt.links.new(src, mix.inputs[6])
            mix.inputs[7].default_value = (*(fur if base == "Fur_Locks" else skin), 1.0)
            hs = nt.nodes.new("ShaderNodeHueSaturation")
            hs.inputs["Saturation"].default_value = sat
            hs.inputs["Value"].default_value = val
            nt.links.new(mix.outputs[2], hs.inputs["Color"])
            nt.links.new(hs.outputs[0], inp)


def pin_feet(rig, foot_pos, toe_pos, f0, floor=30.0, near=0.06, still=0.03, min_len=4, blend=2):
    """Feet that stand on the ledge stay put. The retarget copies rotations, so a foot that the old
    rig held with IK can slide on the new, longer legs. Where a toe tip is on the ledge and barely
    moving for min_len frames or more, an IK target holds the ankle where it was when the foot
    landed; the IK fades in and out over `blend` frames. Returns the held windows per leg."""
    legs = {"Front_Foot.L": "Front_Wrist.L", "Front_Foot.R": "Front_Wrist.R",
            "Hind_Foot.L": "Hind_Hock.L", "Hind_Foot.R": "Hind_Hock.R"}
    held = {}
    for foot, ik_bone in legs.items():
        toe = toe_pos[foot.replace("Foot", "Toes")]
        sp = np.r_[0, np.linalg.norm(np.diff(toe[:, :2], axis=0), axis=1)]
        ok = (toe[:, 2] < floor + near) & (sp < still)
        wins, i = [], 0
        while i < len(ok):
            if ok[i]:
                j = i
                while j + 1 < len(ok) and ok[j + 1]:
                    j += 1
                if j - i + 1 >= min_len:
                    wins.append((i, j))
                i = j + 1
            else:
                i += 1
        if not wins:
            continue
        held[foot] = [(a + f0, b + f0) for a, b in wins]
        tgt = bpy.data.objects.new("IK_" + foot, None)
        bpy.context.scene.collection.objects.link(tgt)
        tgt.empty_display_size = 0.15
        pos = foot_pos[foot].copy()
        for a, b in wins:
            pos[a:b + 1] = pos[a]
        for k, pnt in enumerate(pos):
            tgt.location = pnt.tolist()
            tgt.keyframe_insert("location", frame=k + f0)
        c = rig.pose.bones[ik_bone].constraints.new("IK")
        c.target, c.chain_count, c.use_tail = tgt, 3, True
        inf = np.zeros(len(pos))
        for a, b in wins:
            inf[a:b + 1] = 1.0
            for d in range(1, blend + 1):
                if a - d >= 0:
                    inf[a - d] = max(inf[a - d], 1 - d / (blend + 1))
                if b + d < len(inf):
                    inf[b + d] = max(inf[b + d], 1 - d / (blend + 1))
        prev = None
        for k, v in enumerate(inf):
            if v != prev or (k + 1 < len(inf) and inf[k + 1] != v):
                c.influence = float(v)
                c.keyframe_insert("influence", frame=k + f0)
            prev = v
    return held


def key_exposure(sc, plan_path):
    """Each shot's exposure from the set plan, held from the shot's first camera cut (the set file
    keeps only the last value it rendered with)."""
    plan = json.load(open(plan_path))
    base = plan["environment"].get("exposure", 0.0) or 0.0
    marks = sorted((m.frame, m.camera.name if m.camera else "") for m in sc.timeline_markers)
    vs = sc.view_settings
    vs.exposure = base
    vs.keyframe_insert("exposure", frame=1)
    for sh in plan["shots"]:
        start = max([f for f, c in marks if f <= sh["frame"]] or [1])
        vs.exposure = sh.get("exposure", base) or 0.0
        vs.keyframe_insert("exposure", frame=start)
    ad = sc.animation_data
    fcs = []
    if ad and ad.action:
        from bpy_extras import anim_utils
        cb = anim_utils.action_get_channelbag_for_slot(ad.action, ad.action_slot)
        fcs = [fc for fc in cb.fcurves if "exposure" in fc.data_path] if cb else []
    for fc in fcs:
        for kp in fc.keyframe_points:
            kp.interpolation = "CONSTANT"


def main():
    env, old_p, out = arg("--env"), arg("--old"), arg("--out")
    plan = json.load(open(arg("--plan", os.path.join(ROOT, "plans/storm.json"))))
    fr = arg("--frames", "1-480")
    f0, f1 = (int(x) for x in fr.split("-"))
    bpy.ops.wm.open_mainfile(filepath=env)
    sc = bpy.context.scene
    for n in ("Fire_Rig", "Storm_Rig"):
        o = bpy.data.objects.get(n)
        if o:
            bpy.data.objects.remove(o)
    fire_obs = free(sc.objects["Dragon_Fire"])
    storm_obs = free(sc.objects["Dragon_Storm"])
    log("set open", len(fire_obs), "fire parts,", len(storm_obs), "storm parts")
    frig, fsk = rig_fire(fire_obs, float(arg("--fire_voxel", 0.03)))
    log("fire rigged")
    srig, ssk = rig_storm(storm_obs, plan, float(arg("--storm_voxel", 0.03)))
    log("storm rigged")
    if arg("--tint", "1") == "1":
        storm_tint(storm_obs)
        log("storm tint on")

    ofire, ostorm = RR.Old(old_p, "fire"), RR.Old(old_p, "storm")
    fRM, sRM = RR.rig_rest(frig), RR.rig_rest(srig)
    # the old and new feet centred on the same spot
    feet_new = np.mean([fsk[n][0] for n in ("Front_Foot.L", "Front_Foot.R", "Hind_Foot.L", "Hind_Foot.R")], 0)
    feet_old = np.mean([ofire.rest[ofire.idx[n], :3, 3] for n in ("Front_Foot.L", "Front_Foot.R", "Hind_Foot.L", "Hind_Foot.R")], 0)
    shift = feet_new - feet_old
    shift[2] = 0.0
    log("feet shift", shift.round(2))
    toes = ["Front_Toes.L", "Front_Toes.R", "Hind_Toes.L", "Hind_Toes.R"]
    otoes_len = {n: np.linalg.norm(ofire.rest[ofire.idx[n], :3, 3] - ofire.rest[ofire.idx[n.replace("Toes", "Foot")], :3, 3])
                 for n in toes}
    report = {"frames": [], "feet_shift": shift.tolist()}
    lifts = []
    feet = ["Front_Foot.L", "Front_Foot.R", "Hind_Foot.L", "Hind_Foot.R"]
    foot_pos = {n: [] for n in feet}
    toe_pos = {n: [] for n in toes}
    for f in range(f0, f1 + 1):
        i = f - 1
        P = RR.pose_fire(ofire, fsk, fRM, i, shift)
        # ground: where the old dragon stood, the new lowest toe goes where the old lowest toe was
        old_low = min((ofire.world[i, ofire.idx[n]] @ np.array((0, otoes_len[n], 0, 1.0)))[2] for n in toes)
        new_low = RR.toe_low(P, fsk, toes)
        lift = 0.0
        if old_low < 30.0 + 0.15:
            lift = old_low - new_low
            P = RR.pose_fire(ofire, fsk, fRM, i, shift, lift=lift)
        lifts.append(lift)
        for n in feet:
            foot_pos[n].append(P[n][:3, 3])
        for n in toes:
            toe_pos[n].append((P[n] @ np.array((0, np.linalg.norm(fsk[n][1] - fsk[n][0]), 0, 1.0)))[:3])
        RR.key_pose(frig, P, f)
        S = RR.pose_storm(ostorm, ssk, sRM, i)
        RR.key_pose(srig, S, f)
        if f % 40 == 0:
            log("frame", f, "lift", round(lift, 3))
    held = pin_feet(frig, {n: np.array(v) for n, v in foot_pos.items()},
                    {n: np.array(v) for n, v in toe_pos.items()}, f0)
    report["feet_held"] = held
    log("feet held", held)
    report["lift_max"] = float(np.max(np.abs(lifts)))
    report["lift"] = [round(x, 4) for x in lifts]
    key_exposure(sc, arg("--env_plan", os.path.join(ROOT, "plans/env_dragon_peak.json")))
    sc.frame_set(f0)
    bpy.ops.wm.save_as_mainfile(filepath=out, compress=True)
    json.dump(report, open(out.replace(".blend", "_refit.json"), "w"))
    log("saved", out)


if __name__ == "__main__":
    main()
