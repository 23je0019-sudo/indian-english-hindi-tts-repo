"""Transcribe kept clips (from audition decisions) with Sarvam Saaras v3.

Frugal + resumable: caches every transcript so a clip is never sent twice.
Language is inferred from the source prefix (hi_* -> hi-IN, en_* -> en-IN).

Usage:
    python scripts/transcribe_keepers.py --decisions D1.json [D2.json ...] \
        --segments-root work/segments --out work/dataset_records.json \
        --cache work/transcripts_cache.json
"""
import argparse
import json
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import sarvam_common  # noqa: E402


def lang_of(source):
    return "hi-IN" if source[:2] == "hi" else "en-IN"


def load_json(path, default):
    if os.path.exists(path):
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    return default


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--decisions", nargs="+", required=True)
    ap.add_argument("--segments-root", default="work/segments")
    ap.add_argument("--out", default="work/dataset_records.json")
    ap.add_argument("--cache", default="work/transcripts_cache.json")
    ap.add_argument("--sleep", type=float, default=0.3)
    args = ap.parse_args()

    cache = load_json(args.cache, {})
    decisions = []
    for d in args.decisions:
        decisions += load_json(d, [])

    # de-dupe by clip, keep only kept==True
    seen = {}
    for e in decisions:
        if e.get("keep"):
            seen[e["clip"]] = e
    kept = list(seen.values())

    records = []
    done = 0
    billed_s = 0.0
    for e in kept:
        clip = e["clip"]
        source = e["source"]
        wav = os.path.join(args.segments_root, source, clip)
        if not os.path.exists(wav):
            print(f"[skip-missing] {wav}")
            continue
        lang = lang_of(source)
        if clip in cache:
            res = cache[clip]
        else:
            try:
                res = sarvam_common.transcribe(wav, language_code=lang)
            except Exception as ex:  # noqa
                print(f"[ERR] {clip}: {ex}")
                continue
            cache[clip] = res
            billed_s += e.get("dur", 0) or 0
            with open(args.cache, "w", encoding="utf-8") as f:
                json.dump(cache, f, ensure_ascii=False)
            time.sleep(args.sleep)
            done += 1
            if done % 10 == 0:
                print(f"  transcribed {done} new...")
        records.append({
            "clip": clip,
            "source": source,
            "language": lang,
            "emotion": e.get("emotion", "neutral"),
            "note": e.get("note", ""),
            "dur": e.get("dur"),
            "snr": e.get("snr"),
            "transcript": (res.get("transcript", "") if isinstance(res, dict) else ""),
            "lang_detected": (res.get("language_code") if isinstance(res, dict) else None),
        })

    with open(args.out, "w", encoding="utf-8") as f:
        json.dump(records, f, ensure_ascii=False, indent=2)

    tot_min = sum((r["dur"] or 0) for r in records) / 60.0
    by_lang = {}
    for r in records:
        by_lang[r["language"]] = by_lang.get(r["language"], 0) + (r["dur"] or 0) / 60.0
    print(f"\nKept+transcribed: {len(records)} clips, {tot_min:.1f} min total")
    for k, v in by_lang.items():
        print(f"  {k}: {v:.1f} min")
    print(f"New API minutes this run: {billed_s/60:.1f}  (~Rs {billed_s/3600*30:.2f})")
    print(f"Records -> {args.out}")


if __name__ == "__main__":
    main()
