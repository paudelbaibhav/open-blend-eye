# Reference: a full-body scan of a man in an A-pose

- Source: "A-Pose - Male Full Body 3D Scan" by OverseerThuror, CC BY 4.0, via Sketchfab
  (https://sketchfab.com/3d-models/a-pose-male-full-body-3d-scan-78c2d136f91c46a8a696d5bacfde2daf).
  The author published the scan openly for reuse and the page does not name the person. It is
  used here as a reference for shape only, not to identify anyone.
- 14 views about 25 degrees apart, captured from Sketchfab's web viewer on Dec 12, 2026 (renders of
  the photo-textured scan, not camera photos), 784 x 950 px each, the man about 890 px tall.
  Kept at `/mnt/project-files/open-blend-eye/human/` (`turn_00_000deg_front.png` to
  `turn_13_325deg_front_left.png`, with `reference.txt` and `contact_sheet.png`). The images are
  not copied into the repository; `contact_sheet.png` here is the eye's own sheet.
- He wears a hoodie, cargo shorts, a cap and high-top sneakers. The gray model is the person as
  seen, so the clothes are sculpted as gray form; no textures, hair or colours.
- No size is given. The model is scaled to 1.78 m from the soles to the top of the cap
  (`--height` in `models/make_human.py`), a typical adult height.

What the views can't show:
- No view from above or below: the cap's crown, the tops of the shoulders and the soles are seen
  only edge on.
- The viewer's textures are soft, so the face, hands and ears are blurry up close. Fine detail in
  those parts is limited by the views, not by the model.
- The angles are rough (turned by hand), so the eye solves each camera.
