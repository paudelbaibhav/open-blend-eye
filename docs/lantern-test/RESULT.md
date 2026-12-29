# The lantern test (December 29, 2026): the method did not win

Three pairs of oil lanterns, one of each pair made with the seven gates and the object recipe, one by the same Claude model with only the brief. One person picked blind.

| Pair | Left | Right | Pick |
|---|---|---|---|
| 1 | without (fir) | with (oak) | no difference |
| 2 | with (elm) | without (yew) | right: without |
| 3 | with (ash) | without (bay) | right: without |

The goal was three out of three. The result is none.

| Run | Method | Tokens | Time, first to last file | Objects | Triangles | Faults our own checks count |
|---|---|---|---|---|---|---|
| oak | yes | 325k | 95 min | 29 | 0.71 M | 0 |
| elm | yes | 344k | 137 min | 36 | 0.82 M | 2 |
| ash | yes | 364k | 186 min | 34 | 0.67 M | 0 |
| fir | no | 246k | 119 min | 70 | 1.82 M | 28 |
| yew | no | 240k | 109 min | 56 | 1.88 M | 38 |
| bay | no | 242k | 126 min | 49 | 1.85 M | 50 |

Counted: open skins, faces without area, edges never rounded, parts that touch nothing, one gloss all over. The runs with the method had to pass these very checks, so the zeros are no surprise. Most of these faults can't be seen in a still picture. An open skin can be fine there.

## What the pictures show (our reading, not proof)
- **Made details.** The two that were picked have folded seams or pressed grooves along the tubes, rows of slots and holes in the metal, and a crisp burner. Ours have smooth tubes and plainer metal, and the burner blurs into the light of the flame.
- **What the gates pushed towards.** Every part had to be listed, joined and answered for, and a budget of triangles was set at the start. Ours came out with about half the parts and less than half the triangles. "Round every edge" may also have softened folds that should be crisp.
- **What the gates checked.** Soundness: holes, collisions, floating parts. Not whether it looks like the real thing. Work went into passing gates and writing notes.
- **What was missing on both sides.** Nobody could open a photo of a real lantern, and no second pair of eyes could be started. The recipe leans on both.

## What this test can't say
- Three pairs are few. Guessing alone gives three out of three in 1 of 8 tests. So it doesn't prove that the method hurts. It does speak against a big gain on one object.
- It tested the first build of a new kind of thing. The method's other claim, many things from one finished builder, was not tested.
- The step by step records of the builders could not be read, so "saw nothing of ours" rests on their files and reports. One builder without the method saw part of another's commands after its own lantern was finished.
- Two builds ran on one computer at a time, so times are rough.

Files: both prompts, the shared table, light and camera (final.py), and the six build files. The paths in them are from the test computer.
