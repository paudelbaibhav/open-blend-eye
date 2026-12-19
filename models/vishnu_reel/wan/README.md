# Vishnu reel: Wan 2.2 VACE scripts (series channel)

Everything needed to rebuild the video-model pass of the Vishnu vs Madhu and Kaitabha reel.
Inputs live in the series project folder (/mnt/project-files/series/: references/, animatic/control/), not in this public repo.

1. `make_refs.py OUTDIR`: crops the character sheets into one reference picture per clip (front views, faces, heads).
2. `make_clips_v2.py BUNDLE`: per-clip prompt, negative, control video, strength and reference; writes clips.json + controls.
   `closeup_depth.py` makes the soft synthetic bust depth used for the close-ups (clips 4 and 7) instead of the Blender egg head.
3. Seal the bundle (tar.gz) with `tools/kaggle/seal.py` to the inputs public key printed by job mode `pubkey`, save as
   `kaggle/private/inputs.bin`, set `kaggle/job.json` (template `tools/kaggle/vishnu_reel_v2_template.py`, field `only` = clips) and push:
   the workflow runs it in the private Kaggle notebook "animation".
4. `fetch_outputs.py RUN_LOG OUTDIR`: pulls the sealed outputs out of the run log; needs the output private key
   (kept in the series project folder, never on GitHub).
5. `cut_reel.py CLIPS OUT`: 16 to 24 fps, cut per animatic/edit_list.csv into the 51.4 s reel.

Method from Dec 19 on: one clip at a time (two takes on the two T4s), check, redo until good, save to series/generated/v2/.
See docs/BUILD_LOG.md steps 62-63 for settings and lessons.
