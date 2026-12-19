# Vishnu vs Madhu and Kaitabha: grey Blender animatic (Dec 19)

Blocking, camera and timing only, built to the direction plan (../vishnu-madhu-kaitabha-direction.md):
51.4 s, 21 shots, cut from 11 generation clips plus the plain wide for shot 6. Blocky grey proxies,
no materials, no shading work, no effects beyond plain placeholder shapes. Madhu keeps his heavy
spiked mace (new sheet, Dec 19).

## Files
- `vishnu_animatic_grey.mp4`: the whole cut, 480 x 832 (9:16), 24 fps, with shot number, note and timecode burned in the top bar. Shot 6's night and day cycle is faked by brightness only (it is compositing).
- `vishnu_animatic_contact.jpg`: the middle frame of every shot, in order.
- `edit_list.csv`: for every shot, edit in and out, the clip it comes from and the clip frames used.
- `control/clipNN_grey_24fps.mp4` and `control/clipNN_depth_24fps.mp4`: the control videos for the video model, one per generation clip (120 frames, 72 for clip 10).
- `control/clipNN_*_16fps_81f.mp4` (49 frames for clip 10): the same resampled to 16 fps with 4n+1 frames, Wan 2.2 14B's native length, ready to load.
- `control/shot06_plain_wide_*`: shot 6 (no video model).
- `blend/`: one .blend per clip (Blender 4.0) to open and change.

Depth is near white, far black, with a fixed range per clip so it does not flicker.
Control renders are Workbench, flat grey, no shadows and no motion blur (sharp key poses for the model).
Inside a clip with several shots the camera cuts at the plan's times; the half-second gaps between
shots in clips 2 and 3 are handles that the edit does not use.

## Rebuild
Scripts are in paudelbaibhav/open-blend-eye, branch claude/vishnu-animatic-grey, models/vishnu_reel/.
`blender -b --factory-startup -P build.py -- --clip 02 --render --out DIR` then `python3 assemble.py RENDER OUT`.
