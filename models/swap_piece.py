"""Copy one separate piece (e.g. Fire_Dragon_Crown) from another .blend into a head, replacing its own
(build log step 31: the old crown came back after the frill rows lost on the look-alike eye).

    python models/swap_piece.py --from donor.blend --into head.blend --piece Fire_Dragon_Crown --out out.blend
"""
import sys


def arg(name, default=None):
    return sys.argv[sys.argv.index(name) + 1] if name in sys.argv else default


def main():
    import bpy
    src, dst, piece, out = arg("--from"), arg("--into"), arg("--piece", "Fire_Dragon_Crown"), arg("--out")
    bpy.ops.wm.open_mainfile(filepath=dst, load_ui=False)
    old = bpy.data.objects[piece]
    cols = list(old.users_collection)
    mats = [m.name for m in old.data.materials if m]
    bpy.data.objects.remove(old, do_unlink=True)
    with bpy.data.libraries.load(src, link=False) as (a, b):
        b.objects = [piece]
    ob = b.objects[0]
    for c in cols:
        c.objects.link(ob)
    for m in ob.modifiers:
        if m.type == "ARMATURE":
            m.object = bpy.data.objects["Fire_Rig"]
    for i, m in enumerate(ob.data.materials):     # reuse the head's own material, drop the copy
        base = m.name.rsplit(".", 1)[0] if m else None
        if base in mats and m.name != base:
            ob.data.materials[i] = bpy.data.materials[base]
            if m.users == 0:
                bpy.data.materials.remove(m)
    bpy.ops.wm.save_as_mainfile(filepath=out)
    print("swapped", piece, len(ob.data.vertices), "verts")


if __name__ == "__main__":
    main()
