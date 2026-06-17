"""Auto-curate clips by objective QC when manual audition isn't feasible.

Keeps clean clips (good SNR, no clipping, sane duration), caps total minutes
per language (dropping lowest-SNR first), and writes an audition-compatible
decisions file. Emotion is set later by auto_emotion.py.

Usage:
    python scripts/auto_curate.py --lang hi --out work/auto_decisions_hi.json \
        --max-min 31 work/segments/hi_sandeep_khush work/segments/hi_sandeep_comp ...
"""
import argparse
import glob
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from audio_qc import analyze  # noqa: E402


def passes(q):
    return (3.0 <= q["dur_s"] <= 30.0
            and q["clip_pct"] < 0.5
            and q["est_snr_db"] >= 16.0
            and q["silence_pct"] < 55.0
            and q["peak_dbfs"] <= 0.0)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("dirs", nargs="+")
    ap.add_argument("--lang", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--max-min", type=float, default=31.0)
    args = ap.parse_args()

    cand = []
    for d in args.dirs:
        sid = os.path.basename(d.rstrip("/\\"))
        for wav in sorted(glob.glob(os.path.join(d, "*.wav"))):
            q = analyze(wav)
            if passes(q):
                cand.append({"clip": os.path.basename(wav), "source": sid,
                             "keep": True, "emotion": "neutral", "note": "auto",
                             "dur": q["dur_s"], "snr": q["est_snr_db"]})

    total = sum(c["dur"] for c in cand) / 60.0
    # cap: drop lowest-SNR until under max
    if total > args.max_min:
        order = sorted(range(len(cand)), key=lambda i: cand[i]["snr"])
        drop = set()
        cur = total
        for i in order:
            if cur <= args.max_min:
                break
            drop.add(i)
            cur -= cand[i]["dur"] / 60.0
        cand = [c for i, c in enumerate(cand) if i not in drop]

    with open(args.out, "w", encoding="utf-8") as f:
        json.dump(cand, f, ensure_ascii=False, indent=2)
    mins = sum(c["dur"] for c in cand) / 60.0
    print(f"{args.lang}: kept {len(cand)} clips, {mins:.1f} min -> {args.out}")


if __name__ == "__main__":
    main()
