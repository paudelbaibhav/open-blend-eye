"""The look-alike eye's two neural scores, run wherever torch is (any CPU is enough).

    python -m openblendeye.look_alike_net [--only=dreamsim|dists] PAIRS_FOLDER [PAIRS_FOLDER ...]

For each folder made by `look_alike prepare`, it measures every image in the manifest (ours, the
gray worse render, the blurred sheet, the blank zero and the sheet itself) against the sheet with:

- DreamSim (pip install dreamsim; MIT licence): trained on people's judgments of which of two images
  looks more like a third, so it weighs layout, pose, shape, colour and surface the way a person
  does. Distance 0 = the same image.
- DISTS (pip install piq): structure and texture likeness that allows textures to be shifted or
  resampled, so it asks "is there the same kind of detail", not "is every pixel in place".

and writes net.json beside manifest.json: {panel: {image name: {"dreamsim": d, "dists": d}}}.
With --only one model runs; its scores are merged into net.json, so two computers can share the work.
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


def _dino_from_checkpoint(load_dir):
    """DINO ViT-B/16 built from DreamSim's own download (dino_vitb16_pretrain.pth, the teacher
    backbone, as DINO's released weights are) with DreamSim's own copy of DINO's ViT code. Used when
    torch.hub can't reach facebookresearch/dino on GitHub (a locked-down network); the weights
    are the ones DreamSim ships, so nothing else is downloaded."""
    import torch
    from dreamsim.feature_extraction.vision_transformer import vit_base

    sd = torch.load(os.path.join(load_dir, "dino_vitb16_pretrain.pth"), map_location="cpu", weights_only=True)
    model = vit_base(patch_size=16, num_classes=0)
    bb = {k[len("backbone."):]: v for k, v in sd["teacher"].items() if k.startswith("backbone.")}
    missing, extra = model.load_state_dict(bb, strict=False)
    assert not missing, missing
    return model


def load_dreamsim(device="cpu"):
    """DreamSim's ensemble (DINO + CLIP + OpenCLIP, tuned on people's judgments), with a fallback
    for networks where torch.hub can't fetch DINO's code (see _dino_from_checkpoint)."""
    import torch
    from dreamsim import dreamsim

    cache = os.path.join(CACHE, "dreamsim")
    try:
        return dreamsim(pretrained=True, device=device, cache_dir=cache), "torch.hub"
    except Exception as err:  # noqa: BLE001 - urllib errors from torch.hub
        print(f"torch.hub could not load DINO ({type(err).__name__}); building it from DreamSim's checkpoint")
    real = torch.hub.load

    def hub_load(repo, name, *a, **k):
        if repo.startswith("facebookresearch/dino") and name == "dino_vitb16":
            return _dino_from_checkpoint(cache)
        return real(repo, name, *a, **k)

    torch.hub.load = hub_load
    try:
        return dreamsim(pretrained=True, device=device, cache_dir=cache), "checkpoint"
    finally:
        torch.hub.load = real


def load_models(device="cpu", want=("dreamsim", "dists")):
    """The models that can be loaded here; a missing one is left out and noted."""
    import torch

    torch.set_grad_enabled(False)
    os.makedirs(CACHE, exist_ok=True)  # DreamSim makes only the last folder of its cache path
    models = {"device": device, "notes": []}
    if "dreamsim" in want:
        try:
            models["dreamsim"], how = load_dreamsim(device)
            models["notes"].append(f"dreamsim: ensemble, DINO via {how}")
        except Exception as err:  # noqa: BLE001
            models["notes"].append(f"dreamsim: not loaded ({type(err).__name__}: {err})")
    if "dists" in want:
        try:
            import piq
            models["dists"] = piq.DISTS(reduction="none").to(device)
            models["notes"].append("dists: piq")
        except Exception as err:  # noqa: BLE001
            models["notes"].append(f"dists: not loaded ({type(err).__name__}: {err})")
    return models


def _t(path, size=None):
    import torch
    im = Image.open(path).convert("RGB")
    if size:
        im = im.resize((size, size), Image.BICUBIC)
    a = np.asarray(im, np.float32) / 255.0
    return torch.from_numpy(a).permute(2, 0, 1)[None]


def distances(models, a_path, b_path):
    out = {}
    dev = models["device"]
    if "dreamsim" in models:
        ds_model, ds_pre = models["dreamsim"]
        ia = ds_pre(Image.open(a_path).convert("RGB")).to(dev)
        ib = ds_pre(Image.open(b_path).convert("RGB")).to(dev)
        out["dreamsim"] = round(float(ds_model(ia, ib).reshape(-1)[0]), 5)
    if "dists" in models:
        ta, tb = _t(a_path, 256).to(dev), _t(b_path, 256).to(dev)
        out["dists"] = round(float(models["dists"](ta, tb).reshape(-1)[0]), 5)
    return out


def run(folder, models):
    """Measure every image of every panel against its sheet; merge into an existing net.json, so
    two computers can each add one model's scores."""
    with open(os.path.join(folder, "manifest.json")) as fh:
        man = json.load(fh)
    path = os.path.join(folder, "net.json")
    out = {}
    if os.path.exists(path):
        with open(path) as fh:
            out = json.load(fh)
    for e in man["panels"]:
        sheet = os.path.join(folder, e["files"]["sheet"])
        row = out.setdefault(e["name"], {})
        for name, f in e["files"].items():
            row.setdefault(name, {}).update(distances(models, sheet, os.path.join(folder, f)))
    out.setdefault("_about", {})[os.uname().nodename] = models["notes"]
    with open(path, "w") as fh:
        json.dump(out, fh, indent=1)
    return out


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    want = ("dreamsim", "dists")
    if argv and argv[0].startswith("--only="):
        want = tuple(argv[0].split("=", 1)[1].split(","))
        argv = argv[1:]
    t0 = time.time()
    models = load_models(want=want)
    print(f"models ready in {time.time() - t0:.0f} s: " + "; ".join(models["notes"]))
    for folder in argv:
        t1 = time.time()
        res = run(folder, models)
        print(f"{folder}: {len(res) - 1} panels in {time.time() - t1:.0f} s")


if __name__ == "__main__":
    main()
