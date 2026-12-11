# Wooden chair: what the eye caught, loop by loop

The chair is built in `models/chair.py` from 17 separate parts: 4 legs (the back
legs run up as the back posts), a seat, 4 aprons, 3 stretchers, 2 back rails and
3 slats. `models/check_chair.py` runs the eye on it each loop:

- layout views (front, side, top, camera) with the grid
- collision check on every pair of parts: nothing may poke through
- joints: every part must touch the rest, so the chair is one piece with nothing floating
- floor: all four legs stand on the floor, nothing goes below it
- symmetry: every part on the left has a mirror twin on the right
- sizes against the target: seat height 45 cm, seat 44 x 42 cm, overall height 88 cm, within 5 mm
  (overall size measured from the images, seat from the seat part)

Each loop's full output is in `loop_N/` here (checks.txt is the short list).

## Loop 1: 2 problems

- Back left post pokes 12.5 mm into the seat.
- Back right post pokes 12.5 mm into the seat.

The first draft used a plain rectangle seat while the back legs run straight up
through its corners, so each post sat half inside the seat board. Overlap volume
39 cm3 per post, shown red in `loop_1/collide/0001/`.
Everything else passed: one piece, all legs on the floor, symmetric, every size on target.

Change: the seat outline now steps in around each back post (a 4 x 4 cm notch at each back corner).

The very first run also flagged a 0.6 mm poke at the front left leg. That was the
eye's own mistake, not the chair: a ray crossing the seam between two triangles was
counted twice, so a point just under the seat looked inside it (the right leg, the
same shape, read clean). Fixed in `openblendeye/collide.py`; a point that sits on
the other part's surface now also counts as touching, not inside.

## Loop 2: 1 problem

- Back right post: the seat pokes 0.6 mm into it, at the inside corner of the notch.

The small rounding (bevel) on the seat's edges was also applied to the inside
corners of the new notches. Rounding an inside corner adds a sliver of wood, and that
sliver went into the post's own rounded edge. The left post has the same sliver; its
sample points landed just under the 0.5 mm limit, so only the right one was flagged.

Change: the seat now rounds only its outside edges (bevel by edge weight, set on convex edges only).

## Loop 3: no problems

- Nothing pokes through. Back posts and seat now touch.
- All 17 parts join into one piece.
- All 4 legs stand on the floor within 0.5 mm.
- Left and right mirror each other within 1 mm.
- Overall 44.1 x 42.0 x 88.1 cm from the images (target 44 x 42 x 88; the extra
  1 mm is the image's pixel size). Seat top 45.0 cm, seat 44.0 x 42.0 cm.

The chair is done. One eye run takes about 2 s on the CPU, including loading Blender.

## Planted mistakes

`tests/test_chair.py` checks that the checks themselves work: it lifts a front
leg 3 mm, pushes a slat 4 mm into the top rail and moves an apron 6 mm sideways.
The eye finds the leg 3.0 mm off the floor, the slat 4.0 mm into the rail and the
broken symmetry, and the clean chair shows nothing.

## Preview

`preview.png` is a Cycles render on the CPU (1200 x 900, 64 samples, denoised,
about 37 s on 4 cores) from `models/render_chair.py`.
