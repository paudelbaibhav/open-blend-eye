# Gray lion from the generated sheet: the rounds

The same rounds as the bronze lion (`examples/lion/LOG.md`): each round builds the whole lion,
scores its outline against the views the eye solved a camera for (overlap = shared pixels /
pixels in either; plain ground, nothing masked), and runs the eye's checks: pokes, attachments,
one piece, legs standing apart, paws on the ground, the tail clear of the hind legs, left/right
symmetry.

Before the rounds, the eye (`run_lion_gen.py`): 12 views cut from the sheet, cameras solved from
the paws, the nose and the eyes. It used 8 views. It flagged the front view (turn_00) and the 210
and 330 views (turn_07, turn_11) for outlines that disagree, and left the 180 view (turn_06) out
with only 2 marked points. Two changes were needed first: every camera's height held near 8
degrees (`solve(..., el_abs_sigma=1.0)`; with only points on the ground, looking from above and
from below fit almost equally, and the first solve chose below), and roomier frames for the views
(a tight frame left the carved shape loose beyond its edges).

The model's guide shape is carved again from those cameras with the front view added and no
misses allowed (`models/fit_lion_gen.py`): the front view is the only one that sees the lion's
width, so it cuts a lot on its own, and that is why the eye flagged it. The guide matches the 9
views at 78.8% on average, worst 61.4% (turn_08). Since the views do not agree with each other,
that is the bar: the model has to match them at least as well as the guide does. The bronze
lion's photo bar (85%, worst 75%) can't be met by any one shape here.

| Round | What changed | Mean | Worst | What the eye caught |
|---|---|---|---|---|
| 1 | first build from the bronze lion's builder: the carved skin as the torso, head 1.3 times the bronze's, legs set from the marked paws, legs' tops as new knobs (this lion stands taller), outline fit | 80.6% | 63.4% (turn_08) | the front legs touching (0.3 mm); gray renders showed the torso as a box of flat cuts with ledges, and mane locks over all of it |
| 2 | the carved skin kept for the head and mane only; the torso a smooth loft through the carved sections, their outlines kept to an oval; its width, depth and rump fitted; refit | 80.3% | 63.8% | the front legs "touching" (1.5 mm), which was the chest hanging to the elbow, measured as a leg: the check now stops under the chest; gray renders showed a flat cut where the mane skin ended, and a kink on the rump |
| 3 | the mane's back edge drawn in under the torso, no locks on it, the spine kept straight seen from above, hind leg tops kept lower; refit | 80.5% | 63.3% | no problems |

Final, per view: turn_00 85.9%, turn_01 71.6%, turn_02 87.6%, turn_03 79.8%, turn_04 87.5%,
turn_05 86.8%, turn_08 63.3%, turn_09 84.5%, turn_10 77.3%; check only: turn_06 36.0%,
turn_07 47.9%, turn_11 72.5%.

Where the views are weak:
- The back. Nothing usable sees the lion from behind: the 180 view has too few points, and the
  210 and 240 views solve beside the 120 view instead of behind it. turn_01 and turn_08 match
  worst because the drawn lion there does not fit the cameras the paws give.
- The head. In four views the head is turned toward the viewer, so one rigid head can't match
  them all; it is built facing forward, as the front and side views show.
- Inside the outline. The mane, the face and the muscles don't change the outline, so they come
  from plain lion anatomy, as on the bronze lion. The mane is still blocky, and the tops of the
  thighs show as rounded blocks at the rump.

Real size: the sheet gives none. Scaled like the bronze lion to 1.95 m from nose tip to tail root
along the spine. At that scale it stands 1.25 m at the middle of the back, 1.51 m at the top of
the mane, and 0.83 m at its widest (the mane).

Run it: `python models/fit_lion_gen.py` (the eye, the guide and the body sections), then
`python models/check_lion.py --example lion_gen [--fit 1]`. Outputs go to `out/lion_gen_check/`.
