"""A dragon head kit placed from three sheet points (build log step 44).

The fire dragon's head was sculpted for that dragon alone (models/clay_dragon.py head_clay, then a
graft of the step 35 head). A second dragon needs a head built from its own sheet without new code:
this kit lays the same masses every reptile head has (cranium, cheek, a snout that tapers to a nose
pad, a lower jaw, brow ridges over sunk eye sockets, a mouth line, nostrils) in a head frame set by the
back of the skull and the nose tip read off the side view, and the plan's numbers shape it (a long thin
snout, a heavy brow, a wide jaw). Everything is in head lengths, so the same numbers fit any size.

    F = HeadFrame(back, nose)                 # world points; F(u, v, w): u along the head 0 (back) to
                                              # 1 (nose), v up, w to the creature's left, in head lengths
    head_clay(clay, F, shape)                 # the masses into the clay
    head_parts(F, shape, pal)                 # eyes, pupils, teeth, ears, whiskers, antlers or horns
    fur_roots(F, shape)                       # where the ruff, cheek tufts and beard grow
"""

import numpy as np

from . import parts as PT
from .clay import frame


def _u(v):
    v = np.asarray(v, float)
    return v / max(np.linalg.norm(v), 1e-12)


class HeadFrame:
    def __init__(self, back, nose):
        self.B, N = np.asarray(back, float), np.asarray(nose, float)
        self.L = float(np.linalg.norm(N - self.B))
        self.fwd = _u(N - self.B)
        z = np.array((0.0, 0.0, 1.0))
        self.up = _u(z - self.fwd * (z @ self.fwd))
        self.side = np.array((1.0, 0.0, 0.0))

    def __call__(self, u, v=0.0, w=0.0):
        return self.B + (self.fwd * u + self.up * v + self.side * w) * self.L

    def d(self, u, v=0.0, w=0.0):
        """a direction in head axes"""
        return _u(self.fwd * u + self.up * v + self.side * w)

    def axes(self):
        return frame(self.fwd, self.up)


DEFAULT = {"cranium": [0.2, 0.06, 0.19, 0.22, 0.2], "cheek": [0.3, -0.1, 0.16, 0.24, 0.13],
           "snout_w": [0.14, 0.08], "snout_h": [0.13, 0.075], "snout_v": [0.04, -0.0], "snout_u": [0.38, 0.96],
           "nose_r": 0.075, "jaw_r": [0.11, 0.075, 0.05], "jaw_v": [-0.14, -0.12, -0.08],
           "mouth_v": -0.055, "brow": [0.55, 0.14, 0.1, 0.06, 0.15, 0.05], "eye": [0.6, 0.11, 0.13, 0.045],
           "ear": [0.2, 0.17, 0.14, 0.22], "fang": 0.07, "whisker_len": 1.6, "whiskers": 2}


def head_clay(clay, F, sh):
    s = dict(DEFAULT, **sh)
    L = F.L
    A = F.axes()
    u, v, rw, rl, rh = s["cranium"]
    clay.ellipsoid("head", F(u, v), (rw * L, rl * L, rh * L), A, 0.06)
    u, v, rw, rl, rh = s["cheek"]
    clay.ellipsoid("head", F(u, v), (rw * L, rl * L, rh * L), A, 0.06)
    us = np.linspace(*s["snout_u"], 6)
    f = (us - us[0]) / (us[-1] - us[0])
    cen = [F(a, s["snout_v"][0] + (s["snout_v"][1] - s["snout_v"][0]) * b) for a, b in zip(us, f)]
    hw = (s["snout_w"][0] + (s["snout_w"][1] - s["snout_w"][0]) * f) * L
    hh = (s["snout_h"][0] + (s["snout_h"][1] - s["snout_h"][0]) * f) * L
    clay.stations("snout", cen, hw, hh, k=0.05, up=F.up)
    # the nose pad: a wide soft bulb at the tip, two nostril mounds on it
    clay.ellipsoid("snout", F(us[-1] - 0.02, s["snout_v"][1] + 0.01), (s["nose_r"] * 1.25 * L, s["nose_r"] * L, s["nose_r"] * L), A, 0.03)
    for sd in (1, -1):
        clay.ball("nostril", F(us[-1] - 0.03, s["snout_v"][1] + 0.05, 0.045 * sd), 0.04 * L, k=0.02)
        clay.ball("nostril", F(us[-1] + 0.01, s["snout_v"][1] + 0.055, 0.045 * sd), 0.018 * L, k=0.008, mode="carve")
    # lower jaw: from under the ear forward to the chin
    jv = s["jaw_v"]
    clay.tube("jaw", [F(0.12, jv[0]), F(0.5, jv[1]), F(0.9, jv[2])], [r * L for r in s["jaw_r"]], k=0.04)
    # the mouth line: a thin slit through the front of the head, the lips meet there
    clay.ellipsoid("mouth", F(0.72, s["mouth_v"]), (0.4 * L, 0.32 * L, 0.009 * L), A, 0.006, "carve")
    # brow ridges and cheek ridges
    bu, bv, bw, r1, r2, r3 = s["brow"]
    for sd in (1, -1):
        clay.ellipsoid("brow", F(bu, bv, bw * sd), (r1 * L, r2 * L, r3 * L), frame(F.d(1, 0.15, -0.25 * sd), F.up), 0.03)
        clay.ellipsoid("head", F(0.36, -0.03, 0.14 * sd), (0.05 * L, 0.16 * L, 0.06 * L), A, 0.04)
        eu, ev, ew, er = s["eye"]
        clay.ball("socket", F(eu, ev, (ew + 0.012) * sd), er * 1.15 * L, k=0.015, mode="carve")


def head_parts(F, sh, flip_eyes=False):
    """Parts that are not clay: eyes and pupils, fangs, ears, whiskers, antlers. Returns {name: [parts]}."""
    s = dict(DEFAULT, **sh)
    L = F.L
    out = {"Eyes": [], "Pupils": [], "Teeth": [], "Ears": [], "Whiskers": [], "Horns": []}
    eu, ev, ew, er = s["eye"]
    for sd in (1, -1):
        c = F(eu, ev, ew * sd)
        out["Eyes"].append(PT.sphere(c, er * L, 20))
        # a slit pupil: a thin dark blade standing on the eye's outer face
        o = F.side * sd
        P = c + o * er * L * 0.93
        Vp, Fp = PT.sphere((0, 0, 0), 1.0, 12)
        Vp = Vp * np.array((0.012, 0.012, 0.6)) * er * L * np.array((1, 1, 1))
        Vp = P + Vp[:, 0:1] * o + Vp[:, 1:2] * F.fwd + Vp[:, 2:3] * F.up
        out["Pupils"].append((Vp, Fp))
        # fangs at the front of the upper lip, pointing down
        for fu in (0.82, 0.68):
            b = F(fu, s["mouth_v"] + 0.01, 0.075 * sd * (1.15 - fu * 0.4))
            out["Teeth"].append(PT.spike(b, -F.up, s["fang"] * L * (1.0 if fu > 0.8 else 0.7),
                                         0.02 * L, 0.012 * L, along=F.fwd, curve=-0.15))
        # ears: pointed, behind the eye, swept back and out
        au, av, aw, ah = s["ear"]
        out["Ears"].append(PT.spike(F(au, av, aw * sd), F.d(-0.8, 0.45, 0.55 * sd), ah * L, 0.09 * L, 0.02 * L,
                                    along=F.up, curve=0.2))
        # whiskers: long thin barbels from the upper lip, out, back and down
        for k in range(int(s["whiskers"])):
            r0 = F(0.86 - 0.08 * k, -0.02 - 0.02 * k, 0.08 * sd)
            wl = s["whisker_len"] * (1 - 0.25 * k)
            pts = [r0, r0 + (F.side * sd * 0.25 - F.fwd * 0.05 - F.up * 0.02) * L * wl * 0.3,
                   r0 + (F.side * sd * 0.45 - F.fwd * 0.35 - F.up * 0.25) * L * wl * 0.6,
                   r0 + (F.side * sd * 0.5 - F.fwd * 0.6 - F.up * 0.6) * L * wl]
            from .clay import catmull
            C = catmull(pts, 30)
            R = 0.012 * L * (1 - np.linspace(0, 1, len(C))) ** 0.6 + 0.002
            out["Whiskers"].append(PT.tube(C, R, 6))
    for a in s.get("antlers", []):
        for sd in (1, -1):
            m = np.array((sd, 1.0, 1.0))
            base = a["base_w"] * m if "base_w" in a else None
            bp = np.asarray(a["base"]) * m
            beam = [np.asarray(p) * m for p in a["beam"]]
            tines = [(tb, [np.asarray(q) * m for q in ctrl], rs) for tb, ctrl, rs in a.get("tines", [])]
            out["Horns"] += PT.antler(bp, beam, a["r0"], tines)
    return out


def fur_roots(F, sh, n_ruff=60, n_beard=26, seed=11):
    """Where head fur grows: the ruff round the back of the skull (roots and directions), cheek tufts,
    and the beard under the jaw. Points are a little inside the skin; the locks start there."""
    s = dict(DEFAULT, **sh)
    rng = np.random.default_rng(seed)
    ruff = []
    u0, v0, rw, rl, rh = s["cranium"]
    for k in range(n_ruff):
        a = rng.uniform(-0.15, 1.15) * np.pi          # from one cheek over the top to the other
        uu = u0 + rng.uniform(-0.15, 0.12)
        p = F(uu, v0 + np.sin(a) * rh * 0.85, np.cos(a) * rw * 0.85)
        out = F.up * np.sin(a) + F.side * np.cos(a)
        d = _u(-F.fwd * 0.9 + out * 0.75 + F.up * 0.2)
        ruff.append((p, d))
    cheek = []
    for sd in (1, -1):
        for k in range(10):
            p = F(0.3 + rng.uniform(-0.08, 0.1), -0.05 + rng.uniform(-0.06, 0.05), 0.14 * sd)
            cheek.append((p, _u(-F.fwd * 0.8 + F.side * sd * 0.6 - F.up * 0.15)))
    beard = []
    for k in range(n_beard):
        uu = rng.uniform(0.35, 0.82)
        beard.append(F(uu, s["jaw_v"][1] - 0.05, rng.uniform(-0.06, 0.06)))
    return ruff, cheek, beard
