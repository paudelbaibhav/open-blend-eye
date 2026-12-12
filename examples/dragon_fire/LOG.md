# Gray fire dragon: round by round

Source: Baibhav's AI-generated 8-view turnaround sheet of a red western fire dragon
(`/mnt/project-files/open-blend-eye/dragon_fire/fire_dragon_turnaround_sheet.png`, 2172x724,
one row, about 270 px per view). Size set from the brief: about 6 m snout to tail tip.

| step | what | result |
|---|---|---|
| 1 | cut the sheet into 8 views (`split_sheet.py`), mark snout, eyes, horn tips, wing knuckles, feet, spade | 8 views, side views marked lightly |
| 2 | 360 eye in drawn-sheet mode (`run_dragon.py`, 400 mm lens, turns within 3 degrees) | 7 views used, turn_03 flagged (drawn as a second front-left view) |
| 3 | frame and strict carve (`models/fit_dragon.py`) | the sheet's own best: 80.6% mean, 71.0% worst |
| 4 | first template build and outline fit | about 64% mean; the neck swelled into a wedge between the wings |
| 5 | section bounds and shape penalty, restart from defaults | about 69% |
| 6 | one up-sign per tube, neck tied to the skull, bigger spikes | creases and the collar gone |
| 7 | group moves, full-size fit | 71% mean, 64% worst |
| 8 | first gate | 13 skin pieces, claws under the ground, 85% mirror match: crumbs dropped, ground flattened, tail straightened |
| 9 | shoulders and hips as one leg tube from deep in the body | no more eggs or discs on the chest |
| 10 | horns swept back, focused head fit | horns sweep back as drawn |
| 11 | last full-size fits on neck, chest, tail, spikes and spade | score moved less than 0.1 point: stopped |
| 12 | final gate | see below |

**Final:** outline 71.0% over 7 views (worst 63.1%, turn_05) against the carve's 80.6% (worst
71.0%); per view turn_00 73.9, turn_01 75.4, turn_02 65.9, turn_04 82.8, turn_05 63.1, turn_06
65.2, turn_07 70.6, check only turn_03 70.2. Snout to spade 6.0 m in a straight line (5.57 m along
the ground), 3.19 m tall, wings 3.33 m across. One skin of 721,200 triangles in one piece, four
feet on the ground, 97% left and right mirror match. Deep Detail (pass 70): head 38, front feet 35
and 35, hind feet 34 and 30, wings 33 and 32, horns 27 and 33 (the right horn 7 cm off), tail and
spade 24. The inside eye kept too few spots to measure (4 to 18%).

Time: about 1 hour from the sheet to the final gate (07:51 to 08:47 UTC), as a learning run with
the template written along the way. A check run of the recipe (`models/make_dragon.py`) from
the sheet and the marked points to the gate took 4.6 minutes and gave the same 71.0% (worst 63.4%).

Weak spots: the wings can't match the side and corner views at once (the drawings disagree); the
chest and neck are slimmer than drawn from the side; the tail spikes and spade are smaller than
drawn; no fine detail (scales, teeth, claws as drawn, wing fingers).

Pictures: `pictures/views.png` (drawing, gray model and outlines per view), `pictures/preview.png`,
`pictures/deep_detail.png`; the checks in `final_checks.txt`. The .blend and the inside eye's
sheets are in `/mnt/project-files/open-blend-eye/dragon_fire/`.
