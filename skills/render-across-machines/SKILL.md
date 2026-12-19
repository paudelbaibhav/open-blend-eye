---
name: render-across-machines
description: How to split one Blender film render across the Legion GPU, the Acer and the cloud CPU so every frame matches, and how to move files between them.
---

# Render across machines

Since Dec 19 all work runs on the cloud machine; for GPU frames use Kaggle through GitHub Actions (`skills/kaggle-gpu-render`). The Legion notes below are history.

## Before you start
- Build the scene once per machine from the same plan file and the same commit; never hand-edit a .blend on one machine only.
- Bake anything random or simulated on one machine and ship the result, not the settings: camera shake (Camera Shakify) goes into `cams.json` with `--cams_out`, then every other machine reads it with `--cams_in`. Check the md5 matches.
- Simulation caches (Mantaflow smoke) are too big to move. Give the frames that need the cache to the machine that baked it; give the others the frames before the effect starts.

## Who renders what (car remake, Dec 18)
- Legion RTX 3060 laptop, OptiX: about 23 s a 1080p frame at 48 samples. It works backward from the last frame.
- Cloud CPU (4 cores): about 10 minutes a frame for the same scene. It works forward from frame 1.
- Acer (8 GB RAM, MX130 2 GB): the v2 scene (1.2 million tree faces) did not fit on the MX130; CUDA spilled into system memory and hit the 3.2 GB guard. Use its processor: about 14 minutes a 1080p frame at 48 samples, peak 3.6 GB, so its memory guard sits at 4 GB.
- Stop the fast machine when it meets the slow ones; every run skips frames already on disk, so it can restart with `--load` and a new range.

## Power
- A laptop on battery drops its GPU to a quarter of its power: the Legion went from 23 s to 117 s a frame. Check `Win32_Battery.BatteryStatus` (1 = battery, 2 = charger) before a long render.
- On battery, pause the render and run `claude_tools\obe_resume_on_ac.ps1`: it checks every 20 s, starts the render with `--load` when the charger is in, and stops it again if the charger comes out. Ask him once to plug it in; don't keep asking.

## Moving files
- extensions.blender.org and some other hosts are blocked from the cloud: do not route around it. Make the files on the Legion and bring them over.
- `tools/bytes_png.py pack` turns any files into lossless PNGs (6.8 MB a piece, md5 in a manifest); read the PNG through Desktop Commander, then `unpack` on the cloud.
- `tools/npz_shrink.py` halves mesh files (float16 vertices, delta indices) before packing.
- Don't move 384 PNG frames (1.4 GB). Encode each machine's frames into one mp4 on that machine with `tools/frames_to_mp4.py` (Blender's own FFmpeg, near-lossless, about 130 KB a frame), pack the mp4, and join the pieces on the cloud with ffmpeg.
- A Desktop Commander read breaks above about 7.2 MB, so a single 1080p PNG (about 4 MB) can come over as it is.
- On the Legion run every Python tool with `blender.exe -b --factory-startup --python tool.py -- args`: its standalone Python cannot load numpy.

## Check with the eyes
Look at one frame from each machine side by side at the hand-over points (same shot, neighbouring frames) before you join the film: brightness, grain and tree colour must match.
