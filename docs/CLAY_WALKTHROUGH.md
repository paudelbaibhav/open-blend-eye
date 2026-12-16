# Clay walkthrough: building a creature as one solid body (step 37)

This is how OpenBlendEye now builds a creature from a turnaround sheet, the way a studio sculptor
blocks one in: one lump of clay, masses melted into it, thin parts seated in it, paint read off its
shape, and every round judged against the drawing. It works for any animal-like creature; the fire
dragon was the first.

## 1. Trace the sheet (`models/clay_dragon.py`, top)

Read the sheet's side view in pixels: the torso as stations (x, top, bottom, half-width), the tail,
the neck centre line with its widths, each leg's joints (shoulder, elbow, wrist, ankle, toe tip,
plus how far out to the side), the wing (root, elbow, wrist, finger tips). `W(x, y, lat)` turns a
sheet pixel into metres with one ruler (0.016 m per px), snout toward -Y, ground at z = 0.

## 2. Block in one body (`openblendeye/clay.py`)

`Clay` is a voxel field. Every mass is a signed distance shape (ball, ellipsoid, round cone, tube
along a curve, stations along a spine) blended in with a smooth union, so masses melt together with
no seam. `mesh()` runs marching cubes and returns one closed skin, each vertex labelled with the mass
it came from, and drops floating crumbs.

- The torso is two rows of stations: a wide upper row (back, shoulders) and a narrower lower row
  (ribcage floor, breastbone). One row of round stations makes a barrel, the pot-belly look.
- The head is sculpted in the same clay: cranium, a wedge snout that narrows and flattens toward
  the nose, cheekbones, jaw muscles, a hard brow ridge that overhangs the eye, carved sockets and a
  mouth line that falls toward the hinge (rising, it reads as a smile).

## 3. Anatomy kits (`openblendeye/anatomy.py`)

Muscles placed on bones the way real animals carry them, in each bone's own frame (out, along,
front): a lion-style foreleg (scapula, deltoid, triceps, biceps, forearm thick to the paw), a
digitigrade hind leg (glute, quad, hamstring, calf, shin, hock), the arm a wing grows from (flight
muscle, upper arm, forearm, elbow and wrist knuckles), an S-curved neck with side muscles, a tapering
tail. Muscle grows slower than the limb (size ** 0.6), or it swells into slabs.

## 4. Thin parts (`openblendeye/parts.py`)

What clay can't hold sharp: horns (graded from root to tip, UV v along the horn), blade spikes along
the spine, hooked claws, teeth, wing fingers, membrane panels (fans with a scalloped edge, a Coons
patch from the arm to the flank). They are seated a little into the clay surface.

## 5. Paint from shape (`openblendeye/clay_paint.py`)

Per-vertex attributes from the mesh: cavity (creases dark, convex tops lit), belly (the ventral zone
from the spine curve), seg and around (continuous arc length and angle around the spine) for chevron
belly plates, each lit at its front and shaded where the next overlaps. Scales are Voronoi cells
(finer on the head) with a rim light. The membrane is painted from its UVs: dark near the bones,
lighter toward the free edge, veins.

## 6. Judge it (every round)

1. **Trace overlay** (`models/trace_overlay.py MODEL_mesh.npz out.png`): our outline drawn straight
   into the sheet's side and front views with the same ruler. No fitting, so it shows exactly what is
   too long, too low or too far forward. Do this first.
2. **Close-ups** (`models/clay_closeup.py --center X,Y,Z --radius R`): face, chest, shoulders. The
   whole-body eyes can't see a smile, stair-stepped plates or crumbs.
3. **The eyes**: `body_views.py`, `body_eye_pairs.py`, `python -m openblendeye.body_eye` (proportion,
   outline, colour picker, lines), and the look nets on the Acer (`body_nets_acer.sh`).
4. Rank what's wrong by how much it costs the look, fix the top three, go again.

## 7. The outline trim (a tool, off by default)

`Clay.outline_trim()` with `openblendeye/sheet_outline.py` shaves clay that pokes outside the sheet's
outline (smooth, with a depth limit). It matched outlines but left flat slabs on round shoulders,
so it is off (`"trim": 0`); fix the masses using the overlay instead.

## 8. Hard edges (`openblendeye/clay.py`, round 2)

Smooth unions of round masses always read as a soft vinyl toy. Four tools cut real edges into the clay:

- `Clay.polytope(name, planes, centre, radius)`: a convex block from a list of (point, normal) planes,
  added or carved. Its faces meet at real edges. Every block needs planes on all sides, or it runs off
  as a slab (an open brow block made a helmet on the skull).
- `Clay.chisel(point, normal, radius)`: one flat cut, bounded to a disc. Good for a small facet (the
  nose top, the jaw floor). A wide chisel on a round mass leaves a ring at its rim, so build big planes
  as polytopes instead.
- `Clay.groove(a, b, width)`: a capsule carve, for a hard line such as the lip.
- `Clay.seams(names, depth, width, pairs=...)`: a soft valley wherever two labelled masses meet, so a
  limb reads as its own form against the body. `pairs` picks which meetings crease. Inside one limb
  the seams drew rings on the thigh, so the dragon creases only limb against body (`seam_in` 0).

The fire head uses them for a wedge snout that tapers to the nose, a brow ledge with an angry V and a
chamfered outer corner, a cheekbone keel and a lip line (`hard_planes` in `models/clay_dragon.py`).

## 9. Skin break-up (`openblendeye/clay_paint.py`)

Two knobs keep the scale sheet from looking tiled: `warp` bends the scale grid with low noise, so rows
curve and sizes vary, and `mott` paints large darker and warmer patches over it.

## 10. The sculpt pass (`openblendeye/sculpt.py`, round 3)

A sculptor goes over the blocked body with a muscle brush. `muscle_pass(V, F, names, muscles)` does that
on the finished mesh from the labels alone, so it works on any creature: each muscle gets its long axis
from its own vertices, a bulge brush (full belly, pinched at both ends) and shallow fibre grooves along
that axis. Deep fibres (18 mm) painted as dark slashes, like scars; bulge-led with light fibres reads as
muscle (`sculpt` 2.5, `fibre_d` 0.5).

Scale relief: `P["relief"]` in `clay_paint.py` turns the scale and plate pattern into real displacement
on a subdivided body (`p_relief` 0.006 m, `relief_sub` 1): domed scales rising from their seams, belly
plates as shingles. The hide catches light and casts small shadows instead of being only painted.

## Run it

```
python models/clay_dragon.py --out dragon.blend --knobs '{"voxel":0.011}'
python models/trace_overlay.py dragon_mesh.npz overlay.png
python models/body_views.py --blend dragon.blend --out v --size 900 --samples 48 --clay
python models/clay_compare.py cmp.png "new:v/renders" "clay:v/clay"
python models/body_eye_pairs.py v/renders examples/fire_body/pairs/NAME
python -m openblendeye.body_eye examples/fire_body/pairs/NAME
```
