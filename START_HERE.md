# Start here

You are an agent picking up OpenBlendEye with no history. Read this page first, then the files it points to, before you touch Blender.

## Which branch to use

**`claude/project-thread-e5fsbd` is the all-in-one branch.** It holds every piece of work from every side branch (build log steps 1 to 57, every eye, model, skill and doc). Start new work from it, on a new side branch.

`main` is old on purpose: it holds only the first README and DESIGN.md. **Never merge anything into `main`** and never push to it. That is the owner's firm rule. The old side branches are kept as history; you don't need to read them (see the branch map below if you want to know where something first appeared).

## What OpenBlendEye is

Claude can write `bpy` code, but a script is blind: it changes a scene and gets no picture back. OpenBlendEye gives Claude **eyes** in Blender: small `bpy` tools that render cheap views of a scene, measure them, and compare the result with a target (a reference photo, a character sheet, a turnaround, a previous frame). Claude writes code, looks through the eyes, scores the result and corrects it, in a loop. See [DESIGN.md](DESIGN.md) for the original plan and [README.md](README.md) for each eye with its run command and test.

Since then it has grown a **hand** (Blender's own modelling tools, modifiers and sculpt brushes driven from code) and has been used to make real things: a chair, a bicycle, a lily, a macaw, lions, humans, two dragons, a dragon fight film and a car drift film.

## The rule that matters most: the eyes are your own tools

The eyes are not workers that do the job for you. They are how **you** look at your own work. At every step:

1. make one change,
2. take a quick snapshot through the eyes and look at it yourself,
3. score it, and catch the obvious mistakes before anyone else sees them,
4. only then move on. Quick snapshots while working, one full render at the end of a stage.

When your own look sees a mistake the eyes missed, teach the eyes a new check for it. The goal is a loop that finds, fixes and checks until no problem is found, so the owner never has to point out the simple stuff.

## Read these before any Blender work

1. [skills/realism-core-rules/SKILL.md](skills/realism-core-rules/SKILL.md): the must-do rules. Read it every time.
2. [docs/REALISM_GUIDE.md](docs/REALISM_GUIDE.md): what makes a render read as real, with sources.
3. The skill for the stage you are on, in [skills/](skills/): `modelling-for-realism`, `pbr-materials`, `photoreal-lighting`, `camera-and-lens`, `animation-timing`, `animation-styles`, `effects`, `weather-and-atmosphere`, `water-and-wet-light`, `procedural-trees`, `car-realism`, `compositing-and-grade`, `film-editing`, `render-across-machines`, `kaggle-gpu-render`.
4. The newest steps of [docs/BUILD_LOG.md](docs/BUILD_LOG.md), to see where the work stands.

What you learn goes back into these same places: rules into `realism-core-rules`, method into the matching skill or a new one in `skills/<name>/SKILL.md`, findings into `docs/REALISM_GUIDE.md`, and one BUILD_LOG step per piece of work. Keep learning in these fixed places so nothing is lost.

## How the owner works with us

- **Be a partner, not an order-taker.** Filter his ideas: take what helps, park the rest and say which. Tell him plainly when he is wrong or something can't be done.
- **Plan before each stage.** Explain the plan and get his yes before you start building. One thing at a time.
- **Start nothing he didn't ask for:** no fixes, renders, installs or film work beyond the ask.
- **Show only finished work**, 100% done, or when he asks. No progress reports along the way.
- **Free generator add-ons first.** Before making anything (a car, a road, the sky, fog), search for a free add-on or Blender built-in that generates it, and use it, improve it, or write our own only when nothing free exists. **No asset packs and no other people's models.** We create, but with add-ons and code, not by hand.
- **Never merge to `main`.** Work on a side branch and add a BUILD_LOG step for each piece of work.
- **No renders unless he asks.**

## Repo map

| Folder | What is in it |
| --- | --- |
| `openblendeye/` | The eyes and the hand: layout, compare, collide, motion, photo_ref, turnaround, inside and deep detail, form, gap, colour picker, line, body, pose, taste, drift, car, environment eyes, plus fix loops, sculpt, rig refit, lighting, grade |
| `models/` | Scripts that built each model and film (chair, bicycle, lily, macaw, lion, human, dragons, car), with their check and compare scripts |
| `addons/` | Our own Blender add-ons: `obe_dragon_skin` (scales, belly, horns, eyes, fur) and `obe_hand` |
| `skills/` | Reusable skills, one `SKILL.md` each (see the list above) |
| `docs/` | BUILD_LOG (every step), REALISM_GUIDE, FIGHT_STYLE_GUIDE, ANIMATOR_PIPELINE_COMPARE, TOOL_RESEARCH, walkthroughs and lessons (HEAD, CLAY, DRAGON, HUMAN), CHARACTER_SHEET_GUIDE, EYE_UPGRADE |
| `plans/`, `recipes/` | JSON plans for sets and films (car drift, dragon peak, storm) and recipes (fire) |
| `examples/` | Small saved outputs of each eye and model, used by the README and tests |
| `assets/` | Our own generated pieces (camera rigs, trees), not downloaded packs |
| `tools/` | Helpers: frames to MP4, film sound, tree generation, image shrinking |
| `tests/` | One test per eye or tool |

## How to run things

```bash
python3.13 -m venv .venv && . .venv/bin/activate
pip install -r requirements.txt        # bpy 5.3.1 (Blender as a Python module) and Pillow
# Linux with no desktop also needs Mesa's software OpenGL; the README lists the packages.

python tests/test_cube.py              # the first eye: four measured views of a test cube
python -m openblendeye.layout --test-cube --out out
python -m openblendeye.layout --blend myscene.blend --frame 1 --out out
```

Each test in `tests/` runs on its own with `python tests/<name>.py`. Inside a normal Blender install the eyes also run as `blender -b scene.blend -P openblendeye/layout.py -- --out out`. Every eye's own command and options are in the README under its heading.

## Branch map (where each piece first landed)

All of these are inside the all-in-one branch. The step numbers are BUILD_LOG steps.

| Branch | Holds |
| --- | --- |
| `main` | First README and DESIGN.md only (Dec 11) |
| `claude/project-thread-ekydb5` | Steps 1 to 15: the first eyes, chair, bicycle, lily, macaw, gray lion, inside and deep detail eyes |
| `claude/project-thread-hwt7vy` | Steps 16 and 17: lion from a generated sheet, gray human from a 14-view scan |
| `claude/project-thread-vcmvkf` | Step 18: stocky man from a generated sheet, character sheet guide |
| `claude/project-thread-02sb6z` | Step 19: gray fire dragon from a sheet |
| `claude/project-thread-e06wvo` | Step 20: gray storm dragon (long dragon) |
| `claude/project-thread-drxik1` | Steps 21 and 22: dragon rigs, the stare-down (fight beat 1), mouth and wings |
| `claude/dragon-fight-beat2-aj6oz5`, `claude/dragon-fight-beat3-cdqy2k` | Steps 23 and 24: fight beats 2 and 3 |
| `claude/project-thread-55pg2d` | Step 25: eye upgrade from other open-source eyes |
| `claude/dragon-fight-polish-6885`, `claude/project-thread-1kkf8m` | Step 26: motion polish of the whole fight |
| `claude/project-thread-ugcgyz` | Step 27: look dev, the OBE Dragon Skin add-on |
| `claude/project-thread-gnp0gj` | Step 28: look-alike eye |
| `claude/project-thread-kn6teb` | Steps 29 and 30: fire head rebuilt toward its sheet, the hand and eye |
| `claude/project-thread-r9001y` | Step 31: form eye |
| `claude/project-thread-yyc11r` | Step 32: fire head rebuilt from the sheet |
| `claude/project-thread-kmwxaw` | Step 33: fire head tuned |
| `claude/project-thread-zordyl` | Step 34: gap eye and find-fix-check loop |
| `claude/project-thread-lpsjdv` | Step 35: colour picker and pencil line eyes, big head upgrade |
| `claude/project-thread-y1d1ob` | Research note: outside tools checked (docs/TOOL_RESEARCH.md) |
| `claude/project-thread-btgoa8` | Step 36: whole fire dragon, body eye |
| `claude/project-thread-qt1n91`, `claude/project-thread-cnr03l` | Steps 37 to 41: clay dragon, scales, beauty light |
| `claude/project-thread-qtz155` | Steps 42 and 43: head graft, neck mane and spikes |
| `claude/project-thread-vg7sp2` | Step 44: storm dragon through the fire dragon's steps |
| `claude/project-thread-0jwsu3` | Step 45: dragon fight environment from a plan file |
| `claude/project-thread-kcmomf` | Steps 46 and 47: rigs refit, fight in the set, pose eye |
| `claude/project-thread-9voi0g` | Step 48: fight style guide and taste eye |
| `claude/project-thread-6o9259` | Steps 49 to 51: the dragon fight, final film |
| `claude/project-thread-s6nqdw` | Step 52: car drift film, drift eye |
| `claude/project-thread-uqcubw` | Step 53: car drift film at real-life quality |
| `claude/project-thread-0zrop5` | Step 54: realism study, REALISM_GUIDE and the first 10 skills |
| `claude/project-thread-ukg3jp` | Step 55: our car film against a real animator's process |
| `claude/project-thread-23rasy` | Step 56: car drift film remade with the realism rules |
| `claude/project-thread-c3yqaw` | Step 57: cinematic realism study (focus, weather, wet light, car detail) |
| `claude/project-thread-e5fsbd` | Step 58: everything above gathered in one place, plus this page |
