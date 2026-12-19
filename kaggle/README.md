# Kaggle GPU jobs

`job.json` here starts a job on Kaggle's free GPU (2 x T4) through
`.github/workflows/kaggle-render.yml`. Change the file on a `claude/...` branch
and push: the workflow runs only when a push changes this file. How it all
works, limits and gotchas: `skills/kaggle-gpu-render/SKILL.md`. The Kaggle key is the repo secret `KAGGLE_API`.

## Fields

| Field | What it does |
| --- | --- |
| `id` | Any name for the job; shows in the result. Change it each time so every push is a real change. |
| `mode` | `auth-check` (sign in only, no GPU), `inspect` (find one of your notebooks by title and describe its settings and code, runs nothing), `rename` (new title for a notebook, saved without running), `render` (run `command` on the GPU), `fetch` (bring back the output of the last render kernel, for a run that outlived the workflow) |
| `notebook` | For `inspect` and `rename`: the notebook's title (default `Open Blend Eye`) |
| `new_title` | For `rename`: the new title, at least 5 characters |
| `blender` | Official Blender Linux build to download on Kaggle, default `5.3.1` |
| `accelerator` | Kaggle machine, default `NvidiaTeslaT4` (2 x T4) |
| `command` | Shell command run from the repo root at the pushed commit. `$BLENDER` is Blender, `$OUT` the folder that comes back, `$OBE_GPU` the script that puts Cycles on the GPUs |
| `max_hours` | Kill the command after this long on Kaggle (default 11; Kaggle stops a GPU session at 12) |
| `notebook_slug`, `notebook_title` | For `render` and `fetch`: which notebook runs the job. Default `open-blend-eye` / `Open Blend Eye`; the video model uses `animation` |
| `create_new` | For `render`: refuse to run if a notebook with that title already exists (used once, to create a new notebook safely) |
| `template` | For `render`: the script that becomes the notebook cell, in `tools/kaggle/`. Default `kernel_template.py` (Blender); `animation_template.py` runs ComfyUI with Wan 2.2 VACE |
| `quant`, `test`, `generate_minutes` | For `animation_template.py`: GGUF size (default `Q4_K_M`), the test clip (width, height, frames, fps, seed, shift, prompt, negative) and the generation time limit |
| `wait_minutes` | How long the workflow waits for Kaggle (at most 330); the kernel keeps running after that |
| `stages`, `inputs_file`, `hard_minutes` | For `vishnu_sound_template.py` (sound for the Vishnu reel): which of `voices`, `music`, `foley`, `stingers` to run, the sealed inputs file in `kaggle/private/`, and the time limit. `only` picks clip ids for `foley`. A ready job is `kaggle/sound-job.json`: copy it over `job.json` to start it. See `tools/kaggle/sound/README.md` |

## Examples

One frame of a saved scene:

```json
{
  "id": "street-f1-test",
  "mode": "render",
  "command": "\"$BLENDER\" -b scenes/street.blend -P \"$OBE_GPU\" -o \"$OUT/frame_####\" -F PNG -f 1"
}
```

A model script that builds its own scene (it already takes `--device OPTIX`; not yet tried on Kaggle):

```json
{
  "id": "car-v2-frames-1-24",
  "mode": "render",
  "command": "\"$BLENDER\" -b --factory-startup -P \"$OBE_GPU\" --python models/realism_v2_car.py -- plans/car_realism_v2.json --out \"$OUT/v2.blend\" --range 1 24 1 --dir \"$OUT/frames\" --size 960 --samples 32 --device OPTIX"
}
```

Note the quotes around `$BLENDER`, `$OUT` and `$OBE_GPU`, escaped as `\"` inside JSON.
