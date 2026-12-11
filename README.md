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
