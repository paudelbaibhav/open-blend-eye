# OpenBlendEye design

Status: plan. Nothing described here is built yet.

## The problem

Claude can write `bpy` code, but `bpy` was made for people sitting in front of Blender. From a script, five things get in the way:

1. **It is blind.** A script changes the scene and gets no picture back. Claude cannot see what it made, so mistakes go unnoticed.
2. **Operators depend on context.** Many `bpy.ops` calls need a particular mode, editor or selection. From a script they fail, or run and silently do nothing.
3. **Organic shapes are hard in code.** Creatures, cloth and faces are easy to sculpt by eye and hard to describe with coordinates alone.
4. **Rigging and weights are fiddly.** Bone placement and weight painting are usually judged by looking at the result while posing.
5. **The API drifts.** Names and behaviour change between Blender versions, so code that worked last year breaks.

## The principle: measure, don't guess

A picture alone is not enough. Claude needs a precise, numbered view of the scene, with data behind every pixel, so it can calculate what is there instead of guessing. The goal is a platform where Claude writes code, measures the result and corrects it until the numbers match the target.

## Four pillars

### 1. An animator's layout

For any frame, render four views:

- front, side and top, as orthographic cameras with a fixed scale, so one grid cell is a known number of Blender units;
- the shot camera, with a pixel grid.

Each view gets a numbered grid overlay (columns and rows labelled, like a map), so Claude and a person can both say "the wing tip is at C7 in the side view".

Output per frame: `views/<frame>/{front,side,top,camera}.png` plus `views/<frame>/layout.json` with each camera's position, scale and grid spacing.

### 2. Data under every pixel

Render the shot camera to a multilayer OpenEXR with these passes:

- **Depth** (Z pass): distance from camera for every pixel.
- **Normal**: surface direction for every pixel.
- **Object and material index** (IndexOB, IndexMA) and **Cryptomatte**: which object and material each pixel belongs to.
- **Bone ownership**: Blender has no built-in bone pass. Plan: write each vertex's dominant bone (from its vertex group weights) into a colour attribute and render it through an AOV.

A small query tool reads the EXR and answers questions such as "what is at pixel (812, 430)?" with object, material, bone, depth and normal, as JSON.

### 3. Numbers on the motion

For every frame, export `motion/<frame>.json` with:

- each bone's head and tail in world space (`armature.matrix_world @ pose_bone.head`);
- each bone's position in the shot camera's frame, from `bpy_extras.object_utils.world_to_camera_view`, converted to pixels;
- object locations and bounding boxes.

On top of the tracks, run checks an animator would do by eye:

- **arcs**: does a moving joint follow a smooth curve?
- **spacing**: distance travelled per frame, to see eases and holds;
- **foot sliding**: a foot that is in contact with the ground but still moving sideways;
- **interpenetration**: meshes passing through each other, using `mathutils.bvhtree.BVHTree` overlap tests on the evaluated meshes.

Each check reports frame numbers, object or bone names and an amount, so the fix can be calculated.

### 4. The loop

1. Claude writes or edits `bpy` code.
2. The runner executes it headless (`blender -b -P`), captures errors and logs.
3. The eye produces the layout views, pixel data and motion JSON.
4. A compare step measures the result against a target (positions, poses, timings, framing) and lists the differences.
5. Claude corrects the code and repeats until the differences are within tolerance.

A target is a JSON file: for example "frame 48, fire dragon head at camera pixel (900, 300) ± 10 px, wing span 6 m ± 0.2".

## The full eye: what Claude can see

The eye is built in three layers. Every item works for any scene (a person walking, a car, a cup on a table), not only dragons. Each image comes with a short text report holding the exact numbers, so Claude never has to read values off a picture.

### See: what the scene looks like

- **Four views**: front, side, top and the shot camera, each with a numbered grid (see pillar 1).
- **Silhouette**: the shot in pure black and white. If a pose doesn't read as a clear shape, it doesn't work.
- **Onion skin and motion trails**: faint copies of the frames before and after, plus lines tracing the path of hands, feet or wing tips, so you can see how smoothly something moves.
- **Contact sheet**: many frames of the whole shot laid out on one image, so the eye sees time, not just one moment.
- **Camera guides**: safe areas (the part of the frame that won't get cut off), rule-of-thirds lines and the lens size, so framing is measured.

### Measure: the numbers behind the picture

- **Grid**: every point can be named by its cell, like a map.
- **Data under every pixel**: how far away it is, which way the surface faces, and which object and bone it belongs to (see pillar 2).
- **Scale reference**: a human-sized dummy or ruler in the scene, so Claude knows how big things really are.
- **Contact and collision map**: red where things pass through each other, green where a foot or object truly touches the ground.
- **Stretch heatmap**: colours showing where a mesh stretches or squashes too much when it moves, such as a bad elbow or knee.
- **Curve graphs**: the animation curves drawn as images, showing speed over time: where something speeds up, slows down or holds still.

### Compare: what changed

- **Before and after**: a difference image showing exactly what changed since the last version, so every fix can be checked.
- **Number report**: the same comparison as numbers, for the loop in pillar 4.

## Handling context and version drift

- Prefer `bpy.data` and direct property access over `bpy.ops`. Most scene building can be done without operators.
- Where an operator is unavoidable, wrap it with `bpy.context.temp_override` and set the needed mode first, then check that the scene actually changed. A silent no-op becomes an error.
- Record `bpy.app.version` in every report, and keep version-specific code behind small helper functions so a change in Blender is fixed in one place.
- Keep a short list of known API differences per Blender version in the repo.

## Organic shapes and rigging

These are not solved by code alone. The plan is to lean on the measuring tools: build from simple primitives, modifiers and curves, then use the grid views and pixel data to check proportions against reference. For rigs, the motion checks and bone ownership pass show bad weights (a pixel owned by the wrong bone, a limb that pinches when posed) as numbers instead of something only visible by eye.

## First milestones

1. **Runner**: run a `bpy` script headless and return logs, errors and Blender version as JSON.
2. **Layout views**: four gridded views and `layout.json` for a chosen frame.
3. **Pixel data**: EXR passes and the pixel query tool.
4. **Motion export and checks**: per-frame bone tracks, arcs, spacing, foot sliding, interpenetration.
5. **Targets and compare**: target JSON format and a difference report.
6. **The loop** working end to end on a small test scene.

## First test project

A 20 second fight between a storm dragon and a fire dragon, from the existing storyboard. It exercises everything above: two rigged creatures, wing and tail motion, contact between bodies, and camera framing that has to match the storyboard.
