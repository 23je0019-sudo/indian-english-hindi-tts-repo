"""Auto-tag emotion/style for each clip using acoustic cues + Sarvam LLM.

For each clip we compute coarse acoustic features (energy, dynamics, brightness)
and pass them, with the transcript and the source style, to the Sarvam LLM,
which picks one label from a fixed taxonomy. Falls back to an acoustic
heuristic if the LLM is unavailable.

Usage:
    python scripts/auto_emotion.py --records work/dataset_records.json \
        --segments-root work/segments [--model sarvam-m] [--batch 8]
"""
import argparse
import json
import os
import re
import sys

import numpy as np
import soundfile as sf

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import sarvam_common  # noqa: E402

TAX = ["neutral", "calm", "happy", "excited", "serious", "sad", "angry", "surprised"]


def feats(path):
    x, sr = sf.read(path, always_2d=True)
    x = x.mean(axis=1).astype(np.float64)
    if len(x) == 0:
        return 0.0, 0.0, 0.0
    rms = float(np.sqrt(np.mean(x ** 2)) + 1e-9)
    fl = max(1, int(0.025 * sr))
    hop = max(1, int(0.010 * sr))
    fr = [np.sqrt(np.mean(x[i:i + fl] ** 2) + 1e-12)
          for i in range(0, max(1, len(x) - fl), hop)]
    fr = np.array(fr) if fr else np.array([rms])
    dyn = float(np.std(fr) / (np.mean(fr) + 1e-9))  # coefficient of variation
    zcr = float(np.mean(np.abs(np.diff(np.sign(x))) > 0))
    return rms, dyn, zcr


def bucket(v, lo, hi):
    return "low" if v < lo else ("high" if v > hi else "med")


def heuristic(energy, dyn):
    if energy == "high" and dyn == "high":
        return "excited"
    if energy == "low" and dyn == "low":
        return "calm"
    if dyn == "high":
        return "serious"
    return "neutral"


def parse_labels(text, n):
    text = text.lower()
    found = re.findall(r"\b(" + "|".join(TAX) + r")\b", text)
    return found[:n]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--records", default="work/dataset_records.json")
    ap.add_argument("--segments-root", default="work/segments")
    ap.add_argument("--model", default="sarvam-m")
    ap.add_argument("--batch", type=int, default=8)
    ap.add_argument("--workers", type=int, default=6)
    args = ap.parse_args()

    recs = json.load(open(args.records, encoding="utf-8"))
    # acoustic features
    F = []
    for r in recs:
        wav = os.path.join(args.segments_root, r["source"], r["clip"])
        F.append(feats(wav) if os.path.exists(wav) else (0, 0, 0))
    rms = np.array([f[0] for f in F]); dyn = np.array([f[1] for f in F])
    zcr = np.array([f[2] for f in F])
    rlo, rhi = np.percentile(rms, 33), np.percentile(rms, 66)
    dlo, dhi = np.percentile(dyn, 33), np.percentile(dyn, 66)
    zlo, zhi = np.percentile(zcr, 33), np.percentile(zcr, 66)
    for r, f in zip(recs, F):
        r["_e"] = bucket(f[0], rlo, rhi)
        r["_d"] = bucket(f[1], dlo, dhi)
        r["_b"] = bucket(f[2], zlo, zhi)

    sys_msg = ("You label the dominant emotion/style of a short speech clip for a "
               "TTS dataset. Choose exactly ONE label from: " + ", ".join(TAX) +
               ". Weigh the transcript meaning AND the acoustic cues. Prefer the "
               "most expressive fitting label over 'neutral' when justified. "
               "Reply with ONLY the single lowercase label, nothing else.")

    def label_one(r):
        tx = (r.get("transcript") or "").strip().replace("\n", " ")[:220]
        user = (f'content style: {r["source"]}; acoustic energy={r["_e"]}, '
                f'dynamics={r["_d"]}, brightness={r["_b"]}.\nTranscript: "{tx}"\nLabel:')
        try:
            out = sarvam_common.chat(
                [{"role": "system", "content": sys_msg},
                 {"role": "user", "content": user}],
                model=args.model, temperature=0.0,
                reasoning_effort="low", timeout=45, retries=1)
            labs = parse_labels(out, 1)
            return labs[0] if labs else heuristic(r["_e"], r["_d"])
        except Exception:  # noqa
            return heuristic(r["_e"], r["_d"])

    from concurrent.futures import ThreadPoolExecutor
    with ThreadPoolExecutor(max_workers=args.workers) as ex:
        labels = list(ex.map(label_one, recs))
    n_llm = sum(1 for x in labels if x in TAX)
    for r, lab in zip(recs, labels):
        r["emotion"] = lab

    for r in recs:
        for k in ("_e", "_d", "_b"):
            r.pop(k, None)
    json.dump(recs, open(args.records, "w", encoding="utf-8"),
              ensure_ascii=False, indent=2)
    from collections import Counter
    dist = Counter(r["emotion"] for r in recs)
    print(f"LLM-labeled {n_llm}/{len(recs)}. Emotion distribution: {dict(dist)}")


if __name__ == "__main__":
    main()
