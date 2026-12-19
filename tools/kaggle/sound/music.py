"""Music cues for the Vishnu reel with ACE-Step v1 3.5B (Apache 2.0, not gated), on one GPU.

Runs inside its own venv on Kaggle (see vishnu_sound_template.py):
    python music.py --plan sound_plan.json --out OUT_DIR [--gpu 0]

The reel's music is four short cues rather than one long track, because one generated track
can't follow the cut (fight, near-silence, dialogue drone, the rise, then the new earth).
Each cue gets a few takes (seeds); mix_reel.py places and crossfades the chosen takes.

The T4 has no fast bfloat16, so the pipeline runs in float16 (ACE_PIPELINE_DTYPE) with CPU
offload; if a cue comes out silent or NaN it is retried in float32.
Output: OUT_DIR/{cue}_t{take}.wav (44.1 kHz stereo) and music.json.
"""
import argparse
import json
import os
import time


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--plan", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--gpu", default="0")
    ap.add_argument("--checkpoints", default=os.environ.get("ACE_CKPT", "/kaggle/tmp/ace-step"))
    a = ap.parse_args()
    plan = json.load(open(a.plan))["music"]
    os.makedirs(a.out, exist_ok=True)
    import numpy as np
    import soundfile as sf

    def make_pipe(dtype):
        os.environ["ACE_PIPELINE_DTYPE"] = dtype
        from acestep.pipeline_ace_step import ACEStepPipeline
        return ACEStepPipeline(checkpoint_dir=a.checkpoints, device_id=0, dtype="float32",
                               torch_compile=False, cpu_offload=True, overlapped_decode=True)

    t0 = time.time()
    dtype = plan.get("dtype", "float16")
    pipe = make_pipe(dtype)
    report = {"dtype": dtype, "files": {}}
    for cue in plan["cues"]:
        for take in range(int(cue.get("takes", plan.get("takes", 2)))):
            name = f"{cue['id']}_t{take + 1}.wav"
            path = os.path.join(a.out, name)
            seed = int(cue.get("seed", 7)) + 31 * take
            for attempt in range(2):
                t = time.time()
                try:
                    pipe(format="wav", audio_duration=float(cue["seconds"]), prompt=cue["prompt"],
                         lyrics=cue.get("lyrics", "[instrumental]"), infer_step=int(plan.get("steps", 60)),
                         guidance_scale=float(plan.get("guidance", 15.0)), scheduler_type="euler", cfg_type="apg",
                         omega_scale=10.0, manual_seeds=[seed], guidance_interval=0.5, guidance_interval_decay=0.0,
                         min_guidance_scale=3.0, use_erg_tag=True, use_erg_lyric=False, use_erg_diffusion=True,
                         oss_steps=None, guidance_scale_text=0.0, guidance_scale_lyric=0.0, save_path=path)
                    data, sr = sf.read(path)
                    bad = (not np.isfinite(data).all()) or float(np.abs(data).max()) < 1e-3
                except Exception as e:
                    print(f"{name}: {type(e).__name__}: {e}", flush=True)
                    bad, sr, data = True, 0, []
                if not bad:
                    report["files"][name] = {"seconds": round(len(data) / sr, 2), "gen_seconds": round(time.time() - t, 1),
                                             "dtype": os.environ["ACE_PIPELINE_DTYPE"]}
                    print(f"{name}: {len(data) / sr:.1f} s in {time.time() - t:.0f} s", flush=True)
                    break
                if attempt == 0 and os.environ["ACE_PIPELINE_DTYPE"] != "float32":
                    print(f"{name}: silent/NaN or error in {dtype}; retrying this cue in float32", flush=True)
                    import torch
                    del pipe
                    torch.cuda.empty_cache()
                    pipe = make_pipe("float32")
                else:
                    report["files"][name] = {"error": "silent, NaN or failed"}
    report["total_seconds"] = round(time.time() - t0, 1)
    json.dump(report, open(os.path.join(a.out, "music.json"), "w"), indent=2)


if __name__ == "__main__":
    main()
