"""Reel job: many clips with Wan 2.2 VACE in ComfyUI on both Kaggle T4s (one ComfyUI per GPU).

Inputs are private: kaggle/private/inputs.bin in the public repo is sealed (tools/kaggle/seal.py);
drive.py writes the key that opens it into this private notebook only. Outputs are sealed to
JOB["output_public_key"] and left as out/outputs.bin; nothing readable leaves the notebook except
timings and logs. The rest of this docstring describes the single test clip template it grew from.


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
INPUT_KEY = __INPUT_KEY__
REPO = __REPO__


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




def http(url, data=None, timeout=60):
    req = urllib.request.Request(url, data=json.dumps(data).encode() if data is not None else None,
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read() or b"null")




# ---------------------------------------------------------------- sealing (same format as tools/kaggle/seal.py)

def _seal_key(shared, eph_pub, rec_pub):
    from cryptography.hazmat.primitives import hashes
    from cryptography.hazmat.primitives.kdf.hkdf import HKDF
    return HKDF(hashes.SHA256(), 32, None, b"obe-seal-v1" + eph_pub + rec_pub).derive(shared)


def seal(data, rec_hex):
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric.x25519 import X25519PrivateKey, X25519PublicKey
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    raw = dict(encoding=serialization.Encoding.Raw, format=serialization.PublicFormat.Raw)
    rec = X25519PublicKey.from_public_bytes(bytes.fromhex(rec_hex))
    eph = X25519PrivateKey.generate()
    eph_pub, nonce = eph.public_key().public_bytes(**raw), os.urandom(12)
    k = _seal_key(eph.exchange(rec), eph_pub, rec.public_bytes(**raw))
    return b"OBE1" + eph_pub + nonce + AESGCM(k).encrypt(nonce, data, None)


def open_sealed(blob, priv_hex):
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric.x25519 import X25519PrivateKey, X25519PublicKey
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    raw = dict(encoding=serialization.Encoding.Raw, format=serialization.PublicFormat.Raw)
    priv = X25519PrivateKey.from_private_bytes(bytes.fromhex(priv_hex))
    eph_pub, nonce, ct = blob[4:36], blob[36:48], blob[48:]
    k = _seal_key(priv.exchange(X25519PublicKey.from_public_bytes(eph_pub)), eph_pub, priv.public_key().public_bytes(**raw))
    return AESGCM(k).decrypt(nonce, ct, None)


# ---------------------------------------------------------------- one clip

def build_prompt(info, names, c, cid, w, h, seed, shift, prefix):
    S = {"steps": 8, "split": [2, 4], "cfg_high": 3.5, "sampler": "euler", **JOB.get("gen", {}).get("sampler", {})}
    p = {
        "1": ("UnetLoaderGGUF", {"unet_name": names["unet_high"]}),
        "2": ("UnetLoaderGGUF", {"unet_name": names["unet_low"]}),
        "3": ("LoraLoaderModelOnly", {"model": ["1", 0], "lora_name": names["lora_high"], "strength_model": 1.0}),
        "4": ("LoraLoaderModelOnly", {"model": ["2", 0], "lora_name": names["lora_low"], "strength_model": 1.0}),
        "5": ("ModelSamplingSD3", {"model": ["3", 0], "shift": shift}),
        "6": ("ModelSamplingSD3", {"model": ["4", 0], "shift": shift}),
        "7": ("CLIPLoader", {"clip_name": names["text_encoder"], "type": "wan", "device": "default"}),
        "8": ("CLIPTextEncode", {"clip": ["7", 0], "text": c["prompt"]}),
        "9": ("CLIPTextEncode", {"clip": ["7", 0], "text": c.get("negative", "")}),
        "10": ("VAELoader", {"vae_name": names["vae"]}),
        "11": ("LoadVideo", {"file": c["control"]}),
        "12": ("GetVideoComponents", {"video": ["11", 0]}),
        "13": ("WanVaceToVideo", {"positive": ["8", 0], "negative": ["9", 0], "vae": ["10", 0], "width": w,
                                  "height": h, "length": c["frames"], "batch_size": 1,
                                  "strength": float(c.get("strength", 1.0)), "control_video": ["12", 0]}),
        "14": ("KSamplerAdvanced", {"model": ["20", 0], "add_noise": "enable", "noise_seed": seed, "steps": S["steps"],
                                    "cfg": S["cfg_high"], "sampler_name": S["sampler"], "scheduler": "simple",
                                    "positive": ["13", 0], "negative": ["13", 1], "latent_image": ["13", 2],
                                    "start_at_step": 0, "end_at_step": S["split"][0], "return_with_leftover_noise": "enable"}),
        "21": ("KSamplerAdvanced", {"model": ["5", 0], "add_noise": "disable", "noise_seed": seed, "steps": S["steps"],
                                    "cfg": 1.0, "sampler_name": S["sampler"], "scheduler": "simple",
                                    "positive": ["13", 0], "negative": ["13", 1], "latent_image": ["14", 0],
                                    "start_at_step": S["split"][0], "end_at_step": S["split"][1], "return_with_leftover_noise": "enable"}),
        "15": ("KSamplerAdvanced", {"model": ["6", 0], "add_noise": "disable", "noise_seed": seed, "steps": S["steps"],
                                    "cfg": 1.0, "sampler_name": S["sampler"], "scheduler": "simple",
                                    "positive": ["13", 0], "negative": ["13", 1], "latent_image": ["21", 0],
                                    "start_at_step": S["split"][1], "end_at_step": 10000, "return_with_leftover_noise": "disable"}),
        "20": ("ModelSamplingSD3", {"model": ["1", 0], "shift": shift}),
        "16": ("TrimVideoLatent", {"samples": ["15", 0], "trim_amount": ["13", 3]}),
        "17": ("VAEDecode", {"samples": ["16", 0], "vae": ["10", 0]}),
        "18": ("SaveImage", {"images": ["17", 0], "filename_prefix": prefix}),
    }
    if not c.get("control"):
        del p["11"], p["12"]
        del p["13"][1]["control_video"]
    if S["split"][0] == S["split"][1]:
        del p["21"], p["3"], p["5"]
        p["15"][1]["latent_image"] = ["14", 0]
    if c.get("ref"):
        p["19"] = ("LoadImage", {"image": c["ref"]})
        p["13"][1]["reference_image"] = ["19", 0]
    clip_opts = {**info.get("CLIPLoader", {}).get("input", {}).get("required", {}),
                 **info.get("CLIPLoader", {}).get("input", {}).get("optional", {})}
    if "device" not in clip_opts:
        del p["7"][1]["device"]
    missing = [cls for cls, _ in p.values() if cls not in info]
    if missing:
        raise RuntimeError(f"ComfyUI lacks nodes {sorted(set(missing))}")
    return {nid: {"class_type": cls, "inputs": inputs} for nid, (cls, inputs) in p.items()}


def start_server(comfy, gpu, port, out_dir):
    clog = open(os.path.join(OUT, f"comfyui_gpu{gpu}.log"), "a", buffering=1)
    srv = subprocess.Popen(["python", "main.py", "--listen", "127.0.0.1", "--port", str(port), "--cache-none",
                            "--cuda-device", str(gpu), "--output-directory", out_dir], cwd=comfy, stdout=clog,
                           stderr=subprocess.STDOUT)
    for _ in range(180):
        if srv.poll() is not None:
            raise RuntimeError(f"ComfyUI on GPU {gpu} stopped while starting")
        try:
            return srv, http(f"http://127.0.0.1:{port}/object_info", timeout=30)
        except Exception:
            time.sleep(5)
    raise RuntimeError(f"ComfyUI on GPU {gpu} did not answer")


def main():
    RESULT["stage"] = "machine"
    run("nvidia-smi --query-gpu=name,memory.total --format=csv,noheader", check=False)
    gpus = [g.strip() for g in subprocess.run("nvidia-smi --query-gpu=name --format=csv,noheader", shell=True,
                                               capture_output=True, text=True).stdout.split("\n") if g.strip()]
    RESULT["gpu"] = {"kind": "CUDA", "devices": gpus}
    run("free -g", check=False)
    work, free = roomiest(["/kaggle/tmp", "/tmp", "/root"])
    comfy = os.path.join(work, "ComfyUI")
    private = os.path.join(work, "private")  # plaintext stays here, never in /kaggle/working

    with timed("inputs"):
        url = f"https://raw.githubusercontent.com/{REPO}/{RESULT['sha']}/kaggle/private/inputs.bin"
        blob = urllib.request.urlopen(url, timeout=120).read()
        import io, tarfile
        tarfile.open(fileobj=io.BytesIO(open_sealed(blob, INPUT_KEY)), mode="r:gz").extractall(private)
        spec = json.load(open(os.path.join(private, "clips.json")))
        log(f"inputs opened: {len(spec['clips'])} clips")

    with timed("install"):
        run(["git", "clone", "-q", "--depth", "1", "https://github.com/comfyanonymous/ComfyUI", comfy])
        run(["git", "clone", "-q", "--depth", "1", "https://github.com/city96/ComfyUI-GGUF",
             os.path.join(comfy, "custom_nodes", "ComfyUI-GGUF")])
        RESULT["comfyui_commit"] = subprocess.run(["git", "-C", comfy, "rev-parse", "HEAD"], capture_output=True,
                                                  text=True).stdout.strip()
        import re
        req = [l for l in open(os.path.join(comfy, "requirements.txt"))
               if re.split(r"[<>=!~\[;\s]", l.strip().lower(), 1)[0] not in ("torch", "torchvision", "torchaudio")]
        open(os.path.join(work, "comfy_req.txt"), "w").writelines(req)
        run(["pip", "install", "-q", "-r", os.path.join(work, "comfy_req.txt"), "gguf>=0.13", "hf_transfer"], quiet=True)

    with timed("download models"):
        os.environ["HF_HUB_ENABLE_HF_TRANSFER"] = "1"
        names = download(resolve_models(), os.path.join(work, "models"), comfy)

        up = JOB.get("upscale", {})
        up_name = None
        if up.get("url"):
            try:
                up_name = os.path.basename(up["url"])
                dest = os.path.join(comfy, "models", "upscale_models", up_name)
                os.makedirs(os.path.dirname(dest), exist_ok=True)
                urllib.request.urlretrieve(up["url"], dest)
                log(f"upscaler {up_name}: {os.path.getsize(dest) / 2**20:.0f} MB")
            except Exception as e:
                log(f"upscaler download failed: {e}")
                up_name = None
        RESULT["upscaler"] = up_name
    inp = os.path.join(comfy, "input")
    os.makedirs(inp, exist_ok=True)
    for root, _, files in os.walk(private):
        for f in files:
            if f.endswith((".mp4", ".png")):
                shutil.copy(os.path.join(root, f), os.path.join(inp, f))

    run(f"fallocate -l 40G {work}/swapfile && chmod 600 {work}/swapfile && mkswap {work}/swapfile && swapon {work}/swapfile; free -g", check=False)
    with timed("start ComfyUI"):
        n_gpu = max(1, min(len(gpus), int(JOB.get("max_gpus", 2))))
        servers = {}
        for g in range(n_gpu):
            od = os.path.join(work, f"comfy_out{g}")
            try:
                servers[g] = list(start_server(comfy, g, 8188 + g, od)) + [od]
            except Exception as e:
                log(f"GPU {g}: {e}")
        if not servers:
            raise RuntimeError("no ComfyUI server started")
        info = next(iter(servers.values()))[1]

    gen = JOB.get("gen", {})
    hi_res, lo_res = tuple(gen.get("res", [480, 832])), tuple(gen.get("low_res", [368, 640]))
    budget = 60 * float(gen.get("budget_minutes", 75))     # switch to low_res when the projection passes this
    hard = 60 * float(gen.get("hard_minutes", 90))         # never start a clip that would end past this
    seed, shift = int(spec.get("seed", 1)), float(gen.get("shift", 5.0))
    fps = int(spec.get("fps", 16))
    clips_dir = os.path.join(work, "clips")
    up_dir = os.path.join(work, "up")
    os.makedirs(clips_dir, exist_ok=True)
    os.makedirs(up_dir, exist_ok=True)
    only = JOB.get("only")
    queue = [q for q in spec["order"] if not only or q in only]
    lock = threading.Lock()
    state = {"res": hi_res, "times": [], "done": {}, "skipped": [], "failed": {}}
    g0 = time.time()
    RESULT["stage"] = "generate"
    log(f"== generate: {len(queue)} clips on {len(servers)} GPU(s), start res {hi_res}")

    def per_clip_estimate(res):
        if not state["times"]:
            return None
        base = sum(t * (81 / f) * (hi_res[0] * hi_res[1]) / (r[0] * r[1]) ** 1.0 for t, f, r in state["times"]) / len(state["times"])
        return base * (res[0] * res[1]) / (hi_res[0] * hi_res[1]) * (1.15 if res == hi_res else 1.0)

    def worker(g):
        srv, inf, od = servers[g]
        port = 8188 + g
        restarts = 0
        while True:
            with lock:
                if not queue:
                    return
                est = per_clip_estimate(state["res"])
                elapsed = time.time() - g0
                if est and state["res"] == hi_res:
                    remaining = sum(spec["clips"][q]["frames"] / 81 for q in queue) * est / max(1, len(servers))
                    if elapsed + remaining > budget:
                        state["res"] = lo_res
                        log(f"projection {(elapsed + remaining) / 60:.0f} min > budget: rest at {lo_res}")
                        est = per_clip_estimate(lo_res)
                cid = queue[0]
                if est and elapsed + est * spec["clips"][cid]["frames"] / 81 > hard:
                    state["skipped"] += queue[:]
                    queue.clear()
                    log("hard time limit: remaining clips skipped")
                    return
                queue.pop(0)
                res = state["res"]
            c = spec["clips"][cid]
            prefix = f"clip{cid}"
            t = time.time()
            try:
                if srv.poll() is not None:
                    raise RuntimeError("server down")
                prompt = build_prompt(inf, names, c, cid, res[0], res[1], int(c.get("seed", seed)), shift, prefix)
                pid = http(f"http://127.0.0.1:{port}/prompt", {"prompt": prompt, "client_id": f"gpu{g}"})["prompt_id"]
                hist = None
                while time.time() - t < 3600:
                    if srv.poll() is not None:
                        raise RuntimeError("ComfyUI stopped during generation (likely out of memory)")
                    h_ = http(f"http://127.0.0.1:{port}/history/{pid}")
                    if h_ and pid in h_:
                        hist = h_[pid]
                        break
                    time.sleep(5)
                if hist is None:
                    raise RuntimeError("clip did not finish within 60 min")
                if hist.get("status", {}).get("status_str") != "success":
                    msgs = [m for m in hist["status"].get("messages", []) if m[0] == "execution_error"]
                    e = msgs[0][1] if msgs else hist["status"]
                    raise RuntimeError("ComfyUI error: " + str(e.get("exception_message", e) if isinstance(e, dict) else e)[:600])
                frames = sorted(f for f in os.listdir(od) if f.startswith(prefix + "_"))
                mp4 = os.path.join(clips_dir, f"clip{cid}.mp4")
                run(["ffmpeg", "-y", "-loglevel", "error", "-framerate", str(fps), "-pattern_type", "glob", "-i",
                     os.path.join(od, prefix + "_*.png"), "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "17", mp4], quiet=True)
                shutil.copy(os.path.join(od, frames[len(frames) // 2]), os.path.join(clips_dir, f"clip{cid}_mid.png"))
                for f in frames:
                    os.remove(os.path.join(od, f))
                dt = time.time() - t
                if up_name:
                    try:
                        tu = time.time()
                        shutil.copy(mp4, os.path.join(inp, f"gen{cid}.mp4"))
                        uw, uh = up.get("size", [1080, 1920])
                        sw = int(round(uh * res[0] / res[1] / 2) * 2)
                        upp = {
                            "1": {"class_type": "LoadVideo", "inputs": {"file": f"gen{cid}.mp4"}},
                            "2": {"class_type": "GetVideoComponents", "inputs": {"video": ["1", 0]}},
                            "3": {"class_type": "UpscaleModelLoader", "inputs": {"model_name": up_name}},
                            "4": {"class_type": "ImageUpscaleWithModel", "inputs": {"upscale_model": ["3", 0], "image": ["2", 0]}},
                            "5": {"class_type": "ImageScale", "inputs": {"image": ["4", 0], "upscale_method": "lanczos",
                                                                          "width": sw, "height": uh, "crop": "disabled"}},
                            "6": {"class_type": "ImageCrop", "inputs": {"image": ["5", 0], "width": uw, "height": uh,
                                                                         "x": max(0, (sw - uw) // 2), "y": 0}},
                            "7": {"class_type": "SaveImage", "inputs": {"images": ["6", 0], "filename_prefix": f"up{cid}"}},
                        }
                        upid = http(f"http://127.0.0.1:{port}/prompt", {"prompt": upp, "client_id": f"gpu{g}"})["prompt_id"]
                        uh_ = None
                        while time.time() - tu < 1800 and srv.poll() is None:
                            r_ = http(f"http://127.0.0.1:{port}/history/{upid}")
                            if r_ and upid in r_:
                                uh_ = r_[upid]
                                break
                            time.sleep(5)
                        if not uh_ or uh_.get("status", {}).get("status_str") != "success":
                            raise RuntimeError(str((uh_ or {}).get("status"))[:300])
                        run(["ffmpeg", "-y", "-loglevel", "error", "-framerate", str(fps), "-pattern_type", "glob", "-i",
                             os.path.join(od, f"up{cid}_*.png"), "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf",
                             str(up.get("crf", 20)), "-preset", "slow", os.path.join(up_dir, f"clip{cid}_1080.mp4")], quiet=True)
                        for f in os.listdir(od):
                            if f.startswith(f"up{cid}_"):
                                os.remove(os.path.join(od, f))
                        log(f"clip {cid}: upscaled in {time.time() - tu:.0f} s")
                    except Exception as e:
                        log(f"clip {cid}: upscale failed: {e}")
                with lock:
                    state["times"].append((dt, c["frames"], res))
                    state["done"][cid] = {"gpu": g, "seconds": round(dt, 1), "res": list(res), "frames": len(frames)}
                log(f"clip {cid}: {len(frames)} frames at {res[0]}x{res[1]} on GPU {g} in {dt:.0f} s")
                run("free -g | head -2", check=False, quiet=True)
            except Exception as e:
                log(f"clip {cid} on GPU {g} failed after {time.time() - t:.0f} s: {e}")
                alive = srv.poll() is None
                if alive:
                    try:
                        http(f"http://127.0.0.1:{port}/object_info", timeout=20)
                    except Exception:
                        alive = False
                with lock:
                    if alive:
                        retry = cid not in state["failed"]
                        state["failed"][cid] = str(e)[:300]
                    else:
                        retry = True
                        state["failed"][cid] = "server died: " + str(e)[:280]
                    if retry:
                        queue.insert(0, cid)
                if not alive:
                    run("free -g; dmesg 2>/dev/null | tail -5", check=False)
                    try:
                        srv.kill()
                        srv.wait(timeout=60)
                    except Exception:
                        pass
                    if restarts >= 3:
                        log(f"GPU {g}: server died {restarts + 1} times, worker stops")
                        return
                    restarts += 1
                    time.sleep(20)
                    try:
                        srv, inf = start_server(comfy, g, port, od)
                        servers[g][0] = srv
                        log(f"GPU {g}: ComfyUI restarted ({restarts})")
                    except Exception as e2:
                        log(f"GPU {g}: restart failed: {e2}")
                        return

    ths = [threading.Thread(target=worker, args=(g,), daemon=True) for g in servers]
    for th in ths:
        th.start()
    for th in ths:
        th.join()
    RESULT["timings"]["generate"] = round(time.time() - g0, 1)
    for g, (srv, _, _) in servers.items():
        srv.terminate()
    RESULT["clips"] = state["done"]
    RESULT["skipped"] = state["skipped"] + [q for q in queue]
    RESULT["failed"] = {k: v for k, v in state["failed"].items() if k not in state["done"]}
    log(f"== generate: {RESULT['timings']['generate']} s, {len(state['done'])} clips made")

    with timed("seal"):
        import io, tarfile
        buf = io.BytesIO()
        with tarfile.open(fileobj=buf, mode="w") as tf:
            tf.add(clips_dir, arcname="clips")
            tf.add(up_dir, arcname="up")
            info_ = io.BytesIO(json.dumps({"clips": state["done"], "result": {k: RESULT.get(k) for k in ("skipped", "failed")}}).encode())
            ti = tarfile.TarInfo("clips/info.json"); ti.size = len(info_.getvalue())
            tf.addfile(ti, info_)
        open(os.path.join(OUT, "outputs.bin"), "wb").write(seal(buf.getvalue(), JOB["output_public_key"]))
        log(f"sealed outputs: {os.path.getsize(os.path.join(OUT, 'outputs.bin')) / 2**20:.1f} MB")
    RESULT["command_seconds"] = RESULT["timings"].get("generate")
    RESULT["stage"] = "done"
    RESULT["ok"] = bool(state["done"])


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
