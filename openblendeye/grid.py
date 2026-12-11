"""Draw a labelled, map-style grid around a rendered image (Pillow only, no Blender)."""

from PIL import Image, ImageDraw, ImageFont

BACKGROUND = (236, 236, 236)
GRID = (60, 110, 200)
LABEL = (30, 30, 30)
MARGIN = 26


def col_label(i):
    """0 -> A, 25 -> Z, 26 -> AA, like spreadsheet columns."""
    if i < 0:
        raise ValueError(f"column {i} is left of the grid")
    s = ""
    i += 1
    while i:
        i, r = divmod(i - 1, 26)
        s = chr(65 + r) + s
    return s


def row_label(i):
    return str(i + 1)


def _font(size):
    for name in ("DejaVuSans.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", "Arial.ttf"):
        try:
            return ImageFont.truetype(name, size)
        except OSError:
            pass
    try:
        return ImageFont.load_default(size=size)
    except TypeError:
        return ImageFont.load_default()


def draw_grid(rgba, cell_px, title, h_ticks=None, v_ticks=None):
    """Composite an RGBA render on a light background and draw a grid every cell_px pixels.

    Columns are lettered left to right (A, B, ...), rows numbered top to bottom (1, 2, ...).
    h_ticks / v_ticks are optional text labels for each grid line (world coordinates).
    Returns the new RGB image; the render keeps its pixel size inside a margin.
    """
    w, h = rgba.size
    cols = -(-w // cell_px)
    rows = -(-h // cell_px)
    top = MARGIN + 16  # extra line for the title
    bottom = MARGIN if h_ticks else 8
    out = Image.new("RGB", (w + MARGIN * 2 + (34 if v_ticks else 0), h + top + bottom), (255, 255, 255))
    ox, oy = MARGIN, top
    canvas = Image.new("RGB", (w, h), BACKGROUND)
    canvas.paste(rgba, (0, 0), rgba)
    out.paste(canvas, (ox, oy))
    d = ImageDraw.Draw(out)
    f = _font(11)
    ft = _font(12)
    d.text((ox, 3), title, fill=LABEL, font=ft)
    for c in range(cols + 1):
        x = ox + min(c * cell_px, w - 1)
        d.line([(x, oy), (x, oy + h - 1)], fill=GRID, width=1)
        if h_ticks and c < len(h_ticks):
            d.text((x, oy + h + 2), h_ticks[c], fill=GRID, font=_font(9), anchor="ma")
    for r in range(rows + 1):
        y = oy + min(r * cell_px, h - 1)
        d.line([(ox, y), (ox + w - 1, y)], fill=GRID, width=1)
        if v_ticks and r < len(v_ticks):
            d.text((ox + w + 4, y), v_ticks[r], fill=GRID, font=_font(9), anchor="lm")
    for c in range(cols):
        cx = ox + c * cell_px + min(cell_px, w - c * cell_px) / 2
        d.text((cx, oy - 3), col_label(c), fill=LABEL, font=f, anchor="md")
    for r in range(rows):
        cy = oy + r * cell_px + min(cell_px, h - r * cell_px) / 2
        d.text((ox - 4, cy), row_label(r), fill=LABEL, font=f, anchor="rm")
    return out
