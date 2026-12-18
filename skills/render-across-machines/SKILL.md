---
name: render-across-machines
description: How to split one Blender film render across the Legion GPU, the Acer and the cloud CPU so every frame matches, and how to move files between them.
---

# Render across machines

## Before you start
- Build the scene once per machine from the same plan file and the same commit; never hand-edit a .blend on one machine only.
- Bake anything random or simulated on one machine and ship the result, not the settings: camera shake (Camera Shakify) goes into `cams.json` with `--cams_out`, then every other machine reads it with `--cams_in`. Check the md5 matches.
- Simulation caches (Mantaflow smoke) are too big to move. Give the frames that need the cache to the machine that baked it; give the others the frames before the effect starts.

## Who renders what (car remake, Dec 18)
- Legion RTX 3060 laptop, OptiX: about 23 s a 1080p frame at 48 samples. It works backward from the last frame.
- Cloud CPU (4 cores): about 10 minutes a frame for the same scene. It works forward from frame 1.
- Acer (8 GB RAM, MX130 2 GB): the v2 scene (1.2 million tree faces) did not fit on the MX130; CUDA spilled into system memory and hit the 3.2 GB guard. Use its processor, or give it light jobs.
- Stop the fast machine when it meets the slow ones; every run skips frames already on disk, so it can restart with `--load` and a new range.

## Moving files
- extensions.blender.org and some other hosts are blocked from the cloud: do not route around it. Make the files on the Legion and bring them over.
- `tools/bytes_png.py pack` turns any files into lossless PNGs (6.8 MB a piece, md5 in a manifest); read the PNG through Desktop Commander, then `unpack` on the cloud.
- `tools/npz_shrink.py` halves mesh files (float16 vertices, delta indices) before packing.
- On the Legion run every Python tool with `blender.exe -b --factory-startup --python tool.py -- args`: its standalone Python cannot load numpy.

## Check with the eyes
Look at one frame from each machine side by side at the hand-over points (same shot, neighbouring frames) before you join the film: brightness, grain and tree colour must match.
