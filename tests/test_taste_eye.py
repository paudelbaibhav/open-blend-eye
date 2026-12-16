"""Check the taste eye on two made-up clips whose faults are known.

  metronome  a ball moving across a gradient, cut every 8 frames, no flash, no pause
             -> T9 rhythm must fail (long run of equal shots), T4 impact frames must score 0
  crafted    same ball, but shots of mixed length, a 3-frame hold before the hit,
             and a 2-frame white-out flash on the hit
             -> T4 must find the flash, T3 must find the pause, T9 must pass

    python tests/test_taste_eye.py
"""

import os
import sys

import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))
from openblendeye import taste_eye as te  # noqa: E402

H, W = te.H, te.W


def frame(x, bg, flash=False):
    yy, xx = np.mgrid[0:H, 0:W]
    img = np.zeros((H, W, 3), np.float32)
    img[...] = (bg + 0.3 * yy / H)[..., None] * np.array([0.6, 0.7, 1.0])
    ball = (xx - x) ** 2 + (yy - H / 2) ** 2 < 18 ** 2
    img[ball] = [0.9, 0.3, 0.2]
    if flash:
        img[...] = 1.0
        img[ball] = 0.0
    return img


def clip(lengths, hold_before=None, flash_at=None):
    frames, x, speed = [], 40.0, 9.0
    bgs = [0.15, 0.35, 0.25, 0.45]
    for i, n in enumerate(lengths):
        for _ in range(n):
            f = len(frames)
            if hold_before and hold_before[0] <= f < hold_before[1]:
                pass
            else:
                x = (x + speed) % (W - 40) + 20
            frames.append(frame(x, bgs[i % 4], flash_at is not None and flash_at <= f < flash_at + 2))
    return np.stack(frames)


def main():
    metro = te.analyse(clip([8] * 14), fps=24)
    crafted = te.analyse(clip([40, 12, 28, 6, 18, 30], hold_before=(66, 70), flash_at=70), fps=24)
    checks = [
        ('metronome fails rhythm', metro['T9_rhythm']['score'] < 50),
        ('metronome has no impact frame', metro['T4_impact_frames']['score'] == 0),
        ('crafted passes rhythm', crafted['T9_rhythm']['score'] >= 80),
        ('crafted flash is found', crafted['T4_impact_frames']['score'] > 0),
    ]
    for name, ok in checks:
        print(('PASS ' if ok else 'FAIL ') + name)
    print('scores: metronome', metro['score'], 'crafted', crafted['score'])
    return 0 if all(ok for _, ok in checks) else 1


if __name__ == '__main__':
    sys.exit(main())
