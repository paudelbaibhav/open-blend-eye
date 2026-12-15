"""The look-alike eye's two neural scores, run wherever torch is (any CPU is enough).

    python -m openblendeye.look_alike_net PAIRS_FOLDER [PAIRS_FOLDER ...]

For each folder made by `look_alike prepare`, it measures every image in the manifest (ours, the
gray worse render, the blurred sheet, the blank zero and the sheet itself) against the sheet with:

- DreamSim (pip install dreamsim; MIT licence): trained on people's judgments of which of two images
  looks more like a third, so it weighs layout, pose, shape, colour and surface the way a person
  does. Distance 0 = the same image.
- DISTS (pip install piq): structure and texture likeness that allows textures to be shifted or
  resampled, so it asks "is there the same kind of detail", not "is every pixel in place".

and writes net.json beside manifest.json: {panel: {image name: {"dreamsim": d, "dists": d}}}.
This file imports nothing from Blender, so it can run on another computer that only has the pairs.
The first run downloads the model weights (about 1 GB for DreamSim's ensemble) into
~/.cache/openblendeye.
"""

import json
import os
import sys
import time

import numpy as np
from PIL import Image

CACHE = os.path.expanduser(os.environ.get("OBE_NET_CACHE", "~/.cache/openblendeye"))


def load_models(device="cpu"):
    import torch
    from dreamsim import dreamsim
    import piq

    torch.set_grad_enabled(False)
    os.makedirs(CACHE, exist_ok=True)  # DreamSim makes only the last folder of its cache path
    ds_model, ds_pre = dreamsim(pretrained=True, device=device, cache_dir=os.path.join(CACHE, "dreamsim"))
    dists = piq.DISTS(reduction="none").to(device)
    return {"dreamsim": (ds_model, ds_pre), "dists": dists, "device": device}


def _t(path, size=None):
    import torch
    im = Image.open(path).convert("RGB")
    if size:
        im = im.resize((size, size), Image.BICUBIC)
    a = np.asarray(im, np.float32) / 255.0
    return torch.from_numpy(a).permute(2, 0, 1)[None]


def distances(models, a_path, b_path):
    ds_model, ds_pre = models["dreamsim"]
    dev = models["device"]
    ia, ib = ds_pre(Image.open(a_path).convert("RGB")).to(dev), ds_pre(Image.open(b_path).convert("RGB")).to(dev)
    d_ds = float(ds_model(ia, ib).reshape(-1)[0])
    ta, tb = _t(a_path, 256).to(dev), _t(b_path, 256).to(dev)
    d_dists = float(models["dists"](ta, tb).reshape(-1)[0])
    return {"dreamsim": round(d_ds, 5), "dists": round(d_dists, 5)}


def run(folder, models):
    with open(os.path.join(folder, "manifest.json")) as fh:
        man = json.load(fh)
    out = {}
    for e in man["panels"]:
        sheet = os.path.join(folder, e["files"]["sheet"])
        out[e["name"]] = {name: distances(models, sheet, os.path.join(folder, f)) for name, f in e["files"].items()}
    with open(os.path.join(folder, "net.json"), "w") as fh:
        json.dump(out, fh, indent=1)
    return out


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    t0 = time.time()
    models = load_models()
    print(f"models ready in {time.time() - t0:.0f} s")
    for folder in argv:
        t1 = time.time()
        res = run(folder, models)
        print(f"{folder}: {len(res)} panels in {time.time() - t1:.0f} s")


if __name__ == "__main__":
    main()
