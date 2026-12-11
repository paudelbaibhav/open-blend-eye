# OpenBlendEye

Giving Claude eyes in Blender: tools that let Claude build, see and correct Blender scenes through bpy.

See [DESIGN.md](DESIGN.md) for the design plan.

## The empty canvas eye (first piece)

For one frame it renders four cheap Workbench previews, flat grey and low resolution, that run on a plain CPU with no GPU:

- **front, side and top**: orthographic cameras whose edges sit on grid lines, so one cell is a known number of metres;
- **camera**: the scene's shot camera with a pixel grid.

Every image gets a numbered grid like a map (columns A, B, C left to right, rows 1, 2, 3 top to bottom) with the world coordinates on the edges. Next to the images it writes:

- `layout.json`: each camera's position, rotation, scale, units per pixel, grid spacing and where cell A1 sits, plus each object's box and the cells it covers, and what was measured from the pixels;
- `report.txt`: the same numbers as short text.

Output goes to `<out>/views/<frame>/{front,side,top,camera}.png`, `layout.json` and `report.txt`, plus a small `<view>_mask.png` per view (white where something is drawn) used for comparing. When you pass several frames, every frame uses the same cameras and grid.

### Run it

```bash
python3.13 -m venv .venv && . .venv/bin/activate
pip install -r requirements.txt
# Linux without a desktop also needs Mesa's software OpenGL:
sudo apt-get install -y libegl1 libegl-mesa0 libgl1-mesa-dri libxkbcommon0 libsm6 libxi6 libxxf86vm1

python -m openblendeye.layout --blend myscene.blend --frame 1 --out out
python -m openblendeye.layout --test-cube --out out      # built-in test scene
python -m openblendeye.layout --blend myscene.blend --frame 1 24 --out out   # two frames, same grid
```

Inside a normal Blender install it also runs as `blender -b myscene.blend -P openblendeye/layout.py -- --out out`.

Options: `--size` (pixels of each orthographic view, default 480), `--cells` (about how many cells across, default 12), `--camera-width` (default 640) and `--camera-cell` (pixels per camera cell, default 40).

### Test

```bash
python tests/test_cube.py
```

It builds a 1.37 m cube centred at (2.11, -0.93, 0.685), renders the four views and checks what the eye measured from the pixels against the true numbers. Every edge must be within one pixel (about 8 mm here) and the grid cells read from the images must match the cells worked out from the scene. The latest result, images and JSON are in [examples/cube/views/0001](examples/cube/views/0001), see [test_result.txt](examples/cube/views/0001/test_result.txt).

On the cloud test machine (4 CPU cores, no GPU, Blender 5.3.1) all four previews took about 1 second, and the whole run including loading Blender under 2 seconds.

## Before and after: did something move?

`openblendeye/compare.py` compares two frames from the same run:

```bash
python -m openblendeye.layout --blend myscene.blend --frame 1 24 --out out
python -m openblendeye.compare out/views/0001 out/views/0024 --out out/diff/0001_0024
```

For each view it writes a difference image (red = only before, green = only after, grey = both, with an arrow from the old centre to the new one), plus `diff.json` and `diff_report.txt` with the move in metres and the turn in degrees measured from the pixels, and the same move from the scene data as a check. A square shape can't show turns that are 90 degrees apart.

### Test

```bash
python tests/test_moving_box.py
```

The 1.37 m cube starts at (2.11, -0.93, 0.685) on frame 1 and is keyframed to (-0.84, 1.27, 1.185), turned 30 degrees about Z, on frame 24. The test passes when the move on every axis is within one pixel and the turn within one degree. The latest run measured X -2.949 m (true -2.950), Y +2.200 m, Z +0.500 m and a 30.0 degree turn; both frames and the compare took about 1.5 seconds on CPU. Results: [examples/moving_box/diff/0001_0024](examples/moving_box/diff/0001_0024), see [test_result.txt](examples/moving_box/diff/0001_0024/test_result.txt).

## Contact and collision: what touches, what pokes through

`openblendeye/collide.py` checks every pair of mesh objects on every frame:

1. **Box check:** pairs whose bounding boxes are further apart than the tolerance (1 mm by default) are skipped.
2. **Face check:** the rest get a BVH tree of each evaluated mesh. Points on one object (its corners and points along its edges) are tested inside or outside the other, which gives how deep it pokes in, and their nearest distance gives the gap.
3. **Edge check:** every edge of one object is cast against the other's faces, so an edge running inside the other object is caught even when no corner is inside, such as two thin bars crossing in an X. Where edges of both objects run inside each other, the depth is the distance between those two edges (how far one must move to clear the other). Edge-to-edge distances also give the exact gap for pairs that are close but apart.

Each pair is reported as **apart**, **touching** (surfaces meet within the tolerance) or **poke-through**, per frame, with the depth and the deepest point. For the frame with the deepest poke-through it draws front, top and camera views with a grid: objects see-through grey, touching objects amber, and the overlap volume in solid red, with its volume and box in the report.

```bash
python -m openblendeye.collide --blend myscene.blend --frames 1 24 --out out
```

Output: `out/collide/collide_report.txt`, `collide.json` and `out/collide/<frame>/{front,top,camera}.png`.

### Test

```bash
python tests/test_collision.py
```

Three pairs of boxes: two 0.5 m apart, two touching face to face, and a 1 m Poker sliding into a 2 m Wall (0.2 m gap on frame 1, touching on frame 12, 0.3 m deep on frame 24). The latest run found the poke-through on frames 13 to 24 with every depth within 1 mm (0.300 m on frame 24, overlap volume 0.300 m³), called the face-to-face pair touching, and raised no false alarms on the other 12 pairs. The check took about 0.5 ms per frame and the marked images about 1 second. Results: [examples/collision/collide](examples/collision/collide), see [test_result.txt](examples/collision/collide/test_result.txt).

## Motion: speed, pops and foot sliding

`openblendeye/motion.py` records every bone's head and tail in world space on every frame and works out:

- **speed** per bone per frame (metres per second), drawn as a speed graph;
- **pops**: a frame where a point jumps off its own path. Each position is compared with the smooth curve through the two frames on each side; a big miss is flagged on that exact frame, with roughly how far it jumped (default threshold 1 cm);
- **foot sliding**: bones named foot, toe, heel or ball (or `--feet`) count as planted when they are within 5 cm of the floor and not lifting or landing. Any sideways movement while planted is flagged per frame, with the amount (default threshold 2 mm a frame).

```bash
python -m openblendeye.motion --blend myscene.blend --frames 1 60 --out out
```

Output: `out/motion/motion_report.txt`, `motion.json` (tracks, speeds, flags) and `speed_graph.png` (planted frames grey, sliding orange, pops red).

### Test

```bash
python tests/test_motion.py
```

A rig with three bones keyed on every frame from formulas: a Foot that is planted, swings, slides 1 cm a frame on frames 30 to 34 while planted, swings and plants again; a Hand waving with an 8 cm pop on frame 45; and a Head with a gentle bob as the clean control. The latest run flagged the slide on frames 30 to 34 (5.0 cm in total) and the pop on frame 45 (8.0 cm), matched the known speed on every frame to within 0.01 mm/s, and raised no false alarms. The motion eye took about 0.05 seconds for 60 frames. Results: [examples/motion/motion](examples/motion/motion), see [test_result.txt](examples/motion/motion/test_result.txt).

### Edge crossing test

```bash
python tests/test_edge_cross.py
```

Two thin bars turned 45 degrees about their length cross in an X, with the bottom edge of one 2 cm below the top edge of the other and no corner inside the other bar. A second X is tilted so the edges clear by 4.7 mm, and two boxes touch face to face. The latest run found the X as a poke-through 20.0 mm deep (overlap 5.33 cm³, matching the true 5.33), called the near miss apart with a 4.70 mm gap and the boxes touching, with no false alarms; the point check alone, before this fix, read the X as 0 mm. Checking all 15 pairs took about 1 ms. Results: [examples/edge_cross/collide](examples/edge_cross/collide), see [test_result.txt](examples/edge_cross/collide/test_result.txt).

## First model: a wooden chair, checked by the eye in a loop

![Chair preview](examples/chair/preview.png)

`models/chair.py` builds a simple wooden chair from 17 parts (legs running up into back posts, seat, aprons, stretchers, back rails and slats) to target sizes: seat height 45 cm, seat 44 x 42 cm, overall height 88 cm. `models/check_chair.py` runs the eye on it and lists every problem: parts poking through each other, parts that float or don't join the rest, legs off the floor, left and right not mirroring, and sizes off target (overall size read from the gridded images).

```bash
python models/check_chair.py --out out/chair      # exit code 0 when nothing is flagged
python models/render_chair.py --out out/chair.png  # Cycles on the CPU, about 40 s at 1200 x 900
python tests/test_chair.py                         # clean chair passes, planted mistakes are caught
```

It took three loops. Loop 1 found both back posts 12.5 mm inside a plain rectangle seat, so the seat was notched around them. Loop 2 found the seat's rounded inside corners pushing 0.6 mm into a post, so only outside edges are rounded now. Loop 3 came back clean. The first run also showed the eye a mistake of its own (a ray crossing a triangle seam counted twice), fixed in `collide.py`. The full log is [examples/chair/LOG.md](examples/chair/LOG.md), with each loop's output beside it and a [before and after](examples/chair/before_after.png).

## Second model: a bicycle, gray, checked by the eye in rounds

![Bicycle preview](examples/bicycle/preview.png)

`models/bicycle.py` builds a realistic adult bicycle as a gray model from 28 parts: welded diamond frame, fork, headset, stem, drop bar, seatpost, saddle, 700c wheels with hubs, rims, tyres and laced spokes (front radial, rear 3-cross), bottom bracket, cranks, chainring, cog, a 96-link chain that closes exactly on both sprockets, and pedals. `models/check_bicycle.py` checks alignment (tyres on the floor, wheels round, true and in the frame plane), collisions on all 378 part pairs, 34 joints that must touch, 24 minimum clearances, symmetry, and 16 sizes against real bike geometry.

```
python models/check_bicycle.py --out out/bicycle     # exit code 0 when nothing is flagged, about 2 min
python models/render_bicycle.py --out out/bike.png   # gray Workbench preview, a few seconds
```

It took three rounds. Round 1 found the tyres built inside out (sitting inside the rims, off the floor, wheel 632 mm instead of 676), three tube ends poking into the headset, bottom bracket and front hub, a thin leftover disk that broke the frame's symmetry, and a bar 0.7 mm too wide. Round 2 found the tyre profile still crossing itself and both tyres too close to the fork crown and chainstays. Round 3 came back clean. The bike also showed the eye four mistakes of its own (overlapping chain pieces, too fine roundness slices, axis read from box centres, a seatpost with too few rings), fixed in the tools. The full log is [examples/bicycle/LOG.md](examples/bicycle/LOG.md), with each round's output beside it and a [before and after](examples/bicycle/before_after.png).
