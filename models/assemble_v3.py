"""Preview v3, the 2D finishing step: impact frames, bolt bloom, and the mp4.

Rendered frames come out of Blender clean. Anime fights sell their biggest hits with one to three frames
that break the picture (FIGHT_STYLE_GUIDE.md, "impact frames"): the shot drops to two tones, the bodies go
to solid ink, the world goes to paper. The taste eye's T4 check looks for exactly this: a value break of
six frames or fewer on a big move. This step paints those frames from the render itself, so no extra
Blender pass is needed:

- the dragons come from the same colour keys the taste eye uses (red fire dragon, saturated blue storm
  dragon), grown a little and softened so the ink reads as a clean silhouette
- everything else is the render's own light turned over and cut to three tones, warm paper at dusk and
  cold paper in the storm, so the set's shapes still read behind the ink
- the lightning strike gets a bloom: the bolt's brightest pixels blurred and added back

Run:  python3 models/assemble_v3.py <frames_dir> <out.mp4> [--fps 24]
Frames are named f_0001.png ... as models/../scripts render them. Needs numpy, Pillow and ffmpeg.
"""
import os
import subprocess
import sys

import numpy as np
from PIL import Image, ImageFilter

# the three big hits of preview v3 (after the held beats): the impact, the last flurry hit, the strike
IMPACT = {176: "dusk", 177: "dusk", 282: "dusk", 283: "dusk", 390: "storm"}
BLOOM = range(389, 396)
PAPER = {"dusk": np.array((0.98, 0.93, 0.84)), "storm": np.array((0.86, 0.92, 1.0))}
INK = np.array((0.04, 0.03, 0.05))


def subject_mask(rgb):
    """Both dragons, from the taste eye's colour keys (taste_eye.subject_masks), as one soft mask."""
    r, g, b = rgb[..., 0], rgb[..., 1], rgb[..., 2]
    mx, mn = rgb.max(-1), rgb.min(-1)
    sat = (mx - mn) / (mx + 1e-6)
    red = (r > 0.25) & (r > g * 1.7) & (r > b * 1.5) & (sat > 0.45)
    blue = (b > r * 1.35) & (b > g * 1.05) & (sat > max(0.35, float(np.median(sat)) + 0.28)) & (b > 0.25)
    m = Image.fromarray(((red | blue) * 255).astype(np.uint8))
    # close the small holes the keys leave in fur and wing webbing, then soften the edge
    m = m.filter(ImageFilter.MaxFilter(7)).filter(ImageFilter.MinFilter(5)).filter(ImageFilter.GaussianBlur(1.2))
    return np.asarray(m, np.float32) / 255.0


def impact_frame(rgb, mood):
    """Dusk: ink dragons on paper. Storm: the negative, white dragons and bolt on ink, so the two kinds
    of impact frame differ the way the two moods do. Tones are cut at the frame's own percentiles
    (fixed cuts turned the dark storm frame into speckle), on a lightly blurred light value."""
    luma = rgb @ np.array((0.2126, 0.7152, 0.0722))
    luma = np.asarray(Image.fromarray((luma * 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(2.0)),
                      np.float32) / 255.0
    paper = PAPER[mood]
    mid = 0.5 * (paper + INK)
    m = subject_mask(rgb)[..., None]
    if mood == "dusk":
        lo, hi = np.percentile(luma, [18, 45])
        tone = np.where(luma < lo, 0.0, np.where(luma < hi, 0.5, 1.0))[..., None]
        bg = np.where(tone > 0.75, paper, np.where(tone > 0.25, mid, INK))
        return bg * (1 - m) + INK * m
    lo, hi = np.percentile(luma, [70, 94])
    tone = np.where(luma > hi, 1.0, np.where(luma > lo, 0.5, 0.0))[..., None]
    bg = np.where(tone > 0.75, paper, np.where(tone > 0.25, 0.35 * paper + 0.65 * INK, INK))
    return bg * (1 - m) + paper * m


def bloom(rgb, strength=0.9):
    luma = rgb @ np.array((0.2126, 0.7152, 0.0722))
    bright = np.clip((luma - 0.75) / 0.25, 0, 1)[..., None] * rgb
    im = Image.fromarray((np.clip(bright, 0, 1) * 255).astype(np.uint8))
    glow = sum(np.asarray(im.filter(ImageFilter.GaussianBlur(r)), np.float32) / 255.0 for r in (4, 12, 28)) / 3
    return np.clip(rgb + strength * glow, 0, 1)


def finish(src, dst):
    os.makedirs(dst, exist_ok=True)
    names = sorted(n for n in os.listdir(src) if n.startswith("f_") and n.endswith(".png"))
    done = {"impact": [], "bloom": []}
    for n in names:
        f = int(n[2:6])
        rgb = np.asarray(Image.open(os.path.join(src, n)).convert("RGB"), np.float32) / 255.0
        if f in IMPACT:
            rgb = impact_frame(rgb, IMPACT[f])
            done["impact"].append(f)
        elif f in BLOOM:
            rgb = bloom(rgb, 0.9 if f <= 391 else 0.5)
            done["bloom"].append(f)
        Image.fromarray((np.clip(rgb, 0, 1) * 255 + 0.5).astype(np.uint8)).save(os.path.join(dst, n))
    return done


def encode(frames, out, fps=24):
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-framerate", str(fps), "-start_number", "1",
                    "-i", os.path.join(frames, "f_%04d.png"), "-c:v", "libx264", "-crf", "17",
                    "-pix_fmt", "yuv420p", out], check=True)


if __name__ == "__main__":
    a = sys.argv[1:]
    src, out = a[0], a[1]
    fps = int(a[a.index("--fps") + 1]) if "--fps" in a else 24
    dst = src.rstrip("/") + "_finished"
    print(finish(src, dst))
    encode(dst, out, fps)
    print("wrote", out)
