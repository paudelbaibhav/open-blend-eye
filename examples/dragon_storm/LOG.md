# Gray storm dragon: round by round

Source: Baibhav's AI-generated 8-view turnaround sheet of a blue Chinese-style storm dragon
(`/mnt/project-files/open-blend-eye/dragon_storm/storm_dragon_turnaround_sheet.png`, 2172x724,
one row, about 270 px per view). A long, serpent-like dragon with no wings: a slender body in a
level shallow S-wave, four short legs, a tail that ends in a fur tuft, branching antlers, long
whiskers, a bushy mane and a short beard. Size from the brief: about 12 m long along the body.

| step | what | result |
|---|---|---|
| 1 | cut the sheet into 8 views; the fire dragon's cut (22) lost the pale fur and antlers, so `--cut 8` (the backdrop's noise is about 3) | 8 clean outlines with fur and antlers |
| 2 | mark snout, eyes, antler tips (as horn_L/R), the front and hind feet as midpoints (foot_F, foot_H) and the tuft's end | the walking pose makes left and right feet hard to tell, so one midpoint per pair |
| 3 | 360 eye in drawn-sheet mode (400 mm lens, turns within 3 degrees; freer turns made the solve run backwards) | 6 views used; turn_03 and turn_05 flagged (drawn too short, the hind body about 20 degrees foreshortened) |
| 4 | frame from the midline plane (snout, feet, tail, antler and eye midpoints), tipped so both feet sit on the ground; strict carve | the sheet's own best: 82.1% mean, 76.2% worst |
| 5 | new long-dragon template (`models/long_dragon.py`), first build | 64.3% |
| 6 | the winged dragon's smoothing fought the neck's corner and the S-wave: neck corner left free, wave smoothing lowered; full-size fit and group moves | 74.8% |
| 7 | focused head and antler fit; two more full-size fits | 75.4%, the last round moved 0.1 point |
| 8 | camera nudges tried on every view (turns of 12 degrees, tilts of 6) | under 1 point each: the corner views disagree with the side views about how low the back half sits, not a camera fault |
| 9 | first gate | one skin, feet on the ground, 99% mirror match; but the gray model's mane, ruff and tuft read as beads and bubbles |
| 10 | fur rebuilt as pointed locks (mane, ruff round the head, chest fur, tuft); refit | 75.3%, now reads as fur |
| 11 | final gate | see below |

**Final:** outline 75.2% over 6 views (worst 71.1%, turn_07) against the carve's 82.1% (worst
76.2%); per view turn_00 83.6, turn_01 72.4, turn_02 74.7, turn_04 75.6, turn_06 73.6, turn_07
71.1, check only turn_03 61.5 and turn_05 64.6. Snout to tail tip 9.87 m in a straight line;
10.61 m of spine from the back of the head to the tuft, about 12 m along the body from the snout;
4.97 m tall to the antler tips, 3.26 m across with the whiskers. One skin of 1,186,896 triangles
in one piece, four feet on the ground, 99% left and right mirror match. Deep Detail (pass 70):
head 50, beard 38, hind feet 36, tail and tuft 32, front feet 31, antlers 25 and 25. The inside eye
kept too few spots to measure (0 to 15% per region), as with the fire dragon.

Time: about 40 minutes from the start to the final gate (11:40 to 12:20 UTC), and about 1 hour with the recipe check and this write-up, as a learning run with
the long-dragon template written along the way. A check run of the recipe (`models/make_dragon.py
--length 10 --cut 8 --full`) from the sheet and the marked points to the gate took 10.0 minutes
and gave 75.1% (worst 71.2%), starting from this build's fitted knobs.

Weak spots: the corner views want the back half of the body lower than the side views do (the
drawings disagree), which caps the match; the antlers are thinner and less branched than drawn;
the tuft is a core with radiating locks and reads as a rosette from behind; whiskers are left out
of the outline check (too thin for the cut); no fine detail (scales, claws as drawn, fur strands).

Pictures: `pictures/views.png` (drawing, gray model and outlines per view), `pictures/preview.png`,
`pictures/deep_detail.png`, and the checks in `final_checks.txt`. The inside eye's sheets and
the .blend are in
`/mnt/project-files/open-blend-eye/dragon_storm/`.
