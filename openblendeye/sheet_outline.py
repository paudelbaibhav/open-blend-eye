"""Outlines from a turnaround sheet, as signed distance images (build log step 37).

The clay's outline_trim() carves by these: it is the studio habit of keeping the block-in inside the
reference drawing. Each panel's subject is cut out against the plain backdrop, holes filled, then
turned into metres with the trace's own scale, so the carve and the trace share one ruler.
"""
import numpy as np
from PIL import Image
from scipy import ndimage as nd


def mask(sheet, backdrop=(206, 205, 205), thresh=40):
    a = np.array(Image.open(sheet).convert("RGB")).astype(int)
    m = np.abs(a - np.array(backdrop)).sum(2) > thresh
    m = nd.binary_opening(m, iterations=1)
    return nd.binary_fill_holes(m)


def sdf(m, x0, x1, metres_per_px, smooth=2.5):
    """Signed distance (metres, negative inside) of one panel x0..x1 of the mask.

    The drawn edge is ragged (scale fringes, spikes); carved as it is, it leaves terraces on round
    clay. So the edge is closed and the distance blurred by `smooth` px first: the carve follows the
    drawing's shape, not its pen texture."""
    p = nd.binary_closing(m[:, x0:x1], iterations=2)
    inside = nd.distance_transform_edt(p)
    outside = nd.distance_transform_edt(~p)
    d = (outside - inside).astype(np.float32)
    if smooth:
        d = nd.gaussian_filter(d, smooth)
    return d * metres_per_px
