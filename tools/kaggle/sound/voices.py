"""Hindi dialogue for the Vishnu reel: one WAV per line per take, on one GPU.

Runs inside its own venv on Kaggle (see vishnu_sound_template.py):
    python voices.py --plan sound_plan.json --refs REF_DIR --out OUT_DIR [--gpu 0]

Engine "chatterbox" (default): Resemble AI Chatterbox Multilingual (MIT, not gated on
Hugging Face), language_id "hi". It copies the voice in a short reference clip, so each
voice in the plan names a reference WAV that he gave us (his own voice or someone who agreed).
Engine "indicf5": AI4Bharat IndicF5 (MIT, but gated on Hugging Face: needs HF_TOKEN from an
account that accepted its conditions, and the reference clip's exact transcript).

Output: OUT_DIR/line{N}{part}_{speaker}_t{take}.wav (mono, model sample rate) and voices.json
with durations. The mix step (mix_reel.py) does the pitch, EQ, reverb and placement.
"""
import argparse
import json
import os
import random
import sys
import time


def seed_all(s):
    import numpy as np
    import torch
    random.seed(s)
    np.random.seed(s)
    torch.manual_seed(s)
    torch.cuda.manual_seed_all(s)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--plan", required=True)
    ap.add_argument("--refs", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--gpu", default="0")
    ap.add_argument("--engine", default=None)
    a = ap.parse_args()
    plan = json.load(open(a.plan))
    vcfg = plan["voices"]
    engine = a.engine or vcfg.get("engine", "chatterbox")
    os.makedirs(a.out, exist_ok=True)
    import torch
    import soundfile as sf
    device = f"cuda:{a.gpu}" if torch.cuda.is_available() else "cpu"
    t0 = time.time()

    if engine == "chatterbox":
        from chatterbox.mtl_tts import ChatterboxMultilingualTTS
        model = ChatterboxMultilingualTTS.from_pretrained(device=device, t3_model=vcfg.get("t3_model", "v3"))
        sr = model.sr

        def say(text, voice, take_seed, delivery=None):
            v = {**vcfg["speakers"][voice], **(delivery or {})}
            seed_all(take_seed)
            wav = model.generate(text, language_id="hi",
                                 audio_prompt_path=os.path.join(a.refs, v["ref"]),
                                 exaggeration=float(v.get("exaggeration", 0.5)),
                                 cfg_weight=float(v.get("cfg_weight", 0.5)),
                                 temperature=float(v.get("temperature", 0.8)))
            return wav.squeeze(0).float().cpu().numpy()
    elif engine == "indicf5":
        from transformers import AutoModel
        import numpy as np
        model = AutoModel.from_pretrained("ai4bharat/IndicF5", trust_remote_code=True, token=os.environ.get("HF_TOKEN"))
        model = model.to(device)
        sr = 24000

        def say(text, voice, take_seed, delivery=None):
            v = vcfg["speakers"][voice]
            seed_all(take_seed)
            audio = model(text, ref_audio_path=os.path.join(a.refs, v["ref"]), ref_text=v["ref_text"])
            audio = np.asarray(audio)
            return audio.astype("float32") / 32768.0 if audio.dtype == np.int16 else audio.astype("float32")
    else:
        sys.exit(f"unknown engine {engine}")
    print(f"model ready on {device} in {time.time() - t0:.0f} s (sr {sr})", flush=True)

    report = {"engine": engine, "sr": sr, "files": {}}
    for line in plan["lines"]:
        for part in line["parts"]:
            for speaker in part["speakers"]:
                for take in range(int(vcfg.get("takes", 3))):
                    name = f"line{line['n']}{part.get('id', '')}_{speaker}_t{take + 1}.wav"
                    t = time.time()
                    try:
                        wav = say(part["text"], speaker, 1000 * line["n"] + 97 * take + len(speaker),
                                  (part.get("delivery") or {}).get(speaker))
                    except Exception as e:  # keep going: one bad line must not lose the rest
                        print(f"FAILED {name}: {type(e).__name__}: {e}", flush=True)
                        report["files"][name] = {"error": f"{type(e).__name__}: {e}"[:300]}
                        continue
                    sf.write(os.path.join(a.out, name), wav, sr)
                    dur = len(wav) / sr
                    report["files"][name] = {"seconds": round(dur, 2), "gen_seconds": round(time.time() - t, 1)}
                    print(f"{name}: {dur:.2f} s audio in {time.time() - t:.0f} s", flush=True)
    report["total_seconds"] = round(time.time() - t0, 1)
    json.dump(report, open(os.path.join(a.out, "voices.json"), "w"), indent=2, ensure_ascii=False)


if __name__ == "__main__":
    main()
