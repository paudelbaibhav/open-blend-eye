"""Soft synthetic depth for close-ups: a smooth head-and-shoulders bust, no proxy geometry. Usage: closeup_depth.py OUT.mp4 MODE"""
import sys, os, subprocess, tempfile
import numpy as np
from PIL import Image, ImageFilter
out, mode = sys.argv[1], sys.argv[2]
W, H, N = 480, 832, 81
yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
def frame(scale, cx, cy, tilt=0.0):
    # head: ellipse centred at (cx, cy) in "base" units scaled; base face width ~ 0.62*W at scale 1
    fw, fh = 0.31 * W * scale, 0.42 * W * scale
    hx = (xx - cx) / fw
    hy = (yy - cy) / fh
    head = np.clip(1 - (hx ** 2 + hy ** 2), 0, 1) ** 0.5
    neck = np.clip(1 - ((xx - cx) / (0.18 * W * scale)) ** 2, 0, 1) ** 0.5 * (yy > cy + 0.6 * fh) * 0.75
    shy = cy + 1.25 * fh
    sh = np.clip(1 - ((xx - cx) / (0.75 * W * scale)) ** 2 - ((yy - shy - 0.5 * fh) / (0.8 * fh)) ** 2, 0, 1) ** 0.5 * 0.7
    cr_cy = cy - 1.15 * fh  # tall crown above the head
    crown = np.clip(1 - ((xx - cx) / (0.20 * W * scale * (1 + (yy - cr_cy) / (1.6 * fh)))) ** 2 - ((yy - cr_cy) / (0.55 * fh)) ** 2, 0, 1) ** 0.5 * 0.9
    d = np.maximum(np.maximum(np.maximum(head, neck * (yy < shy + 0.2 * fh)), sh), crown)
    d = 0.12 + 0.88 * d  # far = dark
    img = Image.fromarray((d * 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(8))
    return img.convert("RGB")
tmp = tempfile.mkdtemp()
for i in range(N):
    t = i / (N - 1)
    if mode == "push":      # clip 7: close-up of the whole face -> extreme close-up on the eyes
        e = t * t * (3 - 2 * t)
        s = 1.0 + 2.2 * e
        eye_y = 0.40 * H                      # eyes stay at 40% of frame height
        cy = eye_y + 0.12 * W * s             # head centre sits below the eye line
        img = frame(s, W / 2, cy)
    else:                   # clip 4: steady close-up, slow 8% push, slight nod at the end
        s = 1.2 + 0.08 * t
        nod = 10 * np.sin(np.clip((t - 0.72) / 0.28, 0, 1) * np.pi)
        img = frame(s, W / 2, 0.42 * H + nod)
    img.save(os.path.join(tmp, f"{i:04d}.png"))
subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-framerate", "16", "-i", os.path.join(tmp, "%04d.png"),
                "-c:v", "libx264", "-crf", "12", "-pix_fmt", "yuv420p", out], check=True)
print(out)
