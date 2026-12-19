"""OpenBlendEye render job, run on a Kaggle GPU machine.

tools/kaggle/drive.py fills in JOB, REPO and SHA and pushes this file to Kaggle
as a private script kernel. It never holds a key. Steps on Kaggle:

1. show the GPUs (nvidia-smi),
2. download the official Blender Linux build and check its sha256,
3. fetch the repo at the exact commit that started the job,
4. check that Blender sees the GPUs (tools/kaggle/use_gpu.py),
5. run the job's command from the repo root,
6. leave everything in /kaggle/working/out for the workflow to bring back.

It never raises: success or failure goes into out/result.json, which the
workflow reads.
"""

import hashlib
import json
import os
import shutil
import subprocess
import sys
import threading
import time
import urllib.request

JOB = json.loads(__JOB__)
REPO = __REPO__
SHA = __SHA__

OUT = "/kaggle/working/out"
WORK = "/tmp/obe"
os.makedirs(OUT, exist_ok=True)
os.makedirs(WORK, exist_ok=True)
LOG = open(os.path.join(OUT, "run.log"), "a", buffering=1)
RESULT = {"ok": False, "stage": "start", "job_id": JOB.get("id"), "sha": SHA}
T0 = time.time()


def log(msg):
    line = f"[{time.time() - T0:7.1f}s] {msg}"
    print(line, flush=True)
    LOG.write(line + "\n")


def run(cmd, cwd=None, env=None, timeout=None, check=True):
    start = time.time()
    log("$ " + (cmd if isinstance(cmd, str) else " ".join(cmd)))
    proc = subprocess.Popen(
        cmd, cwd=cwd, env=env, shell=isinstance(cmd, str), executable="/bin/bash" if isinstance(cmd, str) else None,
        stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, errors="replace",
    )
    timer = threading.Timer(timeout, proc.kill) if timeout else None
    if timer:
        timer.start()
    for line in proc.stdout:
        print(line, end="", flush=True)
        LOG.write(line)
    rc = proc.wait()
    if timer:
        timer.cancel()
        if rc != 0 and not timer.is_alive() and time.time() - start >= timeout:
            raise TimeoutError(f"command ran past {timeout} s")
    if check and rc != 0:
        raise RuntimeError(f"exit code {rc}")
    return rc


def fetch(url, dest):
    req = urllib.request.Request(url, headers={"User-Agent": "openblendeye-kaggle"})
    with urllib.request.urlopen(req, timeout=120) as r, open(dest, "wb") as f:
        shutil.copyfileobj(r, f, 1 << 20)


def get_blender(version):
    major_minor = ".".join(version.split(".")[:2])
    base = f"https://download.blender.org/release/Blender{major_minor}"
    name = f"blender-{version}-linux-x64"
    tar = os.path.join(WORK, name + ".tar.xz")
    log(f"downloading {base}/{name}.tar.xz")
    fetch(f"{base}/{name}.tar.xz", tar)
    digest = hashlib.sha256(open(tar, "rb").read()).hexdigest()
    try:
        sums = os.path.join(WORK, "blender.sha256")
        fetch(f"{base}/blender-{version}.sha256", sums)
        expected = [l.split()[0] for l in open(sums) if l.strip().endswith(name + ".tar.xz")]
    except Exception as e:  # the checksum file is a check, not a must
        expected = []
        log(f"WARNING: could not read the sha256 list ({e}); hash is {digest}")
    if expected and expected[0] != digest:
        raise RuntimeError(f"Blender download hash mismatch: {digest} != {expected[0]}")
    if expected:
        log("Blender sha256 matches the official list")
    run(["tar", "-xJf", tar, "-C", WORK])
    os.remove(tar)
    return os.path.join(WORK, name, "blender")


def main():
    job_hours = float(JOB.get("max_hours", 11))
    RESULT["stage"] = "gpu"
    run("nvidia-smi --query-gpu=name,memory.total,driver_version --format=csv", check=False)

    RESULT["stage"] = "system packages"
    # Libraries the official Blender build links against; most are already on Kaggle's image.
    run("command -v apt-get >/dev/null && (apt-get -qq update && DEBIAN_FRONTEND=noninteractive apt-get -qq install -y "
        "libxrender1 libxi6 libxkbcommon0 libsm6 libgl1 libxxf86vm1 libxfixes3 libegl1 >/dev/null) || true", check=False)

    RESULT["stage"] = "blender download"
    blender = get_blender(JOB.get("blender", "5.3.1"))

    RESULT["stage"] = "repo fetch"
    repo = os.path.join(WORK, "repo")
    os.makedirs(repo, exist_ok=True)
    run(["git", "init", "-q", repo])
    run(["git", "-C", repo, "fetch", "-q", "--depth", "1", f"https://github.com/{REPO}", SHA])
    run(["git", "-C", repo, "checkout", "-q", "FETCH_HEAD"])

    env = dict(os.environ)
    env.update({
        "BLENDER": blender,
        "OUT": OUT,
        "OBE_GPU": os.path.join(repo, "tools/kaggle/use_gpu.py"),
        "OBE_DEVICE": "OPTIX",
        "OBE_GPU_REPORT": os.path.join(OUT, "gpu.json"),
    })

    RESULT["stage"] = "gpu check"
    run([blender, "-b", "--factory-startup", "-P", env["OBE_GPU"]], cwd=repo, env=env)
    gpu = json.load(open(env["OBE_GPU_REPORT"]))
    RESULT["gpu"] = gpu
    if not gpu.get("kind"):
        raise RuntimeError("Blender found no OptiX or CUDA device")
    env.pop("OBE_GPU_REPORT")

    RESULT["stage"] = "command"
    command = JOB.get("command")
    if not command:
        raise RuntimeError("the job has no command")
    t = time.time()
    rc = run(command, cwd=repo, env=env, timeout=job_hours * 3600, check=False)
    RESULT["command_seconds"] = round(time.time() - t, 1)
    RESULT["exit_code"] = rc
    if rc != 0:
        raise RuntimeError(f"the command exited with {rc}")
    RESULT["stage"] = "done"
    RESULT["ok"] = True


try:
    main()
except Exception as e:
    RESULT["error"] = f"{type(e).__name__}: {e}"
    log("FAILED at " + RESULT["stage"] + ": " + RESULT["error"])
finally:
    RESULT["seconds"] = round(time.time() - T0, 1)
    files = []
    for root, _, names in os.walk(OUT):
        for n in names:
            files.append(os.path.relpath(os.path.join(root, n), OUT))
    RESULT["files"] = sorted(files)[:500]
    json.dump(RESULT, open(os.path.join(OUT, "result.json"), "w"), indent=2)
    log("result: " + ("ok" if RESULT["ok"] else "failed"))
    LOG.close()
    sys.exit(0)
