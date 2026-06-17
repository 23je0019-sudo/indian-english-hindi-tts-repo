"""Silence-based segmenter for TTS dataset.

Uses ffmpeg `silencedetect` to find pauses, then builds clips at natural
silence boundaries, targeting a duration window. Long speech runs with no
internal silence are hard-split; tiny fragments are merged or dropped.

Usage:
    python scripts/segment.py <input.wav> <out_dir> <source_id> \
        [--ffmpeg PATH] [--min 3] [--max 22] [--target 14] \
        [--silence-db -35] [--silence-dur 0.35] [--pad 0.10]
"""
import argparse
import json
import os
import re
import subprocess
import sys


def run_silencedetect(ffmpeg, wav, noise_db, dur):
    cmd = [ffmpeg, "-hide_banner", "-i", wav, "-af",
           f"silencedetect=noise={noise_db}dB:d={dur}", "-f", "null", "-"]
    p = subprocess.run(cmd, stderr=subprocess.PIPE, stdout=subprocess.DEVNULL,
                       text=True)
    starts, ends = [], []
    for line in p.stderr.splitlines():
        m = re.search(r"silence_start:\s*([0-9.]+)", line)
        if m:
            starts.append(float(m.group(1)))
        m = re.search(r"silence_end:\s*([0-9.]+)", line)
        if m:
            ends.append(float(m.group(1)))
    return starts, ends


def get_duration(ffmpeg, wav):
    d = os.path.dirname(ffmpeg)
    name = "ffprobe.exe" if ffmpeg.lower().endswith(".exe") else "ffprobe"
    ffprobe = os.path.join(d, name) if d else name
    cmd = [ffprobe, "-v", "error", "-show_entries", "format=duration",
           "-of", "default=noprint_wrappers=1:nokey=1", wav]
    out = subprocess.run(cmd, stdout=subprocess.PIPE, text=True).stdout.strip()
    try:
        return float(out)
    except ValueError:
        return 0.0


def speech_intervals(total, sil_starts, sil_ends):
    """Build speech intervals as the complement of silence intervals."""
    sils = []
    s_iter, e_iter = list(sil_starts), list(sil_ends)
    # pair starts/ends robustly
    i = j = 0
    while i < len(s_iter):
        s = s_iter[i]
        e = e_iter[j] if j < len(e_iter) else total
        if e < s:
            j += 1
            continue
        sils.append((s, min(e, total)))
        i += 1
        j += 1
    # complement
    speech = []
    cur = 0.0
    for (s, e) in sils:
        if s > cur:
            speech.append((cur, s))
        cur = max(cur, e)
    if cur < total:
        speech.append((cur, total))
    return [(a, b) for (a, b) in speech if b - a > 0.05]


def build_clips(speech, mn, mx, target, pad):
    """Greedily merge speech runs into clips within [mn, mx]; hard-split long."""
    clips = []
    buf = []  # list of (a,b)
    buf_len = 0.0

    def flush():
        nonlocal buf, buf_len
        if not buf:
            return
        a = buf[0][0]
        b = buf[-1][1]
        if b - a >= mn:
            clips.append((a, b))
        buf = []
        buf_len = 0.0

    for (a, b) in speech:
        seg = b - a
        if seg > mx:
            flush()
            # hard split this long run
            n = int(seg // mx) + 1
            step = seg / n
            for k in range(n):
                ca = a + k * step
                cb = min(b, ca + step)
                if cb - ca >= mn:
                    clips.append((ca, cb))
            continue
        if buf_len + seg <= mx and (buf_len + seg <= target or buf_len == 0):
            buf.append((a, b))
            buf_len += seg
        else:
            flush()
            buf = [(a, b)]
            buf_len = seg
        if buf_len >= target:
            flush()
    flush()

    # apply padding, clamp later by caller against total duration
    padded = []
    for (a, b) in clips:
        padded.append((max(0.0, a - pad), b + pad))
    return padded


def cut(ffmpeg, wav, a, b, out):
    cmd = [ffmpeg, "-y", "-hide_banner", "-loglevel", "error",
           "-ss", f"{a:.3f}", "-i", wav, "-t", f"{b - a:.3f}",
           "-ac", "1", "-ar", "24000", out]
    subprocess.run(cmd, check=True)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("wav")
    ap.add_argument("out_dir")
    ap.add_argument("source_id")
    ap.add_argument("--ffmpeg", default=os.environ.get("FFMPEG", "ffmpeg"))
    ap.add_argument("--min", type=float, default=3.0)
    ap.add_argument("--max", type=float, default=22.0)
    ap.add_argument("--target", type=float, default=14.0)
    ap.add_argument("--silence-db", type=float, default=-35.0)
    ap.add_argument("--silence-dur", type=float, default=0.35)
    ap.add_argument("--pad", type=float, default=0.10)
    args = ap.parse_args()

    os.makedirs(args.out_dir, exist_ok=True)
    total = get_duration(args.ffmpeg, args.wav)
    s_starts, s_ends = run_silencedetect(args.ffmpeg, args.wav,
                                         args.silence_db, args.silence_dur)
    speech = speech_intervals(total, s_starts, s_ends)
    clips = build_clips(speech, args.min, args.max, args.target, args.pad)

    manifest = []
    for idx, (a, b) in enumerate(clips, 1):
        b = min(b, total)
        if b - a < args.min:
            continue
        name = f"{args.source_id}_{idx:04d}.wav"
        out = os.path.join(args.out_dir, name)
        cut(args.ffmpeg, args.wav, a, b, out)
        manifest.append({"clip": name, "source_id": args.source_id,
                         "start": round(a, 3), "end": round(b, 3),
                         "dur": round(b - a, 3)})

    mpath = os.path.join(args.out_dir, f"{args.source_id}_segments.json")
    with open(mpath, "w", encoding="utf-8") as f:
        json.dump(manifest, f, ensure_ascii=False, indent=2)

    tot = sum(m["dur"] for m in manifest)
    print(f"{args.source_id}: {len(manifest)} clips, "
          f"{tot:.1f}s total ({tot/60:.1f} min)  -> {args.out_dir}")


if __name__ == "__main__":
    main()
