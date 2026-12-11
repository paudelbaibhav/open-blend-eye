# Lily from a real photo: what the eye caught, round by round

The chair and the bicycle were built from numbers. The lily is the first model built from a
real photo: `reference.png`, a Citronella lily (Turk's cap shape) seen from below against the
sky, by Derek Ramsey / Chanticleer Garden, CC BY-SA 3.0 (see `REFERENCE.md`).

`models/lily.py` builds it as a gray model, 27 parts: six tepals (three inner, three outer)
with a backward curl, wavy edges, a cupped middle, a groove along the midrib and a twisted tip;
six stamens (a filament that rises a little, then bends down and out under its own weight,
and a long anther hung across its tip); the pistil (ovary, a style that sags then turns up,
a three-lobed stigma); the receptacle, the flower stalk, the stem, a bud on its own stalk and
a leaf. `models/check_lily.py` runs the eye each round.

## The photo reference loop

Every round starts by looking at the photo again, not at a written description of it. Where
the photo and the plan disagreed, the photo won. Each round:

1. The photo is cut out from the sky, and split into colour groups: the flower head (yellow),
   the anthers (brown), the stalks and the bud, and the leaf (green).
2. The camera is matched: its direction, distance, roll and framing are searched until the
   model's outline sits on the photo's outline. With `--fit` the tepal shapes and the stamens
   are fitted too.
3. The gray model is rendered from that camera at the photo's size, and three pictures are
   written side by side: the photo, the gray model, and the overlap (green where both have the
   flower, red where only the photo has it, blue where only the model has it), with a score:
   overlap = both / either.
4. The rest of the eye runs as for the chair and bike: pokes between every pair of parts,
   every part attached, one piece, sizes against a real lily, the six tepals spread evenly
   round the axis and of similar length, stamens alike, pistil on the axis.

After each round I looked at the side by side myself, wrote down what still differed from the
photo, and changed the model.

Each round's output is in `round_N/` here: `checks.txt` (the short list), `photo/side_by_side.png`
and `photo/overlap.png`, `photo/match.json` (scores and camera), and `shape.json` (every knob).

## Round 1: 62% outline match (draft)

Seen in the photo: the tepals are much wider than the draft's and curl back further, and the
stamens fan out wide and hang well below the flower, while the draft's were bunched together.
Change: a first camera match and a fit of the tepal width, curl and opening.

## Round 2: 71%

Seen in the photo: the stem, the flower stalk, the bud and a leaf tip are all in the frame and
the model had none of them. Change: traced the stalks and the bud on the photo and lifted
those points into 3D at the depth of the flower's base, plus 30 mm behind it.

## Round 3: 80%, 17 problems (first full check)

- Filaments poked 0.7 mm into the base of three tepals.
- Neighbouring tepals cut into each other by about 0.25 mm in three places.
- The bud was not attached to its stalk.
- The six tepals were too different in length, the filaments measured 73 mm (a real lily is
  40 to 65) and the pistil 85 mm (50 to 80).
- Photo match: stalks only 41%, anthers only 18%.

The 73 mm was the model's own fault: the filament's droop was added on top of its length, so
the more it hung the longer it got. Filaments and style now bend at a fixed length. The
filaments now start a little higher on the receptacle and rise straight for 6 mm before they
bend, the ovary is smaller and the tepal groove starts later, so nothing pokes at the base.
The bud now hangs from the end of its stalk.

## Round 4: 81%, 8 problems

- Two stamens crossed each other (anther into filament 1.6 mm).
- Tepal 4 and 5 still cut in by 0.25 mm.
- Anthers matched the photo only 15%.

The anther score was no help for fitting: the anthers are small, so moving a stamen a little
either touches its photo blob or misses it, with nothing in between. Change: I marked the six
anther centres and the stigma on the photo as landmarks, and the stamens and pistil are now
fitted to those points. Each stamen stays based at its own tepal and only its direction
turns, so they can't cross.

## Round 5: 2 problems

The stamens now fan out and hang like the photo: anthers within 12 pixels of the photo's,
stigma within 2. Left: anthers 34% (needs 35%) and tepal 4 and 5 cut in by 0.22 mm.

## Rounds 6 to 8: neighbouring tepals

Seen in the photo: the tepal tips curl back and twist sideways, and the bud is longer than
the model's. Change: a twist at the tip of each tepal, and a 70 mm bud. The twist made tepal 4
cut into tepal 5 by 0.69 mm, so the twist was limited, the inner and outer whorls were spaced
2 mm apart, and the fit was given a penalty for every pair of tepals that cut into each other.
At a weak penalty (round 8) the fit still traded a 0.22 mm cut for a better outline.

## Round 9: clean

Nothing flagged, with a stronger penalty.

- Photo match: whole outline 81%, flower head 82%, stalks 61%, anthers 37%. Anther centres
  within 8 pixels of the photo, stigma within 0.
- Sizes against a real lily: tepals 63 to 81 mm long and 27 to 35 mm wide, 112 mm across,
  filaments 65 mm, anthers 17 mm, pistil 70 mm, bud 70 x 21 mm, stem 6.8 mm thick.
- Tepals spread 48 to 75 degrees apart, all 27 parts attached and in one piece.

What still differs from the photo (red in the overlap): the hooked tip of the top tepal, a bit
of the bud's widest part, and the leaf, which is mostly hidden in the photo.

## The eye's own mistakes, fixed in the tools

- `photo_ref.py` drew the model's outline with the camera's framing shift the wrong way round.
  The scores and the camera fit used the same drawing, so they agreed with each other, but the
  gray picture Blender rendered sat off to one side of the photo. The new test
  (`tests/test_photo_ref.py`) caught it on a scene with a known camera. After the fix the lily's
  saved camera shift was flipped to match; the outline and the scores are exactly the same
  (81%), and round 9's pictures were rendered again so the gray model lines up with the photo.
- With the camera fixed, the stem runs off the left edge of the frame, as it does in the photo.
  The layout report then asked for a grid column left of column A, and the column naming never
  finished on a negative number, so the check hung. Cells are now clamped to the first column,
  and a negative column raises an error instead of hanging.
- Parts the photo can't show (stalks behind the tepals) were counted as misses; the score now
  leaves out the area covered by the flower head.
- The anther group at first took in the bud (both are orange-brown); it now uses a stricter
  brown rule and a region.

Gray preview from a new angle: `preview.png` (`models/render_lily.py`, Workbench on the CPU).
Before and after: `before_after.png` (round 1 overlap against round 9).
