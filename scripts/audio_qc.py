"""Objective audio QC metrics for TTS dataset curation.

Computes per-file: duration, sample rate, channels, peak/RMS dBFS,
clipping %, a rough SNR estimate, and silence %. No ML / no network.

Usage:
    python scripts/audio_qc.py <file_or_dir> [<file_or_dir> ...]
"""
import sys
import os
import json
import glob
import numpy as np
import soundfile as sf


def dbfs(x: float) -> float:
    if x <= 0:
        return float("-inf")
    return 20.0 * np.log10(x)


def analyze(path: str) -> dict:
    data, sr = sf.read(path, always_2d=True)
    x = data.mean(axis=1).astype(np.float64)
    n = len(x)
    dur = n / sr if sr else 0.0
    peak = float(np.max(np.abs(x))) if n else 0.0
    rms = float(np.sqrt(np.mean(x ** 2))) if n else 0.0
    clip = float(np.mean(np.abs(x) >= 0.99)) if n else 0.0

    fl = max(1, int(0.025 * sr))
    hop = max(1, int(0.010 * sr))
    frames = []
    for i in range(0, max(1, n - fl), hop):
        seg = x[i:i + fl]
        frames.append(np.sqrt(np.mean(seg ** 2) + 1e-12))
    frames = np.array(frames) if frames else np.array([rms + 1e-12])

    noise = float(np.percentile(frames, 5))
    speech = float(np.percentile(frames, 95))
    snr = 20.0 * np.log10((speech + 1e-12) / (noise + 1e-12))
    thr = max(noise * 2, peak * 0.02)
    silence = float(np.mean(frames < thr))

    return {
        "file": os.path.basename(path),
        "dur_s": round(dur, 2),
        "sr": int(sr),
        "ch": int(data.shape[1]),
        "peak_dbfs": round(dbfs(peak), 1),
        "rms_dbfs": round(dbfs(rms), 1),
        "clip_pct": round(clip * 100, 3),
        "est_snr_db": round(snr, 1),
        "silence_pct": round(silence * 100, 1),
    }


def main():
    paths = []
    for a in sys.argv[1:]:
        if os.path.isdir(a):
            paths += sorted(glob.glob(os.path.join(a, "*.wav")))
        else:
            paths.append(a)
    res = [analyze(p) for p in paths]
    cols = ["file", "dur_s", "sr", "peak_dbfs", "rms_dbfs",
            "clip_pct", "est_snr_db", "silence_pct"]
    widths = {c: (26 if c == "file" else 12) for c in cols}
    print("  ".join(c.ljust(widths[c]) for c in cols))
    print("  ".join("-" * widths[c] for c in cols))
    for r in res:
        print("  ".join(str(r[c]).ljust(widths[c]) for c in cols))
    out = os.path.join(os.path.dirname(paths[0]) if paths else ".", "qc_metrics.json")
    with open(out, "w", encoding="utf-8") as f:
        json.dump(res, f, ensure_ascii=False, indent=2)
    print("\nJSON ->", out)


if __name__ == "__main__":
    main()
