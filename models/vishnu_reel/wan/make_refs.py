import sys
from PIL import Image
R = "/mnt/project-files/series/references/"
O = sys.argv[1]
def crop(f, box): return Image.open(R + f).convert("RGB").crop(box)
V = crop("vishnu-sheet.png", (14, 10, 205, 425))
VF = crop("vishnu-sheet.png", (612, 30, 777, 425))
M = crop("madhu-sheet.png", (0, 30, 420, 900))
K = crop("kaitabha-sheet.png", (8, 18, 205, 475))
KF = crop("kaitabha-sheet.png", (636, 30, 777, 470))
MF = crop("madhu-sheet.png", (130, 40, 300, 260))
W, H = 480, 832
BG = (118, 118, 122)
def canvas(parts, heights, y_bottom=None):
    c = Image.new("RGB", (W, H), BG)
    ims = []
    for im, h in zip(parts, heights):
        r = h / im.height
        ims.append(im.resize((max(1, int(im.width * r)), int(h)), Image.LANCZOS))
    total = sum(i.width for i in ims)
    if total > W - 10:
        s = (W - 10) / total
        ims = [i.resize((int(i.width * s), int(i.height * s)), Image.LANCZOS) for i in ims]
        total = sum(i.width for i in ims)
    gap = (W - total) / (len(ims) + 1)
    x = gap
    for i in ims:
        y = (H - i.height) // 2 if y_bottom is None else y_bottom - i.height
        c.paste(i, (int(x), int(y)))
        x += i.width + gap
    return c
canvas([M, V, K], [600, 600, 600]).save(O + "/ref_all.png")
canvas([V], [800]).save(O + "/ref_vishnu.png")
canvas([VF], [700]).save(O + "/ref_vishnu_face.png")
canvas([M, K], [620, 680], 790).save(O + "/ref_demons.png")
canvas([MF, KF.crop((0, 0, 141, 200))], [300, 300]).save(O + "/ref_heads.png")
