---
name: kaggle-gpu-render
description: How to run Blender renders on Kaggle's free GPU (2 x T4) from GitHub Actions with the repo secret KAGGLE_API, and how to check the connection without spending GPU time.
---

# Kaggle GPU render

Our cloud machine has no GPU, and Baibhav's laptops are not reachable from it. Kaggle gives a free GPU (2 x T4, 16 GB each) to a phone-verified account. GitHub Actions can drive Kaggle through its API, using the key saved as the repo secret `KAGGLE_API`, so the key never passes through the chat or through us.

## The pieces
- `kaggle/job.json`: the job. Push a change to it on a `claude/...` branch to start it. Fields in `kaggle/README.md`.
- `.github/workflows/kaggle-render.yml`: starts on a push to `claude/**` that changes `kaggle/job.json`. A new branch, or a push that leaves the file alone, starts nothing (checked with the compare API), so branching off never repeats an old job. One Kaggle job at a time (concurrency group).
- `tools/kaggle/drive.py`: signs in and runs the mode. A `KGAT_` token goes to `KAGGLE_API_TOKEN`; a legacy kaggle.json text goes to `~/.kaggle/kaggle.json`. The Kaggle username is masked in the log.
- `tools/kaggle/kernel_template.py`: the script that runs on Kaggle as one cell of his private notebook "Open Blend Eye" (his notebook "Claude", renamed for us on Dec 19; he gave it to us to use): nvidia-smi, official Blender Linux build (sha256 checked), repo at the exact pushed commit, GPU check, then the job's command. Never raises; writes `out/result.json`.
- `tools/kaggle/use_gpu.py`: Blender startup script. Turns on OptiX (else CUDA) for every GPU and keeps every scene on GPU, including scenes a script builds later. Put it first: `"$BLENDER" -b scene.blend -P "$OBE_GPU" -f 1`.

## Modes
- `auth-check`: sign in, one read-only call, check the Blender download link. No kernel, no GPU.
- `inspect`: also finds one of his notebooks by title (`notebook`, default `Claude`) and reports its accelerator, GPU and internet switches, last run status, and the shape of its code (cells, lines, imports). Runs and changes nothing on Kaggle.
- `rename`: gives one of his notebooks (`notebook`, exact title) a new title (`new_title`), saved with Quick Save so it does not run.
- `render`: replaces the notebook's code with the job cell and runs it on the GPU (a push runs it), waits up to 330 min, downloads `/kaggle/working` and uploads it as the workflow artifact `kaggle-output-<run>`.
- `fetch`: brings back the last render kernel's output when the run outlived the workflow.

## Rules
- Never start `render` without his yes: it spends his weekly GPU quota (about 30 h a week; one session stops at 12 h).
- The repo is public, so Actions logs and artifacts are readable by others. Never print the key, his notebook code or private data; `inspect` reports only the shape of the code.
- `workflow_dispatch` needs the workflow file on `main`, which we never touch, so jobs start from a push instead.
- From our cloud machine, the Actions API lets us read runs and jobs, but not secrets or settings; nobody can read a secret's value.
- `kernels_list` gives a notebook's slug as `owner/slug`; take the last part before building a ref.
- Kaggle Python packages: pin `kaggle==2.2.5` and add `six` (2.2.5 imports it without listing it).
- Kaggle kernels need internet on (phone-verified account) to fetch Blender and the repo.
- EEVEE on Kaggle is untested (no display); Cycles with OptiX is the path.

## The video model notebook "animation" (Dec 19)
Baibhav asked for a new notebook called "animation" for the video model of the mythology reels (series channel). Job fields `notebook_slug: animation`, `template: tools/kaggle/animation_template.py` (see `kaggle/README.md`). The cell installs ComfyUI and ComfyUI-GGUF from GitHub, finds and downloads Wan 2.2 VACE-Fun A14B GGUF (high and low noise), the Wan 2.2 Lightning 4-step T2V LoRAs, the umt5 fp8 text encoder and the Wan 2.1 VAE from Hugging Face, makes a control clip and runs ComfyUI headless (API workflow saved as `workflow_api.json` in the output, node inputs as `node_inputs.json`). Models download again in every session (no persistent disk). Keep his character sheets and Blender clips out of these runs unless he says so: the repo is public, so artifacts are too.
