# OBE Dragon Skin

The first add-on of the OpenBlendEye bundle: skin for a rigged creature, built by script from
Blender's own nodes, so it is light, changeable and needs no image files.

**What it gives a creature**

- **Scales** (`OBE Dragon Scales` node group): Voronoi scales in a space that runs along the body,
  each one a dome that lifts toward the tail, its own shade, dark gaps between them, and cracks in
  the gaps that can glow (broken up by noise so they don't glow everywhere), plus thin veins inside
  the scales. Inputs: size, stretch, rotation (0 for loose rounded scales, 45 degrees for the diamond
  grid of a snake), randomness, tilt, gap, colour, edge colour, rim light, variation, crack width,
  crack colour, crack glow, crack breakup, veins, seed. Outputs: colour, height (for bump), gap,
  crack, emission, roughness.
- **Belly plates** (`OBE Belly Plates`): wide plates across the belly, each overlapping the next,
  straight or in chevrons.
- **Eyes** (`OBE Creature Eye`): iris with a glow, slit pupil, dark rim, drawn on the skin from an
  eye map (our meshes have no eyeballs, so the eye is a shader mask under the brow).
- **Horns and antlers**: dark root to light tip with growth rings.
- **Wing membranes**: thin, a little see-through, with veins.
- **Fur strands** (`fur.py`): hair strands on their own Curves object that ride the rig, scattered in
  the rest pose so the roots never jump, grown along the body's flow and shaped by Blender's own
  Essentials hair node groups (Hair Curves Noise, Clump, Frizz).
- **Glow** (`glow.py`): a compositor Bloom, since EEVEE in Blender 4.2+ has no bloom setting.
- **Bake** (`bake.py`): colour and glow to image textures on the paint atlas, for a weak GPU or a
  game engine.

**How the scales follow the body: the spine UV.** A general unwrap cuts the body into pieces and
scales come out different sizes on each, turned every which way. `spine_uv.py` makes a UV from the
rig itself: u runs along the bone chains from nose to tail, v runs round the body, both in metres,
so a scale is the same size everywhere and always points down the body. Legs, wings and whiskers get
their own chains. It needs a `part` and `main_bone` attribute on the mesh (our rigging script
writes both). The seam runs down the belly, under the belly plates. `atlas_uv.py` then makes a
normal packed atlas ("UVMap") for painting and baking, cut along the same seams and unwrapped with
Blender's Minimum Stretch (conformal where Minimum Stretch can't solve an island).

**Presets** (`materials.py`): `FIRE` (red scales, glowing orange cracks, orange belly, brown horns,
red-orange wings) and `STORM` (blue diamond scales, white-gray belly, gold antlers, light blue
whiskers, white fur).

**Use it**

- In Blender (4.2 or newer): install the folder as an extension, select the creature's mesh (parented
  to its rig) and pick Object > OBE Dragon Skin > Dress Dragon > Fire or Storm. Add Glow puts the
  bloom in the compositor.
- From Python (`bpy`): `setup.dress(ob, rig, materials.FIRE)`, then `fur.add_fur(...)` and
  `glow.add_bloom(scene)`. `models/lookdev.py` does it all on the dragon fight.

**Borrowed, with thanks**

- Blender's 3D Print Toolbox (GPL, the Blender Foundation) for the mesh cleanup (`cleanup.py`
  imports it; it is not copied here).
- Blender's Essentials hair node groups (shipped with Blender) for shaping the fur.
- Blender's Minimum Stretch unwrap (built in since 4.3) for the atlas.
- We looked at Mio3 UV for the unwrap; the spine UV made it unnecessary.

Everything else here is our own code. Blender add-ons are GPL, so this one is GPL-3.0-or-later.

## Fire Head Details (build log step 29)

Object > OBE Dragon Skin > Fire Head Details, after Dress Dragon > Fire. It gives the head the close-up
sheet's look: deeper red head skin, dark brown horns, a slightly shorter and deeper snout, a red mouth
inside, 46 ivory teeth with fangs, and a crown of blade spikes with cheek frills. Each step was kept
only because it raised the look-alike score of the head views (26% to 45%). From a script:
`python models/fire_head.py --blend IN.blend --out OUT.blend [--steps colour,horn,snout,mouth,teeth,crown]`.


## Companion add-ons (build log step 30)

Three free add-ons from Blender's own extensions site, all GPL and all bundled with Blender until 4.1,
are part of the bundle's toolkit. They are installed, not copied (`companions.py` lists them, what we
use each for and their operators; `companions.status()` says which are switched on):

- **VDM Brush Baker** (Robin Hohnsbeen): bake our own stamp brushes, such as one scale, a horn ridge
  or a brow plate, from a sculpted plane, so the hand presses a whole shape in one dab.
- **LoopTools** (community): relax, space, circle and flatten loops for edge-flow cleanup.
- **Bool Tool** (Nika Kutsniashvili): quick boolean cuts and joins for hard-surface parts.

Install once: `blender --online-mode -c extension install --enable vdm_brush_baker,looptools,bool_tool`.
The OBE Hand (`addons/obe_hand`) calls them like any Blender tool.
