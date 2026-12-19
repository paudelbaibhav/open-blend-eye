"""Sound job for the Vishnu reel on Kaggle's two T4s: Hindi voices, music cues and sound effects.

tools/kaggle/drive.py fills in JOB and puts this file into his private notebook (job fields
notebook_slug/notebook_title; "animation-sound" by default in kaggle/sound-job.json) as one cell.

Inputs are private: kaggle/private/sound_inputs.bin (job field "inputs_file") is sealed with
tools/kaggle/seal.py to the key the workflow derives from the KAGGLE_API secret. It holds
sound_plan.json, refs/*.wav (voice samples he gave us) and clips/clipNN.mp4 (finished clips
for the sound effects). Outputs are sealed to JOB["output_public_key"] as out/outputs.bin.

Job field "stages" picks the work: "voices" (Chatterbox, tools/kaggle/sound/voices.py),
"music" (ACE-Step, music.py), "foley" (HunyuanVideo-Foley XL, foley.py), "stingers" (the
foley model on a black video + prompt). Each tool gets its own venv (uv, Python 3.11,
torch 2.6) so their pinned packages never fight. Work is spread over both GPUs:
voices then half the foley on GPU 0, music then the other half on GPU 1.

It never raises: success or failure goes into out/result.json.
"""

import json
import os
import shutil
import subprocess
import threading
import time
import urllib.request

JOB = json.loads(__JOB__)
OUT = "/kaggle/working/out"
os.makedirs(OUT, exist_ok=True)
LOG = open(os.path.join(OUT, "run.log"), "a", buffering=1)
RESULT = {"ok": False, "stage": "start", "job_id": JOB.get("id"), "sha": __SHA__, "timings": {}}
T0 = time.time()
INPUT_KEY = __INPUT_KEY__
REPO = __REPO__
TORCH = ["torch==2.6.0", "torchaudio==2.6.0", "torchvision==0.21.0"]


def log(msg):
    line = f"[{time.time() - T0:7.1f}s] {msg}"
    print(line, flush=True)
    LOG.write(line + "\n")


def run(cmd, cwd=None, env=None, check=True, logfile=None):
    log("$ " + (cmd if isinstance(cmd, str) else " ".join(cmd))[:300])
    f = open(logfile, "a", buffering=1) if logfile else None
    proc = subprocess.Popen(cmd, cwd=cwd, env=env, shell=isinstance(cmd, str),
                            executable="/bin/bash" if isinstance(cmd, str) else None,
                            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, errors="replace")
    tail = []
    for line in proc.stdout:
        tail = (tail + [line])[-40:]
        (f or LOG).write(line)
    rc = proc.wait()
    if f:
        f.close()
    if check and rc != 0:
        raise RuntimeError(f"exit code {rc}: {''.join(tail[-6:]).strip()[-600:]}")
    return rc


def timed(name):
    class T:
        def __enter__(self):
            self.t = time.time()
            log(f"== {name}")

        def __exit__(self, *a):
            RESULT["timings"][name] = round(time.time() - self.t, 1)
            log(f"== {name}: {RESULT['timings'][name]} s" + (f" (FAILED: {a[1]})" if a[1] else ""))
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



# ---------------------------------------------------------------- setup per tool

def venv(work, name, uv):
    path = os.path.join(work, "venv_" + name)
    if not os.path.exists(os.path.join(path, "bin", "python")):
        run([uv, "venv", "-q", "--python", "3.11", path], logfile=os.path.join(OUT, f"setup_{name}.log"))
    return os.path.join(path, "bin", "python")


def setup(tool, work, uv, env):
    """Make the venv for one tool and fetch its weights. Returns the python to run it with."""
    lf = os.path.join(OUT, f"setup_{tool}.log")
    py = venv(work, tool, uv)
    pip = [uv, "pip", "install", "-q", "--python", py]
    if tool == "voices":
        run(pip + ["chatterbox-tts", "soundfile", "hf_transfer"], env=env, logfile=lf)
    elif tool == "music":
        run(pip + TORCH + ["git+https://github.com/ace-step/ACE-Step.git", "soundfile", "hf_transfer"], env=env, logfile=lf)
    elif tool == "foley":
        repo = os.path.join(work, "HunyuanVideo-Foley")
        if not os.path.isdir(repo):
            run(["git", "clone", "-q", "--depth", "1", "https://github.com/Tencent-Hunyuan/HunyuanVideo-Foley", repo], logfile=lf)
        skip = ("gradio", "black", "isort", "flake8", "mypy", "pre-commit", "torch", "torchvision", "torchaudio")
        req = [l for l in open(os.path.join(repo, "requirements.txt"))
               if l.strip() and not l.startswith("#") and not l.strip().lower().startswith(skip)]
        open(os.path.join(work, "foley_req.txt"), "w").writelines(req)
        run(pip + TORCH + ["-r", os.path.join(work, "foley_req.txt"), "huggingface_hub", "hf_transfer", "soundfile"], env=env, logfile=lf)
        weights = os.path.join(work, "foley_weights")
        run([py, "-c", "import sys; from huggingface_hub import snapshot_download as s; "
             "s('tencent/HunyuanVideo-Foley', local_dir=sys.argv[1], allow_patterns="
             "['hunyuanvideo_foley_xl.pth','synchformer_state_dict.pth','vae_128d_48k.pth','*.yaml'])", weights],
            env=env, logfile=lf)
    return py


# ---------------------------------------------------------------- main

def main():
    RESULT["stage"] = "machine"
    gpus = [g.strip() for g in subprocess.run("nvidia-smi --query-gpu=name --format=csv,noheader", shell=True,
                                               capture_output=True, text=True).stdout.split("\n") if g.strip()]
    RESULT["gpu"] = {"kind": "CUDA", "devices": gpus}
    log(f"GPUs: {gpus}")
    work, free = roomiest(["/kaggle/tmp", "/tmp", "/root"])
    log(f"work dir {work}, {free / 2**30:.0f} GB free")
    private = os.path.join(work, "private")  # plaintext stays here, never in /kaggle/working
    stages = JOB.get("stages", ["voices", "music"])
    hard = 60 * float(JOB.get("hard_minutes", 60))

    RESULT["stage"] = "inputs"
    with timed("inputs"):
        name = JOB.get("inputs_file", "kaggle/private/sound_inputs.bin")
        blob = urllib.request.urlopen(f"https://raw.githubusercontent.com/{REPO}/{RESULT['sha']}/{name}", timeout=120).read()
        import io, tarfile
        tarfile.open(fileobj=io.BytesIO(open_sealed(blob, INPUT_KEY)), mode="r:gz").extractall(private)
        plan = os.path.join(private, "sound_plan.json")
        log(f"inputs opened: refs {sorted(os.listdir(os.path.join(private, 'refs'))) if os.path.isdir(os.path.join(private, 'refs')) else []}, "
            f"clips {sorted(os.listdir(os.path.join(private, 'clips'))) if os.path.isdir(os.path.join(private, 'clips')) else []}")
        scripts = os.path.join(work, "sound_scripts")
        os.makedirs(scripts, exist_ok=True)
        for s in ("voices.py", "music.py", "foley.py"):
            u = f"https://raw.githubusercontent.com/{REPO}/{RESULT['sha']}/tools/kaggle/sound/{s}"
            open(os.path.join(scripts, s), "wb").write(urllib.request.urlopen(u, timeout=60).read())

    RESULT["stage"] = "install uv"
    with timed("install uv"):
        run(["pip", "install", "-q", "uv"])
        uv = shutil.which("uv") or "uv"
    env = dict(os.environ, HF_HOME=os.path.join(work, "hf"), HF_HUB_ENABLE_HF_TRANSFER="1",
               UV_CACHE_DIR=os.path.join(work, "uv_cache"), UV_LINK_MODE="hardlink", PYTHONUNBUFFERED="1")

    results = os.path.join(work, "results")
    for d in ("voices", "music", "foley"):
        os.makedirs(os.path.join(results, d), exist_ok=True)
    foley_on = "foley" in stages or "stingers" in stages
    clip_ids = sorted(f[4:6] for f in os.listdir(os.path.join(private, "clips")) if f.startswith("clip") and f.endswith(".mp4")) \
        if os.path.isdir(os.path.join(private, "clips")) else []
    if JOB.get("only"):
        clip_ids = [c for c in clip_ids if c in JOB["only"]]
    n_gpu = max(1, min(len(gpus), int(JOB.get("max_gpus", 2))))
    halves = [clip_ids[i::n_gpu] for i in range(n_gpu)]
    lanes = [[] for _ in range(n_gpu)]
    if "voices" in stages:
        lanes[0].append(("voices", None))
    if "music" in stages:
        lanes[1 % n_gpu].append(("music", None))
    if foley_on:
        for g in range(n_gpu):
            sting_gpu = 0 if "voices" not in stages else n_gpu - 1  # stingers go to the less busy GPU
            if halves[g] or (g == sting_gpu and "stingers" in stages):
                lanes[g].append(("foley", (halves[g], "stingers" in stages and g == sting_gpu)))
    log(f"plan: {lanes}")

    # Set up every tool once, in parallel (downloads overlap), before any GPU work starts.
    RESULT["stage"] = "setup"
    tools = sorted({t for lane in lanes for t, _ in lane})
    pys, errors = {}, {}

    def do_setup(t):
        try:
            with timed(f"setup {t}"):
                pys[t] = setup(t, work, uv, env)
        except Exception as e:
            errors[t] = f"setup: {type(e).__name__}: {e}"[:600]
    th = [threading.Thread(target=do_setup, args=(t,)) for t in tools]
    [x.start() for x in th]
    [x.join() for x in th]
    RESULT["setup_errors"] = errors

    RESULT["stage"] = "generate"
    done = {}

    def lane(g, items):
        genv = dict(env, CUDA_VISIBLE_DEVICES=str(g), ACE_CKPT=os.path.join(work, "ace-step"))
        for tool, arg in items:
            if tool not in pys:
                continue
            if time.time() - T0 > hard:
                errors[f"{tool}@gpu{g}"] = "skipped: hard time limit"
                continue
            sc = os.path.join(scripts, f"{tool}.py")
            lf = os.path.join(OUT, f"{tool}_gpu{g}.log")
            try:
                with timed(f"{tool} on GPU {g}"):
                    if tool == "voices":
                        run([pys[tool], sc, "--plan", plan, "--refs", os.path.join(private, "refs"),
                             "--out", os.path.join(results, "voices")], env=genv, logfile=lf)
                    elif tool == "music":
                        run([pys[tool], sc, "--plan", plan, "--out", os.path.join(results, "music")], env=genv, logfile=lf)
                    else:
                        ids, stingers = arg
                        out_g = os.path.join(results, "foley", f"gpu{g}")
                        cmd = [pys[tool], sc, "--plan", plan, "--clips", os.path.join(private, "clips"), "--out", out_g,
                               "--repo", os.path.join(work, "HunyuanVideo-Foley"), "--weights", os.path.join(work, "foley_weights"),
                               "--only"] + (ids or ["none"])
                        run(cmd + (["--stingers"] if stingers else []), env=genv, logfile=lf)
                done[f"{tool}@gpu{g}"] = True
            except Exception as e:
                errors[f"{tool}@gpu{g}"] = f"{type(e).__name__}: {e}"[:600]
    th = [threading.Thread(target=lane, args=(g, lanes[g])) for g in range(n_gpu)]
    [x.start() for x in th]
    [x.join() for x in th]
    RESULT["done"] = sorted(done)
    RESULT["errors"] = errors
    for tool in ("voices", "music"):
        f = os.path.join(results, tool, f"{tool}.json")
        if os.path.exists(f):
            RESULT[tool] = {k: v for k, v in json.load(open(f)).items() if k != "files"}
            RESULT[tool]["count"] = len([x for x in json.load(open(f))["files"].values() if "error" not in x])

    RESULT["stage"] = "seal"
    with timed("seal"):
        import io, tarfile
        buf = io.BytesIO()
        with tarfile.open(fileobj=buf, mode="w:gz") as tf:
            tf.add(results, arcname="sound")
        open(os.path.join(OUT, "outputs.bin"), "wb").write(seal(buf.getvalue(), JOB["output_public_key"]))
        log(f"sealed outputs: {os.path.getsize(os.path.join(OUT, 'outputs.bin')) / 2**20:.1f} MB")
    RESULT["command_seconds"] = round(time.time() - T0, 1)
    RESULT["stage"] = "done"
    RESULT["ok"] = bool(done)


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
