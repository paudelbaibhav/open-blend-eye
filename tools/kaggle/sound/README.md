# Sound for the Vishnu reel on Kaggle (voices, music, sound effects)

Template `tools/kaggle/vishnu_sound_template.py`, run through the usual workflow (see
`skills/kaggle-gpu-render/SKILL.md`): copy `kaggle/sound-job.json` over `kaggle/job.json` on a
`claude/...` branch and push. It runs in his private notebook `animation-sound` (created on the first
run with `create_new`; drop that field after). Never run it while a video job is on the GPUs: both use
his Kaggle GPU quota, and the workflow's `kaggle-gpu` concurrency group keeps only ONE pending run, so
a push while another run waits replaces (cancels) that waiting run.

| Stage | Model (licence) | Script | Needs |
|---|---|---|---|
| `voices` | Chatterbox Multilingual v3, Hindi (`hi`) (MIT, not gated) | `voices.py` | voice samples in the inputs (`refs/calm.wav`, `refs/loud.wav`) |
| `music` | ACE-Step v1 3.5B (Apache 2.0, not gated), float16 + CPU offload, float32 retry | `music.py` | nothing |
| `foley` | HunyuanVideo-Foley XL (Tencent Hunyuan Community License: commercial use OK outside EU/UK/South Korea, < 100 M monthly users; mark AI-made content as such in public), fp16 patch with bf16 retry, offload | `foley.py` | finished clips in the inputs (`clips/clipNN.mp4`) |
| `stingers` | same Foley model on a black video + prompt (conch, impact, heartbeat, blade ring) | `foley.py --stingers` | nothing |

Not used: MMAudio (weights CC-BY-NC, non-commercial), MusicGen (weights CC-BY-NC), Stable Audio Open
(gated, Stability Community License), IndicF5 and Indic Parler-TTS (gated on Hugging Face; IndicF5 is
wired in `voices.py` as engine `indicf5` if an `HF_TOKEN` from an account that accepted its conditions is
ever added). Chatterbox is no longer maintained by Resemble AI (retired Aug 2026) but the package and
weights install fine; every Chatterbox output carries Resemble's inaudible PerTh watermark.

Each tool gets its own venv (uv, Python 3.11, torch 2.6) so the pinned packages never clash. Lanes: GPU 0
runs voices then half the clips' effects; GPU 1 runs music then the other half and the stingers.

The private side (the dialogue text, the sound plan, voice samples, clips, the mix) lives in the private
repo paudelbaibhav/automations, `reels/vishnu-madhu-kaitabha/sound/`: `sound_plan.json`,
`make_sound_inputs.py` (packs and seals `kaggle/private/sound_inputs.bin`), `open_outputs.py` (decodes the
sealed outputs from the run log) and `mix_reel.py` (CPU mix onto the cut).
