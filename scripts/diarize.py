"""Diarize a multi-speaker chunk with Sarvam Batch API (SDK) and cut the
DOMINANT speaker's turns into clean single-speaker clips.

The batch job returns transcripts too, so we also pre-fill the transcript
cache for the cut clips (no extra ASR spend later).

Usage:
    python scripts/diarize.py --audio work/raw/en_rajshamani_chunk.wav \
        --source en_rajshamani_chunk --lang en-IN \
        --out-dir work/segments/en_rajshamani_chunk \
        --cache work/transcripts_cache.json [--ffmpeg PATH] [--max 18] [--min 3]
"""
import argparse
import glob
import json
import os
import subprocess
import sys
from collections import defaultdict

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import sarvam_common  # noqa: E402


def run_job(audio, lang, jobout, mode="transcribe", num_speakers=2):
    from sarvamai import SarvamAI
    client = SarvamAI(api_subscription_key=sarvam_common.get_key())
    job = client.speech_to_text_job.create_job(
        model="saaras:v3", mode=mode, language_code=lang,
        with_diarization=True, num_speakers=num_speakers)
    job.upload_files(file_paths=[audio])
    job.start()
    job.wait_until_complete()
    os.makedirs(jobout, exist_ok=True)
    job.download_outputs(output_dir=jobout)
    return sorted(glob.glob(os.path.join(jobout, "*.json")))


def extract_entries(data):
    """Pull (speaker, start, end, text) entries from varied JSON shapes."""
    candidates = []
    if isinstance(data, dict):
        for key in ("diarized_transcript", "output", "result"):
            sub = data.get(key)
            if isinstance(sub, dict):
                candidates.append(sub)
        for key in ("entries", "segments", "chunks", "diarized_entries"):
            if isinstance(data.get(key), list):
                candidates.append({"entries": data[key]})
        for sub in candidates:
            raw = sub.get("entries") or sub.get("segments") or sub.get("chunks")
            if raw:
                break
        else:
            raw = (data.get("entries") or data.get("segments")
                   or data.get("chunks") or [])
    else:
        raw = data if isinstance(data, list) else []
    out = []
    for e in raw:
        if not isinstance(e, dict):
            continue
        spk = (e.get("speaker_id") or e.get("speaker") or e.get("speaker_label")
               or "SPEAKER_00")
        st = e.get("start_time_seconds", e.get("start",
             e.get("start_time", e.get("start_ts"))))
        en = e.get("end_time_seconds", e.get("end",
             e.get("end_time", e.get("end_ts"))))
        tx = e.get("transcript", e.get("text", ""))
        if st is None or en is None:
            continue
        out.append({"speaker": str(spk), "start": float(st),
                    "end": float(en), "text": (tx or "").strip()})
    return out


def build_clips(entries, mn, mx, gap=0.6):
    """Dominant speaker -> runs -> clips in [mn, mx]."""
    dur = defaultdict(float)
    for e in entries:
        dur[e["speaker"]] += e["end"] - e["start"]
    if not dur:
        return None, []
    dom = max(dur, key=dur.get)
    dom_entries = [e for e in entries if e["speaker"] == dom]
    clips = []
    cur = []
    for e in dom_entries:
        if not cur:
            cur = [e]
            continue
        prev = cur[-1]
        span = e["end"] - cur[0]["start"]
        if e["start"] - prev["end"] <= gap and span <= mx:
            cur.append(e)
        else:
            clips.append(cur)
            cur = [e]
    if cur:
        clips.append(cur)
    # split overlong, drop tiny
    final = []
    for run in clips:
        a = run[0]["start"]
        b = run[-1]["end"]
        if b - a <= mx:
            if b - a >= mn:
                final.append((a, b, " ".join(x["text"] for x in run).strip()))
        else:
            # split at entry boundaries
            buf = []
            for x in run:
                if buf and (x["end"] - buf[0]["start"]) > mx:
                    aa, bb = buf[0]["start"], buf[-1]["end"]
                    if bb - aa >= mn:
                        final.append((aa, bb, " ".join(y["text"] for y in buf).strip()))
                    buf = []
                buf.append(x)
            if buf:
                aa, bb = buf[0]["start"], buf[-1]["end"]
                if bb - aa >= mn:
                    final.append((aa, bb, " ".join(y["text"] for y in buf).strip()))
    return dom, final


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--audio", required=True)
    ap.add_argument("--source", required=True)
    ap.add_argument("--lang", default="en-IN")
    ap.add_argument("--out-dir", required=True)
    ap.add_argument("--cache", default="work/transcripts_cache.json")
    ap.add_argument("--ffmpeg", default=os.environ.get("FFMPEG", "ffmpeg"))
    ap.add_argument("--mode", default="transcribe")
    ap.add_argument("--max", type=float, default=18.0)
    ap.add_argument("--min", type=float, default=3.0)
    ap.add_argument("--reuse", action="store_true",
                    help="reuse existing job JSON (no API call)")
    args = ap.parse_args()

    jobout = os.path.join(args.out_dir, "_job")
    if args.reuse:
        jsons = sorted(glob.glob(os.path.join(jobout, "*.json")))
        print(f"reuse: {len(jsons)} cached job json(s)")
    else:
        jsons = run_job(args.audio, args.lang, jobout, mode=args.mode)
    if not jsons:
        print("No job output JSON found.")
        return
    data = json.load(open(jsons[0], encoding="utf-8"))
    entries = extract_entries(data)
    print(f"diarized entries: {len(entries)}")
    if not entries:
        print("TOP-LEVEL KEYS:", list(data.keys()) if isinstance(data, dict) else type(data))
        print(json.dumps(data, ensure_ascii=False)[:1500])
        return
    dom, clips = build_clips(entries, args.min, args.max)
    spk_count = len({e["speaker"] for e in entries})
    print(f"speakers={spk_count} dominant={dom} clips={len(clips)}")

    os.makedirs(args.out_dir, exist_ok=True)
    for old in glob.glob(os.path.join(args.out_dir, f"{args.source}_*.wav")):
        os.remove(old)
    cache = {}
    if os.path.exists(args.cache):
        cache = json.load(open(args.cache, encoding="utf-8"))
    total = 0.0
    for i, (a, b, text) in enumerate(clips, 1):
        name = f"{args.source}_{i:04d}.wav"
        out = os.path.join(args.out_dir, name)
        subprocess.run([args.ffmpeg, "-y", "-hide_banner", "-loglevel", "error",
                        "-ss", f"{a:.3f}", "-i", args.audio, "-t", f"{b-a:.3f}",
                        "-ac", "1", "-ar", "24000", out], check=True)
        cache[name] = {"transcript": text, "language_code": args.lang}
        total += b - a
    json.dump(cache, open(args.cache, "w", encoding="utf-8"), ensure_ascii=False)
    print(f"cut {len(clips)} clips, {total/60:.1f} min -> {args.out_dir}")
    print(f"transcripts cached for {len(clips)} clips")


if __name__ == "__main__":
    main()
