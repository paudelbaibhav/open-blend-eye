"""The dragon fight, final cut: the 2D finishing step on the full render.

Same finishing as preview v3 (models/assemble_v3.py): painted impact frames on the three big hits and a
bloom on the lightning strike. Two changes for the final:

- the fire breath (170 to 185) gets a soft bloom too, so the flame glows instead of sitting flat on the
  sky; kept light (0.35), the plume is already the brightest thing in those frames
- the impact frames stay where the taste eye found them in v4: 176-177 on the close shot of the heads,
  282-283 on the last flurry hit, 390 on the strike (frame numbers as rendered, from 1)

- the impact frames are painted from a sharp render with an exact dragon matte when one is given
  (models/matte_frames.py): on the final render the colour keys lost the dragons in the motion blur and
  fire of 176-177, and the frame read as paper and mush. In the storm frame the bolt joins the matte.

Run:  python3 models/assemble_v4.py <frames_dir> <out.mp4> [--matte <dir from matte_frames.py>]
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import assemble_v3 as A  # noqa: E402

import numpy as np  # noqa: E402
from PIL import Image, ImageFilter  # noqa: E402

BREATH = range(170, 186)


def matte_mask(path, rgb, mood):
    m = np.asarray(Image.open(path).convert("L"), np.float32) / 255.0
    m = (m < 0.5).astype(np.float32)
    if mood == "storm":   # the bolt is part of the hit
        luma = rgb @ np.array((0.2126, 0.7152, 0.0722))
        m = np.maximum(m, (luma > 0.85).astype(np.float32))
    im = Image.fromarray((m * 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(0.8))
    return np.asarray(im, np.float32) / 255.0


def finish(src, dst, matte=None):
    os.makedirs(dst, exist_ok=True)
    names = sorted(n for n in os.listdir(src) if n.startswith("f_") and n.endswith(".png"))
    done = {"impact": [], "bloom": [], "breath": []}
    for n in names:
        f = int(n[2:6])
        rgb = np.asarray(Image.open(os.path.join(src, n)).convert("RGB"), np.float32) / 255.0
        if f in A.IMPACT:
            mp = os.path.join(matte, f"m_{f:04d}.png") if matte else None
            if mp and os.path.exists(mp):
                rgb = np.asarray(Image.open(os.path.join(matte, f"f_{f:04d}.png")).convert("RGB"),
                                 np.float32) / 255.0
                mask = matte_mask(mp, rgb, A.IMPACT[f])
                keep = A.subject_mask
                A.subject_mask = lambda _rgb: mask
                try:
                    rgb = A.impact_frame(rgb, A.IMPACT[f])
                finally:
                    A.subject_mask = keep
            else:
                rgb = A.impact_frame(rgb, A.IMPACT[f])
            done["impact"].append(f)
        elif f in A.BLOOM:
            rgb = A.bloom(rgb, 0.9 if f <= 391 else 0.5)
            done["bloom"].append(f)
        elif f in BREATH:
            rgb = A.bloom(rgb, 0.35)
            done["breath"].append(f)
        Image.fromarray((np.clip(rgb, 0, 1) * 255 + 0.5).astype(np.uint8)).save(os.path.join(dst, n))
    return done


if __name__ == "__main__":
    src, out = sys.argv[1], sys.argv[2]
    dst = src.rstrip("/") + "_finished"
    matte = sys.argv[sys.argv.index("--matte") + 1] if "--matte" in sys.argv else None
    print(finish(src, dst, matte))
    A.encode(dst, out, 24)
    print("wrote", out)
