"""Sound effects for the Vishnu reel from the finished clips, with Tencent HunyuanVideo-Foley XL.

Licence: Tencent Hunyuan Community License (commercial use allowed outside the EU, UK and
South Korea, under 100 million monthly users; AI-made content shown in public must be marked
as machine-made). Weights on Hugging Face, not gated. MMAudio was not used: its weights are
CC-BY-NC (non-commercial).

Runs inside its own venv on Kaggle (see vishnu_sound_template.py):
    python foley.py --plan sound_plan.json --clips CLIP_DIR --out OUT_DIR --repo FOLEY_REPO
                    --weights WEIGHTS_DIR [--only 01 02] [--gpu 0]

For each clip in the plan whose video is in CLIP_DIR (clipNN.mp4), one or more takes of
48 kHz audio the length of the clip, from the video plus a text prompt. "Stingers" (conch,
blade ring, splashes...) that the picture can't drive are made from a plain black video of
the right length plus a prompt. The model is loaded once.

The model ships in bfloat16, which the T4 can't run fast. dtype "fp16" (default) patches a
copy of the repo to float16; any take that comes out NaN or silent is redone in bfloat16.
Output: OUT_DIR/clipNN_t{take}.wav, OUT_DIR/stinger_{id}_t{take}.wav and foley.json.
"""
import argparse
import importlib
import json
import os
import shutil
import subprocess
import sys
import time


def patched_copy(repo, dtype):
    if dtype == "bf16":
        return repo
    dst = repo.rstrip("/") + "_fp16"
    if not os.path.isdir(dst):
        shutil.copytree(repo, dst)
        for root, _, files in os.walk(dst):
            for f in files:
                if f.endswith((".py", ".yaml")):
                    p = os.path.join(root, f)
                    s = open(p).read()
                    s2 = s.replace("torch.bfloat16", "torch.float16").replace("model_precision: bf16", "model_precision: fp16")
                    if s2 != s:
                        open(p, "w").write(s2)
    return dst


def load(repo, weights, size, offload):
    for m in [k for k in sys.modules if k == "infer" or k.startswith("hunyuanvideo_foley")]:
        del sys.modules[m]
    sys.path.insert(0, repo)
    try:
        inf = importlib.import_module("infer")
        mu = importlib.import_module("hunyuanvideo_foley.utils.model_utils")
    finally:
        sys.path.pop(0)
    import torch
    cfg_path = os.path.join(repo, "configs", f"hunyuanvideo-foley-{size}.yaml")
    model_dict, cfg = mu.load_model(weights, cfg_path, torch.device("cuda:0"), enable_offload=offload, model_size=size)
    return inf, model_dict, cfg


def black_video(path, seconds):
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi", "-i", f"color=c=black:s=480x832:r=16:d={seconds}",
                    "-pix_fmt", "yuv420p", path], check=True)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--plan", required=True)
    ap.add_argument("--clips", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--repo", required=True)
    ap.add_argument("--weights", required=True)
    ap.add_argument("--only", nargs="*", default=None)
    ap.add_argument("--stingers", action="store_true", help="also make the stingers")
    a = ap.parse_args()
    plan = json.load(open(a.plan))["foley"]
    os.makedirs(a.out, exist_ok=True)
    import numpy as np
    import torch
    import torchaudio

    jobs = []  # (name, video, prompt, seed)
    for cid, c in sorted(plan["clips"].items()):
        if a.only and cid not in a.only:
            continue
        v = os.path.join(a.clips, f"clip{cid}.mp4")
        if not os.path.exists(v):
            print(f"clip {cid}: no video yet, skipped", flush=True)
            continue
        for t in range(int(c.get("takes", plan.get("takes", 2)))):
            jobs.append((f"clip{cid}_t{t + 1}", v, c["prompt"], 11 + 7 * t))
    if a.stingers:
        bdir = os.path.join(a.out, "_black")
        os.makedirs(bdir, exist_ok=True)
        for s in plan.get("stingers", []):
            v = os.path.join(bdir, f"{s['id']}.mp4")
            black_video(v, s["seconds"])
            for t in range(int(s.get("takes", plan.get("takes", 2)))):
                jobs.append((f"stinger_{s['id']}_t{t + 1}", v, s["prompt"], 23 + 7 * t))
    print(f"{len(jobs)} foley jobs", flush=True)
    if not jobs:
        json.dump({"files": {}}, open(os.path.join(a.out, "foley.json"), "w"))
        return

    t0 = time.time()
    dtype = plan.get("dtype", "fp16")
    size, offload = plan.get("size", "xl"), bool(plan.get("offload", True))
    inf, md, cfg = load(patched_copy(a.repo, dtype), a.weights, size, offload)
    print(f"Foley {size} ({dtype}) loaded in {time.time() - t0:.0f} s", flush=True)
    report = {"dtype": dtype, "size": size, "files": {}}
    neg = plan.get("negative", "noisy, harsh, music, speech, voice, singing")
    retry = []
    for name, video, prompt, seed in jobs:
        t = time.time()
        try:
            inf.set_manual_seed(seed)
            audio, sr = inf.infer(video, prompt, md, cfg, guidance_scale=float(plan.get("guidance", 4.5)),
                                  num_inference_steps=int(plan.get("steps", 50)), neg_prompt=neg)
            audio = audio.float().cpu()
            ok = bool(torch.isfinite(audio).all()) and float(audio.abs().max()) > 1e-3
        except Exception as e:
            print(f"{name}: {type(e).__name__}: {e}", flush=True)
            ok = False
        if ok:
            torchaudio.save(os.path.join(a.out, name + ".wav"), audio, sr)
            report["files"][name] = {"seconds": round(audio.shape[-1] / sr, 2), "gen_seconds": round(time.time() - t, 1), "dtype": dtype}
            print(f"{name}: {audio.shape[-1] / sr:.1f} s in {time.time() - t:.0f} s", flush=True)
        else:
            retry.append((name, video, prompt, seed))
    if retry and dtype != "bf16":
        print(f"{len(retry)} takes NaN/silent/failed in {dtype}: redoing them in bf16", flush=True)
        del md
        torch.cuda.empty_cache()
        inf, md, cfg = load(a.repo, a.weights, size, offload)
        for name, video, prompt, seed in retry:
            t = time.time()
            try:
                inf.set_manual_seed(seed)
                audio, sr = inf.infer(video, prompt, md, cfg, guidance_scale=float(plan.get("guidance", 4.5)),
                                      num_inference_steps=int(plan.get("steps", 50)), neg_prompt=neg)
                audio = audio.float().cpu()
                torchaudio.save(os.path.join(a.out, name + ".wav"), audio, sr)
                report["files"][name] = {"seconds": round(audio.shape[-1] / sr, 2), "gen_seconds": round(time.time() - t, 1), "dtype": "bf16"}
            except Exception as e:
                report["files"][name] = {"error": f"{type(e).__name__}: {e}"[:300]}
    report["total_seconds"] = round(time.time() - t0, 1)
    json.dump(report, open(os.path.join(a.out, "foley.json"), "w"), indent=2)


if __name__ == "__main__":
    main()
