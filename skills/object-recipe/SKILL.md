---
name: object-recipe
description: Build one real-looking object in Blender from nothing, through seven gates that can't be skipped. Read it before the first line of code.
---

# One object, from nothing to finished

You build with code, and code is blind. So the work goes through seven gates, in this order. Each one makes pictures and counts what can be counted. It stays shut until you have looked and written down what you saw.

```
python -m openblendeye.gates look  GATE --work W     pictures and numbers
python -m openblendeye.gates pass  GATE --work W     close it
python -m openblendeye.gates state --work W          where you are
python -m openblendeye.gates finish --work W         everything once more, on the final file
```

`build.py` in W always makes the whole thing from nothing and writes `model.blend`. Never mend the .blend by hand. Keep the numbers (sizes, radii, heights) together at the top: the next object of the family is this file with other numbers.

**The three habits that made the difference**
1. **Look yourself.** Open every picture the tool names, at full size, and crop into it where something is small. The numbers point at faults; they never say that it is good.
2. **Mend the cause, then look at everything again.** A mended part breaks something that was set by eye on the old one.
3. **Finish one step before the next.** Colour on a wrong shape is wasted.

## 1. brief
Write `brief.json` (run the gate once and it prints the form). Find the real thing first: a maker's sheet for sizes, a page or a patent for how its parts fit together, pictures from more than one side where you can open them. Never invent a size you could look up.
- **Every part, as somebody would take it apart.** What is missing in this list will be missing in the model. Think of what holds it together: seams, rivets, wires, hinges, screws, clips, folded edges.
- `fixed_to` says what is soldered, folded or screwed to what: those may go into each other. Everything else may only touch.
- **Five things that make it real, five that would give it away**, for this very object, not in general. You will check them at the end.

## 2. shape
Grey, no materials. First the big masses at the true size, then the outline: it is what the eye reads first. Compare it with the real one in words: which part is widest, where are the waists, how thick is it against how tall.
- Turned parts are a profile spun round (many points where it bends). Tubes and wires follow a curve with a true radius.
- Sheet metal has a thickness, a rolled or folded edge and pressed ribs. A plain cylinder with a cap is what gives a computer model away.

## 3. parts
- No edge in the world is a knife. Round every one: 0.2 to 0.5 mm on sheet metal, 1 to 3 mm on wood and castings. Shade smooth, by angle.
- Glass is a closed skin with an outside and an inside, 1.5 to 3 mm apart. Nothing else gives the right edge.
- What is joined goes a little way into the other and has its joint: a bead of solder, a flange, a wrapped wire. What only rests, touches.
- Look at the picture with pink: pink is the back of a surface, where a model is inside out or open.
- Nothing made by hand is perfectly straight, centred or round. Bend, lean and dent by about one part in a hundred, from a fixed random seed.

## 4. surface
Only now colour. Build each material from what happened to it: the bare stuff, then its coat, then what time did.
- Base colour from the real material, never above 0.8. Metal is metallic 1 and takes its colour from the metal; paint, rust, soot, dust and oil are metallic 0. Mix them with a mask.
- The gloss is never one number. Hands polish, dust dulls, oil shines, heat blackens.
- **Wear has a place.** Rust starts at seams, feet, chips and where water stands. Soot sits above a flame. Dirt gathers in inner corners, bare metal shows on edges that get knocked. Drive the masks by height, by the angle of the surface, by nearness to edges (`Geometry: Pointiness`, or an Ambient Occlusion or Bevel node), and break their borders with noise in two sizes. Even speckle all over is what gives it away.
- Texture in the object's own coordinates and in real sizes: brushing 0.1 mm, orange peel 1 mm, stains 1 to 5 cm.
- Small unevenness (dents 2 to 5 cm wide and 0.3 mm deep) makes long reflections waver. It does more for metal than any colour.
- Look in all four lights. What only works in one is a trick.
- What gives light: true size and a colour that changes inside it, brighter than its surroundings and never a white blob. Its light must fall on the parts around it.

## 5. movement
Turn or slide every moving part through its whole way. What hits something is in the wrong place, even if nobody will ever move it: people see that it couldn't work.

## 6. cost
Inside the budget in the brief. Triangles belong where it bends and where the eye comes close.

## 7. fresh
Somebody who didn't build it looks for faults. If you can start a helper, give it only your pictures and the brief, with this: "You didn't make this. Compare it with a real one. Name at least eight faults, the worst first, and where each is. Don't praise." Without a helper, do it yourself, cold: look only at the pictures, not at the code, and go down your list of what would give it away. Write the faults in `critic.md`, one a line. Mend them, worst first, write in `answers.md` what you did about each, and look again.

Then, side by side with your list of five and five: is every real thing there, and none of the others? Only then `finish`.
