# Fight style guide

How real editors, anime studios and film crews make a big fight feel powerful, written so an AI can
judge its own shots. Step 48 of the build log. Nothing here was applied to the film yet.

The short version: **power is contrast.** A hit feels big because of what comes before it (a held
breath), what it does to the world (light, air, rock), and how fast it is over. Our preview has the
moves but none of the contrast: every shot is the same length, the same height, the same light, and
nothing reacts when the dragons hit.

Where a line comes from a source it says so; the rest is common craft knowledge, marked *(craft)*.
Sources are listed at the end.

---

## 1. Taste: why a shot feels powerful

These are the ideas underneath every rule below. When a rule doesn't fit a shot, go back to these.

1. **Ma, the beat before.** Miyazaki: "The time in between my clapping is *ma*." Non-stop action makes
   the audience "just get numb." A hit lands hardest after a pause: a held pose, a stare, silence,
   a slow push in. Anime hits follow *pause, burst, pause*: 2 to 4 still frames, the burst, 2 to 4
   frames held at the peak, then the release.
2. **Build to the biggest moment, and keep it for last.** Editors save the largest scale, the widest
   shot and the strongest effect for the climax. If every hit gets lightning, the final strike means
   nothing. Keep normal hits light and the finisher strong (game-feel writers say the same about
   hit-stop and shake).
3. **Hide, then reveal.** The C++ motion guide's WHITEOUT short holds the creature back; Godzilla
   Minus One shows the monster in fog and pieces before the full body. What you can't see yet is
   bigger than what you can.
4. **The world shows the power.** In One Piece, when Luffy and Kaido clash, the sky splits; when the
   fighters aren't even visible, the clouds and light around them say how strong they are. A hit
   that doesn't move air, light, rock or cloud reads as weak no matter how fast the bodies move.
5. **Scale needs a ruler.** A giant only looks giant next to something we know: a mountain, a cloud
   layer, a bird, the other dragon. Low camera, the subject overflowing the frame, a small reference
   in the shot.
6. **Contrast in everything.** Long shot then short shot. Wide then extreme close. Dark frame then a
   white flash. Warm dusk then cold storm. Still camera then a short shake. Sameness is what makes a
   sequence feel "made by AI".
7. **Clarity first.** The audience must always know where each fighter is and which way they face.
   Chaos on screen is fine for a few frames; confusion about geography is never fine.
8. **Every shot has one job.** If you can't say in a few words what a shot tells the audience
   (who is winning, how big the threat is, what just changed), cut it or change it *(craft)*.

---

## 2. Editing and rhythm

**Do**
- Open on a wide *establishing* shot so the audience knows the space and where each fighter stands.
- **Cut on action**: cut in the middle of a move so the eye carries across the cut.
- Show each action **complete** inside a shot (wind-up, hit, result) at least for the key hits.
- **Vary shot length.** Haywire mixes long takes with 1 s punches; a Fallout fight runs 31 cuts in 42 s,
  but never all the same length. Long, short, short, hold.
- Use **reaction shots**: the one who gets hit, or a face after the hit, sells the hit.
- Give the fight a **mini arc**: probe, exchange, turn (one side gains), climax, result.
- Keep **screen direction**: fire on the left, storm on the right (180° rule) unless a shot shows them
  swap.
- Use **bookends**: echo the opening shot at the end so the fight feels finished *(craft)*.

**Don't**
- Cut on a timer. A run of equal shots ticks like a clock (our flurry: 13 shots of 8 frames in a row).
- Cut away before the hit lands, or after the action has stopped.
- Swap screen sides without showing it.

## 3. Camera language

**Do**
- Choose a **height on purpose**: low camera for the hero and for size, high camera for a fall or a
  loss, eye level only for calm or equal moments.
- Use **close to wide** reveals: start close on a claw or eye, pull back so the canyon opens behind
  (How to Train Your Dragon, 2025).
- Frame with **foreground**: rock, cloud, a wing tip in front of the lens gives depth and scale.
- Mix **shot sizes**: wide for geography, medium for exchange, close and **extreme close** (eye, claw,
  teeth) for feeling.
- Move the camera **with a reason**: a push in during the held beat, a whip pan to follow a launch,
  a **short decaying shake** right after a hit (about 0.15 s, then settle).
- Arcane uses a virtual handheld camera; Camera Shakify uses real captured handheld shakes. Both are
  small and believable, not wild.

**Don't**
- Bolt the camera to a bone so it thrashes with every move (our flurry: 15 px jumps at 320 wide,
  about 5% of the frame, all the time).
- Put every shot at eye level.
- Frame a giant like a portrait with space all around it.

## 4. Anime fight craft

- **Impact frames**: 1 to 4 frames where the image breaks into high contrast or inverted
  black-and-white silhouettes on the hit (Yutaka Nakamura; Vincent Chansard's Kaido and Yamato hits in
  One Piece Wano). They are a punctuation mark, not decoration: one per big hit, never on small ones.
- **Held frames**: Kanada-style timing holds a pose so long it "blanks out the action", then snaps.
  Irregular timing (hold, hold, snap) reads as power; even timing reads as floaty.
- **Smears and speed lines**: a stretched shape or straight lines on the fastest frame instead of
  motion blur (Spider-Verse dropped motion blur for graphic smears and lines).
- **Animate on twos**, mix in ones for fast moves and threes for heavy ones (Spider-Verse). Arcane
  runs 2D effects at 12 fps over 24 fps characters.
- **Angular lightning and shaped shadows** (Kanada): effects drawn as bold shapes, not soft noise.
- **Power clash**: two attacks meet, the light between them grows, the environment cracks (sky splits,
  clouds blow out in a ring, ground breaks), then one side breaks through.
- **Light flashes when fighters are hidden**: inside a cloud, show only bursts of light and the cloud
  shape changing. The audience fills in the fight.

## 5. Scale (giant creature shots)

- Low camera and the subject filling or overflowing the frame.
- A reference object in every shot: peak, cloud layer, birds, the other dragon's head.
- POV at a small thing's eye level looking up.
- Isolating light: the giant against a lit cloud or a sky break.
- Atmosphere between camera and subject: the far dragon is lighter and bluer than the near one.
- Slow, heavy movement for big bodies; fast only at the strike *(craft)*.
- Godzilla Minus One: the creature reads like a mountain, and scale is shown in every shot.

## 6. Effects, atmosphere and light

- **Lighting tells power**: lightning, fire and flashes must light the set and the dragons, not sit
  on top as a flat shape. A strike lights the clouds from inside, throws hard shadows, and leaves a
  short afterglow.
- **Rim light** separates a dragon from the sky. Dusk dragons need a bright edge or a darker backdrop.
- **Motivated light**: every light comes from something (sun, fire, lightning). HTTYD uses warm
  motivated light and treats the landscape as a character.
- **Atmosphere**: fog and mist between layers (Blender mist pass, volumes or cards), god rays in a
  break, clouds that react (blown back by a wingbeat, burst by a hit).
- **Debris and secondary motion**: rock chips, cloud wisps, sparks, embers, smoke trails all say
  "something heavy happened" *(craft)*.
- **Textures**: Arcane paints textures and projects painted backgrounds; real-world surface detail
  (rock, scale, cloud) beats flat colour. Avoid procedural patterns that read as patterns (our storm
  sky shows concentric rings).
- **Colour moves with the story**: warm calm, cold threat, a white or hot peak at the climax, a
  changed palette after.

## 7. Lessons from the two C++ projects you liked

**cpp-motion-guide** (previs rules, read from its README):
- "Block the action with simple shapes and clear silhouettes" before any detail.
- "Keep scale and screen direction consistent."
- For each shot, set camera position, lens and move on purpose, then check the **start, middle and
  end** of the shot and **both sides of every cut**.
- WHITEOUT: hold the creature back, don't show it too early.

**cpp-3d-styles** (630 short styles, each a 6 s clip with a recipe and C++ code, MIT licence):
- The idea that matters for us: an agent should **pick a proven look from a library** (a lighting,
  camera and timing recipe) instead of inventing one each time. Example style: "Wet streets at night".
- Its reference films (Night Shift, Twelve Steps from the Sea, Parkour) look good in one frame
  because light, value and framing are designed first, detail second.
- I could read the descriptions, not the code of each style. Fit for us: a small **shot recipe
  library** for OpenBlendEye (for example "stare down", "power clash", "reveal through cloud",
  "fall"), each with camera height, lens, move, light and timing, that a shot plan can name.

## 8. Shot checklist

Before a shot is called done, answer yes to these:

1. Can I say in a few words what this shot tells the audience?
2. Is the camera height chosen on purpose (low, eye, high)?
3. Do I know where each fighter is, and are they on the same screen side as last shot?
4. Is the shot length different from its neighbours?
5. Does the cut land on a move, at the peak of the move?
6. Is there a held beat before the big move in this shot (if it has one)?
7. Does the hit touch: bodies meet, the struck one recoils?
8. Does the world react: light, cloud, rock, air?
9. Is there an impact frame or a short hold on the biggest hit, and only there?
10. Does each dragon read against the background when I squint (value gap, rim light)?
11. Is there something in the frame that shows scale or depth (foreground, haze, a reference)?
12. Does the colour fit this point of the story?
13. Start, middle, end of the shot and both sides of each cut look right in still frames.

## 9. Free tools and techniques that fit (nothing installed)

| What | Where | Use |
|---|---|---|
| Camera Shakify | Blender extensions site, free | real captured handheld shakes, layered on a camera |
| Glare node (fog glow, streaks) | built into Blender compositor | flash bloom, lightning glow |
| Grease Pencil + Line Art | built in | speed lines, smears, impact frame line work |
| Freestyle | built in | ink outlines for silhouette impact frames |
| Mist pass, volumes, cloud cards | built in | atmosphere, depth haze |
| Lens Distortion node | built in | punch-in on hits |

Paid ones exist (a speed-lines add-on and an anime impact-frames pack); listed only, not bought.
Installing any of these needs your yes.

## 10. Taste checks (what the eye can score)

The new taste eye is `openblendeye/taste_eye.py`. It reads a clip or a folder of frames, works on
320×180 frames with numpy only, and scores each check 0 to 100.

| Check | What it looks for | Good |
|---|---|---|
| T1 shots | average shot length and how much lengths vary | about 1 to 2.5 s, variety 0.6 or more |
| T2 cut on action | cuts that land while something moves, at the peak of the move | 60% or more |
| T3 ma | a held beat 3 to 12 frames before each big move | every big move |
| T4 impact frames | a 1 to 6 frame value break near each big move | one per big move |
| T5 camera | steady when calm, a short small shake after hits, no thrashing (over 3% of frame) | steady + small shake |
| T6 values | clean dark and light split, full range | split over 70% |
| T7 colour | colour temperature changes over the clip | spread 0.25 or more |
| T8 contact | big moves marked by a cut, flash or hold | every big move |
| T9 rhythm | runs of equal shot lengths | never more than 2 in a row |
| T10 screen direction | dragons swapping screen sides across cuts | few swaps |
| T11 touch | dragons meeting on screen, above all at big moves | contact at big moves |
| T12 shot sizes | mix of wide, medium, close, extreme close | all four present |
| T13 subject read | light gap between each dragon and what is behind it | 0.18 or more |
| T14 depth staging | one dragon in front of the other, not side by side | most two-dragon shots |
| T15 camera height | horizon position per shot (rough guess) | not mostly eye level |

Run it: `python -m openblendeye.taste_eye clip.mp4 out_dir --dragons`.
Test: `python tests/test_taste_eye.py` (a metronome clip must fail rhythm; a crafted clip with a held
beat and a flash must pass).

Limits, honestly: the eye measures timing, values and on-screen positions. It can't tell if a pose
is expressive, if a hit is readable, or if effects are beautiful. Those stay my own look at frames.
T11 uses 2D overlap, which is not the same as real contact. T15 guesses the horizon from the strongest
row edge and can be fooled by cloud edges.

## 11. Grade of the 20 s preview (Dec 16)

**Taste eye: 61.3 of 100.**

| Check | Score | What it found |
|---|---|---|
| T1 shots | 91 | 26 shots, average 0.8 s, good variety overall |
| T2 cut on action | 100 | cuts land on motion (but see T9) |
| T3 ma | 33 | only 1 of 6 big moves has a held beat before it |
| T4 impact frames | **0** | no flash or value break on any of the 6 big moves |
| T5 camera | 45 | first three shots locked still; flurry camera thrashes 15 px at 320 wide |
| T6 values | 85 | clean split |
| T7 colour | 100 | warm dusk to cold storm works |
| T8 contact | 67 | 4 of 6 big moves marked |
| T9 rhythm | **0** | 13 shots of exactly 8 frames in a row in the flurry |
| T10 screen direction | 73 | dragons swap sides 7 times in 19 cuts |
| T11 touch | 50 | overlap in half the two-dragon shots, contact at 0 of the 3 big moves where both show |
| T12 shot sizes | 80 | 1 wide, 14 medium, 11 close, no extreme close |
| T13 subject read | **47** | dragons barely separate from the sky (gap 0.09, want 0.18) |
| T14 depth staging | 100 | most shots put one dragon in front |
| T15 camera height | 100 | rough guess, mixed heights |

**My own look at the frames** (strips in `open-blend-eye/taste/`):
- **The impact (shot 5)**: the dragons fly side by side, far apart, at the same depth, eye-level
  profile. No contact, no flash, no recoil. The storm dragon is stiff like a statue. This is the
  weakest shot and it should be the strongest.
- **The flurry**: metronome cuts every 8 frames, camera positions that jump around, screen sides
  swapping, a camera that jerks with the claw.
- **The strike (shot 9)**: the lightning is a flat white zigzag on top. It lights nothing; no bloom,
  no flash, no afterglow. The fire dragon barely reacts.
- **Glitch near frame 368**: the camera sits inside or against a dark rock, blurry.
- **Look**: flat light, no rim light, dusk dragons merge with the sky; the storm sky shows fake
  concentric rings; no fog layers between the dragons; no fire, smoke, shockwave, debris or cloud burst.
- **Story**: no stare-down or held beat before the first clash; no extreme close shot (eye, claw);
  mostly eye-level cameras.

## 12. What I'd apply first

**One stage: rebuild the impact moment (shot 5) to the checklist, then judge it before touching
anything else.** Bodies actually collide; a 3-frame held beat before; one 2-frame impact frame on the
hit; a short decaying shake; the struck dragon recoils; the clouds blow out around them. It is the
weakest shot and it is the heart of the fight, so it is the best single proof that this guide works.

Next in order: break the flurry's metronome (vary lengths, keep sides, free the camera from the
claw); make the strike lightning light the set; then a lighting pass with rim lights. Each one needs
your yes first.

---

## Sources

Editing: frame.io blog (fight scene editing, Haywire and Fallout examples); StudioBinder (180° rule,
shot sizes, camera angles). Anime: Animétudes (Kanada style); Know Your Meme and Buttondown notes on
impact frames (Nakamura, Chansard); Sportskeeda (One Piece sky split). Timing: Final Draft blog (ma,
Miyazaki quote); wikidocs notes on pause, burst, pause. Game feel: uhiyama (hit-stop and shake
timings). Scale: Medium article on filming kaiju scale. Spider-Verse: Cartoon Brew. Arcane: RedShark
News. How to Train Your Dragon 2025: British Cinematographer (Bill Pope). C++ projects: cth9191
cpp-motion-guide README on GitHub; petergpt cpp-3d-styles description. Camera Shakify: Blender
extensions site.
