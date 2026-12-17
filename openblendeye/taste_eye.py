"""Taste eye: scores a finished fight clip the way an editor or director would.

It reads only the video (any MP4 or a folder of frames), so it can judge any
film, ours or a reference. It uses numpy and Pillow only.

What it measures (see docs/FIGHT_STYLE_GUIDE.md, part 6, for why):
  T1 cuts and shot lengths     shot count, average length, variety of lengths
  T2 cut on action             is there movement on both sides of each cut
  T3 ma (pause before burst)   a quiet stretch before the biggest moves
  T4 impact frames             a 1 to 4 frame flash or value break on big hits
  T5 camera life               shots that move, and shake that follows hits
  T6 value structure           a clear dark/light pattern (notan) per shot
  T7 colour story              a temperature arc across the film
  T8 contact                   big moves land on a cut, a flash or a hold
  T9 rhythm                    no long run of equal-length shots
  T10-T14 (with --dragons)     screen direction, bodies touching, shot sizes,
                               dragon against background, depth staging

Each check gives 0 to 100 and a plain note. The eye does not decide alone:
it points Claude at frames to look at.

Usage:
  python -m openblendeye.taste_eye clip.mp4 out_dir [--fps 24] [--dragons]
  --dragons adds T10-T14, which find our red fire dragon and blue storm dragon by colour.
"""
import json
import os
import subprocess
import sys
import tempfile

import numpy as np
from PIL import Image

W, H = 320, 180


def load_frames(src, fps=24):
    if os.path.isdir(src):
        files = sorted(f for f in os.listdir(src) if f.endswith('.png'))
        paths = [os.path.join(src, f) for f in files]
    else:
        tmp = tempfile.mkdtemp(prefix='taste_')
        subprocess.run(['ffmpeg', '-v', 'error', '-i', src, '-vf',
                        f'fps={fps},scale={W}:{H}', os.path.join(tmp, 'f_%04d.png')],
                       check=True)
        paths = [os.path.join(tmp, f) for f in sorted(os.listdir(tmp))]
    rgb = np.stack([np.asarray(Image.open(p).convert('RGB').resize((W, H)),
                               dtype=np.float32) / 255.0 for p in paths])
    return rgb


def luma(rgb):
    return rgb[..., 0] * 0.2126 + rgb[..., 1] * 0.7152 + rgb[..., 2] * 0.0722


def small(g, k=8):
    h, w = g.shape[-2] // k * k, g.shape[-1] // k * k
    g = g[..., :h, :w]
    return g.reshape(*g.shape[:-2], h // k, k, w // k, k).mean(axis=(-1, -3))


def hist(g, bins=32):
    h, _ = np.histogram(g, bins=bins, range=(0, 1))
    return h / max(1, h.sum())


def phase_shift(a, b):
    """Global shift of b against a (camera pan) by phase correlation."""
    win = np.outer(np.hanning(a.shape[0]), np.hanning(a.shape[1]))
    fa, fb = np.fft.fft2(a * win), np.fft.fft2(b * win)
    r = fa * np.conj(fb)
    r /= np.abs(r) + 1e-9
    c = np.abs(np.fft.ifft2(r))
    y, x = np.unravel_index(np.argmax(c), c.shape)
    if y > a.shape[0] // 2:
        y -= a.shape[0]
    if x > a.shape[1] // 2:
        x -= a.shape[1]
    return float(x), float(y), float(c.max())


def find_cuts(g):
    s = small(g)
    d = np.abs(np.diff(s, axis=0)).mean(axis=(1, 2))
    hd = np.array([np.abs(hist(g[i + 1]) - hist(g[i])).sum() for i in range(len(g) - 1)])
    score = d / (np.median(d) + 1e-6) + hd / (np.median(hd) + 1e-6)
    cuts = []
    for i in range(len(score)):
        lo, hi = max(0, i - 6), min(len(score), i + 7)
        local = np.median(np.r_[score[lo:i], score[i + 1:hi]]) if hi - lo > 1 else 1
        if score[i] > 6 and score[i] > 3 * local and d[i] > 0.04:
            if not cuts or i + 1 - cuts[-1] > 3:
                cuts.append(i + 1)
    return cuts, d


def looks_painted(f):
    """An impact frame's look: cut to a few flat tones (ink, paper, one wash), or a flash. Rendered frames
    spread their light over many values (the three fullest of 32 bins hold about a fifth of the pixels in
    preview v3); painted ones put most of the frame in three (0.76 to 0.92)."""
    # a flat dark frame also packs its pixels into few bins, so painted also needs ink-and-paper contrast
    return (np.sort(hist(f))[-3:].sum() > 0.6 and f.std() > 0.2) or f.std() > 0.33


def same_layout(a, b):
    """How far two frames differ once each is brought to the same light (0 = same picture). A light that
    fades (a bolt going out, bloom dying) changes the light, not the layout; a cut changes the layout."""
    na = (a - a.mean()) / (a.std() + 1e-6)
    nb = (b - b.mean()) / (b.std() + 1e-6)
    return float(np.abs(na - nb).mean())


def find_inserts(g, cuts, longest=4):
    """Impact frames painted over a running shot: the picture jumps away for 1 to 6 frames and then comes
    back to where it was. find_cuts sees the jump as a cut (and drops the jump back, as it is within 3
    frames), which split the shot, made the frame after the flash the biggest move of the new shot and
    hid the held beat before the hit (preview v3: T3 read 0 though the frames show the hold). Returns
    the cuts that are real and the inserts as (first, last) frame pairs."""
    s = small(g)
    real, inserts = [], []
    for c in cuts:
        if c < 1:
            real.append(c)
            continue
        jump = np.abs(s[c] - s[c - 1]).mean()
        found = None
        for k in range(1, longest + 1):
            if c + k >= len(s):
                break
            back = np.abs(s[c + k] - s[c - 1]).mean()
            if back < 0.35 * jump and back < 0.06:
                # a short shot that cuts back to a similar camera is not an impact frame: the frames
                # between must look painted or flash (first try took a 6 frame flurry shot for one)
                flash = all(looks_painted(g[j]) or abs(g[j].mean() - g[c - 1].mean()) > 0.12
                            for j in range(c, c + k))
                if flash:
                    found = k
                break
        if found is None:
            real.append(c)
        else:
            inserts.append((c, c + found - 1))
    # a cut found inside an insert, or on the frame the picture comes back, is part of it
    real = [c for c in real if not any(a <= c <= b + 1 for a, b in inserts)]
    # just after a flash the light itself fades (preview v3: the bolt going out at 394 read as a cut);
    # drop a cut there when the layout stays put. Real cuts in v3 read 0.7 to 1.4 here.
    real = [c for c in real if not (any(b < c <= b + 6 for a, b in inserts)
                                    and same_layout(s[c], s[c - 1]) < 0.55)]
    return real, inserts


def otsu_split(g):
    h = hist(g, 64)
    c = np.arange(64) / 63.0
    best, bt = -1, 0.5
    for t in range(1, 64):
        w0, w1 = h[:t].sum(), h[t:].sum()
        if w0 < 1e-3 or w1 < 1e-3:
            continue
        m0, m1 = (h[:t] * c[:t]).sum() / w0, (h[t:] * c[t:]).sum() / w1
        bv = w0 * w1 * (m0 - m1) ** 2
        if bv > best:
            best, bt = bv, t / 63.0
    total = ((c - (h * c).sum()) ** 2 * h).sum()
    return bt, best / (total + 1e-9)


def subject_masks(rgb):
    """Colour keys for our two dragons: red fire dragon, saturated blue storm dragon.
    The blue key is relative to the frame, because the storm mood turns the whole set blue."""
    r, g, b = rgb[..., 0], rgb[..., 1], rgb[..., 2]
    mx, mn = rgb.max(-1), rgb.min(-1)
    sat = (mx - mn) / (mx + 1e-6)
    red = (r > 0.25) & (r > g * 1.7) & (r > b * 1.5) & (sat > 0.45)
    med = np.median(sat.reshape(len(rgb), -1), axis=1)[:, None, None]
    blue = (b > r * 1.35) & (b > g * 1.05) & (sat > np.maximum(0.35, med + 0.28)) & (b > 0.25)
    return {'fire': red, 'storm': blue}


def box(m):
    ys, xs = np.nonzero(m)
    if len(xs) < 40:
        return None
    x0, x1 = np.percentile(xs, [2, 98])
    y0, y1 = np.percentile(ys, [2, 98])
    return {'cx': float(xs.mean() / W), 'cy': float(ys.mean() / H), 'w': float((x1 - x0) / W),
            'h': float((y1 - y0) / H), 'area': float(len(xs) / (W * H)), 'x0': x0, 'x1': x1, 'y0': y0, 'y1': y1}


def gap(m1, m2):
    """Closest distance between two masks in frame widths (0 means touching)."""
    p1 = np.argwhere(m1[::2, ::2])
    p2 = np.argwhere(m2[::2, ::2])
    if len(p1) == 0 or len(p2) == 0:
        return None
    if len(p1) > 400:
        p1 = p1[np.linspace(0, len(p1) - 1, 400).astype(int)]
    if len(p2) > 400:
        p2 = p2[np.linspace(0, len(p2) - 1, 400).astype(int)]
    d = np.sqrt(((p1[:, None, :] - p2[None, :, :]) ** 2).sum(-1)).min() * 2
    return float(d / W)


def clamp(x):
    return float(max(0.0, min(100.0, x)))


def analyse(rgb, fps=24, subjects=False):
    g = luma(rgb)
    n = len(g)
    cuts, d = find_cuts(g)
    cuts, inserts = find_inserts(g, cuts)
    in_insert = set()
    for a_, b_ in inserts:
        in_insert.update(range(a_, b_ + 1))
    bounds = [0] + cuts + [n]
    shots = []
    for a, b in zip(bounds[:-1], bounds[1:]):
        shots.append({'start': a, 'end': b - 1, 'frames': b - a, 'seconds': round((b - a) / fps, 2)})

    # per-frame camera shift and subject motion (motion left after the pan is removed)
    pan = np.zeros((n, 2))
    subj = np.zeros(n)
    cuts_set = set(cuts)
    back_to = {b_ + 1: a_ - 1 for a_, b_ in inserts}
    for i in range(1, n):
        if i in cuts_set or i in in_insert:
            continue
        if i in back_to:
            # the frame after an impact frame is compared with the last frame before it, spread over the gap
            j = back_to[i]
            x, y, _ = phase_shift(g[j], g[i])
            b = np.roll(np.roll(g[i], -int(round(y)), 0), -int(round(x)), 1)
            subj[i] = np.abs(b - g[j])[8:-8, 8:-8].mean() / (i - j)
            pan[i] = (x / (i - j), y / (i - j))
            continue
        x, y, _ = phase_shift(g[i - 1], g[i])
        pan[i] = (x, y)
        b = np.roll(np.roll(g[i], -int(round(y)), 0), -int(round(x)), 1)
        subj[i] = np.abs(b - g[i - 1])[8:-8, 8:-8].mean()

    mean_l = g.mean(axis=(1, 2))
    out = {'frames': n, 'fps': fps, 'cuts': cuts, 'shots': shots,
           'inserts': [{'start': a_, 'frames': b_ - a_ + 1} for a_, b_ in inserts]}

    # T1 cuts and shot lengths
    lens = np.array([s['seconds'] for s in shots])
    asl = float(lens.mean())
    cv = float(lens.std() / (lens.mean() + 1e-9))
    asl_score = clamp(100 - 35 * max(0.0, abs(np.log(asl / 1.8)) - 0.35))
    var_score = clamp(cv / 0.6 * 100)
    out['T1_shots'] = {'count': len(shots), 'avg_seconds': round(asl, 2), 'variety': round(cv, 2),
                       'score': round(0.5 * asl_score + 0.5 * var_score, 1),
                       'note': f'{len(shots)} shots, average {asl:.1f} s; fight scenes run about 1 to 2.5 s '
                               f'with long and short mixed (variety {cv:.2f}, aim 0.6 or more)'}

    # T2 cut on action
    med = np.median(subj[subj > 0]) if (subj > 0).any() else 1e-6
    hits, rows = 0, []
    for c in cuts:
        before = subj[max(1, c - 3):c].mean() / (med + 1e-9)
        after = subj[c + 1:c + 4].mean() / (med + 1e-9)
        ok = before > 0.9 and after > 0.9
        hits += ok
        rows.append({'cut': c, 'move_before': round(float(before), 2), 'move_after': round(float(after), 2),
                     'on_action': bool(ok)})
    on_peak = 0
    for c in cuts:
        win = subj[max(1, c - 8):min(n, c + 8)]
        loc = subj[max(1, c - 3):min(n, c + 3)]
        on_peak += bool(len(win) and len(loc) and loc.max() >= 0.9 * win.max())
    timer = len(set(np.diff(cuts).tolist())) < 0.5 * max(1, len(cuts) - 1)
    share = 0.5 * hits / max(1, len(cuts)) + 0.5 * on_peak / max(1, len(cuts))
    out['T2_cut_on_action'] = {'cuts': rows, 'share': round(share, 2), 'cuts_at_motion_peak': on_peak,
                               'score': round(clamp(share / 0.6 * 100), 1),
                               'note': f'{hits} of {len(cuts)} cuts land while something moves, {on_peak} sit on the '
                                       'peak of a move; editors cut on the move itself, not on a timer'}

    # T3 ma: a quiet stretch before the biggest moves
    peaks = []
    for s in shots:
        a, b = s['start'] + 1, s['end']
        if b - a < 10:
            continue
        seg = subj[a:b + 1]
        p = int(np.argmax(seg)) + a
        if seg.max() < 1.8 * med:
            continue
        pre = subj[max(a, p - 12):max(a, p - 3)]
        ratio = float(pre.mean() / (subj[p] + 1e-9)) if len(pre) else 1.0
        peaks.append({'frame': p, 'peak': round(float(subj[p] / med), 2), 'quiet_before': round(ratio, 2),
                      'ma': bool(ratio < 0.4)})
    ma_share = sum(p['ma'] for p in peaks) / max(1, len(peaks))
    out['T3_ma'] = {'peaks': peaks, 'share': round(ma_share, 2), 'score': round(clamp(ma_share / 0.5 * 100), 1),
                    'note': f'{sum(p["ma"] for p in peaks)} of {len(peaks)} big moves have a held beat before them '
                            '(pause, burst, pause)'}

    # T4 impact frames: a short value break (flash, inversion, silhouette)
    flashes = []
    for s in shots:
        a, b = s['start'], s['end']
        base = np.median(mean_l[a:b + 1])
        i = a
        while i <= b:
            if abs(mean_l[i] - base) > 0.12 or g[i].std() > 0.33:
                j = i
                while j + 1 <= b and (abs(mean_l[j + 1] - base) > 0.12 or g[j + 1].std() > 0.33):
                    j += 1
                sudden = i > a and abs(mean_l[i] - mean_l[i - 1]) > 0.08
                painted = any(looks_painted(g[k]) for k in range(i, j + 1))
                if j - i + 1 <= 6 and (sudden or painted):
                    flashes.append({'start': i, 'frames': j - i + 1,
                                    'kind': 'bright' if mean_l[i] > base else 'dark'})
                i = j + 1
            else:
                i += 1
    # an impact frame painted over a shot is a value break too, whatever its mean light
    for a_, b_ in inserts:
        if not any(f['start'] <= a_ <= f['start'] + f['frames'] for f in flashes):
            flashes.append({'start': a_, 'frames': b_ - a_ + 1, 'kind': 'insert'})
    flashes.sort(key=lambda f: f['start'])
    big = [p for p in peaks if p['peak'] > 2.5]
    want = max(1, len(big))
    out['T4_impact_frames'] = {'flashes': flashes, 'big_moves': len(big),
                               'score': round(clamp(len(flashes) / want * 100), 1),
                               'note': f'{len(flashes)} short value breaks found for {len(big)} big moves; '
                                       'a big hit wants a 1 to 4 frame flash or silhouette frame'}

    # T5 camera life: moving shots, calm frames steady, shake that follows hits
    big_frames = [p['frame'] for p in peaks if p['peak'] > 2.5]
    moving, rows = 0, []
    after, calm = [], []
    for s_ in shots:
        a, b = s_['start'] + 1, s_['end']
        if b - a < 4:
            continue
        p = pan[a:b + 1]
        travel = float(np.abs(p).sum(axis=0).sum())
        k = 5
        smooth = np.vstack([np.convolve(p[:, t], np.ones(k) / k, mode='same') for t in (0, 1)]).T
        jit = np.abs(p - smooth).sum(axis=1)
        for i, j in enumerate(jit):
            f = a + i
            (after if any(0 <= f - bf <= 6 for bf in big_frames) else calm).append(float(j))
        mv = travel / (b - a + 1) > 0.25
        moving += mv
        rows.append({'shot': s_['start'], 'pan_px_per_frame': round(travel / (b - a + 1), 2),
                     'jitter_px': round(float(jit.mean()), 2), 'moving': bool(mv)})
    ms = moving / max(1, len(rows))
    calm_j = float(np.median(calm)) if calm else 0.0
    after_j = float(np.mean(after)) if after else 0.0
    follows = after_j > 1.5 * calm_j + 0.3
    steady = calm_j < 1.0
    wild = after_j > 0.03 * W
    out['T5_camera'] = {'shots': rows, 'moving_share': round(ms, 2), 'calm_jitter_px': round(calm_j, 2),
                        'jitter_after_hits_px': round(after_j, 2), 'shake_follows_hits': bool(follows),
                        'wild_shake': bool(wild),
                        'score': round(clamp(40 * min(1, ms / 0.5) + 30 * steady + 30 * (follows and not wild)
                                             - 25 * wild), 1),
                        'note': f'{moving} of {len(rows)} shots move. Jitter when calm {calm_j:.1f} px, after big hits '
                                f'{after_j:.1f} px' + (' (wild: over 3% of the frame, the camera thrashes instead of '
                                                       'shaking)' if wild else '') +
                                '. Good: steady when calm, a short shake of 1 to 2% that dies in a few frames'}

    # T15 camera height: where the horizon sits says where the camera stands
    hz = []
    for s_ in shots:
        m = (s_['start'] + s_['end']) // 2
        row = g[m].mean(axis=1)
        grad = np.abs(np.convolve(np.diff(row), np.ones(5) / 5, mode='same'))
        lo, hi = int(0.05 * H), int(0.95 * H)
        y = int(np.argmax(grad[lo:hi])) + lo
        if grad[y] > 0.004:
            hz.append(round(y / H, 2))
    eye = sum(0.3 <= y <= 0.6 for y in hz)
    low = sum(y > 0.6 for y in hz)
    high = sum(y < 0.3 for y in hz)
    eye_share = eye / max(1, len(hz))
    out['T15_camera_height'] = {'horizon_rows': hz, 'eye_level': eye, 'low_angle': low, 'high_angle': high,
                                'score': round(clamp(100 - max(0, eye_share - 0.5) * 160 + 10 * min(low, 2)), 1),
                                'note': f'horizon near the middle in {eye} of {len(hz)} shots (camera at dragon '
                                        f'height), low in {low}, high in {high}. Heroes and giants want low cameras; '
                                        'falls and scale want high ones'}

    # T9 rhythm: runs of equal-length shots read as a metronome
    run, best = 1, 1
    for x, y in zip(lens[:-1], lens[1:]):
        run = run + 1 if abs(x - y) <= 0.15 * max(x, y) else 1
        best = max(best, run)
    out['T9_rhythm'] = {'longest_equal_run': best, 'score': round(clamp(100 - max(0, best - 2) * 12), 1),
                        'note': f'{best} shots in a row share one length; editors vary the beat (long, short, short, '
                                'hold) so it never ticks like a clock'}

    # T6 value structure (notan) on each shot's middle frame
    rows = []
    for s in shots:
        m = (s['start'] + s['end']) // 2
        t, sep = otsu_split(g[m])
        lo, hi = np.percentile(g[m], [3, 97])
        rows.append({'frame': m, 'split': round(float(t), 2), 'separation': round(float(sep), 2),
                     'range': round(float(hi - lo), 2)})
    sep = float(np.mean([r['separation'] for r in rows]))
    rng = float(np.mean([r['range'] for r in rows]))
    out['T6_values'] = {'shots': rows, 'separation': round(sep, 2), 'range': round(rng, 2),
                        'score': round(clamp(55 * min(1, sep / 0.8) + 45 * min(1, rng / 0.85)), 1),
                        'note': f'two-value split explains {sep:.0%} of the light; range {rng:.2f}. '
                                'Strong frames read as a clear dark and light pattern even when squinting'}

    # T7 colour story: temperature arc across the film
    temp = (rgb[..., 0] - rgb[..., 2]).mean(axis=(1, 2))
    shot_t = [float(temp[s['start']:s['end'] + 1].mean()) for s in shots]
    spread = float(max(shot_t) - min(shot_t)) if shot_t else 0.0
    out['T7_colour'] = {'shot_temperature': [round(x, 3) for x in shot_t], 'spread': round(spread, 3),
                        'score': round(clamp(spread / 0.25 * 100), 1),
                        'note': 'temperature should move with the story (warm calm, cold threat, a hot or white '
                                f'peak); spread here {spread:.2f}'}

    # T8 contact: each of the biggest moves sits on a cut, a flash or a hold
    flash_frames = set()
    for f in flashes:
        flash_frames.update(range(f['start'] - 2, f['start'] + f['frames'] + 2))
    landed = 0
    for p in big:
        f = p['frame']
        near_cut = any(abs(f - c) <= 2 for c in cuts)
        hold = subj[f + 2:f + 6].mean() < 0.35 * subj[f] if f + 6 < n else False
        landed += bool(near_cut or f in flash_frames or hold)
    out['T8_contact'] = {'landed': landed, 'big_moves': len(big),
                         'score': round(clamp(landed / max(1, len(big)) * 100), 1),
                         'note': f'{landed} of {len(big)} big moves are punctuated by a cut, flash or hit-stop'}

    if subjects:
        subject_checks(out, rgb, g, shots, peaks)

    keys = [k for k in out if k.startswith('T')]
    weights = {'T1_shots': 1, 'T2_cut_on_action': 1, 'T3_ma': 1, 'T4_impact_frames': 1.5,
               'T5_camera': 1, 'T6_values': 1, 'T7_colour': 0.5, 'T8_contact': 1.5, 'T9_rhythm': 1,
               'T10_screen_direction': 1, 'T11_touch': 1.5, 'T12_shot_sizes': 1, 'T13_subject_read': 1,
               'T14_depth_staging': 1, 'T15_camera_height': 0.5}
    out['score'] = round(sum(out[k]['score'] * weights[k] for k in keys) / sum(weights[k] for k in keys), 1)
    out['_series'] = {'subject_motion': [round(float(x), 4) for x in subj],
                      'pan': [[round(float(a), 2), round(float(b), 2)] for a, b in pan],
                      'luma': [round(float(x), 3) for x in mean_l]}
    return out


def subject_checks(out, rgb, g, shots, peaks):
    masks = subject_masks(rgb)
    per_shot = []
    for s_ in shots:
        if s_['frames'] < 3:
            continue
        m = (s_['start'] + s_['end']) // 2
        row = {'start': s_['start'], 'frame': m}
        for k in ('fire', 'storm'):
            row[k] = box(masks[k][m])
        if row['fire'] and row['storm']:
            row['gap'] = gap(masks['fire'][m], masks['storm'][m])
        per_shot.append(row)

    # T10 screen direction: does each dragon keep its side between two-dragon shots
    sides = [np.sign(r['fire']['cx'] - r['storm']['cx']) for r in per_shot if r['fire'] and r['storm']]
    flips = int(sum(a != b for a, b in zip(sides[:-1], sides[1:])))
    pairs = max(1, len(sides) - 1)
    out['T10_screen_direction'] = {'two_dragon_shots': len(sides), 'side_flips': flips,
                                   'score': round(clamp(100 - max(0, flips / pairs - 0.2) * 160), 1),
                                   'note': f'the dragons swap screen sides {flips} times in {pairs} cuts; keep fire on '
                                           'one side and storm on the other unless a cut shows the swap'}

    # T11 touch: in the fight, do the dragons ever visibly meet
    fight = [r for r in per_shot if 'gap' in r and r['gap'] is not None]
    touching = [r for r in fight if r['gap'] < 0.02]
    close_frames, both = 0, 0
    for p in peaks:
        f = p['frame']
        gg = gap(masks['fire'][f], masks['storm'][f])
        if gg is None:
            continue
        both += 1
        if gg < 0.03:
            close_frames += 1
    out['T11_touch'] = {'two_dragon_shots': len(fight), 'touching_shots': len(touching),
                        'gaps': [round(r['gap'], 3) for r in fight], 'big_moves_in_contact': close_frames,
                        'big_moves_with_both': both,
                        'score': round(clamp(50 * min(1, len(touching) / max(1, len(fight)) / 0.35)
                                             + 50 * close_frames / max(1, both)), 1),
                        'note': f'the dragons meet or overlap on screen in {len(touching)} of {len(fight)} two-dragon '
                                f'shots, and are in contact at {close_frames} of {both} big moves where both show; '
                                'the biggest moves are where bodies must collide'}

    # T12 shot sizes: wide, medium, close, extreme close on the subject
    sizes = []
    for r in per_shot:
        hs = [r[k]['h'] for k in ('fire', 'storm') if r[k]]
        ws = [r[k]['w'] for k in ('fire', 'storm') if r[k]]
        if not hs:
            continue
        size = max(max(hs), max(ws) * 0.56)
        sizes.append('wide' if size < 0.3 else 'medium' if size < 0.65 else 'close' if size < 1.0 else 'extreme')
    kinds = {k: sizes.count(k) for k in ('wide', 'medium', 'close', 'extreme')}
    used = sum(v > 0 for v in kinds.values())
    top = max(kinds.values()) / max(1, len(sizes))
    out['T12_shot_sizes'] = {'kinds': kinds, 'score': round(clamp(used / 4 * 70 + (1 - top) * 60), 1),
                             'note': f'shot sizes {kinds}; strong fights mix wides for geography with close and '
                                     'extreme close shots (an eye, a claw) for feeling'}

    # T13 subject readability: value gap between each dragon and the ground right around it
    reads = []
    for r in per_shot:
        f = r['frame']
        for k in ('fire', 'storm'):
            if not r[k]:
                continue
            m = masks[k][f]
            dil = m.copy()
            for _ in range(6):
                dil = dil | np.roll(dil, 1, 0) | np.roll(dil, -1, 0) | np.roll(dil, 1, 1) | np.roll(dil, -1, 1)
            ring = dil & ~m
            if ring.sum() < 20:
                continue
            reads.append(abs(float(g[f][m].mean() - g[f][ring].mean())))
    rd = float(np.mean(reads)) if reads else 0.0
    out['T13_subject_read'] = {'value_gap': round(rd, 3), 'score': round(clamp(rd / 0.18 * 100), 1),
                               'note': f'average light gap between a dragon and what is behind it {rd:.2f}; a rim '
                                       'light or a darker or lighter backdrop should lift it to about 0.18'}

    # T14 depth staging: one dragon near and one far, or overlapping, beats a flat line-up
    depth = 0
    for r in fight:
        a, b = r['fire'], r['storm']
        ratio = max(a['h'], b['h']) / max(1e-3, min(a['h'], b['h']))
        overlap = r['gap'] < 0.005
        depth += bool(ratio > 1.6 or overlap)
    out['T14_depth_staging'] = {'shots_with_depth': depth, 'two_dragon_shots': len(fight),
                                'score': round(clamp(depth / max(1, len(fight)) / 0.6 * 100), 1),
                                'note': f'{depth} of {len(fight)} two-dragon shots stage one dragon in front of the '
                                        'other; the rest line up side by side on one flat plane'}
    out['_subject_shots'] = [{k: (v if not isinstance(v, dict) else {kk: round(float(vv), 3) for kk, vv in v.items()})
                              for k, v in r.items()} for r in per_shot]


def chart(res, path):
    """Motion, light and cuts over time, for Claude to look at."""
    n = res['frames']
    h = 200
    img = Image.new('RGB', (n * 2, h), (20, 20, 24))
    px = img.load()
    m = np.array(res['_series']['subject_motion'])
    m = m / (m.max() + 1e-9)
    lum = np.array(res['_series']['luma'])
    for i in range(n):
        for y in range(int(m[i] * 120)):
            px[i * 2, h - 1 - y] = (230, 120, 60)
            px[i * 2 + 1, h - 1 - y] = (230, 120, 60)
        ly = h - 1 - int(lum[i] * 180)
        px[i * 2, ly] = (240, 240, 240)
    for c in res['cuts']:
        for y in range(h):
            px[c * 2, y] = (90, 160, 255)
    for f in res['T4_impact_frames']['flashes']:
        for y in range(0, 20):
            px[f['start'] * 2, y] = (255, 255, 80)
    img.save(path)


def main():
    src, out_dir = sys.argv[1], sys.argv[2]
    fps = int(sys.argv[sys.argv.index('--fps') + 1]) if '--fps' in sys.argv else 24
    os.makedirs(out_dir, exist_ok=True)
    res = analyse(load_frames(src, fps), fps, subjects='--dragons' in sys.argv)
    chart(res, os.path.join(out_dir, 'taste_timeline.png'))
    with open(os.path.join(out_dir, 'taste_eye.json'), 'w') as f:
        json.dump(res, f, indent=1)
    print('taste score', res['score'])
    for k in res:
        if k.startswith('T'):
            print(f"{k:20s} {res[k]['score']:6.1f}  {res[k]['note']}")


if __name__ == '__main__':
    main()
