# Reference: an invented stocky man from a generated turnaround sheet

- Source: an 8-view turnaround sheet that Baibhav generated with an image model on Dec 12, 2026,
  from the prompt in `docs/CHARACTER_SHEET_GUIDE.md`. The character is invented, not a real
  person: a short, stocky, bald man in his 50s with a short gray beard, in tight dark gray boxer
  briefs, barefoot, in an A-pose.
- The sheet is 2172 x 724 px, kept at
  `/mnt/project-files/open-blend-eye/character_stocky/stocky_turnaround_sheet.png`. The 8 views
  cut from it (`split_sheet.py`, 460 x 724 px each, the man about 557 px tall) are in `views/`
  beside it, named `turn_00_000deg_front.png` to `turn_07_315deg_front_right.png`. The images
  are not copied into the repository; `contact_sheet.png` here is the eye's own sheet.
- The views are meant as front, front-left 45, left 90, back-left 135, back 180, back-right 225,
  right 270 and front-right 315 degrees, orthographic, on one ground line. Checked: view 2 shows
  his left side and view 6 his right, as asked; the 360 eye places the turns within about 13
  degrees of those steps (0, 47, 92, 128, 167, 231, 267, 320) with each held near its step.
- The sheet gives no size. The prompt said about 165 cm, so the model is 1.65 m from the soles
  to the top of the head (`--height 1.65`).
- Built as a bare base body (`"outfit": "bare"` in `params.json`): the briefs are part of the
  body's shape, and clothes come later as separate pieces. Gray only: no colours or skin.

What the views can't show:
- No view from above or below: the top of the head, the tops of the shoulders and the soles are
  seen only edge on.
- The drawings are small (557 px for the whole man), so the face, hands, ears and toes give little
  detail to match up close.
