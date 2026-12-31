---
name: lantern-family
description: Make old oil lanterns (hurricane, barn, railway, tubular) in Blender from a finished builder. Read it when a lantern is asked for, one or many.
---

# Oil lanterns, starting from a finished one

The first good lantern took hours. It is now `openblendeye/builders/lantern.py`: a dictionary of numbers in, a finished lantern out, in about 40 seconds. So don't model one again. Spend your time on what makes each one its own, and on looking.

```python
from openblendeye.builders import lantern
lantern.build({'seed': 4, 'globe': {'shape': 'ball', 'height': 88}, 'paint': {'colour': lantern.rgb('#8c1f17')}}, 'model.blend')
```

Read `DEFAULT` at the top of the file: every number is there with what it does, and a wrong name stops with the list of right ones.

## How to go about it
1. **Turn the order into numbers.** One dictionary for each lantern, all in one file. Always give each its own `seed`.
2. **Build them all, take the quick finished pictures of all, and put them side by side** before you polish any. Look first at the outline: can you tell them apart as black shapes? If not, change tank, globe, hood and handle, not the colour.
3. **Look close at each one**, at full size, against the order. Is every word of the order there? Then the light: is something too clean, too even, too dark to see?
4. **What the numbers don't know, add.** `'extra': f` calls `f(K, L)`: K has the workshop (`lathe`, `sheet`, `wire`, `ball`, `boolean`, `painted`, `bare_metal`), L has the places (`L.spread`, `L.g0`, `L.g1`, `L.hoop`, `L.crown`, `L.ear`, `L.rt`, `L.drum`, `L.mat[...]`). The new part gets its wear like all the others. Give it real joints: a bead of solder, a rivet, a wrapped wire.
5. **Mend a fault in the builder, not in one lantern**, when it could show on the others too. Then build all again and look at all again.

## What makes it look real, learned from the one that was picked
- Made details beat everything: the folded lip and the pressed grooves on the tubes, wrinkles inside the bends, rows of holes, beads on the edges. Keep them on.
- Wear has a place: rims, seams, feet, under the handle's ears, where a wire rubs. The builder puts it there. `wear` and `rust` say how much, so let them differ: one that hung indoors, one that lived on a cart.
- Dents, lean and bent wires, by a hair. 0 looks like a computer.
- A dark lantern in a dark picture shows nothing. If the paint is very dark, more dust, fading and worn edges carry the shape.

## Numbers worth knowing
- Real ones stand 25 to 38 cm high without the handle, and the tank is 12 to 20 cm wide. `scale` changes the whole thing at the very end.
- `metal`: paint, tin, zinc, brass, copper. Brass and copper don't rust.
- `globe.tint` is what white looks like through the glass: ruby (.9, .06, .03), green (.10, .65, .22), blue (.10, .25, .80), amber (1, .50, .08).

At the end, once: every lantern stands on z = 0, nothing floats, no part of the order is missing.
