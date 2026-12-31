"""The family of old tubular oil lanterns. One dictionary of numbers in, one finished lantern out.

    from openblendeye.builders import lantern
    lantern.build({'seed': 4, 'globe': {'shape': 'ball', 'height': 88}, 'paint': {'colour': (.20, .02, .012)}}, 'model.blend')

    python -m openblendeye.builders.lantern spec.json model.blend

DEFAULT below is the lantern it was made from. Give only what differs. Sizes are millimetres. Angles count from the front,
plus is to the right. Colours are linear, the way Blender takes them, so (.03, .09, .09) is a dark teal; `rgb('#2a5c58')` turns a
screen colour into one. Whatever isn't a number here can still be added: 'extra' is a function(K, L) that is called before the
wear is worked out. K is the workshop (metalwork.py), L holds the heights, the widths and the materials of this lantern.
"""
import copy, json, math, os, sys
import numpy as np
from numpy import pi
from . import metalwork as K
from .metalwork import az, ss, rounded, resample, spline, sheet, lathe, lathe_at, wire, ball, boolean, rod, knurl, make, grid_faces, noise, fbm

DEFAULT = {
    'seed': 0,                       # another number = other dents, other rust, another lean
    'scale': 1.,                     # the whole lantern, at the very end
    'tank': {'radius': 70., 'height': 39., 'shape': 'drum',     # drum, bowl, cone, step
             'shoulder': 13.6,                                  # how high the sloping top is
             'badge': 'No 3', 'badge_rim': 'oval',              # raised letters on the front (up to about 6); rim: oval, round, none
             'filler_at': -27., 'filler': 'knurled'},           # knurled, wing
    'neck': 0.,                      # extra height between tank and globe
    'globe': {'shape': 'pear', 'height': 96.3, 'radius': 45.2, 'tint': (1, 1, 1)},      # pear, ball, barrel, tall, tulip; tint: what white looks like through it
    'guard': 'cross',                # cross, cage, rings, none
    'cage_wires': 8,
    'tubes': {'spread': None, 'width': 10.6, 'depth': 6.4, 'bend': 19., 'grooves': True, 'crimp': True},      # spread: from the middle to the tube, None = what fits
    'head': {'shape': 'drum', 'radius': 37.4, 'height': 24.6, 'holes': 'slots', 'count': 24},                  # shape: drum, cone, step; holes: slots, round, none
    'bell': {'holes': 20},
    'hood': {'shape': 'stepped', 'radius': 38.4, 'height': 18.4, 'gap': 5.6},       # stepped, dome, cone, flat, ogee; gap: from the head to the rim
    'top': 'ring',                   # ring, knob, none
    'bail': {'shape': 'peaked', 'height': 138., 'grip': 'none', 'wire': 1.65, 'lean': 1.},      # peaked, round, square; grip: none, wood, coil; height above its ears
    'lever': {'side': -1, 'style': 'leaf'},      # -1 left, 1 right; leaf, loop, none
    'wheel_at': 58.,                 # which way the wick wheel points
    'flame': {'lit': True, 'height': 30., 'light': 150.},
    'metal': 'paint',                # paint, tin, zinc, brass, copper: what the body is made of. 'paint' uses the next line
    'paint': {'colour': (.030, .092, .088), 'faded': None, 'hood': None, 'tank': None, 'tubes': None, 'gloss': 0.},     # hood, tank, tubes: another colour for that part
    'wire': 'steel', 'fittings': 'brass',        # wire: steel, brass; fittings (burner, cap, wheel): brass, steel, copper
    'age': {'wear': .5, 'rust': .5, 'dents': 1., 'scratches': 1., 'dust': 1., 'soot': 1., 'oil': 1., 'lean': 1.},       # .5 and 1 are the lantern that was picked; 0 = as new
    'extra': None,
}
GLOBES = {       # (part of the height, part of the radius), from the plate up
    'pear': [(0, .70), (.06, .712), (.143, .80), (.247, .92), (.372, .991), (.486, 1.), (.621, .942), (.756, .823), (.86, .704), (.932, .642), (1, .628)],
    'ball': [(0, .66), (.05, .675), (.13, .79), (.24, .91), (.36, .98), (.48, 1.), (.60, .98), (.71, .91), (.81, .80), (.89, .70), (.95, .645), (1, .635)],
    'barrel': [(0, .80), (.06, .82), (.16, .90), (.28, .965), (.42, .995), (.55, 1.), (.68, .985), (.80, .935), (.90, .86), (1, .80)],
    'tall': [(0, .84), (.05, .85), (.15, .92), (.27, .985), (.38, 1.), (.52, .97), (.66, .90), (.80, .82), (.92, .77), (1, .76)],
    'tulip': [(0, .74), (.05, .755), (.14, .88), (.25, .98), (.35, 1.), (.47, .955), (.60, .85), (.72, .755), (.84, .705), (.93, .695), (1, .71)]}
HOODS = {        # (part of the radius, part of the height, rounding), from the rim to the crown
    'stepped': [(1, 0, 0), (.948, .141, 2.5), (.703, .402, 3), (.661, .533, 1.5), (.417, .75, 3), (.380, .848, 1.2), (.182, .978, 3), (.0005, 1, 0)],
    'dome': [(1, 0, 0), (.975, .09, 1.5), (.90, .34, 9), (.72, .66, 14), (.42, .92, 14), (.18, .985, 8), (.0005, 1, 0)],
    'cone': [(1, 0, 0), (.955, .10, 1.5), (.56, .50, 5), (.525, .56, 1.2), (.17, .93, 4), (.13, .985, 1.5), (.0005, 1, 0)],
    'flat': [(1, 0, 0), (.965, .24, 2), (.80, .42, 4), (.40, .56, 4), (.375, .82, 1.5), (.33, .95, 1.5), (.0005, 1, 0)],
    'ogee': [(1, 0, 0), (.95, .07, 2), (.72, .20, 16), (.52, .42, 9), (.40, .76, 8), (.20, .96, 6), (.0005, 1, 0)]}
METALS = {'tin': dict(base=(.42, .41, .39), dark=(.14, .135, .125), rough=(.27, .55)), 'zinc': dict(base=(.40, .42, .43), dark=(.17, .18, .185), rough=(.33, .62), zinc=True),
          'steel': dict(base=(.40, .385, .36), dark=(.13, .12, .11), rough=(.30, .60)), 'brass': dict(base=(.60, .39, .150), dark=(.185, .108, .042), rough=(.24, .50), brass=True),
          'copper': dict(base=(.62, .27, .15), dark=(.17, .070, .042), rough=(.24, .50), brass=True)}

def rgb(h): h = h.lstrip('#'); return tuple(round(((c / 12.92) if c <= .04045 else ((c + .055) / 1.055) ** 2.4), 4) for c in (int(h[i:i + 2], 16) / 255 for i in (0, 2, 4)))
def full(spec):
    """the given numbers over the usual ones; an unknown name stops it, so that a typing mistake can't pass unseen"""
    def over(a, b, at):
        for k, v in b.items():
            if k not in a: raise KeyError(f'{at}{k} is no number of this family. There are: {", ".join(a)}')
            if isinstance(a[k], dict): over(a[k], v, at + k + '.')
            else: a[k] = v
        return a
    p = over(copy.deepcopy(DEFAULT), spec, '')
    for k, v, ok in (('tank.shape', p['tank']['shape'], ('drum', 'bowl', 'cone', 'step')), ('globe.shape', p['globe']['shape'], GLOBES), ('hood.shape', p['hood']['shape'], HOODS), ('head.shape', p['head']['shape'], ('drum', 'cone', 'step')), ('guard', p['guard'], ('cross', 'cage', 'rings', 'none')),
                     ('top', p['top'], ('ring', 'knob', 'none')), ('bail.shape', p['bail']['shape'], ('peaked', 'round', 'square')), ('bail.grip', p['bail']['grip'], ('none', 'wood', 'coil')), ('metal', p['metal'], ('paint', *METALS)), ('lever.style', p['lever']['style'], ('leaf', 'loop', 'none'))):
        if v not in ok: raise ValueError(f'{k} is {v!r}. It can be: {", ".join(ok)}')
    return p

class Places:
    """every height and width that parts share, worked out once from the numbers"""
    def __init__(s, p):
        t, g, h, hd = p['tank'], p['globe'], p['head'], p['hood']
        s.rt, s.drum = t['radius'], t['height']; s.kt = s.rt / 70.; s.kg = float(np.clip(g['radius'] / 45.2, .82, 1.35)) ** .75
        s.ztop = s.drum + t['shoulder']                              # where the tank meets the chamber
        s.d1 = s.ztop - 52.4; s.d2 = s.d1 + p['neck']; s.d3 = s.d2 + g['height'] - 96.3          # how far chamber, plate and head moved against the first lantern
        s.g0, s.g1 = 84.2 + s.d2, 84.2 + s.d2 + g['height']; q = np.array(GLOBES[g['shape']]); s.gprof = np.stack([q[:, 1] * g['radius'], s.g0 + q[:, 0] * g['height']], 1)
        s.g_base, s.g_neck = s.gprof[0, 0], s.gprof[-1, 0]; s.plate = max(41.1 * s.kg, s.g_base + 6.); s.bell = max(35. * s.kg, s.g_neck + 5.4)
        s.widest = s.gprof[:, 0].max(); s.head = max(h['radius'], s.bell + 1.); s.h0 = 199.6 + s.d3; s.h1 = s.h0 + h['height']
        s.spread = p['tubes']['spread'] or max(s.widest + 24.6 * (p['tubes']['depth'] / 6.4) ** .5, s.plate + 21., s.head + 25., min(s.rt - 1., s.widest + 40)); s.top = 211.5 + s.d3 + (h['height'] - 24.6) * .4; s.low = 67.5 + s.d1 + p['neck'] * .5
        s.chim = 22.6 * min(1.2, s.head / 37.4); s.rim = s.h1 + 11.8 + hd['gap']; s.crown = s.rim + hd['height']; s.hoodr = hd['radius']
        s.ear = 193.5 + s.d3 + (h['height'] - 24.6) * .4; s.wick = 99.9 + s.d2; s.hoop = s.g0 + .64 * g['height']
    def globe(s, z): return np.interp(z, s.curve[:, 1], s.curve[:, 0])

def letters(text, rim, step=.12):
    """raised letters as a height map in mm: (x to the right, z up) -> 0..1"""
    from PIL import Image, ImageDraw, ImageFont
    from scipy.ndimage import distance_transform_edt, gaussian_filter
    W, H = 60., 26.; f = ImageFont.load_default(int((11.5 if len(text) < 5 else 9.5) / step)); I = Image.new('L', (int(W / step), int(H / step)), 0); d = ImageDraw.Draw(I); d.text((I.width / 2, I.height / 2), text, font=f, fill=255, anchor='mm', stroke_width=2)
    x0, _, x1, _ = d.textbbox((I.width / 2, I.height / 2), text, font=f, anchor='mm'); half = max((x1 - x0) / 2 + 4.6 / step, 9 / step); w = int(1.5 / step)
    if rim == 'oval': d.ellipse((I.width / 2 - half * 1.12, I.height / 2 - 9.2 / step, I.width / 2 + half * 1.12, I.height / 2 + 9.2 / step), outline=255, width=w)
    if rim == 'round': d.rounded_rectangle((I.width / 2 - half, I.height / 2 - 8.6 / step, I.width / 2 + half, I.height / 2 + 8.6 / step), radius=5 / step, outline=255, width=w)
    M = np.asarray(I) > 127; D = distance_transform_edt(M) * step; h = gaussian_filter(np.clip(D / .55, 0, 1) ** .7, .22 / step)[::-1]; hw = half * step * 1.15
    return (lambda x, z: h[np.clip(((z + H / 2) / step).astype(int), 0, h.shape[0] - 1), np.clip(((x + W / 2) / step).astype(int), 0, h.shape[1] - 1)] * (np.abs(x) < W / 2 - 1) * (np.abs(z) < H / 2 - 1)), hw

def tank_line(p, s):
    r, h, k = s.rt, s.drum, s.kt; top = [(33.4, s.ztop, 2.5), (33, s.ztop + 5.6, 0)]; sh = s.ztop - h
    foot = [(0, 3.2, 0), (r - 8, 3.2, 1.5), (r - 4.5, 0, 1.6), (r - .2, 0, 1.9), (r + .9, 4.6, 1.3), (r - 1.6, 6.4, .8)]
    ring = [(r - 1.4, h - 5.4, .8), (r + .9, h - 4., 1.1), (r + .7, h - .8, 1.2), (r - 2.4, h - .2, 1.)]
    slope = [(33.4 + (r - 33.4) * .78, h + sh * .38, 14), (33.4 + (r - 33.4) * .45, h + sh * .75, 5), (33.4 + (r - 33.4) * .385, h + sh * .69, 2), (33.4 + (r - 33.4) * .317, h + sh * .794, 2)]
    if p['tank']['shape'] == 'drum': return foot + [(r - .4, h * .51, 40)] + ring + slope + top
    if p['tank']['shape'] == 'bowl':
        foot = [(0, 3.2, 0), (r * .70 - 7, 3.2, 1.5), (r * .70 - 4, 0, 1.6), (r * .70, 0, 1.9), (r * .70 + 1, 4.2, 1.3), (r * .70 - .8, 6., .8)]; b = [(r * .93, h * .32, 16), (r * 1.0, h * .62, 14), (r * .955, h * .93, 12)]; return foot + b + [(33.4 + (r - 33.4) * .66, h + sh * .42, 14)] + slope[1:] + top
    if p['tank']['shape'] == 'cone': return foot + [(r * .93, h * .5, 60), (r * .84, h - 4.4, .8), (r * .84 + 2.2, h - 3., 1.1), (r * .84 + 2., h - .4, 1.2), (r * .84 - 1., h + .2, 1.)] + [(33.4 + (r * .84 - 33.4) * .7, h + sh * .42, 10), (33.4 + (r * .84 - 33.4) * .30, h + sh * .80, 2)] + top
    m = h * .60; return foot + [(r - .6, m * .6, 40), (r - 1.4, m - 3, .8), (r + .6, m - 1.8, 1.1), (r + .2, m + .8, 1.2), (r - 7, m + 2.4, 3), (r - 9, m + 3.4, 2), (r - 9.4, h - 2.4, 1.6), (r - 11.5, h, 1.6)] + [(33.4 + (r - 45) * .60, h + sh * .5, 10), (33.4 + (r - 45) * .30, h + sh * .82, 2)] + top

def build(spec, out=None, say=print):
    p = full(spec); s = Places(p); a = p['age']; R = np.random.default_rng(1000 + p['seed']); T, G, U, HD, HO, B = p['tank'], p['globe'], p['tubes'], p['head'], p['hood'], p['bail']
    d1, d2, d3 = s.d1, s.d2, s.d3; first = p['seed'] == 0
    # ---------------------------------------------------------------- knocks and lean
    X = s.spread; dents = []
    if first: spots = [(-12, .9999, .31, 15, 1.5), (40, .99, .62, 21, 2.), (62, .99, .26, 9, 1.1), (-58, .99, .67, 17, 1.6), (8, .86, 1.09, 13, 1.2), (-140, 1., .51, 22, 2.)]
    else: spots = [(q, 1., R.uniform(.2, .8), R.uniform(9, 23), R.uniform(.9, 2.1)) for q in R.uniform(-180, 180, 7)] + [(R.uniform(-60, 60), .84, 1.1, R.uniform(10, 15), R.uniform(.8, 1.5))]
    dents += [(az(q, s.rt * r, z * s.drum), w, h) for q, r, z, w, h in spots]; up = lambda q: s.low + (s.top - s.low) * q
    dents += [(np.array([side * (X + 6), y, up(q)]), w, h) for side, y, q, w, h in ([(1, -4, .57, 13, 1.5), (-1, -5, .35, 11, 1.4), (1, -3, .28, 8, .8), (-1, -6, .73, 10, .9)] if first else [(R.choice((-1, 1)), R.uniform(-7, 3), R.uniform(.2, .85), R.uniform(8, 14), R.uniform(.8, 1.6)) for _ in range(5)])]
    dents += [(az(q, s.head - .4, s.h0 + z * HD['height']), w, h) for q, z, w, h in ([(35, .79, 10, 1.1), (-50, .34, 9, 1.)] if first else [(R.uniform(-90, 90), R.uniform(.2, .9), R.uniform(8, 12), R.uniform(.7, 1.3)) for _ in range(3)])]
    dents += [(az(q, s.hoodr * .9, s.rim + .33 * HO['height']), w, h) for q, w, h in ([(20, 13, 1.6), (-60, 10, 1.4)] if first else [(R.uniform(-120, 120), R.uniform(9, 14), R.uniform(.9, 1.8)) for _ in range(3)])]
    dents = [(c, r, h * a['dents']) for c, r, h in dents if a['dents'] > 0]; lx, ly, tilt = (1.5, .9, -.010) if first else (R.uniform(-1.9, 1.9), R.uniform(-1.4, 1.4), R.uniform(-.012, .012))
    def warp(q): t = ss(q[:, 2], s.g0, s.top + 14); q[:, 0] += lx * a['lean'] * t; q[:, 1] += ly * a['lean'] * t; q[:, 2] += tilt * a['lean'] * q[:, 0] * ss(q[:, 2], s.top - 31, s.top + 19); return q
    K.start('LANTERN', dents, warp)
    # ---------------------------------------------------------------- what it is made of
    n = p['seed'] * 5.3; rust, chips = a['rust'], (a['wear'] - .5) * .34 - (.25 if a['wear'] <= .02 else 0); bare = (.5 - rust) * .55
    P = p['paint']; fade = lambda c: tuple(.62 * q + .32 * (sum(c) / 3) + .045 for q in c)
    def body(name, colour, off, less):
        if p['metal'] == 'paint': return K.painted(name, colour, P['faded'] if P['faded'] and colour == P['colour'] else fade(colour) if colour != (.030, .092, .088) else (.085, .165, .150), seed=n + off, bare=bare + less, chips=chips, scratches=a['scratches'], dusty=a['dust'], gloss=P['gloss'])
        return K.bare_metal(name, **METALS[p['metal']], seed=n + off, rust=(rust * .84 - .02 + less if p['metal'] in ('tin', 'zinc', 'steel') else -.2))
    M = {'tank': body('enamel_body', P['tank'] or P['colour'], 0., .02), 'tubes': body('enamel_tubes', P['tubes'] or P['colour'], 3.3, 0.), 'hood': body('enamel_hood', P['hood'] or P['colour'], 7.1, -.03)}
    wm = lambda name, off, r, kind=p['wire']: K.bare_metal(name, **METALS[kind], seed=n + off, rust=rust * 2 * r if kind not in ('brass', 'copper') else -.2)
    M.update(wire=wm('wire', 1., .54), lever=wm('lever', 6., .42, 'steel'), bail=wm('bail', 4., .56), solder=K.bare_metal('solder', (.42, .42, .41), (.12, .115, .11), (.32, .62), rust=.70 * rust, seed=n + 12.), plate=K.bare_metal('globe_plate_tin', (.42, .40, .36), (.15, .13, .11), (.32, .6), rust=.88 * rust, seed=n + 15.),
             fit=wm('fittings', 8., .5, p['fittings']), glass=K.glass_mat(G['tint']), wick=K.wick_mat(s.wick, p['flame']['lit'])); s.mat = M
    # ---------------------------------------------------------------- the tank
    line = resample(rounded(tank_line(p, s)), .42); bm, bw = letters(T['badge'], T['badge_rim']) if T['badge'] else (None, 0); mid = .5 * s.drum * (.60 if T['shape'] == 'step' else 1.); wall = line[(line[:, 1] > 6.5) & (line[:, 1] < s.drum * (.55 if T['shape'] == 'step' else .84))]; rb = float(np.interp(mid, wall[:, 1], wall[:, 0])) if len(wall) > 1 and (np.diff(wall[:, 1]) > 0).all() else s.rt
    def relief(q, V, N):
        h = np.zeros(len(q)); x = np.radians(q - 4) * rb; k = (np.abs(x) < bw + 1) & (np.hypot(V[:, 0], V[:, 1]) > s.rt * .74) & (V[:, 2] > 6) & (V[:, 2] < s.drum * .9)
        if bm and k.any(): h[k] = .85 * bm(x[k], V[k, 2] - mid)
        seam = np.abs((q - 150 + 180) % 360 - 180) * 1.2 * s.kt; return h + .5 * ss(seam, 2.2, 1.2) * ss(V[:, 2], 7, 9) * ss(V[:, 2], s.drum - 5, s.drum - 7)
    lathe('tank', line, M['tank'], th=K.thetas(.75, s.rt, [(-24, 32, .34)] if T['badge'] else None), fn=relief)
    fr = 33.4 + (max(line[line[:, 1] > s.drum - .5][:, 0]) - 33.4) * .60; fz = float(np.interp(-fr, -line[line[:, 1] >= s.drum - .5][:, 0], line[line[:, 1] >= s.drum - .5][:, 1])); FC = az(T['filler_at'], fr, fz + .6); FN = az(T['filler_at'], .22, 1.); s.filler = FC
    lathe_at('filler_neck', resample(rounded([(13.6, -4, 0), (13.4, 1.2, .8), (11.3, 1.9, .8), (10.2, 3.0, .5), (10.0, 9, 0)]), .35), M['tank'], FC, FN)
    cap = [(9.6, 3.6, 0), (10.6, 3.3, .3), (12.6, 3.3, .4), (12.7, 9.2, 1.0), (10.6, 10.4, .6), (10.0, 9.9, .5), (4.5, 10.6, 3), (3.8, 11.8, .5), (0, 12.0, 0)]
    if T['filler'] == 'knurled': lathe_at('filler_cap', resample(rounded(cap), .30), M['fit'], FC, FN, step=.28, fn=knurl(56, .55, 3.6, 8.9, 12.2))
    else: lathe_at('filler_cap', resample(rounded([(9.6, 3.6, 0), (10.6, 3.3, .3), (12.2, 3.3, .4), (12.2, 6.4, .8), (9., 7.6, 2), (0, 8.6, 0)]), .30), M['fit'], FC, FN, step=.3); u = FN / np.linalg.norm(FN); w = np.array([1., 0, 0]); wire('filler_wing', spline([FC + u * 7.4 - w * 2, FC + u * 13 - w * 7.6, FC + u * 16 - w * 6.4, FC + u * 13.4 - w * 1.2, FC + u * 13.4 + w * 1.2, FC + u * 16 + w * 6.4, FC + u * 13 + w * 7.6, FC + u * 7.4 + w * 2], 10), 1.3, M['fit'], kink=.05)
    # ---------------------------------------------------------------- air chamber, side tubes, their solder
    e = p['neck']; lathe('air_chamber', resample(rounded([(33.9, 53.2 + d1, 0), (32.2, 53.6 + d1, .8), (30.6, 55.5 + d1, 1.2), (30.2, 59.5 + d1, 1), (31.2, 60.6 + d1, .7), (31.2, 62 + d1, .7), (30.2, 63 + d1, 1), (30.2, 73 + d1 + e, 1.2), (33.8 * s.kg, 78.2 + d2, 1.5), (35.6 * s.kg, 79.2 + d2, .6), (35.6 * s.kg, 80.4 + d2, .6), (33.5 * s.kg, 80.6 + d2, .5), (29, 76 + d2, 0)]), .42), M['tank'], step=.55)
    sect = np.radians(np.unique(np.r_[np.linspace(-78, 78, 39), 90 + np.array([-9, -7, -5.6, -4.6, -3.6, -2.4, 0, 2.4, 3.6, 4.6, 5.6, 7, 9]), np.linspace(102, 258, 39), 270 + np.array([-9, -7, -5.6, -4.6, -3.6, -2.4, 0, 2.4, 3.6, 4.6, 5.6, 7, 9])])); ta, tb = U['depth'], U['width']
    for side, sd in ((1, n), (-1, n + 2.)):
        L_ = resample(rounded([(29.5, s.top, 0), (X - 1.6, s.top, U['bend'] * .9), (X, s.low + .57 * (s.top - s.low), 200), (X, s.low + .4 * (s.top - s.low), 200), (X - 1.2, s.low, U['bend'] * 1.1), (27, s.low, 0)]), .55); q = np.r_[0, np.cumsum(np.linalg.norm(np.diff(L_, axis=0), axis=1))]; L = q[-1]
        t = np.gradient(L_, axis=0); t /= np.linalg.norm(t, axis=1)[:, None]; No = np.stack([-t[:, 1], t[:, 0]], 1); cu = np.gradient(np.unwrap(np.arctan2(t[:, 1], t[:, 0])), q); bend = ss(np.abs(cu), .02, .045)[:, None]
        S_, PH = np.meshgrid(q, sect, indexing='ij'); cp, sp = np.cos(PH), np.sin(PH); A = ta - .5 * bend + .5 * ss(np.minimum(S_, L - S_), 30, 5); r = (np.abs(cp / A) ** 2.5 + np.abs(sp / tb) ** 2.5) ** (-1 / 2.5); x, y = r * cp, r * sp
        if U['crimp']:           # the lip where the two halves are folded together
            c = ss(np.abs(np.degrees(np.arcsin(np.clip(np.abs(sp), 0, 1)))), 84.6, 86.); y = y + np.sign(sp) * c * (1.75 + .25 * np.sin(S_ * .31 + sd) + .15 * np.sin(S_ * 1.9 + 2 * sd)); x = np.where(c > .5, np.clip(x, -.55, .55) + .10 * np.sin(S_ * 2 * pi / 5.2) * np.sign(sp), x)
        if U['grooves']: x = x - np.where(cp > 0, 1, 0) * ss(S_, 48, 56) * ss(S_, L - 52, L - 60) * .85 * np.exp(-((np.abs(y) - .34 * tb) / 1.15) ** 4)
        x = x + np.where(cp < 0, 1, 0) * bend * .42 * np.sin(S_ * 2 * pi / 3.7 + .7 * np.sin(S_ * .4 + sd)) * (np.abs(cp) ** 1.5) * (.6 + .4 * np.sin(S_ * .9 + sd))      # wrinkles inside the bends
        C = L_[:, None, :] + x[..., None] * No[:, None, :]; Q = np.stack([side * C[..., 0], side * -y, C[..., 1]], -1); N = -K.grid_normals(Q, False, True); make('tube_' + ('right' if side > 0 else 'left'), K.knock(Q.reshape(-1, 3), N.reshape(-1, 3), 1., .25), grid_faces(len(q), len(sect), False, True)[:, ::-1], M['tubes'])
        for nm, i, r0 in (('top', np.searchsorted(L_[:, 0], s.head + .2), s.head - .2), ('low', len(L_) - np.searchsorted(L_[::-1, 0], 31.2), 30.4)):
            t_ = np.linspace(0, 2 * pi, 150, endpoint=False); rad = (np.abs(np.cos(t_) / (ta + .5)) ** 2.5 + np.abs(np.sin(t_) / (tb + .4)) ** 2.5) ** (-1 / 2.5); c = np.stack([np.zeros(150), rad * np.sin(t_), L_[i, 1] + rad * np.cos(t_)], 1); c[:, 0] = side * (np.sqrt(np.maximum(r0 ** 2 - c[:, 1] ** 2, 0)) + .35); wire(f'solder_{nm}_{side}', c, 1.3, M['tubes'], closed=True, kink=.6, sides=14)
    # ---------------------------------------------------------------- globe plate, burner, wick, flame
    k = s.plate / 41.1; plate = lathe('globe_plate', sheet(rounded([(16.2, 87.2 + d2, 0), (17.6, 86.0 + d2, .8), (27 * k, 84.6 + d2, 1), (28.6 * k, 82.6 + d2, .8), (33.6 * k, 82.6 + d2, .8), (35.6 * k, 84.4 + d2, 1.2), (39.2 * k, 85.0 + d2, 1.2), (40.6 * k, 87.2 + d2, 0)]), .5), M['plate'], closed='sheet', step=.6, dent=0, wobble=.12); m = int(26 * k)
    boolean(plate, [rod(az(i * 360 / m + 3, 21.3 * k ** .5, 85.3 + d2), (0, 0, 1), 1.55, 8) for i in range(m)] + [rod(az(i * 360 / m + 10, 25. * k, 84.9 + d2), (0, 0, 1), 1.0, 8) for i in range(m)] + [rod(az(i * 360 / 20, 37.6 * k, 84.7 + d2), (0, 0, 1), 1.1, 8) for i in range(20)])
    wire('globe_plate_bead', [az(q, s.plate, 87.6 + d2) for q in np.arange(0, 360, 4)], 1.0, M['plate'], closed=True, kink=.12); WX, WY = az(p['wheel_at']), az(p['wheel_at'] + 90)
    dome = lathe('burner_dome', sheet(rounded([(18.6, 83.6 + d2, 0), (18.4, 88.2 + d2, .8), (16.6, 89.4 + d2, .8), (15.6, 93.2 + d2, 3), (12.0, 98.6 + d2, 6), (6, 101.4 + d2, 6), (0.02, 101.9 + d2, 0)]), .5), M['fit'], closed='sheet', step=.4, dent=0, wobble=.10)
    boolean(dome, [rod(np.array([0, 0, 100. + d2]), (0, 0, 1), 2.7, 14, 28, ry=7.0, side=WY)] + [rod(az(i * 20 + 9, 16.2, 91.4 + d2), az(i * 20 + 9), .95, 6, 14, ry=.7, side=(-math.cos(math.radians(i * 20 + 9)), -math.sin(math.radians(i * 20 + 9)), 0)) for i in range(18)])
    lathe('burner_gallery', resample(rounded([(18.9, 76.4 + d2, 0), (19.0, 84.0 + d2, .5), (20.2, 85.6 + d2, .5), (20.2, 86.6 + d2, .4), (18.7, 86.9 + d2, .3), (18.2, 84 + d2, 0)]), .3), M['fit'], step=.35, fn=lambda q, V, N: .22 * np.sin(np.radians(q) * 60) * ss(V[:, 2], 86.2 + d2, 85.6 + d2) * ss(V[:, 2], 84.4 + d2, 85 + d2), dent=0, wobble=.06)
    def slab(name, w, t, z0, z1, mat, step=.35, ragged=0.):
        o = resample(rounded([(-w, -t, t * .9), (w, -t, t * .9), (w, t, t * .9), (-w, t, t * .9)], closed=True), step, True); zs = np.linspace(z0, z1, int((z1 - z0) / step) + 1); Q = np.stack([np.stack([q[0] * WX + q[1] * WY + (0, 0, z) for z in zs]) for q in o])
        if ragged: Q[..., 2] += ragged * noise(Q.reshape(-1, 3), 1.3, 4).reshape(Q.shape[:2]) * ss(Q[..., 2], z1 - 1.5, z1); Q += .10 * noise(Q.reshape(-1, 3), .9, 6).reshape(Q.shape[:2])[..., None] * WY
        c = Q[:, -1].mean(0); caps = [np.stack([c + (v - c) * np.array([f, f, 1]) + (0, 0, ragged * .8 * noise(v[None] * (f + 1), 1.1, 8)[0]) for v in Q[:, -1]]) for f in (.8, .55, .3)]; Q = np.concatenate([Q] + [v[:, None] for v in caps], 1); return make(name, Q.reshape(-1, 3), grid_faces(len(o), Q.shape[1], True, False), mat)
    slab('wick_tube', 8.7, 2.1, 80 + d2, 98.9 + d2, M['fit']); slab('wick', 7.9, 1.35, 90 + d2, 100.5 + d2, M['wick'], .3, ragged=.55)
    def flame(name, k, mat, nu, nv, z0, H):
        t = np.linspace(.002, .998, nv) if nv > 20 else np.linspace(.12, .97, nv); T_, V_ = np.meshgrid(t, np.linspace(0, 2 * pi, nu, endpoint=False), indexing='xy'); f = (p['flame']['height'] / 30.) ** .5
        w = 6.9 * f * (1 + .22 * np.sin(pi * np.clip(T_ / .60, 0, 1))) * np.clip(1 - T_ ** 2.6, 0, 1) ** .72; d = f * (2.0 + 2.2 * np.sin(pi * np.clip(T_, 0, 1) ** .7)) * (1 - T_ ** 4) ** .8 * np.clip(T_ / .03, .45, 1) ** .5; j = n * .7
        x = w * np.cos(V_) + .9 * math.cos(j) * T_ ** 2 - .35 * np.sin(T_ * 5 + j); y = d * np.sin(V_) + .5 * T_ ** 2; z = z0 + H * T_ - (1.6 * (np.cos(V_) * .55 - .25) * T_ ** 2); Q = (x * k)[..., None] * WX + (y * k)[..., None] * WY; Q[..., 2] = z
        o = make(name, Q.reshape(-1, 3), grid_faces(nu, nv, True, False), mat, shut=False); q = o.data.attributes.new('ht', 'FLOAT', 'POINT'); q.data.foreach_set('value', T_.reshape(-1).astype('f')); K.close(o.data); return o
    if p['flame']['lit']:
        H = p['flame']['height']; f = flame('flame', 1., K.flame_mat(), 96, 80, s.wick, H); f.visible_diffuse = False; f.visible_shadow = False
        f = flame('flame_light', .72, K.glow_mat(p['flame']['light'] * 1.25), 10, 7, s.wick + H * .27, H * .6); f.visible_camera = False; f.visible_transmission = False; f.visible_shadow = False
    sp = lambda r, z=68.6 + d1 + e * .5: WX * r + (0, 0, z); wr = 58. if e < 12 else 56.; wire('spindle', [sp(28), sp(52)], 1.15, M['fit'], kink=0.); lathe_at('spindle_gland', resample(rounded([(5.2, 0, 0), (5.0, 1.6, .5), (3.2, 2.2, .5), (3.0, 5.4, .5), (1.2, 5.6, 0)]), .25), M['fit'], sp(29.6), WX, step=.25)
    wh = [(1.2, -2.2), (2.6, -2.0), (2.8, -.5), (8.6, -.5), (9.6, -.25), (9.6, .25), (8.6, .5), (6.6, .35), (5.6, 1.0), (3.2, 1.1), (2.4, 2.2), (0.01, 2.4)]
    lathe_at('thumb_wheel', resample(rounded([(*q, .3) for q in wh]), .22), M['fit'], sp(51.5), WX, step=.22, fn=lambda T_, R_, Z: (R_ + .30 * np.sin(T_ * 24) * ss(R_, 7.4, 9.4), Z + .30 * np.sin(T_ * 12) * ss(R_, 6.8, 9.2)))
    # ---------------------------------------------------------------- the globe
    go = spline(s.gprof, 16); s.curve = go; t = np.gradient(go, axis=0); t /= np.linalg.norm(t, axis=1)[:, None]; gi = go - np.stack([t[:, 1], -t[:, 0]], 1) * (1.9 + .5 * np.exp(-((go[:, 1] - s.g0) / 5) ** 2))[:, None]
    rim = lambda a_, b, q: [(a_ + b) / 2 + (a_ - b) / 2 * math.cos(v) + np.array([0, q]) * np.linalg.norm(a_ - b) / 2 * math.sin(v) for v in np.linspace(0, pi, 9)[1:-1]]
    gp = resample(np.vstack([go, rim(go[-1], gi[-1], 1), gi[::-1], rim(gi[0], go[0], -1)]), .8, True); globe = lathe('globe', gp, M['glass'], closed=True, step=.9, dent=0, wobble=.05)
    V = np.array([v.co for v in globe.data.vertices]) * 1000; inn = np.tile((gp[:, 0] < s.globe(gp[:, 1]) - .95).astype('f'), len(V) // len(gp)); b1, b2, z = fbm(V, 17, 61 + n), fbm(V * (.6, .6, 1), 5, 62 + n), V[:, 2]; u = (z - s.g0) / G['height']      # soot climbs the inside, with one tongue where the flame once ran high
    q = math.radians(0 if first else R.uniform(-70, 70)); tx = V[:, 0] * math.cos(q) + V[:, 1] * math.sin(q); ty = V[:, 1] * math.cos(q) - V[:, 0] * math.sin(q); tongue = np.exp(-((tx - 17 - 4 * b1) / 9) ** 2) * (ty < 0) * ss(u, .29, .79)
    gs = (ss(u + (b1 * 13 + b2 * 6 + tongue * 24) / 96.3 + (a['soot'] - 1) * .13, .62, 1.0) ** 1.35 * .95 + .16 * tongue * (1 + b2) + .05 * ss(u, .12, .02)) * inn * min(a['soot'], 1.); wipe = fbm(V * (.12, .12, .8), 5, 63 + n, 2)
    K.layer(globe.data, 'inner', inn); K.layer(globe.data, 'gsoot', np.clip(gs, 0, 1)); K.layer(globe.data, 'gfilm', a['dust'] * np.clip((.012 + .042 * ss(b1 * .6 + wipe * .5, -.05, .55)) * np.where(inn > .5, .55, 1) + .06 * ss(u, .10, .02) * (1 - inn), 0, 1))
    # ---------------------------------------------------------------- guard wires
    ztop, zbot = s.g1 - 6.0, s.g0 + 3.4; rtop, rbot = s.bell - .4, s.plate + .5; clear = lambda z, more=0.: np.convolve(np.pad(np.maximum(s.globe(z) + 2.6 + more, rbot + (rtop - 1.2 - rbot) * ((z - zbot) / (ztop - zbot))), 3, 'edge'), np.ones(7) / 7, 'valid')
    ends = lambda q0, q1, P_: np.array([az(q0, s.plate - 2.6, 83.6 + d2), az(q0, rbot, 85.2 + d2)] + P_ + [az(q1, rtop, ztop + 2.1), az(q1, s.bell - 3.5, ztop + 3.5)])
    if p['guard'] == 'cross':
        for bk in (0, 180):
            for fl in (1, -1):
                zz = np.linspace(zbot, ztop, 44); q = np.interp(zz, [zbot, s.hoop, ztop], [-31, 0, 35]) * fl; q = np.convolve(np.pad(q, 6, 'reflect', reflect_type='odd'), np.ones(13) / 13, 'valid'); r = clear(zz, 1.7 if fl > 0 else 0); wire(f'guard_{bk}_{fl}', spline(ends(bk + q[0], bk + q[-1], [az(bk + b, c, d) for b, c, d in zip(q, r, zz)]), 5), .85, M['wire'], kink=.16)
    if p['guard'] == 'cage':
        m = p['cage_wires']
        for i in range(m): zz = np.linspace(zbot, ztop, 24); q = 180 / m + i * 360 / m; wire(f'guard_{i}', spline(ends(q, q, [az(q, c, d) for c, d in zip(clear(zz), zz)]), 5), .95, M['wire'], kink=.14)
        for i, u in enumerate((.30, .72)): z = s.g0 + u * G['height']; wire(f'guard_ring_{i}', [az(q, float(clear(np.full(9, z))[4]) + 1.75, z) for q in np.arange(0, 360, 4)], .95, M['wire'], closed=True, kink=.16)
    if p['guard'] in ('cross', 'rings'):
        levels = [(s.hoop, 7.1)] if p['guard'] == 'cross' else [(s.g0 + u * G['height'], 5.2) for u in (.26, .50, .74)]
        for i, (z, out_) in enumerate(levels):
            r = float(s.globe(z)) + out_; w = X + ta + .9; half = tb + 3.; sidep = lambda sx: [(sx * w, 7, z + .4), (sx * (w + .1), 0, z + .6), (sx * w, -7, z + .5), (sx * (w - 1.7), -half + .4, z + .3), (sx * X, -half - .9, z + .1), (sx * (X - 8.8), -half - .5, z)]
            fr_ = [tuple(az(q, r + 4.5 * ss(abs(q), 45, 66), z)) for q in np.arange(-64, 65, 8) if abs(math.sin(math.radians(q))) * (r + 4.5) < X - 11]; R2 = sidep(1)[::-1]; loop = np.array(fr_ + R2 + [(x, -y, z_) for x, y, z_ in R2[::-1][2:]] + [(x, -y, z_) for x, y, z_ in fr_[::-1]] + [(x, -y, z_) for x, y, z_ in sidep(-1)[::-1][:4]] + sidep(-1)[1:]); keep = [0] + [j for j in range(1, len(loop)) if np.linalg.norm(loop[j] - loop[j - 1]) > 1.5]
            wire(f'guard_hoop_{i}', spline(loop[keep], 10, True), .95, M['wire'], closed=True, kink=.13)
        if p['guard'] == 'cross':
            for bk in (0, 180): ball(f'guard_joint_{bk}', az(bk + .3, float(clear(np.full(9, s.hoop), 1.7)[4]) + 1., s.hoop + .3), 1.9, M['solder'], sq=(1.35, 1.0, .75), d=az(bk), lump=.35)
    # ---------------------------------------------------------------- lever that lifts the globe
    if p['lever']['style'] != 'none':
        sx = p['lever']['side']; o = X - 69.8; yy = -(tb + 6.8); LP = resample(rounded([(33.5 * k, 82.0, 0), (41 * k, 81.8, 3), (50 + o * .6, 91, 9), (69.6 + o, 98.5, 30)] + ([(83 + o, 96.5, 9), (90 + o, 81, 5), (94.5 + o, 79.4, 2.4), (95.6 + o, 82.6, 0)] if p['lever']['style'] == 'leaf' else [(80 + o, 97, 9), (86 + o, 90, 6), (88 + o, 80, 0)])), .5); t = np.gradient(LP, axis=0); t /= np.linalg.norm(t, axis=1)[:, None]; N2 = np.stack([-t[:, 1], t[:, 0]], 1); q = np.linspace(0, 1, len(LP))
        w = 3.3 + .9 * np.exp(-((LP[:, 0] - 69.6 - o) / 5) ** 2) + (3.0 * ss(LP[:, 0], 82 + o, 89 + o) if p['lever']['style'] == 'leaf' else 0.); sec = resample(rounded([(-1, -.42, .14), (1, -.42, .14), (1, .42, .14), (-1, .42, .14)], closed=True), .09, True); hw = w[:, None] * sec[None, :, 0]; f = sec[None, :, 1] + .55 * np.exp(-((hw / 1.1) ** 2)) * (ss(q, .14, .2) * ss(q, .80, .74))[:, None]
        Q = np.stack([sx * (LP[:, None, 0] + f * N2[:, None, 0]), yy + hw - .3 * (w[:, None] - 3.3), LP[:, None, 1] + f * N2[:, None, 1] + d2], -1); make('lift_lever', Q.reshape(-1, 3), grid_faces(len(LP), len(sec), False, True), M['lever']); c = np.array([sx * X, 0, 97.2 + d2])
        if p['lever']['style'] == 'loop': wire('lever_loop', [np.array([sx * (88 + o), yy, 74.6 + d2]) + 6 * np.array([math.sin(v) * .9, 0, math.cos(v)]) for v in np.linspace(0, 2 * pi, 40, endpoint=False)], 1.2, M['lever'], closed=True, kink=.1)
        wire('lever_pin', [c + (0, -8, 0), c + (0, yy - 3.2, 0)], 1.5, M['wire'], kink=0); ball('lever_rivet', c + (0, yy - 3.6, 0), 2.9, M['wire'], sq=(1, 1, .42), d=(0, -1, 0)); lathe_at('lever_boss', resample(rounded([(6.4, -4.5, 0), (6.2, .4, .7), (4.6, .9, .5), (3.0, 2.6, .6), (.01, 2.9, 0)]), .3), M['tubes'], c + (0, -(tb + 1.4), 0), (0, -1, 0), step=.35)
    # ---------------------------------------------------------------- bell, head, chimney, hood
    k = s.bell / 35.; Z = d3; m = p['bell']['holes']; bell = lathe('bell', sheet(rounded([(34.6 * k, 173.4 + Z, 0), (32.6 * k, 175.4 + Z, 1.2), (32.2 * k, 181.5 + Z, 1.5), (30.0 * k, 184.2 + Z, 1.5), (28.2 * k, 190 + Z, 6), (21.5, 194.4 + Z, 3), (20.4, 197 + Z, 1.2), (20.2, 206 + Z, 0)]), .5), M['hood'], closed='sheet', step=.6, dent=.5, wobble=.15)
    if m: boolean(bell, [rod(az(i * 360 / m + 4, 29.3 * k, 187.2 + Z), az(i * 360 / m + 4, .9, .42), 1.75, 7) for i in range(m)])
    wire('bell_bead', [az(q, 35.0 * k, 173.2 + Z) for q in np.arange(0, 360, 4)], 1.15, M['hood'], closed=True, kink=.15); r, z0, z1, c = s.head, s.h0, s.h1, s.chim
    shape = {'drum': [(r - 1, z0, 0), (r, z0 + 2.4, 1), (r - .2, z1 - 4.7, 1), (r + .8, z1 - 3.4, .8), (r + .8, z1 - 1.6, .8), (r - 1, z1 - .2, 1.2)], 'cone': [(r - 1, z0, 0), (r, z0 + 2.4, 1), (r, z0 + .50 * (z1 - z0), 3), (r - 2.2, z0 + .56 * (z1 - z0), 2), (r * .55 + c * .45, z1 - 1.6, 5)], 'step': [(r - 1, z0, 0), (r, z0 + 2.4, 1), (r - .2, z0 + .58 * (z1 - z0), 1), (r + .8, z0 + .62 * (z1 - z0), .8), (r - .4, z0 + .70 * (z1 - z0), 1), (r * .80, z0 + .76 * (z1 - z0), 1.5), (r * .79, z1 - 1.8, 1.4)]}[HD['shape']]
    drum = lathe('air_drum', sheet(rounded(shape + [((c + 3.5 + r * .22) if HD['shape'] != 'cone' else c + 5, z1 + 6.3, 5), (c + 2., z1 + 7.8, 1), (c + 1.0, z1 + 11.8, 0)]), .5), M['hood'], closed='sheet', step=.6); m = HD['count']; hz = z0 + 6.7
    if HD['holes'] != 'none' and m: boolean(drum, [rod(az(i * 360 / m + 7, r - .1, hz), az(i * 360 / m + 7), 1.9, 6, 20, ry=1.1 if HD['holes'] == 'slots' else None, side=(-math.sin(math.radians(i * 360 / m + 97)), math.cos(math.radians(i * 360 / m + 97)), 0)) for i in range(m) if abs(((i * 360 / m + 7) % 180) - 90) > 13 + math.degrees(tb / r) * .7])
    wire('drum_bead', [az(q, r - .5, z0 - .2) for q in np.arange(0, 360, 4)], 1.25, M['hood'], closed=True, kink=.15); hp = rounded([(q * s.hoodr, s.rim + u * HO['height'], b * min(1, s.hoodr / 38)) for q, u, b in HOODS[HO['shape']]]); s.crown = s.rim + HO['height']; under = lambda q: float(np.interp(-q, -hp[:, 0], hp[:, 1])); ct = under(c) - .15
    lathe('inner_pipe', sheet([(20.65, z0 - 1.), (20.65, z1 + 4.5), (c + 1.2, z1 + 8.4)], .5), M['hood'], closed='sheet', step=.6, dent=0, wobble=.05)
    ch = lathe('chimney', sheet([(c + .45, z1 + 4), (c + .45, ct)], .5), M['hood'], closed='sheet', step=.6, dent=0, wobble=.05); hh = min(2.8, max(.2, (ct - z1 - 12.4) / 2 - 1.8))
    if ct - z1 > 15: boolean(ch, [rod(az(i * 30 + 12, c + .4, (z1 + 12.0 + ct) / 2), az(i * 30 + 12), 1.5, 5, 20, ry=hh, side=(math.cos(math.radians(i * 30 + 12)), math.sin(math.radians(i * 30 + 12)), 0)) for i in range(12)])
    lathe('hood', sheet(hp, .55), M['hood'], closed='sheet', step=.6, dent=.7, wobble=.16); wire('hood_bead', [az(q, s.hoodr + .3, s.rim - .3) for q in np.arange(0, 360, 4)], 1.2, M['hood'], closed=True, kink=.35); z = s.crown
    if p['top'] == 'ring':
        wire('staple', spline([(-5.5, 0, z - 1.4), (-5.0, 0, z + 2.6), (-2.6, 0, z + 5.2), (0, 0, z + 5.9), (2.6, 0, z + 5.2), (5.0, 0, z + 2.6), (5.5, 0, z - 1.4)], 8), 1.15, M['bail'], kink=0); ball('staple_foot_a', (-5.5, 0, under(5.5) + .5), 2.4, M['solder'], sq=(1, 1, .5), lump=.4); ball('staple_foot_b', (5.5, 0, under(5.5) + .5), 2.4, M['solder'], sq=(1, 1, .5), lump=.4)
        q = np.array([0, .93, .22]); q /= np.linalg.norm(q); c0 = np.array([.6, 0, z + 3.75]) + q * 8.4 + (0, 0, 0); wire('ring', [c0 + 8.4 * (math.cos(v) * np.array([1, 0, 0]) + math.sin(v) * q) for v in np.linspace(0, 2 * pi, 60, endpoint=False)], 1.15, M['bail'], closed=True, kink=.1)
    if p['top'] == 'knob': lathe('knob', resample(rounded([(5.2, z - 1.6, 0), (5, z + .6, .5), (2.6, z + 1.4, .8), (2.4, z + 4, 1), (5.4, z + 6, 1.6), (5.6, z + 8.4, 1.6), (3, z + 10.6, 2), (.01, z + 11, 0)]), .3), M['hood'], step=.35, dent=0, wobble=.05)
    # ---------------------------------------------------------------- bail and its ears
    er = X + ta - 1.8
    for sx in (-1, 1): E = np.array([sx * er, 0, s.ear]); lathe_at(f'ear_{sx}', resample(rounded([(6.2, -1.4, 0), (6.2, .5, .5), (4.4, 1.0, .5), (3.6, 3.2, .8), (0.01, 3.4, 0)]), .3), M['tubes'], E, (sx, 0, 0), step=.35); lathe_at(f'ear_rivet_{sx}', resample(rounded([(2.2, 1.5, 0), (2.2, 7.8, 0), (3.9, 7.9, .4), (3.6, 9.2, 1.1), (0.01, 9.8, 0)]), .25), M['bail'], E, (sx, 0, 0), step=.3)
    eye = lambda sx: [np.array([sx * (er + 5.6), 0, s.ear]) + (sx * (.75 - 1.5 * j / 26), 4.0 * math.sin(t), 4.0 * math.cos(t)) for j, t in enumerate(np.linspace(-pi * 1.72, 0, 27))]; w, H, b0 = er + 6.9, B['height'], s.ear
    if B['shape'] == 'peaked': mid_ = [(w, .12), (w * .978, .308), (w * .892, .54), (w * .72, .757), (w * .492, .902), (w * .332, .961), (w * .264, .987), (w * .148, .975), (0, .970)]
    if B['shape'] == 'round': mid_ = [(w * math.cos(t), .10 + .90 * math.sin(t)) for t in np.linspace(.03, pi / 2, 10)]
    if B['shape'] == 'square': mid_ = [(w, .12), (w * .985, .40), (w * .955, .70), (w * .90, .86), (w * .78, .955), (w * .60, .99), (w * .3, 1.), (0, 1.)]
    mid_ = [(q, 0, b0 + u * H) for q, u in mid_]; P_ = spline(np.array([tuple(q) for q in eye(1)] + [(er + 6.5, 1.2, b0 + 7.5)] + mid_ + [(-q, y, z) for q, y, z in mid_[:-1]][::-1] + [(-er - 6.5, 1.2, b0 + 7.5)] + [tuple(q) for q in eye(-1)[::-1]]), 10); u = ss(P_[:, 2], b0 + 6.5, b0 + H) * B['lean']; f = 1 if first else R.choice((-1, 1)); P_[:, 1] += (5. * u + 2.2 * np.sin(P_[:, 0] / 23) * u) * f; P_[:, 2] += 1.3 * np.sin(P_[:, 0] / 19 + 1 + n) * u; P_[:, 0] += 1.8 * np.exp(-((P_[:, 2] - b0 - .45 * H) / 18) ** 2) * (P_[:, 0] * f > 0); wire('bail', P_, B['wire'], M['bail'], kink=.5 * min(1, a['lean']), sides=20, step=.7); s.bail = P_
    if B['grip'] != 'none':
        L_ = P_[(np.abs(P_[:, 0]) < 27) & (P_[:, 2] > b0 + H * .6)]; L_ = resample(L_, .5)
        if B['grip'] == 'coil': q = np.arange(0, len(L_) - 1, .05); t = np.stack([np.interp(q, np.arange(len(L_)), L_[:, j]) for j in range(3)], 1); v = q * .5 / 2.1 * 2 * pi; wire('grip', t + (B['wire'] + .75) * np.stack([0 * v, np.cos(v), np.sin(v)], 1), .85, M['bail'], kink=0, step=.45, sides=10)
        else:
            t, a_, b = K.frames(L_); q = np.linspace(0, 1, len(L_)); r = np.interp(q, [0, .02, .06, .12, .5, .88, .94, .98, 1], [3.2, 5, 6., 5.4, 7., 5.4, 6., 5, 3.2]); v = np.linspace(0, 2 * pi, 40, endpoint=False); Q = L_[:, None] + r[:, None, None] * (np.cos(v)[None, :, None] * a_[:, None] + np.sin(v)[None, :, None] * b[:, None]); make('grip', Q.reshape(-1, 3), grid_faces(len(L_), 40, False, True)[:, ::-1], wood('grip_wood', n))
    if p['extra']: p['extra'](K, s)
    # ---------------------------------------------------------------- where the years went
    def where(nm, V, N, ao, inside, L):
        x, y, z = V.T; r = np.hypot(x, y); w, so, run, oil = L['wear'], L['soot'], L['run'], L['oil']; zt, dz = s.drum, z - d3
        if nm == 'tank':
            w += .035 + .19 * ss(z, 12, 1) + .08 * ss(noise(V, 15, 71 + n), .15, .55) * ss(z, zt + 1, zt - 9) + .10 * np.exp(-((z - zt + 2.5) / 2.5) ** 2) + .05 * ss(z, zt + 5, zt); run += np.where(z > zt - 1, .25, .45 + .75 * np.exp(-np.clip(zt - 5 - z, 0, 99) / 16) * (z < zt - 5))
            d = np.linalg.norm(V - FC, axis=1); f = FC[:2] / np.linalg.norm(FC[:2]); across = V[:, 0] * f[1] - V[:, 1] * f[0]; oil += np.clip(ss(d, 25, 12) + ss(np.abs(across + 1.5 * np.sin(z * .3)), 7, 2.5) * (V[:, :2] @ f > 0) * ss(z, 2, 14) * .8, 0, 1) * a['oil']; run *= 1 - .7 * np.clip(oil, 0, 1)
        if nm.startswith('filler'): oil += .7 * a['oil']; so += .42 + .30 * fbm(V, 7, 81) + .25 * (1 - ao)
        if nm.startswith(('tube', 'ear')):
            q = s.hoop if p['guard'] == 'cross' else -99; w += .13 * ss(np.abs(x), X + 3.2, X + 6.7) * (z > s.low + 3) + .09 * ss(z, s.top - 23, s.top) + .10 * np.exp(-((z - q) / 7) ** 2) * ss(np.abs(x), X - 4, X + 5) + .12 * np.exp(-((np.hypot(y, z - s.ear)) / 11) ** 2) + .05 * ss(z, s.low + 17, s.low + 3); run += .55 * np.exp(-np.clip(s.ear - 1.5 - z, 0, 200) / 26) * (z < s.ear - 1.5) + .7 * np.exp(-np.clip(q - z, 0, 200) / 16) * (z < q) + .15; so += .25 * ss(z, s.top - 11, s.top + 3)
        if nm in ('bell', 'bell_bead'): w += .20 * ss(dz, 172, 192); so += .42 + .45 * ss(dz, 181, 196) * (1 - .4 * ss(noise(V, 14, 41 + n), 0, .5)); run += .4
        if nm in ('drum_bead', 'air_drum'): w += .15 + .08 * ss(z, s.h1 - 8, s.h1 + 6); so += .18 + .60 * ss(z, s.h1 - 3, s.h1 + 8) + .20 * np.exp(-((z - s.h0 - 6.4) / 5) ** 2); run += .8 * np.exp(-np.clip(s.h1 - 3 - z, 0, 99) / 9)
        if nm in ('chimney', 'inner_pipe'): w += .3; so += .95
        if nm.startswith('hood') or nm == 'knob': w += .26 + .06 * ss(r, .52 * s.hoodr, .88 * s.hoodr); so += np.where((inside > .5) & (nm == 'hood'), .95, .20 + .22 * ss(r, .83 * s.hoodr, .99 * s.hoodr) + .42 * ss(fbm(V, 24, 44 + n), -.05, .40)); run += .5
        if nm == 'air_chamber': w += .06; run += .5 * ss(z, 60 + d1, 76 + d1); oil += .35 * ss(z, 60 + d1, 53 + d1) * a['oil']
        if nm == 'burner_dome': so += .24 + .95 * ss(np.hypot((V @ WX) * .62, V @ WY), 13, 5) * ss(z, 94 + d2, 99 + d2) + .34 * ss(z, 91 + d2, 100 + d2)
        if nm == 'wick_tube': so += .9
        if nm == 'globe_plate': so += .28 + .2 * ss(noise(V, 9, 51 + n), 0, .5)
        if nm.startswith('guard'): so += .30 * ss(z, ztop - 14, ztop)
        if nm.startswith(('solder', 'lever_boss')): w -= .1
        if nm == 'bail': w += .25 * ss(z, s.ear + 31, s.ear) - .35 * ss(z, s.ear + .9 * H_, s.ear + .97 * H_)
        so *= a['soot'] if a['soot'] < 1 else 1 + (a['soot'] - 1) * .35; run *= min(1.4, 2 * rust) * (a['wear'] > .02)
    H_ = B['height']; skip = (M['glass'], M['wick']); metal = [o for o in K.STATE['col'].objects if o.type == 'MESH' and o.data.materials and o.data.materials[0] not in skip and o.name not in ('flame', 'flame_light')]
    K.age(metal, where, p['seed']); say(f'{len(K.STATE["col"].objects)} parts, {sum(len(o.data.polygons) for o in K.STATE["col"].objects)} faces, {2 * w:.0f} mm wide, {s.ear + H_:.0f} mm high with the handle')
    if out: K.save(out, p['scale']); say('wrote ' + out)
    return s

def wood(name, seed=0., colour=(.16, .075, .032)):
    """turned beech, dark from hands"""
    g = K.Mat(name); mid, wear, ao = g.attr('mid'), g.attr('wear'), g.attr('ao'); grain = g.noise(1., 5, .6, stretch=(.06, .55, .55), seed=seed + 2); fine = g.noise(1., 3, .6, stretch=(.12, 2.4, 2.4), seed=seed + 5)
    col = g.mix(g.ss(grain * .7 + fine * .3, .35, .65), tuple(.45 * c for c in colour), colour); col = g.mix(g.ss(mid + fine * .3, .55, .85) * .6, col, (.030, .018, .011)); ro = g.lerp(g.ss(mid, .3, .7), .34, .58)
    p = g.node('ShaderNodeBsdfPrincipled', 0, Base_Color=col, Roughness=ro, Normal=g.bump(grain * .12 + fine * .10)); return g.two(p, tuple(.7 * c for c in colour), .5)

if __name__ == '__main__': build(json.load(open(sys.argv[1])), sys.argv[2])
