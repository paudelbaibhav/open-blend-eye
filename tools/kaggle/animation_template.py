"""Video model job (Wan 2.2 VACE in ComfyUI), run on a Kaggle GPU machine.

tools/kaggle/drive.py fills in JOB and puts this file into his private notebook
"animation" as one cell. It never holds a key. Steps on Kaggle:

1. show the GPUs, disk and memory,
2. install ComfyUI and the ComfyUI-GGUF loader (official GitHub repos),
3. download the free models from Hugging Face (names found at run time):
   Wan 2.2 VACE-Fun A14B, compressed GGUF (high-noise and low-noise experts),
   the Wan 2.2 Lightning 4-step LoRAs, the umt5 text encoder and the Wan VAE,
4. make a small control clip (a grey figure walking, like a depth pass),
5. run ComfyUI headless: control clip + prompt -> video, 4 steps,
6. leave the clip, a side-by-side with the control, timings and node
   descriptions in /kaggle/working/out for the workflow to bring back.

It never raises: success or failure goes into out/result.json.
"""

import json
import os
import shutil
import subprocess
import threading
import time
import urllib.error
import urllib.request

JOB = json.loads(__JOB__)
OUT = "/kaggle/working/out"
os.makedirs(OUT, exist_ok=True)
LOG = open(os.path.join(OUT, "run.log"), "a", buffering=1)
RESULT = {"ok": False, "stage": "start", "job_id": JOB.get("id"), "sha": __SHA__, "timings": {}}
T0 = time.time()
TEST = JOB.get("test", {})


def log(msg):
    line = f"[{time.time() - T0:7.1f}s] {msg}"
    print(line, flush=True)
    LOG.write(line + "\n")


def run(cmd, cwd=None, env=None, check=True, quiet=False):
    log("$ " + (cmd if isinstance(cmd, str) else " ".join(cmd)))
    proc = subprocess.Popen(cmd, cwd=cwd, env=env, shell=isinstance(cmd, str),
                            executable="/bin/bash" if isinstance(cmd, str) else None,
                            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, errors="replace")
    tail = []
    for line in proc.stdout:
        tail = (tail + [line])[-40:]
        LOG.write(line)
        if not quiet:
            print(line, end="", flush=True)
    rc = proc.wait()
    if check and rc != 0:
        raise RuntimeError(f"exit code {rc}: {''.join(tail[-5:]).strip()[-400:]}")
    return rc


def timed(name):
    class T:
        def __enter__(self):
            RESULT["stage"] = name
            self.t = time.time()
            log(f"== {name}")

        def __exit__(self, *a):
            RESULT["timings"][name] = round(time.time() - self.t, 1)
            log(f"== {name}: {RESULT['timings'][name]} s")
    return T()


def roomiest(paths):
    best, free = None, -1
    for p in paths:
        try:
            os.makedirs(p, exist_ok=True)
            f = shutil.disk_usage(p).free
        except OSError:
            continue
        if f > free:
            best, free = p, f
    return best, free


# ---------------------------------------------------------------- models

def pick(files, must, prefer=()):
    """Files whose lower-case path holds every word in `must`; the first `prefer` word that matches wins."""
    hits = [f for f in files if all(w in f.lower() for w in must)]
    for p in prefer:
        ph = [f for f in hits if p.lower() in f.lower()]
        if ph:
            return sorted(ph)[-1]
    return sorted(hits)[-1] if hits else None


def resolve_models():
    from huggingface_hub import HfApi
    api = HfApi()
    listing = {}

    def files(repo):
        if repo not in listing:
            try:
                listing[repo] = api.list_repo_files(repo)
            except Exception as e:
                log(f"cannot list {repo}: {type(e).__name__}: {e}")
                listing[repo] = []
        return listing[repo]

    quant = JOB.get("quant", "Q4_K_M")
    quants = [quant, "Q4_K_M", "Q4_K_S", "Q4_0", "Q3_K_M"]
    found = {}
    for repo in JOB.get("vace_repos", ["QuantStack/Wan2.2-VACE-Fun-A14B-GGUF"]):
        g = [f for f in files(repo) if f.endswith(".gguf")]
        hi, lo = pick(g, ["high"], quants), pick(g, ["low"], quants)
        if hi and lo:
            found["unet_high"], found["unet_low"] = (repo, hi), (repo, lo)
            break
    rp = "Comfy-Org/Wan_2.2_ComfyUI_Repackaged"
    lo_files = [f for f in files(rp) if f.endswith(".safetensors") and "/loras/" in f]
    hi = pick(lo_files, ["lightx2v", "4step", "t2v", "high"], ["v1.1"])
    lo = pick(lo_files, ["lightx2v", "4step", "t2v", "low"], ["v1.1"])
    if hi and lo:
        found["lora_high"], found["lora_low"] = (rp, hi), (rp, lo)
    else:
        lr = "lightx2v/Wan2.2-Lightning"
        lf = [f for f in files(lr) if f.endswith(".safetensors") and "t2v-a14b-4steps" in f.lower()]
        hi, lo = pick(lf, ["high_noise"], ["v1.1"]), pick(lf, ["low_noise"], ["v1.1"])
        if hi and lo:
            found["lora_high"], found["lora_low"] = (lr, hi), (lr, lo)
    for key, repos, name in [
        ("text_encoder", ["Comfy-Org/Wan_2.1_ComfyUI_repackaged", rp], "umt5_xxl_fp8_e4m3fn_scaled.safetensors"),
        ("vae", [rp, "Comfy-Org/Wan_2.1_ComfyUI_repackaged"], "wan_2.1_vae.safetensors"),
    ]:
        for repo in repos:
            hit = [f for f in files(repo) if f.endswith("/" + name) or f == name]
            if hit:
                found[key] = (repo, hit[0])
                break
    missing = [k for k in ("unet_high", "unet_low", "lora_high", "lora_low", "text_encoder", "vae") if k not in found]
    json.dump({r: [f for f in fl if f.endswith((".gguf", ".safetensors"))] for r, fl in listing.items()},
              open(os.path.join(OUT, "hf_listing.json"), "w"), indent=1)
    if missing:
        raise RuntimeError(f"could not find these models on Hugging Face: {missing} (see hf_listing.json)")
    return found


def download(found, models_dir, comfy):
    from huggingface_hub import hf_hub_download
    folders = {"unet_high": "unet", "unet_low": "unet", "lora_high": "loras", "lora_low": "loras",
               "text_encoder": "text_encoders", "vae": "vae"}
    names = {}
    for key, (repo, path) in found.items():
        t = time.time()
        local = hf_hub_download(repo, path, local_dir=os.path.join(models_dir, repo.replace("/", "__")))
        size = os.path.getsize(local) / 2**30
        name = key + "__" + os.path.basename(path)  # unique name inside ComfyUI's folder
        dest = os.path.join(comfy, "models", folders[key], name)
        os.makedirs(os.path.dirname(dest), exist_ok=True)
        if os.path.lexists(dest):
            os.remove(dest)
        os.symlink(local, dest)
        names[key] = name
        log(f"{key}: {repo}/{path} ({size:.2f} GB in {time.time() - t:.0f} s)")
        RESULT.setdefault("models", {})[key] = {"repo": repo, "file": path, "gb": round(size, 2)}
    return names


# ---------------------------------------------------------------- control clip

def make_control(path_mp4, tmp, w, h, frames, fps):
    """A grey figure walking left to right in front of a dark floor: a stand-in for a Blender depth pass."""
    from PIL import Image, ImageDraw
    import math
    os.makedirs(tmp, exist_ok=True)
    for i in range(frames):
        t = i / max(1, frames - 1)
        img = Image.new("L", (w, h), 0)
        d = ImageDraw.Draw(img)
        horizon = int(h * 0.55)
        for y in range(horizon, h):  # floor gets nearer (brighter) toward the bottom
            d.line([(0, y), (w, y)], fill=int(25 + 70 * (y - horizon) / (h - horizon)))
        s = h / 448
        cx, foot = int(w * (0.25 + 0.5 * t)), int(h * 0.88)
        sw = math.sin(t * math.pi * 4)
        g = 215
        hip, sh = foot - int(150 * s), foot - int(260 * s)
        d.ellipse([cx - 22 * s, sh - 62 * s, cx + 22 * s, sh - 14 * s], fill=g)          # head
        d.rectangle([cx - 30 * s, sh - 10 * s, cx + 30 * s, hip], fill=g)                 # torso
        for side in (-1, 1):
            d.line([(cx + side * 12 * s, hip), (cx + side * 12 * s + sw * side * 40 * s, foot)], fill=g, width=int(20 * s))
            d.line([(cx + side * 30 * s, sh), (cx + side * 40 * s - sw * side * 45 * s, hip + 10 * s)], fill=g, width=int(16 * s))
        img.convert("RGB").save(os.path.join(tmp, f"{i:04d}.png"))
    run(["ffmpeg", "-y", "-loglevel", "error", "-framerate", str(fps), "-i", os.path.join(tmp, "%04d.png"),
         "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "12", path_mp4])
    return tmp


# ---------------------------------------------------------------- ComfyUI API

def http(url, data=None, timeout=60):
    req = urllib.request.Request(url, data=json.dumps(data).encode() if data is not None else None,
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read() or b"null")


def build_prompt(info, names, has_video_loader):
    w, h, n = TEST.get("width", 256), TEST.get("height", 448), TEST.get("frames", 33)
    seed = TEST.get("seed", 20261219)
    shift = TEST.get("shift", 5.0)
    p = {
        "1": ("UnetLoaderGGUF", {"unet_name": names["unet_high"]}),
        "2": ("UnetLoaderGGUF", {"unet_name": names["unet_low"]}),
        "3": ("LoraLoaderModelOnly", {"model": ["1", 0], "lora_name": names["lora_high"], "strength_model": 1.0}),
        "4": ("LoraLoaderModelOnly", {"model": ["2", 0], "lora_name": names["lora_low"], "strength_model": 1.0}),
        "5": ("ModelSamplingSD3", {"model": ["3", 0], "shift": shift}),
        "6": ("ModelSamplingSD3", {"model": ["4", 0], "shift": shift}),
        "7": ("CLIPLoader", {"clip_name": names["text_encoder"], "type": "wan", "device": "default"}),
        "8": ("CLIPTextEncode", {"clip": ["7", 0], "text": TEST.get("prompt", "")}),
        "9": ("CLIPTextEncode", {"clip": ["7", 0], "text": TEST.get("negative", "")}),
        "10": ("VAELoader", {"vae_name": names["vae"]}),
        "13": ("WanVaceToVideo", {"positive": ["8", 0], "negative": ["9", 0], "vae": ["10", 0], "width": w,
                                  "height": h, "length": n, "batch_size": 1, "strength": 1.0,
                                  "control_video": ["12", 0]}),
        "14": ("KSamplerAdvanced", {"model": ["5", 0], "add_noise": "enable", "noise_seed": seed, "steps": 4,
                                    "cfg": 1.0, "sampler_name": "euler", "scheduler": "simple",
                                    "positive": ["13", 0], "negative": ["13", 1], "latent_image": ["13", 2],
                                    "start_at_step": 0, "end_at_step": 2, "return_with_leftover_noise": "enable"}),
        "15": ("KSamplerAdvanced", {"model": ["6", 0], "add_noise": "disable", "noise_seed": seed, "steps": 4,
                                    "cfg": 1.0, "sampler_name": "euler", "scheduler": "simple",
                                    "positive": ["13", 0], "negative": ["13", 1], "latent_image": ["14", 0],
                                    "start_at_step": 2, "end_at_step": 10000, "return_with_leftover_noise": "disable"}),
        "16": ("TrimVideoLatent", {"samples": ["15", 0], "trim_amount": ["13", 3]}),
        "17": ("VAEDecode", {"samples": ["16", 0], "vae": ["10", 0]}),
        "18": ("SaveImage", {"images": ["17", 0], "filename_prefix": "wan_test"}),
    }
    if has_video_loader:
        p["11"] = ("LoadVideo", {"file": "control.mp4"})
        p["12"] = ("GetVideoComponents", {"video": ["11", 0]})
    else:  # LoadImage returns every frame of an animated image as one batch
        p["12"] = ("LoadImage", {"image": "control.webp"})
    if "TrimVideoLatent" not in info:
        p["17"][1]["samples"] = ["15", 0]
        del p["16"]
    clip_opts = {**info.get("CLIPLoader", {}).get("input", {}).get("required", {}),
                 **info.get("CLIPLoader", {}).get("input", {}).get("optional", {})}
    if "device" not in clip_opts:
        del p["7"][1]["device"]
    problems = []
    for nid, (cls, inputs) in p.items():
        if cls not in info:
            problems.append(f"node {cls} is missing")
            continue
        req = info[cls]["input"].get("required", {})
        opt = info[cls]["input"].get("optional", {})
        for k in req:
            if k not in inputs:
                problems.append(f"{cls} needs input {k!r} that this script does not set")
        for k, v in inputs.items():
            spec = req.get(k) or opt.get(k)
            if spec is None:
                problems.append(f"{cls} has no input {k!r}")
                continue
            choices = spec[0] if isinstance(spec[0], list) else (
                (spec[1] or {}).get("options") if spec[0] == "COMBO" and len(spec) > 1 else None)
            if isinstance(v, str) and choices is not None and v not in choices:
                problems.append(f"{cls}.{k}={v!r} is not one of {list(choices)[:8]}")
    if problems:
        raise RuntimeError("ComfyUI workflow does not match this ComfyUI: " + "; ".join(problems))
    return {nid: {"class_type": cls, "inputs": inputs} for nid, (cls, inputs) in p.items()}


def main():
    RESULT["stage"] = "machine"
    run("nvidia-smi --query-gpu=name,memory.total,driver_version --format=csv,noheader", check=False)
    gpus = subprocess.run("nvidia-smi --query-gpu=name --format=csv,noheader", shell=True,
                          capture_output=True, text=True).stdout.split("\n")
    RESULT["gpu"] = {"kind": "CUDA", "devices": [g.strip() for g in gpus if g.strip()]}
    run("free -g; df -h /kaggle/working /kaggle/tmp /tmp 2>/dev/null; python --version", check=False)
    work, free = roomiest(["/kaggle/tmp", "/tmp", "/root"])
    log(f"working folder {work}, {free / 2**30:.0f} GB free")
    RESULT["free_disk_gb"] = round(free / 2**30)
    comfy = os.path.join(work, "ComfyUI")

    with timed("install"):
        run(["git", "clone", "-q", "--depth", "1", "https://github.com/comfyanonymous/ComfyUI", comfy])
        run(["git", "clone", "-q", "--depth", "1", "https://github.com/city96/ComfyUI-GGUF",
             os.path.join(comfy, "custom_nodes", "ComfyUI-GGUF")])
        RESULT["comfyui_commit"] = subprocess.run(["git", "-C", comfy, "rev-parse", "HEAD"], capture_output=True,
                                                  text=True).stdout.strip()
        import re
        req = [l for l in open(os.path.join(comfy, "requirements.txt"))  # keep Kaggle's CUDA torch (torchsde stays)
               if re.split(r"[<>=!~\[;\s]", l.strip().lower(), 1)[0] not in ("torch", "torchvision", "torchaudio")]
        open(os.path.join(work, "comfy_req.txt"), "w").writelines(req)
        run(["pip", "install", "-q", "-r", os.path.join(work, "comfy_req.txt"), "gguf>=0.13", "hf_transfer"], quiet=True)
        run("python -c \"import torch;print('torch', torch.__version__, 'cuda', torch.version.cuda, torch.cuda.device_count(), 'GPUs')\"", check=False)

    with timed("download models"):
        os.environ["HF_HUB_ENABLE_HF_TRANSFER"] = "1"
        found = resolve_models()
        names = download(found, os.path.join(work, "models"), comfy)
        run(f"df -h {work}; free -g", check=False)

    with timed("control clip"):
        w, h, n, fps = TEST.get("width", 256), TEST.get("height", 448), TEST.get("frames", 33), TEST.get("fps", 16)
        inp = os.path.join(comfy, "input")
        os.makedirs(inp, exist_ok=True)
        frames_dir = make_control(os.path.join(inp, "control.mp4"), os.path.join(work, "control_frames"), w, h, n, fps)
        shutil.copy(os.path.join(inp, "control.mp4"), os.path.join(OUT, "control.mp4"))
        from PIL import Image
        ims = [Image.open(os.path.join(frames_dir, f)) for f in sorted(os.listdir(frames_dir))]
        ims[0].save(os.path.join(inp, "control.webp"), save_all=True, append_images=ims[1:], lossless=True,
                    duration=int(1000 / fps))

    with timed("start ComfyUI"):
        out_dir = os.path.join(work, "comfy_out")
        clog = open(os.path.join(OUT, "comfyui.log"), "w", buffering=1)
        server = subprocess.Popen(["python", "main.py", "--listen", "127.0.0.1", "--port", "8188", "--cache-none",
                                   "--output-directory", out_dir], cwd=comfy, stdout=clog, stderr=subprocess.STDOUT)
        info = None
        for _ in range(180):
            if server.poll() is not None:
                raise RuntimeError("ComfyUI stopped while starting (see comfyui.log)")
            try:
                info = http("http://127.0.0.1:8188/object_info", timeout=30)
                break
            except Exception:
                time.sleep(5)
        if not info:
            raise RuntimeError("ComfyUI did not answer within 15 min")
        used = ["UnetLoaderGGUF", "LoraLoaderModelOnly", "ModelSamplingSD3", "CLIPLoader", "CLIPTextEncode",
                "VAELoader", "LoadVideo", "GetVideoComponents", "LoadImage", "WanVaceToVideo", "KSamplerAdvanced",
                "TrimVideoLatent", "VAEDecode", "SaveImage"]
        json.dump({k: info.get(k) for k in used}, open(os.path.join(OUT, "node_inputs.json"), "w"), indent=1)

    with timed("generate"):
        has_loader = "LoadVideo" in info and "GetVideoComponents" in info
        RESULT["control_loader"] = "LoadVideo" if has_loader else "LoadImage (animated webp)"
        prompt = build_prompt(info, names, has_loader)
        json.dump(prompt, open(os.path.join(OUT, "workflow_api.json"), "w"), indent=1)
        try:
            pid = http("http://127.0.0.1:8188/prompt", {"prompt": prompt, "client_id": "kaggle"})["prompt_id"]
        except urllib.error.HTTPError as e:
            raise RuntimeError(f"ComfyUI refused the workflow: {e.read().decode(errors='replace')[:1500]}")
        deadline = time.time() + 60 * float(JOB.get("generate_minutes", 45))
        hist = None
        while time.time() < deadline:
            if server.poll() is not None:
                raise RuntimeError("ComfyUI stopped during generation (likely out of memory; see comfyui.log)")
            h_ = http(f"http://127.0.0.1:8188/history/{pid}")
            if h_ and pid in h_:
                hist = h_[pid]
                break
            time.sleep(10)
        if hist is None:
            raise RuntimeError("generation did not finish in time")
        status = hist.get("status", {})
        if status.get("status_str") != "success":
            msgs = [m for m in status.get("messages", []) if m[0] == "execution_error"]
            err = msgs[0][1] if msgs else status
            raise RuntimeError(f"ComfyUI error: {json.dumps(err)[:1500]}")
        imgs = sorted(os.listdir(out_dir))
        log(f"{len(imgs)} frames made")

    with timed("encode"):
        fps = TEST.get("fps", 16)
        run(["ffmpeg", "-y", "-loglevel", "error", "-framerate", str(fps), "-pattern_type", "glob", "-i",
             os.path.join(out_dir, "wan_test_*.png"), "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "16",
             os.path.join(OUT, "test_clip.mp4")])
        run(["ffmpeg", "-y", "-loglevel", "error", "-i", os.path.join(OUT, "control.mp4"), "-i",
             os.path.join(OUT, "test_clip.mp4"), "-filter_complex", "[0:v][1:v]hstack=inputs=2", "-c:v", "libx264",
             "-pix_fmt", "yuv420p", "-crf", "16", os.path.join(OUT, "test_side_by_side.mp4")])
        shutil.copy(os.path.join(out_dir, imgs[len(imgs) // 2]), os.path.join(OUT, "test_middle_frame.png"))
    m = [l for l in open(os.path.join(OUT, "comfyui.log"), errors="replace") if "Prompt executed in" in l]
    RESULT["comfyui_says"] = m[-1].strip() if m else None
    RESULT["command_seconds"] = RESULT["timings"].get("generate")
    server.terminate()
    RESULT["stage"] = "done"
    RESULT["ok"] = True


try:
    main()
except Exception as e:
    RESULT["error"] = f"{type(e).__name__}: {e}"
    log("FAILED at " + RESULT["stage"] + ": " + RESULT["error"])
finally:
    RESULT["seconds"] = round(time.time() - T0, 1)
    RESULT["files"] = sorted(os.path.relpath(os.path.join(r, n), OUT) for r, _, ns in os.walk(OUT) for n in ns)[:500]
    json.dump(RESULT, open(os.path.join(OUT, "result.json"), "w"), indent=2)
    log("result: " + ("ok" if RESULT["ok"] else "failed"))
    LOG.close()
