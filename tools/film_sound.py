"""Engine, tyre and wind sound for the drift film, following the car frame by frame.

Engine: the free Engine Sound Generator (enginesound, MIT) records the engine at a ladder of
rpm; this script plays those recordings along the car's rpm curve (gear model from the drift's
own speed and wheel spin), with the pitch moved by the Doppler shift at each camera.
Tyres: squeal and scrub only while the rear tyres slide (the drift's slip number).
Wind and road roar grow with speed. Loudness and left/right follow each shot's camera.

python3 tools/film_sound.py plans/car_realism_v2.json --cams cams.json --engine enginesound \
    --esc example1.esc --out film_sound.wav
"""
import argparse
import json
import math
import os
import subprocess
import sys
import tempfile
import wave

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))

SR = 48000


def read_wav(path):
    """Any WAV (the generator writes 32-bit float) as mono float at 48 kHz, through ffmpeg."""
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", path, "-f", "f32le", "-ac", "1", "-ar", str(SR), "-"],
                         check=True, capture_output=True).stdout
    return np.frombuffer(raw, np.float32).copy()


def write_wav(path, st):
    st = np.clip(st, -1, 1)
    with wave.open(path, "w") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes((st * 32767).astype(np.int16).tobytes())


def engine_ladder(exe, esc, rpms, work):
    """One short recording per rpm from the Engine Sound Generator, normalised by loudness."""
    loops = {}
    for r in rpms:
        out = os.path.join(work, f"eng_{r}.wav")
        if not os.path.exists(out):
            subprocess.run([exe, "-h", "-c", esc, "-r", str(r), "-l", "1.2", "-w", "0.6",
                            "-v", "0.25", "-o", out], check=True, capture_output=True)
        a = read_wav(out)
        a = a - a.mean()
        loops[r] = a / (np.sqrt((a ** 2).mean()) + 1e-9)
    return loops


def rpm_curve(run, car):
    """Engine rpm from road speed, gears and the rear wheel spin of the slide."""
    d_tyre = car["tyre_d"]
    gears = [3.2, 2.2, 1.6, 1.25, 1.0]
    final = 3.9
    wheel = run.speed * (1 + 1.2 * run.slip) / (math.pi * d_tyre) * 60
    rpm = np.zeros(run.n)
    g = 1
    for i in range(run.n):
        r = wheel[i] * gears[g] * final
        if r > 7200 and g < len(gears) - 1:
            g += 1
        elif r < 3300 and g > 0 and run.acc_long[i] < -1.0:
            g -= 1
        rpm[i] = wheel[i] * gears[g] * final
    rpm = np.clip(rpm, 950, 7600)
    # limiter flutter while the tyres are lit up
    flutter = 1 - 0.025 * (run.slip > 0.6) * (np.sin(run.t * 2 * math.pi * 11) > 0.3)
    load = np.clip(0.35 + 0.65 * np.maximum(run.acc_long / 4.0, 0) + 0.6 * run.slip, 0.15, 1.0)
    load[run.brake > 0] = 0.12
    return rpm * flutter, load


def synth_engine(loops, rpm_s, load_s):
    """Overlap-add grains from the nearest recordings, resampled to the exact rpm."""
    keys = np.array(sorted(loops))
    n = len(rpm_s)
    out = np.zeros(n + 4096, np.float32)
    hop = 512
    win = np.hanning(hop * 2).astype(np.float32)
    phase = {k: 0.0 for k in keys}
    for s0 in range(0, n, hop):
        r = rpm_s[min(s0, n - 1)]
        j = int(np.clip(np.searchsorted(keys, r), 1, len(keys) - 1))
        lo, hi = keys[j - 1], keys[j]
        w = (r - lo) / (hi - lo)
        grain = np.zeros(hop * 2, np.float32)
        for k, wk in ((lo, 1 - w), (hi, w)):
            if wk < 1e-3:
                continue
            src = loops[k]
            ratio = r / k
            idx = phase[k] + np.arange(hop * 2) * ratio
            phase[k] = (phase[k] + hop * ratio) % (len(src) - 1)
            grain += wk * np.interp(idx % (len(src) - 1), np.arange(len(src)), src)
        out[s0:s0 + hop * 2] += grain * win * (0.35 + 0.65 * load_s[min(s0, n - 1)])
    return out[:n]


def lowpass(x, fc):
    """One-pole low-pass with a cutoff that can change per sample."""
    fc = np.broadcast_to(np.asarray(fc, np.float32), x.shape)
    a = np.exp(-2 * math.pi * fc / SR)
    y = np.empty_like(x)
    acc = 0.0
    for i in range(0, len(x)):
        acc = a[i] * acc + (1 - a[i]) * x[i]
        y[i] = acc
    return y


def band(x, lo, hi):
    X = np.fft.rfft(x)
    f = np.fft.rfftfreq(len(x), 1 / SR)
    # soft shoulders (about 12 dB per octave) so nothing sounds cut with a knife
    lf = np.log2(np.maximum(f, 1.0))
    X *= 1 / (1 + 2.0 ** (2 * (np.log2(lo) - lf))) / (1 + 2.0 ** (2 * (lf - np.log2(hi))))
    return np.fft.irfft(X, len(x)).astype(np.float32)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("plan")
    ap.add_argument("--cams", required=True, help="baked camera moves (cams.json)")
    ap.add_argument("--engine", required=True)
    ap.add_argument("--esc", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--work", default=None)
    a = ap.parse_args()
    import bpy  # noqa: F401  (the road and drift need Blender's maths)
    from openblendeye import road_set, drift, car as carmod
    plan = json.load(open(a.plan))
    carmod.clean_scene()
    road = road_set.build(plan)
    run = drift.Run(plan, road)
    fps = run.fps
    n = int(run.n / fps * SR)
    ts = np.arange(n) / SR
    fi = np.clip(ts * fps, 0, run.n - 1)

    def at(arr):
        return np.interp(fi, np.arange(run.n), arr).astype(np.float32)

    rpm, load = rpm_curve(run, plan["car"])
    # camera: distance, radial speed (Doppler) and side of frame for each frame
    cams = json.load(open(a.cams))
    shots = sorted(((rows[0][0], rows[-1][0], name, rows) for name, rows in cams.items()))
    dist = np.zeros(run.n)
    vrad = np.zeros(run.n)
    pan = np.zeros(run.n)
    inside = np.zeros(run.n)
    car_xyz = np.array([(run.xy[i][0], run.xy[i][1], road.height_at(*run.xy[i]) + 0.6) for i in range(run.n)])
    car_v = np.gradient(car_xyz, 1 / fps, axis=0)
    for f0, f1, name, rows in shots:
        for f, m, lens, fd in rows:
            i = f - 1
            if i >= run.n:
                continue
            M = np.array(m).reshape(4, 4)
            cpos = M[:3, 3]
            right = M[:3, 0]
            dvec = car_xyz[i] - cpos
            d = np.linalg.norm(dvec) + 1e-6
            dist[i] = d
            vrad[i] = np.dot(car_v[i], dvec / d)          # away from camera > 0
            pan[i] = np.clip(np.dot(dvec / d, right) * 1.4, -1, 1)
            inside[i] = 1.0 if ("chase" in name and "drone" not in name) else 0.0
    c = 343.0
    dop = c / (c + np.clip(vrad, -60, 60))
    work = a.work or tempfile.mkdtemp()
    rpms = list(range(900, 7801, 300))
    loops = engine_ladder(a.engine, a.esc, rpms, work)
    eng = synth_engine(loops, at(rpm * dop), at(load))
    # intake opens up with load: brighter at full throttle
    eng = 0.6 * lowpass(eng, 2500 + 7000 * at(load)) + 0.4 * eng
    rnd = np.random.default_rng(7)
    noise = rnd.standard_normal(n).astype(np.float32)
    slip = at(run.slip)
    speed = at(run.speed)
    # tyre squeal: a narrow band that wanders, plus rough scrub
    sq_f = 1050 + 140 * np.sin(2 * math.pi * 3.1 * ts) + 90 * np.sin(2 * math.pi * 7.3 * ts + 1)
    ph = np.cumsum(2 * math.pi * sq_f * at(dop) / SR)
    squeal = (np.sin(ph) + 0.5 * np.sin(2.01 * ph) + 0.25 * np.sin(3.02 * ph)).astype(np.float32)
    squeal *= 0.55 + 0.45 * band(noise, 2, 25) / (np.abs(band(noise, 2, 25)).max() + 1e-9)
    scrub = band(noise, 300, 4000)
    tyre = (0.5 * squeal + 1.4 * scrub / (np.abs(scrub).max() + 1e-9)) * np.clip(slip, 0, 1) ** 1.3
    road_roar = band(noise, 40, 400)
    road_roar = road_roar / (np.abs(road_roar).max() + 1e-9) * np.clip(speed / 30, 0, 1)
    wind = band(rnd.standard_normal(n).astype(np.float32), 80, 1600)
    wind = wind / (np.abs(wind).max() + 1e-9)
    gust = 0.6 + 0.4 * np.sin(2 * math.pi * 0.13 * ts) * np.sin(2 * math.pi * 0.31 * ts + 2)
    # mix at the camera: inverse distance (soft near field), more wind on the chase cars
    g = 1 / (1 + at(dist) / 9.0) ** 0.8
    car_mix = (0.42 * eng / (np.abs(eng).max() + 1e-9) * 3 + 0.35 * tyre + 0.18 * road_roar) * g
    p = at(pan)
    L = car_mix * np.sqrt(0.5 * (1 - p)) + 0.05 * wind * gust * (1 + 2 * at(inside))
    R = car_mix * np.sqrt(0.5 * (1 + p)) + 0.05 * np.roll(wind, 2400) * gust * (1 + 2 * at(inside))
    st = np.stack([L, R], 1)
    # soft hard-cut smoothing: 8 ms fades at each shot change hide clicks
    for f0, f1, name, rows in shots:
        s = int((f0 - 1) / fps * SR)
        w = int(0.008 * SR)
        if 0 < s < n - w:
            st[s - w:s] *= np.linspace(1, 0.7, w)[:, None]
            st[s:s + w] *= np.linspace(0.7, 1, w)[:, None]
    st = st / (np.abs(st).max() + 1e-9) * 0.89
    write_wav(a.out, st)
    json.dump({"rpm_min": float(rpm.min()), "rpm_max": float(rpm.max()), "doppler_min": float(dop.min()),
               "doppler_max": float(dop.max()), "seconds": n / SR}, open(a.out + ".json", "w"), indent=1)
    print("sound", a.out)


if __name__ == "__main__":
    main()
