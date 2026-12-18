---
name: procedural-trees
description: Making real-looking conifer trees for a Blender set with the free Sapling Tree Gen add-on instead of downloaded tree models.
---

# Procedural trees

## Add-on first
Sapling Tree Gen (free, extensions.blender.org, 1.3.4 works on Blender 5.3.1) and Modular Tree (free, 5.6.0) both generate trees from settings. No tree packs.

## What worked (car remake, Dec 18)
- Sapling preset `balsam_fir` gave the best mountain conifer: dense layered needle clumps, 11 to 17 m tall, 225k to 343k faces each. `douglas_fir` came out too sparse, `monterey_pine` too round, `small_pine` too small.
- Modular Tree's pine came out at 2.6 million faces and 213 MB, sparse and white; dropped.
- Generate 4 seeds, bake each evaluated mesh (not the curve or envelope objects), join bark and needles, and scatter those as instances.
- Run the add-on with its preset as a Python dict: read the preset file, `ast.literal_eval` the dict, set the seed, then `bpy.ops.curve.tree_add(**preset)` (`tools/legion_sapling.py`).

## Trap
- Clearing a mesh's material slots (`me.materials.clear()`) also wipes the face material indices, so every needle turned to bark and the trees rendered orange. Read the indices first with `foreach_get`, swap the materials, then write them back (`openblendeye/trees_v2.py`).

## Check with the eyes
Snapshot one tree close up and the treeline at a distance; needles must read green and dark against a low sun, never brown.
