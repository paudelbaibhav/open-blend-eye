"""Run an OpenBlendEye job on Kaggle from GitHub Actions (or any shell).

    python tools/kaggle/drive.py --job kaggle/job.json --out kaggle_out

The Kaggle key comes from the KAGGLE_SECRET environment variable (the repo
secret named KAGGLE_API). It is never printed: a KGAT_ token goes to
KAGGLE_API_TOKEN, a legacy kaggle.json goes to ~/.kaggle/kaggle.json.

Modes (the "mode" field of the job file):
  auth-check  sign in to Kaggle and make one read-only call. No GPU, no kernel.
  render      put tools/kaggle/kernel_template.py (or the job's "template")
              into his notebook "Open Blend Eye" (or the job's
              "notebook_slug"/"notebook_title") as one cell and run it on the GPU,
              wait for it, download its output to --out.
  fetch       download the latest output of the render kernel to --out
              (for a run that outlived the workflow's time limit).
  rename      give one of his notebooks (job field "notebook") a new title
              ("new_title"), saved without running, so no GPU session starts.
  inspect     find one of his own notebooks by title (job field "notebook"),
              read its settings and describe its code. Runs nothing on Kaggle.
              The code itself is not printed or uploaded: the repo is public,
              so its logs and artifacts are too.
"""

import argparse
import ast
import re
import tempfile
import json
import os
import pathlib
import sys
import time
import urllib.request

ROOT = pathlib.Path(__file__).resolve().parents[2]
INPUT_KEY = ""  # derived from the KAGGLE_API secret in main(); opens kaggle/private/*.bin on Kaggle
# His notebook "Claude", renamed for us on Dec 19. Renders run inside it.
KERNEL_SLUG = "open-blend-eye"
KERNEL_TITLE = "Open Blend Eye"


def gh(kind, msg):
    """GitHub Actions annotation (::notice:: / ::error::); plain text elsewhere."""
    print(f"::{kind}::{msg}" if os.environ.get("GITHUB_ACTIONS") else f"{kind.upper()}: {msg}", flush=True)


def summary(lines):
    path = os.environ.get("GITHUB_STEP_SUMMARY")
    if path:
        with open(path, "a") as f:
            f.write("\n".join(lines) + "\n")


def load_credentials():
    secret = os.environ.pop("KAGGLE_SECRET", "").strip()
    if not secret:
        gh("error", "The repo secret KAGGLE_API is missing or empty. Save the Kaggle API token as an Actions secret named KAGGLE_API.")
        sys.exit(2)
    if secret.startswith("{"):
        try:
            data = json.loads(secret)
        except ValueError:
            gh("error", "The API secret starts like a kaggle.json file but is not valid JSON.")
            sys.exit(2)
        cfg = pathlib.Path.home() / ".kaggle"
        cfg.mkdir(mode=0o700, exist_ok=True)
        f = cfg / "kaggle.json"
        f.write_text(json.dumps(data))
        f.chmod(0o600)
        return "legacy kaggle.json"
    os.environ["KAGGLE_API_TOKEN"] = secret
    return "API token" + (" (KGAT_)" if secret.startswith("KGAT_") else "")


def sign_in():
    kind = load_credentials()
    from kaggle.api.kaggle_api_extended import KaggleApi  # import after the key is in place

    api = KaggleApi()
    try:
        api.authenticate()
    except (Exception, SystemExit) as e:
        gh("error", f"Kaggle refused the KAGGLE_API secret ({type(e).__name__}). Make a new token and save it again as the secret KAGGLE_API.")
        sys.exit(3)
    user = api.get_config_value("username")
    if not user:
        gh("error", "Kaggle accepted the key but returned no username.")
        sys.exit(3)
    if os.environ.get("GITHUB_ACTIONS"):
        print(f"::add-mask::{user}", flush=True)  # keep the Kaggle username out of the public log
    return api, user, kind


def blender_url(version):
    mm = ".".join(version.split(".")[:2])
    return f"https://download.blender.org/release/Blender{mm}/blender-{version}-linux-x64.tar.xz"


def url_ok(url):
    try:
        req = urllib.request.Request(url, method="HEAD", headers={"User-Agent": "openblendeye-kaggle"})
        with urllib.request.urlopen(req, timeout=30) as r:
            return r.status == 200, r.headers.get("Content-Length")
    except Exception as e:
        return False, str(e)


def auth_check(api, kind, job, out):
    api.kernels_list(mine=True, page_size=1)  # one read-only call that needs a working key
    gh("notice", f"Kaggle sign-in works with the KAGGLE_API secret ({kind}). No kernel was started and no GPU time was used.")
    ok, size = url_ok(blender_url(job.get("blender", "5.3.1")))
    if ok:
        gh("notice", f"Blender {job.get('blender', '5.3.1')} Linux build is downloadable ({int(size or 0) // 2**20} MB).")
    else:
        gh("warning", f"Blender {job.get('blender', '5.3.1')} Linux build not found at {blender_url(job.get('blender', '5.3.1'))}: {size}")
    result = {"ok": True, "mode": "auth-check", "credential": kind, "blender_url_ok": ok}
    (out / "result.json").write_text(json.dumps(result, indent=2))
    summary(["## Kaggle auth check", "", f"- Sign-in: works ({kind})", f"- Blender build reachable: {ok}", "- GPU used: none"])
    return 0


def describe_code(text, is_notebook):
    """Shape of the code without the code: cells, lines, imports, Blender use."""
    cells = []
    if is_notebook:
        try:
            nb = json.loads(text)
            for c in nb.get("cells", []):
                src = c.get("source", "")
                cells.append((c.get("cell_type"), src if isinstance(src, str) else "".join(src)))
        except ValueError:
            cells = [("code", text)]
    else:
        cells = [("code", text)]
    code = "\n".join(src for kind, src in cells if kind == "code")
    imports = set()
    for line in code.splitlines():
        m = re.match(r"\s*(?:from\s+([\w.]+)\s+import|import\s+([\w., ]+))", line)
        if m:
            for name in (m.group(1) or m.group(2)).split(","):
                imports.add(name.strip().split(".")[0].split(" ")[0])
    low = code.lower()
    return {
        "cells": len(cells),
        "code_cells": sum(1 for k, _ in cells if k == "code"),
        "markdown_cells": sum(1 for k, _ in cells if k == "markdown"),
        "code_lines": sum(1 for l in code.splitlines() if l.strip()),
        "imports": sorted(i for i in imports if i),
        "shell_lines": sum(1 for l in code.splitlines() if l.strip().startswith("!")),
        "mentions_blender": "blender" in low or "bpy" in imports,
        "mentions_gpu": any(w in low for w in ("cuda", "optix", "nvidia-smi", "torch.cuda", "gpu")),
    }


def find_notebook(api, title):
    want = title.strip().lower()
    mine = []
    for page in range(1, 6):
        batch = api.kernels_list(mine=True, page=page, page_size=100) or []
        mine += [k for k in batch if k]
        if len(batch) < 100:
            break
    exact = [k for k in mine if k.title.strip().lower() == want or k.slug.lower() == want]
    found = exact or [k for k in mine if want in k.title.lower() or want in k.slug.lower()]
    print(f"Your Kaggle notebooks: {len(mine)}; matching {want!r}: {len(found)}", flush=True)
    if not found:
        return None, None
    k = found[0]
    return k, (k.slug or k.ref or "").rstrip("/").split("/")[-1]  # the API may give "owner/slug" here


def inspect(api, user, job, out):
    k, slug = find_notebook(api, job.get("notebook") or KERNEL_TITLE)
    if not k:
        gh("error", f"No notebook of yours matches {job.get('notebook')!r}. Check the job's notebook field.")
        return 1
    ref = f"{user}/{slug}"
    with tempfile.TemporaryDirectory() as tmp:
        api.kernels_pull(ref, tmp, metadata=True, quiet=True)
        meta = json.loads(pathlib.Path(tmp, "kernel-metadata.json").read_text())
        code_path = pathlib.Path(tmp, meta.get("code_file", ""))
        text = code_path.read_text(errors="replace") if code_path.is_file() else ""
    try:
        state, msg = status_of(api, ref)
    except Exception as e:
        state, msg = f"unknown ({type(e).__name__})", None
    info = {
        "title": k.title,
        "slug": slug,
        "kernel_type": meta.get("kernel_type"),
        "language": meta.get("language"),
        "is_private": meta.get("is_private"),
        "enable_gpu": meta.get("enable_gpu"),
        "enable_internet": meta.get("enable_internet"),
        "machine_shape": meta.get("machine_shape") or "(none set)",
        "dataset_sources": len(meta.get("dataset_sources") or []),
        "model_sources": len(meta.get("model_sources") or []),
        "last_run_status": state + (f" ({msg})" if msg else ""),
        "code": describe_code(text, meta.get("kernel_type") == "notebook"),
    }
    print(json.dumps(info, indent=2), flush=True)
    (out / "result.json").write_text(json.dumps({"ok": True, "mode": "inspect", "notebook": info}, indent=2))
    c = info["code"]
    summary(["## Kaggle notebook check", "",
             f"- Notebook: {k.title} ({info['kernel_type']}, {info['language']}, private: {info['is_private']})",
             f"- Accelerator: {info['machine_shape']}, GPU on: {info['enable_gpu']}, internet on: {info['enable_internet']}",
             f"- Last run: {info['last_run_status']}",
             f"- Code: {c['code_cells']} code cells, {c['markdown_cells']} text cells, {c['code_lines']} lines, imports {', '.join(c['imports']) or 'none'}",
             "- Nothing was run or changed on Kaggle; the code itself is not copied here."])
    gh("notice", f"Found notebook '{k.title}': accelerator {info['machine_shape']}, GPU on {info['enable_gpu']}, "
                 f"last run {info['last_run_status']}, {c['code_lines']} code lines. Nothing was run.")
    return 0


def rename(api, user, job, out):
    """Give one of his notebooks a new title, saved without running (Quick Save: no GPU session)."""
    old, new = job.get("notebook"), job.get("new_title")
    if not old or not new or len(new) < 5:
        gh("error", "rename needs notebook (the current title) and new_title (at least 5 characters).")
        return 2
    k, slug = find_notebook(api, old)
    if not k or k.title.strip().lower() != old.strip().lower():
        gh("error", f"No notebook of yours is titled exactly {old!r}; nothing renamed.")
        return 1
    with tempfile.TemporaryDirectory() as tmp:
        api.kernels_pull(f"{user}/{slug}", tmp, metadata=True, quiet=True)
        mf = pathlib.Path(tmp, "kernel-metadata.json")
        meta = json.loads(mf.read_text())
        meta["title"] = new
        if getattr(k, "id", None):
            meta["id_no"] = k.id
        mf.write_text(json.dumps(meta))
        resp = api.kernels_push(tmp, no_run=True)
    if resp is None or resp.error:
        gh("error", f"Kaggle refused the rename: {getattr(resp, 'error', 'no response')}")
        return 1
    k2, slug2 = find_notebook(api, new)
    title2 = getattr(k2, "title", None)
    (out / "result.json").write_text(json.dumps({"ok": bool(k2), "mode": "rename", "old_title": k.title,
                                                  "new_title": title2, "new_slug": slug2}, indent=2))
    summary(["## Kaggle notebook rename", "", f"- {k.title} -> {title2} (address slug: {slug2})",
             "- Saved without running: no GPU session started."])
    if not k2:
        gh("warning", f"Kaggle accepted the save but no notebook titled {new!r} shows yet.")
        return 1
    gh("notice", f"Renamed '{k.title}' to '{title2}' (slug {slug2}), saved without running. No GPU used.")
    return 0


def target(job):
    """Which notebook a render or fetch uses: "Open Blend Eye" unless the job names another
    (job fields notebook_slug and notebook_title, e.g. "animation" for the video model)."""
    slug = job.get("notebook_slug") or KERNEL_SLUG
    title = job.get("notebook_title") or (KERNEL_TITLE if slug == KERNEL_SLUG else slug)
    return slug, title


def build_kernel(user, job, folder):
    repo = os.environ.get("GITHUB_REPOSITORY", "paudelbaibhav/open-blend-eye")
    sha = os.environ.get("GITHUB_SHA") or os.popen("git -C %s rev-parse HEAD" % ROOT).read().strip()
    slug, title = target(job)
    template = job.get("template") or "tools/kaggle/kernel_template.py"
    if not template.startswith("tools/kaggle/") or ".." in template:
        raise SystemExit(f"template must be a file in tools/kaggle/, got {template!r}")
    src = (ROOT / template).read_text()
    src = (src.replace("__JOB__", json.dumps(json.dumps(job)))
              .replace("__REPO__", json.dumps(repo))
              .replace("__SHA__", json.dumps(sha))
              .replace("__INPUT_KEY__", json.dumps(INPUT_KEY if job.get("private_inputs") else "")))
    folder.mkdir(parents=True, exist_ok=True)
    nb = {"cells": [{"cell_type": "code", "execution_count": None, "metadata": {}, "outputs": [], "source": src}],
          "metadata": {"kernelspec": {"display_name": "Python 3", "language": "python", "name": "python3"}},
          "nbformat": 4, "nbformat_minor": 4}
    code_file = slug.replace("-", "_") + ".ipynb"
    (folder / code_file).write_text(json.dumps(nb))
    meta = {
        "id": f"{user}/{slug}",
        "title": title,
        "code_file": code_file,
        "language": "python",
        "kernel_type": "notebook",
        "is_private": "true",
        "enable_gpu": "true",
        "enable_internet": "true",
        "machine_shape": job.get("accelerator", "NvidiaTeslaT4"),
        "dataset_sources": [],
        "competition_sources": [],
        "kernel_sources": [],
        "model_sources": [],
    }
    (folder / "kernel-metadata.json").write_text(json.dumps(meta, indent=2))
    return sha


def status_of(api, ref):
    s = api.kernels_status(ref)
    name = getattr(s.status, "name", str(s.status)).upper()
    return name, getattr(s, "failure_message", None)


def download(api, ref, out):
    files, _ = api.kernels_output(ref, str(out), force=True, quiet=True, page_size=200)
    try:
        (out / "kaggle_kernel.log").write_text(api.kernels_logs(ref) or "")
    except Exception as e:
        print(f"(could not read the kernel log: {type(e).__name__})")
    return files


def show_tails(out):
    """Print the end of the kernel's own logs into the workflow log (artifacts can't be read from our cloud box)."""
    for name, n in (("result.json", 80), ("run.log", 80), ("comfyui.log", 80), ("comfyui_gpu0.log", 40), ("comfyui_gpu1.log", 40),
                    ("setup_voices.log", 25), ("setup_music.log", 25), ("setup_foley.log", 25),
                    ("voices_gpu0.log", 40), ("music_gpu1.log", 40), ("music_gpu0.log", 40),
                    ("foley_gpu0.log", 40), ("foley_gpu1.log", 40)):
        f = out / "out" / name
        if f.exists():
            lines = f.read_text(errors="replace").splitlines()
            print(f"----- {name} (last {min(n, len(lines))} of {len(lines)} lines) -----", flush=True)
            print("\n".join(lines[-n:]), flush=True)
    # Small result clips, base64 in the log, so the series channel can keep a copy
    # (our cloud box can read run logs but not artifacts). Only files the job itself made.
    import base64
    for name in ("test_clip.mp4", "test_side_by_side.mp4", "test_middle_frame.png", "outputs.bin"):
        f = out / "out" / name
        cap = 200 * 2**20 if name == "outputs.bin" else 3 * 2**20  # outputs.bin is sealed (unreadable without our key)
        if f.exists() and f.stat().st_size < cap:
            print(f"----- BASE64 {name} {f.stat().st_size} -----", flush=True)
            data = base64.b64encode(f.read_bytes()).decode()
            for i in range(0, len(data), 4000):
                print(data[i:i + 4000], flush=True)
            print(f"----- END {name} -----", flush=True)


def scrub(out):
    """The private notebook holds INPUT_KEY in its code. Make sure no downloaded file carries it,
    since everything in --out is printed or uploaded where the public can read it."""
    if not INPUT_KEY:
        return
    needle = INPUT_KEY.encode()
    for f in list(out.rglob("*")):
        if f.is_file() and (f.suffix in (".ipynb", ".html", ".py") or needle in f.read_bytes()):
            f.unlink()
            print(f"(removed {f.name} from the output: it could hold private notebook code)", flush=True)


def finish(out, label):
    show_tails(out)
    res_file = out / "out" / "result.json"
    if not res_file.exists():
        gh("error", f"{label}: the kernel left no result.json; see kaggle_kernel.log in the artifact.")
        return 1
    res = json.loads(res_file.read_text())
    gpu = res.get("gpu") or {}
    lines = [f"## Kaggle render: {'done' if res.get('ok') else 'failed'}", "",
             f"- Job: {res.get('job_id')}", f"- Commit: {res.get('sha')}",
             f"- GPU: {gpu.get('kind')} on {', '.join(gpu.get('devices', [])) or 'none'}",
             f"- Command time: {res.get('command_seconds')} s, whole run {res.get('seconds')} s",
             f"- Files: {len(res.get('files', []))}"]
    if not res.get("ok"):
        lines.append(f"- Stopped at: {res.get('stage')}: {res.get('error')}")
    summary(lines)
    if res.get("ok"):
        gh("notice", f"{label}: done on {gpu.get('kind')} ({', '.join(gpu.get('devices', []))}) in {res.get('seconds')} s.")
        return 0
    gh("error", f"{label}: failed at {res.get('stage')}: {res.get('error')}")
    return 1


def render(api, user, job, out, wait_minutes):
    slug, title = target(job)
    if job.get("create_new"):
        k, _ = find_notebook(api, title)
        if k and (k.title.strip().lower() == title.lower() or (k.slug or "").split("/")[-1] == slug):
            gh("error", f"A notebook titled {k.title!r} already exists; create_new refuses to overwrite it.")
            return 1
    folder = out.parent / "kernel_src"
    sha = build_kernel(user, job, folder)
    ref = f"{user}/{slug}"
    resp = api.kernels_push(str(folder), acc=job.get("accelerator", "NvidiaTeslaT4"))
    if resp is None or resp.error:
        gh("error", f"Kaggle refused the kernel push: {getattr(resp, 'error', 'no response')}")
        return 1
    print(f"Pushed kernel version {resp.version_number} for commit {sha[:10]}; waiting for Kaggle.", flush=True)
    deadline = time.time() + wait_minutes * 60
    last = None
    time.sleep(30)
    while True:
        try:
            state, msg = status_of(api, ref)
        except Exception as e:
            state, msg = "UNKNOWN", f"{type(e).__name__}"
        if state != last:
            print(f"[{time.strftime('%H:%M:%S')}] kernel status: {state}" + (f" ({msg})" if msg else ""), flush=True)
            last = state
        if state in ("COMPLETE", "ERROR", "CANCEL_ACKNOWLEDGED"):
            break
        if time.time() > deadline:
            gh("warning", f"Still {state} after {wait_minutes} min. The kernel keeps running on Kaggle; "
                          "commit kaggle/job.json with mode fetch later to bring the output back.")
            return 1
        time.sleep(60)
    files = download(api, ref, out)
    print(f"Downloaded {len(files)} output files.")
    scrub(out)
    rc = finish(out, "Render")
    if state != "COMPLETE":
        gh("error", f"Kaggle ended the kernel with status {state}" + (f": {msg}" if msg else ""))
        return 1
    return rc


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--job", default=str(ROOT / "kaggle/job.json"))
    ap.add_argument("--out", default="kaggle_out")
    ap.add_argument("--wait-minutes", type=float, default=330)
    a = ap.parse_args()
    job = json.loads(pathlib.Path(a.job).read_text())
    out = pathlib.Path(a.out).resolve()
    out.mkdir(parents=True, exist_ok=True)
    mode = job.get("mode")
    global INPUT_KEY
    if mode == "pubkey" or job.get("private_inputs"):
        sys.path.insert(0, str(ROOT / "tools" / "kaggle"))
        import seal
        INPUT_KEY = seal.derived_private_hex(os.environ.get("KAGGLE_SECRET", "").strip())
        if mode == "pubkey":  # public half only; private inputs are sealed to it (see seal.py)
            print(f"PRIVATE_INPUTS_PUBLIC_KEY {seal.public_hex(INPUT_KEY)}", flush=True)
            return 0
    if mode not in ("auth-check", "inspect", "rename", "render", "fetch"):
        gh("error", f"Unknown mode {mode!r} in {a.job}; use auth-check, inspect, rename, render or fetch.")
        return 2
    api, user, kind = sign_in()
    if mode == "auth-check":
        return auth_check(api, kind, job, out)
    if mode == "rename":
        return rename(api, user, job, out)
    if mode == "inspect":
        auth_check(api, kind, job, out)
        return inspect(api, user, job, out)
    if mode == "fetch":
        ref = f"{user}/{target(job)[0]}"
        state, msg = status_of(api, ref)
        print(f"kernel status: {state}")
        if state != "COMPLETE":
            gh("warning", f"Kernel is {state}" + (f" ({msg})" if msg else "") + "; fetched whatever output exists.")
        download(api, ref, out)
        scrub(out)
        return finish(out, "Fetch")
    return render(api, user, job, out, min(a.wait_minutes, float(job.get("wait_minutes", a.wait_minutes))))


if __name__ == "__main__":
    sys.exit(main())
