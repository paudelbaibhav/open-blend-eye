# Gray lion: the rounds

Each round builds the whole lion, scores its outline against the 14 photos the turnaround eye
solved a camera for (overlap = shared pixels / pixels in either, with the stone block and the
bronze ground plate left out of both outlines), and runs the eye's checks: pokes between parts,
every attachment touching, one piece, the legs standing apart, paws on the plate, the tail clear
of the hind legs, left/right symmetry. turn_07 (straight behind, flagged by the eye) is scored as a
check only. The carved shape from the eye scores 93% on the same views; it is a guide, not the
answer, because it is fat between the legs and wherever no photo looks.

| Round | What changed | Mean | Worst | What the eye caught |
|---|---|---|---|---|
| 1 | first build: torso lofted through the carved sections, built head, oval legs, paws, tail; outline fit | 85.3% | 79.0% (turn_09) | the two front legs poking each other at the paws (24.6 mm), the two hind legs too (39.9 mm), the tail root inside the left haunch (48.5 mm); the head turned the wrong way (a sign error); the fit stopping at its limits |
| 2 | paws kept on their own side of the lion's middle, haunches leaving room for the tail, tail pushed back behind the hind legs, head turn fixed, refit | 86.5% | 82.4% | the same three pokes, shallower (21 to 40 mm): the leg tubes' sides still crossed the middle above the paws |
| 3 | each leg's side kept off the middle by 3 mm, legs merged with the body into one remeshed skin, soles laid flat on the plate | 86.7% | 81.7% | two faults in the checks themselves: tail clearance compared metres with millimetres, and hind-leg symmetry was measured with the tail's room off-centre (13 mm) |
| 4 | the two check faults fixed, leg tops rounded into the body, body shape eased along the spine | 86.6% | 81.9% | no problems, but gray renders showed the body as a smooth tube with only a thin mane ridge |
| 5 | body rebuilt from the carved shape's own skin above the belly line, pulled in where the photos say; carved mane locks; refit | 86.9% | 81.6% | no problems, but close-ups showed the face buried in the skin and mane locks growing over it |
| 6 | the skin pulled back over the face, the face built from whisker pads, a nose bridge, nose and chin; locks kept off a wider face area | 86.8% | 81.4% | no problems |

Final, per view: turn_00 89.4%, turn_01 81.4%, turn_02 89.6%, turn_03 89.5%, turn_04 86.2%,
turn_05 87.8%, turn_06 82.2%, turn_08 81.9%, turn_09 82.0%, turn_10 89.2%, turn_11 90.2%,
turn_12 86.1%, turn_13 88.9%, turn_14 90.5%; check only: turn_07 57.0%.

Where the photos are weak:
- The back. The worst views are the three from behind and to the side (turn_06, turn_08,
  turn_09); straight behind (turn_07) the eye's camera disagrees with its neighbours, so it is
  only a check.
- Between the legs. Most photos show the legs hiding each other, so the carved shape fills the
  gap; the legs are built on their own and kept apart by the checks.
- Inside the outline. The mane's locks, the face and the muscles don't change the outline, so
  they come from plain lion anatomy and close-up gray renders, not from the photos. The body
  skin keeps some of the carved shape's roughness, most of all under the belly.

Real size: the source gives no size. The model is scaled to a big adult male lion, 1.95 m from
nose tip to tail root along the spine (typically 1.84 to 2.08 m). At that scale it stands 126 cm
at the shoulder (top of the mane) and the statue's stone block would be 131 cm tall.

Run it: `python models/check_lion.py --fit 1` (refit, save `params.json`, check, render), or
without `--fit` to check the saved numbers. Outputs go to `out/lion_check/`.
