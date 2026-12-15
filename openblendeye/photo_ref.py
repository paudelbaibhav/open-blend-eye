"""Photo reference loop: build a model from a real photo, and keep looking at the photo while you do.

Each round of the loop:

1. load the reference photo and cut out what is in front of the background (a mask), with
   optional colour groups (for a flower: petals, anthers, stem) so parts can be scored one by one
2. match the camera: search the camera's view direction, distance, roll and framing until the
   model's outline sits on the photo's outline as well as it can
3. render the gray model from that camera at the photo's size
4. write a side by side (photo | gray model | overlap) and a match score per group:
   overlap = both / either (intersection over union), plus how much of the photo the model
   misses and how much the model adds that the photo doesn't have

The images are for looking at, by whoever builds the model, every round: the score says how
close, the overlap image says where. Green = in both, red = in the photo only (model missing),
blue = in the model only (model too big there).

Nothing here depends on scipy or OpenCV: masks use numpy and Pillow only. The model outline is
drawn by projecting the mesh triangles through the Blender camera (the same maths Blender uses
for a perspective camera, sensor fit auto), so a camera search needs no render per step.

    from openblendeye import photo_ref
    ref = photo_ref.load_reference("photo.png", key="blue_sky", groups={...})
    cam = photo_ref.make_camera(scene, photo_ref.CamParams(...), ref.size)
    params, score = photo_ref.fit_camera(scene, cam, params, ref, {"all": names})
    photo_ref.write_round(scene, cam, ref, {"all": names, ...}, "out/round_1")
"""

import json
import math
import os
import time
from dataclasses import asdict, dataclass, replace

import numpy as np

try:  # the picture-only parts (cut_out, fill_holes) also run outside Blender
    import bpy
    from mathutils import Euler, Matrix, Vector
except ImportError:
    bpy = None
    Euler = Matrix = Vector = None
from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont

GREEN = (40, 170, 70)
RED = (220, 40, 40)
BLUE = (40, 90, 230)


# ----------------------------------------------------------------------------- masks

def _img(mask):
    return Image.fromarray((mask.astype(np.uint8) * 255), "L")


def _arr(img):
    return np.asarray(img) > 127


def dilate(mask, px):
    return _arr(_img(mask).filter(ImageFilter.MaxFilter(2 * px + 1))) if px > 0 else mask


def erode(mask, px):
    return _arr(_img(mask).filter(ImageFilter.MinFilter(2 * px + 1))) if px > 0 else mask


def close(mask, px):
    """Morphological closing: fills small gaps such as dark spots on a petal."""
    return erode(dilate(mask, px), px)


def open_(mask, px):
    """Morphological opening: removes specks and threads thinner than about 2*px."""
    return dilate(erode(mask, px), px)


def fill_holes(mask):
    """Fill every hole not connected to the image border."""
    h, w = mask.shape
    pad = Image.new("L", (w + 2, h + 2), 0)
    pad.paste(_img(mask), (1, 1))
    ImageDraw.floodfill(pad, (0, 0), 128)
    outside = np.asarray(pad)[1:-1, 1:-1] == 128
    return ~outside


def component_at(mask, seeds):
    """The connected piece(s) of the mask that contain any of the seed points (x, y)."""
    img = _img(mask).copy()
    for x, y in seeds:
        if mask[y, x]:
            ImageDraw.floodfill(img, (x, y), 128)
    return np.asarray(img) == 128


KEYS = {
    # Background is blue sky (and grey-blue cloud): keep pixels that are not bluer than they are red.
    "blue_sky": lambda rgb: (rgb[..., 0].astype(int) - rgb[..., 2].astype(int)) > 0,
    # Background is white or very light paper/studio.
    "white": lambda rgb: rgb.astype(int).min(axis=2) < 225,
}


def border_key(rgb, thresh=40.0):
    """Background is whatever colour fills the image border: keep pixels far from it."""
    edge = np.concatenate([rgb[0], rgb[-1], rgb[:, 0], rgb[:, -1]]).astype(float)
    med = np.median(edge, axis=0)
    return np.linalg.norm(rgb.astype(float) - med, axis=2) > thresh


@dataclass
class Reference:
    path: str
    rgb: np.ndarray          # H x W x 3 uint8
    mask: np.ndarray         # H x W bool, the subject
    groups: dict             # name -> H x W bool
    size: tuple              # (W, H)

    def scaled(self, factor):
        """A smaller copy for fast camera search."""
        w, h = max(1, round(self.size[0] * factor)), max(1, round(self.size[1] * factor))
        rs = lambda m: np.asarray(_img(m).resize((w, h), Image.BILINEAR)) > 127
        rgb = np.asarray(Image.fromarray(self.rgb).resize((w, h), Image.BILINEAR))
        return Reference(self.path, rgb, rs(self.mask), {k: rs(v) for k, v in self.groups.items()}, (w, h))


def load_reference(path, key="border", groups=None, clean_px=1, keep=None):
    """Load the photo and cut out the subject.

    key: "blue_sky", "white", "border" or a function rgb -> bool mask.
    groups: name -> function(rgb, mask) -> bool mask, for scoring parts on their own.
    clean_px: opening radius that removes specks of noise from the subject mask.
    keep: optional list of (x, y) seed points; only the pieces of the mask touching them are kept
          (drops blurred background objects).
    """
    rgb = np.asarray(Image.open(path).convert("RGB"))
    fn = border_key if key == "border" else KEYS.get(key, key)
    mask = fn(rgb)
    mask = open_(mask, clean_px)
    if keep:
        mask = component_at(mask, keep)
    mask = fill_holes(mask)
    g = {"all": mask}
    for name, gf in (groups or {}).items():
        g[name] = gf(rgb, mask) & mask
    return Reference(path, rgb, mask, g, (rgb.shape[1], rgb.shape[0]))


# ----------------------------------------------------------------------------- camera

@dataclass
class CamParams:
    """A camera orbiting a target: where it looks from, how far, how it is turned, how it frames."""
    target: tuple = (0.0, 0.0, 0.0)
    azimuth: float = 0.0       # degrees around world Z, 0 = looking along +Y (camera on -Y side)
    elevation: float = 0.0     # degrees, negative = camera below the target looking up
    distance: float = 1.0      # metres
    roll: float = 0.0          # degrees around the view direction
    lens: float = 50.0         # mm, 36 mm sensor
    shift_x: float = 0.0       # framing offset, fraction of the larger image side
    shift_y: float = 0.0

    def location(self):
        az, el = math.radians(self.azimuth), math.radians(self.elevation)
        d = Vector((math.sin(az) * math.cos(el), -math.cos(az) * math.cos(el), math.sin(el)))
        return Vector(self.target) + d * self.distance


def apply_camera(cam, p):
    cam.location = p.location()
    look = (Vector(p.target) - cam.location).to_track_quat("-Z", "Y").to_matrix().to_4x4()
    roll = Matrix.Rotation(math.radians(p.roll), 4, "Z")
    cam.rotation_euler = (look @ roll).to_euler()
    cam.data.lens = p.lens
    cam.data.sensor_fit = "AUTO"
    cam.data.sensor_width = 36.0
    cam.data.shift_x, cam.data.shift_y = p.shift_x, p.shift_y
    cam.data.clip_start = 0.001
    cam.data.clip_end = 100.0


def make_camera(scene, p, name="PhotoCamera"):
    if name in bpy.data.objects:
        cam = bpy.data.objects[name]
    else:
        cam = bpy.data.objects.new(name, bpy.data.cameras.new(name))
        scene.collection.objects.link(cam)
    apply_camera(cam, p)
    scene.camera = cam
    return cam


# ----------------------------------------------------------------------------- projection

def world_tris(ob):
    """World-space triangles of an evaluated object, as an (n, 3, 3) array."""
    dg = bpy.context.evaluated_depsgraph_get()
    ev = ob.evaluated_get(dg)
    me = ev.to_mesh()
    me.calc_loop_triangles()
    co = np.empty(len(me.vertices) * 3)
    me.vertices.foreach_get("co", co)
    co = co.reshape(-1, 3)
    tri = np.empty(len(me.loop_triangles) * 3, dtype=np.int64)
    me.loop_triangles.foreach_get("vertices", tri)
    tri = tri.reshape(-1, 3)
    M = np.array(ob.matrix_world)
    co = co @ M[:3, :3].T + M[:3, 3]
    ev.to_mesh_clear()
    return co[tri]


def project(cam, pts, size):
    """Project world points (n, 3) to pixel coords (n, 2) the way Blender's camera does."""
    w, h = size
    M = np.array(cam.matrix_world.inverted())
    pc = pts @ M[:3, :3].T + M[:3, 3]
    z = -pc[:, 2]
    z = np.where(z > 1e-6, z, 1e-6)
    big = max(w, h)
    f = cam.data.lens / cam.data.sensor_width * big
    x = w / 2 + f * pc[:, 0] / z - cam.data.shift_x * big
    y = h / 2 - f * pc[:, 1] / z + cam.data.shift_y * big
    return np.stack([x, y], axis=1)


def silhouette(cam, tris_list, size, supersample=1):
    """Fill the projected triangles of all given objects: the model's outline in the photo frame."""
    w, h = size
    s = supersample
    img = Image.new("L", (w * s, h * s), 0)
    d = ImageDraw.Draw(img)
    for tris in tris_list:
        if not len(tris):
            continue
        px = project(cam, tris.reshape(-1, 3), size).reshape(-1, 3, 2) * s
        for t in px:
            d.polygon([(t[0, 0], t[0, 1]), (t[1, 0], t[1, 1]), (t[2, 0], t[2, 1])], fill=255)
    if s > 1:
        img = img.resize((w, h), Image.BILINEAR)
    return np.asarray(img) > 127


def model_masks(scene, cam, groups, size, cache=None):
    """Silhouette per group of object names, plus 'all' if not given."""
    cache = {} if cache is None else cache
    out = {}
    for g, names in groups.items():
        tl = []
        for n in names:
            if n not in cache:
                cache[n] = world_tris(scene.objects[n])
            tl.append(cache[n])
        out[g] = silhouette(cam, tl, size)
    return out


# ----------------------------------------------------------------------------- scores and images

def score(photo, model):
    inter = np.logical_and(photo, model).sum()
    union = np.logical_or(photo, model).sum()
    p, m = photo.sum(), model.sum()
    return {"overlap": float(inter / union) if union else 1.0,
            "photo_missed": float((photo & ~model).sum() / p) if p else 0.0,
            "model_extra": float((model & ~photo).sum() / m) if m else 0.0,
            "photo_px": int(p), "model_px": int(m)}


def ignore_mask(ref, exclude, g):
    """Region left out when scoring group g: where the photo can't show that part (hidden behind another)."""
    ex = (exclude or {}).get(g)
    if ex is None:
        return None
    return ref.groups[ex] if isinstance(ex, str) else ex


def score_group(ref, g, model, exclude=None):
    ig = ignore_mask(ref, exclude, g)
    photo = ref.groups[g]
    if ig is not None:
        photo, model = photo & ~ig, model & ~ig
    return score(photo, model)


def overlap_image(ref_rgb, photo, model):
    """Photo washed out, then green where both have the subject, red photo only, blue model only."""
    base = (ref_rgb.astype(float) * 0.35 + 255 * 0.65).astype(np.uint8)
    out = base.copy()
    for m, c in ((photo & model, GREEN), (photo & ~model, RED), (~photo & model, BLUE)):
        out[m] = (np.array(c) * 0.75 + base[m] * 0.25).astype(np.uint8)
    edge = model & ~erode(model, 1)
    out[edge] = (20, 20, 20)
    return out


def _font(sz):
    for f in ("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
              "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"):
        if os.path.exists(f):
            return ImageFont.truetype(f, sz)
    return ImageFont.load_default()


def side_by_side(panels, labels, path, width=None):
    """Panels (arrays or images) next to each other, each with a label on top."""
    ims = [p if isinstance(p, Image.Image) else Image.fromarray(p) for p in panels]
    ims = [im.convert("RGB") for im in ims]
    h = ims[0].height
    ims = [im.resize((round(im.width * h / im.height), h)) for im in ims]
    pad, top = 10, 34
    W = sum(im.width for im in ims) + pad * (len(ims) + 1)
    out = Image.new("RGB", (W, h + top + pad), "white")
    d = ImageDraw.Draw(out)
    f = _font(max(14, h // 34))
    x = pad
    for im, lab in zip(ims, labels):
        out.paste(im, (x, top))
        d.text((x + 2, 7), lab, fill="black", font=f)
        x += im.width + pad
    if width and out.width > width:
        out = out.resize((width, round(out.height * width / out.width)), Image.LANCZOS)
    out.save(path, optimize=True)
    return out


def render_gray(scene, cam, size, path, color=(0.62, 0.62, 0.62), background=(0.93, 0.93, 0.93), hide=()):
    """Gray Workbench render from the matched camera at the photo's size."""
    r = scene.render
    keep = (r.engine, r.resolution_x, r.resolution_y, r.film_transparent, r.filepath, scene.camera)
    hidden = []
    for ob in scene.objects:
        if ob.type == "MESH" and (ob.name in hide) and not ob.hide_render:
            ob.hide_render = True
            hidden.append(ob)
    r.engine = "BLENDER_WORKBENCH"
    r.resolution_x, r.resolution_y = size
    r.resolution_percentage = 100
    r.pixel_aspect_x = r.pixel_aspect_y = 1
    r.film_transparent = False
    r.image_settings.file_format = "PNG"
    r.image_settings.color_mode = "RGB"
    scene.display.render_aa = "16"
    sh = scene.display.shading
    sh.light = "STUDIO"
    sh.show_xray = False                     # solid, even after a collision pass left x-ray on
    sh.color_type = "SINGLE"
    sh.single_color = color
    sh.show_cavity = True
    sh.cavity_type = "BOTH"
    sh.show_object_outline = False
    sh.background_type = "VIEWPORT"
    sh.background_color = background
    scene.camera = cam
    r.filepath = path
    bpy.ops.render.render(write_still=True)
    r.engine, r.resolution_x, r.resolution_y, r.film_transparent, r.filepath, scene.camera = keep
    for ob in hidden:
        ob.hide_render = False
    return np.asarray(Image.open(path).convert("RGB"))


# ----------------------------------------------------------------------------- camera search

def fit_camera(scene, cam, p, ref, groups, fit=("azimuth", "elevation", "distance", "roll", "shift_x", "shift_y"),
               steps=None, weights=None, rounds=6, scale=0.25, extra=None, log=None, exclude=None, penalty=None):
    """Coordinate search on the camera (and optional extra knobs) to raise the weighted overlap.

    groups: score group -> object names (the photo must have a group of the same name).
    weights: score group -> weight (default 1 each).
    extra: optional dict knob -> (getter, setter, step[, object names it changes]) for scene knobs
           searched with the camera, for example a turn of the model about its own axis, or a
           shape knob that rebuilds one part (then only that part's outline is redrawn).
    penalty: optional function () -> number taken off the score, for rules the photo can't see
             (for example parts that must not cut into each other).
    exclude: score group -> photo group name (or mask) left out of that group's score, for parts
             the photo can't show where another part covers them.
    Returns the best CamParams and its weighted overlap at full size of the search.
    """
    small = ref.scaled(scale)
    if exclude:
        exclude = {g: (e if isinstance(e, str) else small_mask(e, small.size)) for g, e in exclude.items()}
    weights = weights or {g: 1.0 for g in groups}
    steps = dict(steps or {})
    base_steps = {"azimuth": 6.0, "elevation": 6.0, "distance": p.distance * 0.1, "roll": 6.0,
                  "shift_x": 0.03, "shift_y": 0.03, "lens": p.lens * 0.1}
    for k in fit:
        steps.setdefault(k, base_steps[k])
    extra = extra or {}
    for k, e in extra.items():
        steps.setdefault(k, e[2])
    cache = {}

    def evaluate(q):
        apply_camera(cam, q)
        bpy.context.view_layer.update()
        mm = model_masks(scene, cam, groups, small.size, cache)
        tot = sum(weights[g] for g in groups)
        s = sum(weights[g] * score_group(small, g, mm[g], exclude)["overlap"] for g in groups) / tot
        return s - (penalty() if penalty else 0.0)

    def invalidate(k):
        names = extra[k][3] if len(extra[k]) > 3 else None
        if names is None:
            cache.clear()
        else:
            for n in names:
                cache.pop(n, None)

    def eval_extra(q, k, v):
        getter, setter = extra[k][:2]
        old = getter()
        setter(v)
        invalidate(k)
        bpy.context.view_layer.update()
        s = evaluate(q)
        return s, old

    best = evaluate(p)
    t0 = time.perf_counter()
    for rnd in range(rounds):
        improved = False
        for k in list(fit) + list(extra):
            for sign in (1, -1):
                while True:
                    if k in extra:
                        getter, setter = extra[k][:2]
                        old = getter()
                        s, _o = eval_extra(p, k, old + sign * steps[k])
                        if s > best + 1e-5 and getter() != old:
                            best, improved = s, True
                            continue
                        setter(old)
                        invalidate(k)
                        bpy.context.view_layer.update()
                        break
                    q = replace(p, **{k: getattr(p, k) + sign * steps[k]})
                    s = evaluate(q)
                    if s > best + 1e-5:
                        p, best, improved = q, s, True
                    else:
                        break
        if log:
            log(f"camera search pass {rnd + 1}: overlap {best:.3f} ({time.perf_counter() - t0:.1f} s)")
        if not improved:
            steps = {k: v / 2 for k, v in steps.items()}
    apply_camera(cam, p)
    bpy.context.view_layer.update()
    return p, best


# ----------------------------------------------------------------------------- one round

def small_mask(m, size):
    return np.asarray(_img(m).resize(size, Image.BILINEAR)) > 127


def write_round(scene, cam, ref, groups, out, params=None, hide_in_render=(), notes=None, width=1800, exclude=None):
    """Render the gray model from the matched camera and write the round's images and scores.

    Writes: gray.png (render at photo size), overlap.png, side_by_side.png
    (photo | gray model | overlap), per-group overlap images, and match.json.
    Returns the scores.
    """
    os.makedirs(out, exist_ok=True)
    bpy.context.view_layer.update()
    mm = model_masks(scene, cam, groups, ref.size)
    scores = {g: score_group(ref, g, mm[g], exclude) for g in groups}
    gray = render_gray(scene, cam, ref.size, os.path.join(out, "gray.png"), hide=hide_in_render)
    ov = overlap_image(ref.rgb, ref.groups["all"], mm["all"])
    Image.fromarray(ov).save(os.path.join(out, "overlap.png"), optimize=True)
    for g in groups:
        if g != "all":
            ig = ignore_mask(ref, exclude, g)
            pg, mg = (ref.groups[g], mm[g]) if ig is None else (ref.groups[g] & ~ig, mm[g] & ~ig)
            Image.fromarray(overlap_image(ref.rgb, pg, mg)).save(
                os.path.join(out, f"overlap_{g}.png"), optimize=True)
    s = scores["all"]["overlap"]
    side_by_side([ref.rgb, gray, ov], ["Photo", "Gray model, matched camera",
                                       f"Overlap {s:.0%}  green both, red photo only, blue model only"],
                 os.path.join(out, "side_by_side.png"), width=width)
    cp = {k: (list(v) if isinstance(v, tuple) else v) for k, v in asdict(params).items()} if params else None
    with open(os.path.join(out, "match.json"), "w") as f:
        json.dump({"photo": os.path.basename(ref.path), "size": list(ref.size), "scores": scores,
                   "camera": {"location": list(cam.location), "rotation_euler": list(cam.rotation_euler),
                              "lens": cam.data.lens, "shift": [cam.data.shift_x, cam.data.shift_y]},
                   "camera_params": cp, "notes": notes or []}, f, indent=2)
    return scores


# ----------------------------------------------------------------------------- lifting traced points

def lift(cam, size, pixels, depth):
    """Lift points traced on the photo (x, y pixels) into 3D, at a given distance in front of the camera.

    Use it for parts you trace by eye on the photo (a stem, a bud's axis): pick the depth from a
    part you already matched (for example the flower's base), plus how far behind or in front it sits.
    Returns world points (metres) on the camera rays through those pixels.
    """
    w, h = size
    big = max(w, h)
    f = cam.data.lens / cam.data.sensor_width * big
    M = np.array(cam.matrix_world)
    out = []
    for x, y in pixels:
        xc = (x - w / 2 + cam.data.shift_x * big) / f
        yc = -(y - h / 2 - cam.data.shift_y * big) / f
        pc = np.array([xc * depth, yc * depth, -depth])
        out.append(M[:3, :3] @ pc + M[:3, 3])
    return out


def depth_of(cam, point):
    """Distance in front of the camera (along its view direction) of a world point."""
    M = np.array(cam.matrix_world.inverted())
    return float(-(M[:3, :3] @ np.asarray(point) + M[:3, 3])[2])


# ----------------------------------------------------------------------------- landmarks

def blobs(mask, min_px=30):
    """Separate pieces of a mask: list of (centroid x, y, pixel count), biggest first."""
    work = mask.copy()
    out = []
    ys, xs = np.nonzero(work)
    while len(xs):
        piece = component_at(work, [(int(xs[0]), int(ys[0]))])
        n = int(piece.sum())
        if n >= min_px:
            py, px = np.nonzero(piece)
            out.append((float(px.mean()), float(py.mean()), n))
        work &= ~piece
        ys, xs = np.nonzero(work)
    return sorted(out, key=lambda b: -b[2])


def match_points(model_px, photo_px):
    """Best one-to-one pairing of model points to photo points (small sets): mean distance in pixels."""
    import itertools
    m, p = np.asarray(model_px, float), np.asarray(photo_px, float)
    d = np.linalg.norm(m[:, None, :] - p[None, :, :], axis=2)
    k = min(len(m), len(p))
    best = None
    rows = range(len(m))
    for cols in itertools.permutations(range(len(p)), k):
        for rsel in itertools.combinations(rows, k) if len(m) > k else [tuple(rows)]:
            s = sum(d[r, c] for r, c in zip(rsel, cols))
            if best is None or s < best[0]:
                best = (s, list(zip(rsel, cols)))
    return best[0] / k, best[1]


def fit_knobs(knobs, objective, rounds=6, log=None):
    """Coordinate search that raises objective() by turning knobs: name -> (getter, setter, step)."""
    steps = {k: v[2] for k, v in knobs.items()}
    best = objective()
    for rnd in range(rounds):
        improved = False
        for k, (get, set_) in ((k, v[:2]) for k, v in knobs.items()):
            for sign in (1, -1):
                while True:
                    old = get()
                    set_(old + sign * steps[k])
                    s = objective()
                    if s > best + 1e-6 and get() != old:
                        best, improved = s, True
                    else:
                        set_(old)
                        break
        if log:
            log(f"knob search pass {rnd + 1}: {best:.4f}")
        if not improved:
            steps = {k: v / 2 for k, v in steps.items()}
    return best
