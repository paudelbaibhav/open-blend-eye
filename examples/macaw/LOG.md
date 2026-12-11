# Gray macaw: the rounds

Each round builds the whole bird, scores its outline against the 8 photos the turnaround eye
solved a camera for (overlap = shared pixels / pixels in either), and runs the eye's checks:
pokes between parts, every attachment touching, one piece, feet on the perch, left/right
symmetry. turn_05 and turn_07 are scored too but only as a check (the eye left them out).
The carved shape from the eye scores 88.8% mean, 82.8% worst on the same views; it is a guide,
not the answer, because it is fat wherever no photo looks.

| Round | What changed | Mean | Worst | What the eye caught |
|---|---|---|---|---|
| 1 | first build from the carved sections and plain anatomy | 77.8% | 66.0% (turn_06) | back too low in the side views, head small, tail short and thin, wing tips sticking out past the body |
| 2 | outline fit of about 35 numbers (body shrink, neck, head, beak, wings, tail) | 84.1% | | the 3D look: plate-like wings, faceted body, primaries forking out behind the bird because the marked wing-tip points sit behind the carved shape (bad points; the real tips lie on the tail) |
| 3 | wings rebuilt as feathers lying on the body (covert shell, 8 feather strips, 5 primaries to the tip), smoother body, wing tip on the tail, refit | 84.2% | 73.5% (turn_06) | photo match short of 85%/75%; wing tips poking the body by 0.3 mm; symmetry measured wrongly (off-centre spine, subsampled points) |
| 4 | bird turned 1.8 deg and leaning 1.2 deg on the perch (turn_06/07 asked for it), stand sizes, bigger head, deeper beak, thicker toes that splay apart, fuller thighs; knob-only saved numbers; refit | 85.5% | 77.7% (turn_06) | a saved-numbers bug (old defaults overriding new geometry); beak hidden in the face and too thin; toes like hoops; leg symmetry counting the bird's lean |

Final, per view: turn_00 90.6%, turn_01 80.5%, turn_02 84.2%, turn_03 82.4%, turn_06 77.7%,
turn_08 88.2%, turn_09 89.8%, turn_10 90.9%; check only: turn_05 80.5%, turn_07 71.9%.

Where the photos are weak:
- The back. Only turn_03 and turn_06 look from behind at the side, and from straight behind the
  tail hides almost everything. The back's shape comes mostly from the side views and plain
  anatomy; turn_06 is the worst view and turn_07 (flagged by the eye) disagrees with it.
- turn_01 wants a longer tail than turn_08 allows; its camera is probably a little off.
- No top view, so the crown and the top of the back come from the side views only.

Real size: scaled to 87.5 cm beak tip to tail tip (the species is 85 to 90 cm). This specimen's
tail is short and its head big, so the body and stand are larger than a typical bird of that
length would have them.

Run it: `python models/check_macaw.py --fit 1` (refit, save `params.json`, check, render), or
without `--fit` to check the saved numbers. Outputs go to `out/macaw_check/`.
