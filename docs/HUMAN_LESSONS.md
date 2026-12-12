# What the first human taught the recipe

The first gray human (examples/human, 14 views of an A-pose scan) was built in fix rounds: build,
check with the outlines, the inside eye and the Deep Detail Check, fix, check again. Each mistake
the checks caught, and the fix that worked, is listed here. Every fix is already a default in the
recipe (`models/make_human.py`) or in the base model's knobs (`human.P` in `models/human.py`), so
the next person starts from the fixed state and the checks only run at the end as a quality gate.
Read this before changing the recipe.

| # | What went wrong | How it was caught | The fix, now the default |
|---|---|---|---|
| 1 | The marked points (finger tips, toes, nose, ears) were placed with the cameras from before the tune-up, so the nose and soles sat about 4 cm off. The nose marked at 140 px landed at 162 px. | Model features off their photo spots in the Deep Detail sheet. | `fit_human.retriangulate` places the marks again with the tuned cameras before his frame and size are set (recipe step 2). |
| 2 | A slice whose rays all missed the guide made the curve fit fail (singular matrix). | Crash in the build. | `human_body.part` reuses the previous slice's curve; a first slice that misses is skipped. |
| 3 | Slices whose centre had gone wild grew fins. | Fins in the gray renders. | The centre is only moved when 60% of the rays hit and the move is under 8 cm. Each slice also starts from the last slice's centre. |
| 4 | The voxel join left eight-vertex specks, so the skin read as 8 pieces. | Blender check: skin in 8 pieces. | `human.drop_specks` removes them. The skin is in 1 piece since round 2. |
| 5 | A forgiving carve (one camera may disagree) raised the outline match 0.5% but made every region 1 cm fatter in depth. | Inside eye, round 3. | The guide stays strict (`misses=0`). Only the head and the sleeves grow 3 mm (`head_grow`, `arm_grow`), where the outlines showed photo-only edges. |
| 6 | The palm was turned 75° the wrong way, showing the back of the hand from the front. | Outlines and the photos. The front view shows the hands edge-on. | `palm_turn` 20°, set by the fast hand fitter (best of -40 to 60°: 0.61 against 0.51-0.59). |
| 7 | The hand ran straight on from the forearm, but in the photos it bends down at the wrist. | Hands at 17-21 in the Deep Detail Check. | The wrist sits on the forearm's line, one hand's length from the marked finger tip. Hands rose to 30-34. |
| 8 | The thumb pointed out 38° and down 28°, sticking 4 cm forward in the side views like a fork prong. | Blue spike in the hand outlines. The close-up render showed it too. | `thumb_out` 5°, `thumb_down` 0°, the root moved onto the palm side with a web and a thumb ball: the thumb lies along the index finger. |
| 9 | Moving the ears and sneakers by the Deep Detail Check's "would move" made them worse. The right ear moved 1.8 cm, then the check asked for 3.4 cm more the same way. Ear scores fell 29 to 20 and 43 to 36. | The next round's scores. | The recipe tries half of a move once and keeps it only for parts whose score rose (`make_human.py` gate). |
| 10 | The sneaker's padded collar ring floated off the leg as a loose loop. | Blue rings in the shoe outlines. | `collar_roll` off. The collar now follows the leg's own surface (see 18), and the shoes region rose 17 to 26. |
| 11 | With no view from above, the strict carve left the cap's crown a cone. The photos show a round dome, and some views missed cap at the top. | Profile close-up and red outline at the crown. | `crown_dome` 2.2: above the brim the crown is filled out to a dome standing on the crown at the brim. It is never cut in. |
| 12 | The inside eye's matched depth says the whole body sticks out 1-2 cm, even on the legs, where 14 outlines pin the surface within millimetres. On this dark, soft-textured set its depth reads too deep. | Inside eye against the outlines, every round. | The model moves only 25% of the way toward the measured depth, at most 12 mm (`pull`, `pull_in`). Treat the inside eye's depth as a hint on sets like this, and trust its shading and the outlines more. |
| 13 | Horizontal steps across the face from the 1.5 mm carve. | Face close-ups. | `head_along` 3: the head's slices are smoothed more along its height. |
| 14 | The finer carve box for the right hand pointed the wrong way, so it held 13,069 points against the left hand's 33,218. | Right hand thinner than the left in the close-ups. | `fit_human_fine` mirrors each hand's box by side. |
| 15 | Pushing the sides of the face back (`face_round`) made flaps beside the jaw. | Face close-ups. | `face_round` 0. The corners are rounded instead by relaxing the skin there (`face_corner` 14 passes); 25 passes hollowed the cheeks. |
| 16 | The hood's rim came out beaded. | Back close-up. | `body_ring` 144 points round the body (96 was too few for a 4 mm rim), and the rim was widened. |
| 17 | A 2.5 mm voxel join smudged the eyes and lids away: from the front the eyes nearly vanished. | Face close-up of the joined skin against the unjoined parts. | `voxel` 1.5 mm, `final_smooth` 4. The skin has 3 million triangles and the check takes about 3 minutes instead of 2. |
| 18 | The sneakers read as low slip-ons. The leg's carve is wider than the shoe's upper at the ankle, so the high-top's shaft was hidden inside the leg. | Sneaker close-ups against the photos. | A shaft stands off the leg 7 mm (`shaft_t`) from the collar down, flaring to the sole's outline, with laces up its front. Shoes rose 41 to 46. |
| 19 | The eyes were round balls behind two tubes, the eyeball hidden. | Face close-ups. | A wider eyeball (`eye_w`) 4 mm proud of the socket, almond lids that meet at the corners (`lid_up`, `lid_lo`, `lid_span`), a fold above. |
| 20 | The ears sat 7 mm inside the skin at only 8°, so only the rim showed, as a thin hook. | Side close-ups against the photos; ears at 22-33. | `ear_sink` 0, `ear_out` 22°, a ridge inside the rim and a tragus. |

## What the second person taught: a generated sheet and a bare body

The second person (examples/stocky) was an invented short, stocky, bald, bearded man from an
8-view turnaround sheet that an image model drew (`docs/CHARACTER_SHEET_GUIDE.md`), built as a
bare base body in tight briefs. Everything below is a knob or a switch, so the first human's
build is unchanged (`outfit` "hoodie" is still the default) and the third person starts here.

| # | What went wrong | How it was caught | The fix, now in the recipe |
|---|---|---|---|
| 21 | Left free, the 360 eye placed the drawn views up to 27° off their 45° steps (the back view at 194°) and flagged two views (81.2% mean, worst 67.8%). | The eye's table and flagged views. | `--ortho`: a long fixed lens (400 mm) for a sheet with no perspective, cameras held level, and each turn held near its step (`--az-sigma 3`, a new prior in `turnaround.solve`). All 8 views used, 87.3% (worst 82.2%). 1° held too tight and lost the back view; 8° let it drift. |
| 22 | The camera tune-up made the carve worse on the drawn sheet (strict carve 91.7% fell to 74.1%): the drawn views' matched spots pulled the camera distances 1-2% apart. | The strict carve's match after the tune-up. | With `--ortho` the tune-up is skipped and the 360 eye's cameras are kept. Keep the tune-up for photos. |
| 23 | Two places assumed a 1.78 m person: the fine carve's head box and the head's profile search. On a 1.65 m man the head box missed his chin. | The head carve's box against the marked nose. | Both now scale with the height (`fit_human_fine`, `human_head.head_marks`). |
| 24 | With no cap, the brow line had to come from somewhere else. | The forehead sat in the wrong place. | `outfit` "bare": the brow is `brow_above_nose` (5 cm) above the nose tip, read from the head's front profile. No cap, brim or button. |
| 25 | A wide, round body came out as a flat-sided vest with square shoulders. | Gray front and back looks. | For a stocky build: `torso_half` 0.30, `shoulder_x` 0.19, `arm_cap` 0.10 (the defaults suit a slim man). |
| 26 | A flat lid closed the torso's bottom between the thighs. | Gray front look. | `torso_from` +0.02 m: the torso starts 2 cm above the crotch, inside the legs. |
| 27 | A stocky man's shoulders rise to his jaw. The head part's slices below the chin took the shoulders in, and its 16 cm ray cap left a round plate standing out of the slope, front and back. Ending the torso lower left a flat shelf round the neck instead. | Gray front, back and three-quarter looks. | `neck_r` (8.5 cm for him): below the chin the head part is only a neck column, and the torso's top closes onto it as a shallow cone (`trap_slope` 3.5), ending 1 cm above the chin (`neck_below_chin` -0.01). |
| 28 | With level views only, `crown_dome` built a wall round the forehead: the carve's crown was already round enough. | Head close-up. | `crown_dome` 0 for a sheet of level views. It is for photo sets where the crown carves to a cone. |
| 29 | Bare feet: long finger-like toes, and a crack where the leg met the foot. | Foot close-up. | `human_bare.foot`: a loft to 93% of the foot's length with five short toe tubes; the leg ends low (`ankle_z` 0.05) inside a taller foot (`foot_top` 0.12). A faint crease is left at the ankle. |
| 30 | The beard was missing: the carve gives the jaw's outline but not a beard's softness. | Face close-up against the sheet. | `beard` (1.2 cm for him): a soft layer on the jaw and chin, lips left bare, a moustache, thinner toward the ears. |
| 31 | `check_human` assumed 14 views and hoodie parts: it cropped fixed boxes and named the sneakers. | Crash and empty pictures on the 8-view set. | It now crops round the figure, shows four spread views for other sets, names parts from `human.region_names`, and has `--quick` (outline and gray views only). |
| 32 | Bare forearms and hands came out thinner than the drawings (hands 21 and 26), since the sleeves' 3 mm grow went with the hoodie. A constant grow then left a step at the wrist. | Red edges round the forearms and hands in the Deep Detail sheet; a cuff-like step in the gray look. | Bare arms grow by `arm_grow` too (8 mm for him), tapered to nothing over the last 4 cm before the wrist; stockier hands with `palm_w` 0.094, `palm_t` 0.037, `finger_r` 0.0108. The right hand rose 26 to 34. |
| 33 | When the gate's only tried move was undone, it ran the whole check a third time on a model identical to the first gate's (2.7 minutes). | The run's own timings. | The first gate always saves its Blender file, and when every move is undone its checks stand as the final ones. |

## What still needs a look on a new person

- **The marked points**: finger tips, toes, heels, nose and ears in every view that shows them. About 75 clicks for 14 views; still done by eye.
- **One gate run, two at most**: the outline, inside-eye and Deep Detail checks at the end. The parts that fail on a soft photo set (ears, hand detail) are limited by the photos, not the recipe.
- **Clothes that differ**: the base model wears a hoodie, cargo shorts, a cap and high-top sneakers (`outfit` "hoodie"), or nothing but tight briefs (`outfit` "bare", lessons 24-31). Other clothes are to be built as separate pieces on the bare body. The body, head, face, ears and hands carry over.
- **A very different build**: lessons 25 and 27 are the knobs that set a body's width and its neck; check them in the first gray look.
