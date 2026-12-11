# Bicycle: what the eye caught, round by round

The bicycle is built in `models/bicycle.py` as a gray model only (no materials), from
28 parts: welded diamond frame with track ends, fork, two headset cups, stem, drop bar,
seatpost, saddle, and for each wheel a hub, rim, tyre and laced spokes (front radial,
rear 3-cross with spokes heads in and heads out), plus bottom bracket, both cranks,
chainring with spider, rear cog, a 96-link chain and two pedals. Sizes follow a real
adult road/track bike: 700c wheels (622 mm rim, 676 mm over the tyre), 73 deg head and
73.5 deg seat angle, 45 mm fork rake, 70 mm bottom bracket drop, 175 mm cranks, 420 mm
bar, 42 mm chainline. The chain is solved so both straight runs are whole 12.7 mm
pitches: the rear axle slides in the track end until the loop closes on an even link
count (closing error 0.0000 mm at 96 links).

`models/check_bicycle.py` runs the eye each round:

- layout views (front, side, top, camera) with the grid
- collisions on all 378 part pairs: nothing may poke through another part
- 34 joints that must touch (tyre on rim, every spoke set in its hub and rim, chain on
  both sprockets, cranks on the axle, pedals, headset, stem, bar, seatpost, saddle),
  and all parts must join into one piece
- 24 clearances with a minimum gap (tyres to frame and fork, chain, cranks, pedals, spokes)
- alignment: both tyres on the floor, each rim and tyre fitted to a plane and a circle,
  so a wheel that is tilted, off centre, out of round or not true is flagged, and both
  wheels must sit in the frame's centre plane
- symmetry of the centre parts (frame, fork, bar, stem, seatpost, saddle, rims, tyres,
  headset, bottom bracket)
- 16 sizes against the targets above (angles within 0.2 deg, lengths within 0.5 mm)

Each round's full output is in `round_N/` here (checks.txt is the short list).

## Round 1: 15 problems

- Both tyres were built inside out. The tyre's cross section went round the inside of
  the bead line instead of the outside, so each tyre sat inside its rim and spokes.
  That one fault gave 7 poke-throughs (tyre into rim 16.7 mm, into spokes up to 62 mm),
  both tyres 22.1 mm off the floor and a wheel diameter of 632 mm instead of 676.2.
- The down tube's end stuck 1.8 mm out below the head tube, into the lower headset cup.
- The chainstays covered the ends of the bottom bracket shell, 5.7 mm into the bearing cups.
- The fork blades ran 5.8 mm past the inside of the dropouts, into the front hub.
- The frame was 17.4 mm off symmetric: the weld left a thin disk inside the
  bottom bracket bore on one side.
- The bar measured 420.7 mm, not 420: the smooth curve overshot at the drops.

Changes: the tyre arc now goes round the outside; the down tube starts 12 mm higher
on the head tube; the chainstays start inside the shell; the fork blades end above
the dropouts and taper to 4 mm; the bar curve is held at 210 mm each side; the
bore cut no longer runs the weld's self union, and doubled or zero length edges are
cleaned after every cut (this also cleared 9 open edges in the frame).

The eye also made mistakes of its own on this first run, fixed in the tools:

- The chain is many small pieces that overlap and share faces, so the inside test
  could not tell inside from outside and gave false pokes (chain into rear hub 11.5 mm,
  into chainring 2.5 mm). `collide.py` now tests each closed piece on its own.
- Roundness used 1 deg slices, which split the rim's vertex rings and read 20 mm out
  of round. Now 5 deg slices in `checks.wheel_fit`.
- Head angle, rake and trail read 73.6 deg, 48.7 and 49 mm because stepped, tilted
  parts have box centres off their axis. The axis now comes from the vertex mean.
- Seat angle read 90 deg and saddle height 0, because the seatpost had only two rings
  for the axis fit. The seatpost now has rings along its length.

## Round 2: 5 problems

- The tyre was still wrong: the arc now went the right way but started at the wrong
  bead, so the cross section crossed itself. Tyre into rim 20 mm, into spokes 65.8 mm.
- Front tyre 2.6 mm from the fork crown (needs 4).
- Rear tyre 2.3 mm from the chainstays (needs 4).

Changes: the tyre arc runs from the top bead round the outside to the bottom bead;
the fork crown is 3 mm shallower underneath (6.3 mm gap); the chainstays now bow out
past the tyre and come back in to the track ends (7.1 mm gap), still 3.4 mm clear
of the chainring.

## Round 3: clean

Nothing flagged. All 34 joints touch, all 28 parts form one piece, all 24 clearances
kept, both tyres on the floor, both wheels round and true within 0.01 mm and in line,
13 centre parts mirror within 0.5 mm, and every size on target: wheelbase 999.3 mm,
chainstay 415.2, BB drop 70.0, BB height 268.1, head 73.0 deg, seat 73.5 deg, rake
45.0, trail 56.3, saddle height 730.7, bar 420.0, cranks 175.0, chainline 42.0 at both
sprockets, pedal clearance 81.1 mm.

Gray preview: `preview.png` (`models/render_bicycle.py`, Workbench on the CPU, a few seconds).
Before and after: `before_after.png` (round 1 camera view with pokes in red, against round 3).
