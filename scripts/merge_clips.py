"""Merge consecutive kept short clips into coherent ~30-45s clips.

Instead of stitching files, we re-cut ONE continuous span from the SOURCE
audio (natural pauses intact) using the segment manifest's start/end, and
concatenate the already-paid-for transcripts. No extra ASR spend.

Diarized (Raj) clips are ingested from a directory using the transcript cache.

Usage:
    python scripts/merge_clips.py --records work/dataset_records.json \
        --segments-root work/segments --raw-wav-root work/raw_wav \
        --out-seg work/segments_merged --out-records work/dataset_records_merged.json \
        --raj-dir work/segments_merged/en_rajshamani_chunk \
        --cache work/transcripts_cache.json --ffmpeg <path> \
        --min 28 --max 52 --target 38
"""
import argparse
import glob
import json
import os
import subprocess
import sys
from collections import Counter

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from audio_qc import analyze  # noqa: E402


def load(p):
    with open(p, encoding="utf-8") as f:
        return json.load(f)


def idx_of(clip):
    return int(clip.rsplit("_", 1)[1].split(".")[0])


def find_source_wav(root, source):
    cand = os.path.join(root, source + ".wav")
    if os.path.exists(cand):
        return cand
    g = glob.glob(os.path.join(root, source + "*.wav"))
    return g[0] if g else None


def cut(ffmpeg, wav, s, dur, out):
    subprocess.run([ffmpeg, "-y", "-hide_banner", "-loglevel", "error",
                    "-ss", f"{s:.3f}", "-i", wav, "-t", f"{dur:.3f}",
                    "-ac", "1", "-ar", "24000", out], check=True)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--records", default="work/dataset_records.json")
    ap.add_argument("--segments-root", default="work/segments")
    ap.add_argument("--raw-wav-root", default="work/raw_wav")
    ap.add_argument("--out-seg", default="work/segments_merged")
    ap.add_argument("--out-records", default="work/dataset_records_merged.json")
    ap.add_argument("--raj-dir", default=None)
    ap.add_argument("--cache", default="work/transcripts_cache.json")
    ap.add_argument("--ffmpeg", default=os.environ.get("FFMPEG", "ffmpeg"))
    ap.add_argument("--exclude-prefix", default="en_rajshamani")
    ap.add_argument("--min", type=float, default=28.0)
    ap.add_argument("--max", type=float, default=52.0)
    ap.add_argument("--target", type=float, default=38.0)
    args = ap.parse_args()

    records = load(args.records)
    bysrc = {}
    for r in records:
        bysrc.setdefault(r["source"], []).append(r)

    os.makedirs(args.out_seg, exist_ok=True)
    out = []

    for source, recs in bysrc.items():
        if source.startswith(args.exclude_prefix):
            continue
        manp = os.path.join(args.segments_root, source, f"{source}_segments.json")
        if not os.path.exists(manp):
            print(f"[no manifest] {source}")
            continue
        mani = {m["clip"]: m for m in load(manp)}
        recs = [r for r in recs if r["clip"] in mani]
        recs.sort(key=lambda r: idx_of(r["clip"]))
        wav = find_source_wav(args.raw_wav_root, source)
        if not wav:
            print(f"[no source wav] {source}")
            continue

        groups, cur = [], []
        for r in recs:
            if not cur:
                cur = [r]
            else:
                last = idx_of(cur[-1]["clip"])
                span = mani[r["clip"]]["end"] - mani[cur[0]["clip"]]["start"]
                if idx_of(r["clip"]) == last + 1 and span <= args.max:
                    cur.append(r)
                else:
                    groups.append(cur)
                    cur = [r]
            span_cur = mani[cur[-1]["clip"]]["end"] - mani[cur[0]["clip"]]["start"]
            if span_cur >= args.target:
                groups.append(cur)
                cur = []
        if cur:
            groups.append(cur)

        outdir = os.path.join(args.out_seg, source)
        os.makedirs(outdir, exist_ok=True)
        for old in glob.glob(os.path.join(outdir, "*.wav")):
            os.remove(old)
        k = 0
        for g in groups:
            s = mani[g[0]["clip"]]["start"]
            e = mani[g[-1]["clip"]]["end"]
            dur = e - s
            if dur < args.min:
                continue
            k += 1
            name = f"{source}_m{k:04d}.wav"
            cut(args.ffmpeg, wav, s, dur, os.path.join(outdir, name))
            transcript = " ".join((r.get("transcript") or "").strip() for r in g).strip()
            emo = Counter(r.get("emotion", "neutral") for r in g).most_common(1)[0][0]
            out.append({"clip": name, "source": source,
                        "language": g[0]["language"], "emotion": emo,
                        "transcript": transcript, "dur": round(dur, 2),
                        "snr": round(sum(r.get("snr") or 0 for r in g) / len(g), 1)})
        print(f"{source}: {len(groups)} groups -> {k} clips")

    # ingest diarized (Raj) clips from a directory using the cache
    if args.raj_dir and os.path.isdir(args.raj_dir):
        cache = load(args.cache) if os.path.exists(args.cache) else {}
        src = os.path.basename(args.raj_dir.rstrip("/\\"))
        n = 0
        for wav in sorted(glob.glob(os.path.join(args.raj_dir, "*.wav"))):
            clip = os.path.basename(wav)
            q = analyze(wav)
            if q["dur_s"] < args.min:
                continue
            c = cache.get(clip, {})
            out.append({"clip": clip, "source": src, "language": "en-IN",
                        "emotion": "neutral",
                        "transcript": (c.get("transcript", "") if isinstance(c, dict) else ""),
                        "dur": q["dur_s"], "snr": q["est_snr_db"]})
            n += 1
        print(f"{src}: ingested {n} diarized clips")

    with open(args.out_records, "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=2)
    tot = sum(r["dur"] for r in out) / 60.0
    from collections import Counter as C
    bylang = C()
    for r in out:
        bylang[r["language"]] += r["dur"] / 60.0
    print(f"\nMERGED: {len(out)} clips, {tot:.1f} min "
          f"(hi {bylang['hi-IN']:.1f} / en {bylang['en-IN']:.1f}) -> {args.out_records}")


if __name__ == "__main__":
    main()
