"""Cut the grey animatic from the rendered clips, by the plan's edit list, and
encode the per-clip control videos for the video model.

  python3 assemble.py RENDER_DIR OUT_DIR

RENDER_DIR holds cNN/grey/g_####.png and cNN/depth/d_####.png from build.py.
"""
import csv
import math
import os
import shutil
import subprocess
import sys
import tempfile

from PIL import Image, ImageDraw, ImageEnhance, ImageFont

FPS = 24
# shot, edit in, edit out, clip, source in (seconds), short note
EDIT = [
    (1, 0.0, 1.2, '03', 0.0, 'hook: chakra hits the mace'),
    (2, 1.2, 3.2, '01', 0.0, 'reveal, chakra lands on his finger'),
    (3, 3.2, 4.2, '02', 0.0, 'Madhu charges'),
    (4, 4.2, 5.5, '02', 1.2, 'mace to the jaw'),
    (5, 5.5, 7.0, '02', 3.0, 'conch shockwave'),
    (6, 7.0, 8.0, 's06', 0.0, '5000 years (comp)'),
    (7, 8.0, 9.2, '04', 0.0, 'eyes half close, chakra lifts'),
    (8, 9.2, 12.2, '03', 1.5, 'chakra clash'),
    (9, 12.2, 13.4, '01', 3.3, 'stand-off, line 1 begins'),
    (10, 13.4, 18.4, '05', 0.0, 'boon offer, line 1'),
    (11, 18.4, 22.2, '06', 0.0, 'laugh, line 2'),
    (12, 22.2, 24.5, '04', 1.2, 'line 3'),
    (13, 24.5, 25.7, '06', 3.8, 'fists, line 4'),
    (14, 25.7, 30.0, '07', 0.0, 'line 5, push to the eyes'),
    (15, 30.0, 35.0, '08', 0.0, 'line 6'),
    (16, 35.0, 36.2, '01', 2.0, 'where there is no water'),
    (17, 36.2, 37.7, '04', 3.5, 'line 7'),
    (18, 37.7, 42.7, '09', 0.0, 'growth and lap'),
    (19, 42.7, 43.4, '07', 4.3, 'the kill on his face'),
    (20, 43.4, 46.4, '10', 0.0, 'heads fall'),
    (21, 46.4, 51.4, '11', 0.0, 'the new earth'),
]


def font(size):
    for p in ('/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf',):
        if os.path.exists(p):
            return ImageFont.truetype(p, size)
    return ImageFont.load_default()


def ffmpeg(args):
    subprocess.run(['ffmpeg', '-y', '-loglevel', 'error'] + args, check=True)


def main(render, out):
    os.makedirs(out, exist_ok=True)
    ctl = os.path.join(out, 'control')
    os.makedirs(ctl, exist_ok=True)
    tmp = tempfile.mkdtemp()
    f_lab, f_small = font(22), font(15)
    rows = []
    k = 0
    mids = []
    for shot, e0, e1, clip, s0, note in EDIT:
        a, b = int(round(e0 * FPS)), int(round(e1 * FPS))
        src0 = 1 + int(round(s0 * FPS))
        n = b - a
        rows.append(dict(shot=shot, edit_in=e0, edit_out=e1, frames=n, clip=clip,
                         clip_in_s=s0, clip_out_s=round(s0 + n / FPS, 3),
                         clip_frame_in=src0, clip_frame_out=src0 + n - 1, note=note))
        for i in range(n):
            src = os.path.join(render, f'c{clip}', 'grey', f'g_{src0 + i:04d}.png')
            im = Image.open(src).convert('RGB')
            if shot == 6:
                # placeholder for the comp: night and day cycle three times
                tt = i / max(1, n - 1)
                im = ImageEnhance.Brightness(im).enhance(1.0 + 0.55 * math.sin(2 * math.pi * 3 * tt))
            d = ImageDraw.Draw(im)
            d.rectangle((0, 0, im.width, 30), fill=(0, 0, 0))
            d.text((8, 4), f'S{shot:02d}', font=f_lab, fill=(255, 255, 255))
            d.text((70, 8), f'{note}', font=f_small, fill=(200, 200, 200))
            tc = (a + i) / FPS
            d.text((im.width - 62, 8), f'{tc:05.2f}s', font=f_small, fill=(200, 200, 200))
            im.save(os.path.join(tmp, f'a_{k:05d}.png'))
            if i == n // 2:
                mids.append((shot, im.copy()))
            k += 1
    ffmpeg(['-framerate', str(FPS), '-i', os.path.join(tmp, 'a_%05d.png'), '-c:v', 'libx264', '-pix_fmt', 'yuv420p',
            '-crf', '20', os.path.join(out, 'vishnu_animatic_grey.mp4')])
    with open(os.path.join(out, 'edit_list.csv'), 'w', newline='') as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)
    # contact sheet: the middle frame of every shot, in order
    tw, th = 160, 277
    cols = 7
    sheet = Image.new('RGB', (cols * tw, 3 * th), 'white')
    for i, (shot, im) in enumerate(mids):
        sheet.paste(im.resize((tw, th)), ((i % cols) * tw, (i // cols) * th))
    sheet.save(os.path.join(out, 'vishnu_animatic_contact.jpg'), quality=88)
    # control videos, one per generation clip
    for clip in sorted({r['clip'] for r in rows}):
        for kind, pre in (('grey', 'g_'), ('depth', 'd_')):
            src = os.path.join(render, f'c{clip}', kind, f'{pre}%04d.png')
            name = 'shot06_plain_wide' if clip == 's06' else f'clip{clip}'
            ffmpeg(['-framerate', str(FPS), '-start_number', '1', '-i', src, '-c:v', 'libx264', '-pix_fmt', 'yuv420p',
                    '-crf', '16', os.path.join(ctl, f'{name}_{kind}_24fps.mp4')])
            if clip != 's06':
                nframes = len(os.listdir(os.path.join(render, f'c{clip}', kind)))
                n16 = int(round(nframes / FPS * 16)) + 1   # Wan: 4n+1 frames at 16 fps (81 for 5 s, 49 for 3 s)
                ffmpeg(['-framerate', str(FPS), '-start_number', '1', '-i', src, '-vf', 'fps=16,tpad=stop_mode=clone:stop=2',
                        '-frames:v', str(n16), '-c:v', 'libx264', '-pix_fmt', 'yuv420p', '-crf', '16',
                        os.path.join(ctl, f'{name}_{kind}_16fps_{n16}f.mp4')])
    shutil.rmtree(tmp)


if __name__ == '__main__':
    main(sys.argv[1], sys.argv[2])
