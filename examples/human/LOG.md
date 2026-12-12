# Gray human: round by round

Outline match is the overlap of the model's outline with the photo's in each of the 14 views
(mean, worst). Deep Detail scores pass at 70. Every lesson below is now a default; see
[docs/HUMAN_LESSONS.md](../../docs/HUMAN_LESSONS.md).

| Version | Outline (front, side, back) | What changed |
|---|---|---|
| First build | 90%, 89%, 92% | Slice-lofted body on the carved guide, head and cap, face, ears, hands, hoodie, shorts and sneakers as gray form; one skin by voxel join. A rough clay stage. |
| v2 | 93%, 92%, 93% | Marked points placed again with the tuned cameras (they were 4 cm off), finer carve for the head, hands and feet, smooth skin, cap brim, five-finger hands. |
| v3 | 94%, 93%, 94% | Hands bend down at the wrist, thumb along the hand, palm turned 20 degrees, cap crown filled out to a dome. |
| v4 | 94%, 93%, 94% | Hood lying on the back, rounder face with fuller cheeks and a broader nose, padded sneaker collars. |
| v5 | 94%, 93%, 94% | Real high-top sneakers (a shaft round the ankle flaring into the sole, laces up the front), almond eyes with lids, a finer skin (1.5 mm) so the eyes survive the join. |
| Final | 94%, 93%, 94% | Ears standing off the head with an inner ridge, knuckles and a rounded palm; built by the one-command recipe. |

Check rounds (mean outline over 14 views, worst view, then Deep Detail scores):

| Round | Outline | Face | Ears L / R | Hands L / R | Shoes L / R | Note |
|---|---|---|---|---|---|---|
| r4 | 92.2% (88.8%) | 57 | 29 / 43 | 30 / 33 | 40 / 41 | |
| r5 | 92.3% | | 20 / 36 | | 38 / | the Deep Detail moves for ears and shoes made them worse; undone |
| r6 | 92.6% (89.2%) | 55 | 23 / 33 | 32 / 34 | 40 / 40 | one skin, no Blender problems |
| r7 | 92.4% (87.9%) | 57 | 38 / 49 | | | forgiving head carve: ears up, outline down; not kept |
| r9 | 92.5% (88.8%) | 59 | 23 / 33 | 30 / 34 | 41 / 42 | |
| r10 | 92.5% (88.8%) | 54 | 22 / 33 | 30 / 34 | 41 / 42 | v4 |
| r22 | 92.5% | 55 | 25 / 33 | 34 / 31 | 46 / 43 | v5: high-tops, eyes, 1.5 mm skin |
| r23 | 92.4% | 55 | 18 / 49 | 35 / 32 | 46 / 43 | ears out of the skin with a ridge |
| r24 | | 55 | 17 / 39 | | | ears flared less (14 degrees): worse, not kept |
| final (recipe gates) | 92.5% (88.8%) | 55 | 18 / 49 | 35 / 32 | 47 / 43 | `make_human.py --from build`: the gate tried half of the right ear's and the left shoe's moves, kept the shoe's (46 to 47), undid the ear's |

Final: 92.5% over 14 views (worst 88.8%, turn_10) against the carved guide's own 94.0% (worst
90.3%); 1.78 m soles to cap top; one skin of 3.0 million triangles, no Blender problems. The
inside eye still reads the whole surface 1-2 cm "out" everywhere, which on this soft, dark set is
its depth's bias (lesson 12), so its region scores are not used as targets.
