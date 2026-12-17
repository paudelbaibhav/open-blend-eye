"""Film grade: what a real camera and lens add after the light, done on the rendered frames.

Each step is one thing a real picture has and a clean render lacks:
- bloom: bright highlights (sun glints, tail lights, chrome) bleed a soft glow into the air and glass
- vignette: a real lens is a little darker toward the corners
- lateral chromatic aberration: red and blue land a fraction of a pixel apart toward the frame edge
- grain: fine, luminance-weighted noise that changes every frame, so flat areas never look plastic

All of it is kept faint on purpose: real-life photos give each of these away only on a close look.
numpy + OpenCV only; works on 8- or 16-bit PNGs; writes 8-bit PNGs ready for the encoder.
"""
import os
import sys

import cv2
import numpy as np


def load(path):
    im = cv2.imread(path, cv2.IMREAD_UNCHANGED)
    if im is None:
        raise FileNotFoundError(path)
    im = im[..., :3].astype(np.float32)
    return im / (65535.0 if im.max() > 255 else 255.0)


def to_lin(x):
    return np.where(x <= 0.04045, x / 12.92, ((x + 0.055) / 1.055) ** 2.4)


def to_srgb(x):
    x = np.clip(x, 0, None)
    return np.where(x <= 0.0031308, x * 12.92, 1.055 * np.power(x, 1 / 2.4) - 0.055)


def bloom(lin, amount=0.05, thresh=0.75):
    h, w = lin.shape[:2]
    lum = lin @ np.array([0.0722, 0.7152, 0.2126], np.float32)          # BGR order
    bright = lin * np.clip((lum - thresh) / (1.0 - thresh + 1e-6), 0, 1)[..., None]
    glow = np.zeros_like(lin)
    for s, wgt in ((0.004, 0.5), (0.012, 0.3), (0.035, 0.2)):         # sigmas as a share of width
        glow += wgt * cv2.GaussianBlur(bright, (0, 0), s * w)
    return lin + amount * glow


def vignette(lin, strength=0.16):
    h, w = lin.shape[:2]
    y, x = np.mgrid[0:h, 0:w].astype(np.float32)
    r = np.hypot((x - w / 2) / (w / 2), (y - h / 2) / (h / 2)) / np.sqrt(2)
    return lin * (1.0 - strength * r ** 2.2)[..., None]


def chroma(img, px=0.7):
    """Scale red out and blue in about the centre by px pixels at the corner."""
    h, w = img.shape[:2]
    diag = np.hypot(w / 2, h / 2)
    out = img.copy()
    for ch, sign in ((2, 1.0), (0, -1.0)):                              # R out, B in
        s = 1.0 + sign * px / diag
        m = np.float32([[s, 0, (1 - s) * w / 2], [0, s, (1 - s) * h / 2]])
        out[..., ch] = cv2.warpAffine(img[..., ch], m, (w, h), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REFLECT)
    return out


def grain(srgb, seed, amount=0.018):
    rng = np.random.default_rng(seed)
    h, w = srgb.shape[:2]
    n = rng.standard_normal((h, w)).astype(np.float32)
    n = cv2.GaussianBlur(n, (0, 0), 0.6) * 1.6                          # film grain is not single-pixel noise
    lum = srgb.mean(axis=2)
    k = amount * (0.35 + 1.3 * lum * (1 - lum) * 2)                      # strongest in the mid-tones
    return srgb + (n * k)[..., None]


def grade(src, dst, frame):
    s = load(src)
    lin = to_lin(s)
    lin = bloom(lin)
    lin = vignette(lin)
    out = to_srgb(lin)
    out = chroma(out)
    out = grain(out, seed=frame)
    cv2.imwrite(dst, (np.clip(out, 0, 1) * 255 + 0.5).astype(np.uint8))


def main(src_dir, dst_dir):
    os.makedirs(dst_dir, exist_ok=True)
    names = sorted(n for n in os.listdir(src_dir) if n.endswith(".png"))
    for n in names:
        d = os.path.join(dst_dir, n)
        if os.path.exists(d):
            continue
        grade(os.path.join(src_dir, n), d, int("".join(c for c in n if c.isdigit()) or 0))
    print("graded", len(names))


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
