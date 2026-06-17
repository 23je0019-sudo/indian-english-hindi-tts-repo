"""Package curated clips into a HuggingFace audio dataset + dataset card.

Reads dataset_records.json (kept clips + transcripts + emotions) and
sources.json (attribution). Copies audio into an `audiofolder` layout,
writes metadata.csv / metadata.jsonl, generates README.md (dataset card),
and optionally pushes to the Hub.

Usage:
    python scripts/build_dataset.py --records work/dataset_records.json \
        --segments-root work/segments --out dataset \
        [--push --repo <user>/<name> --token <hf_token>]
"""
import argparse
import csv
import json
import os
import shutil
import sys
from collections import Counter

HERE = os.path.dirname(os.path.abspath(__file__))


def load(path, default=None):
    if os.path.exists(path):
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    return default


def lang_short(code):
    return "hi" if code.startswith("hi") else "en"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--records", default="work/dataset_records.json")
    ap.add_argument("--segments-root", default="work/segments")
    ap.add_argument("--sources", default=os.path.join(HERE, "sources.json"))
    ap.add_argument("--out", default="dataset")
    ap.add_argument("--push", action="store_true")
    ap.add_argument("--repo", default=None)
    ap.add_argument("--token", default=os.environ.get("HF_TOKEN"))
    args = ap.parse_args()

    records = load(args.records, [])
    sources = load(args.sources, {})
    audio_dir = os.path.join(args.out, "audio")
    if os.path.isdir(audio_dir):
        shutil.rmtree(audio_dir)
    os.makedirs(audio_dir, exist_ok=True)

    rows = []
    for r in records:
        src = sources.get(r["source"], {})
        clip = r["clip"]
        srcwav = os.path.join(args.segments_root, r["source"], clip)
        if not os.path.exists(srcwav):
            print(f"[skip-missing] {srcwav}")
            continue
        shutil.copy(srcwav, os.path.join(audio_dir, clip))
        rows.append({
            "file_name": f"audio/{clip}",
            "transcript": r.get("transcript", "").strip(),
            "emotion": r.get("emotion", "neutral"),
            "language": r.get("language", src.get("language", "")),
            "speaker": src.get("speaker", ""),
            "speaker_gender": src.get("speaker_gender", ""),
            "style": src.get("style", ""),
            "duration": round(r.get("dur") or 0, 2),
            "snr_db": r.get("snr"),
            "source_url": src.get("url", ""),
            "license": src.get("license", ""),
        })

    # write metadata.csv (audiofolder) + jsonl
    cols = ["file_name", "transcript", "emotion", "language", "speaker",
            "speaker_gender", "style", "duration", "snr_db",
            "source_url", "license"]
    with open(os.path.join(args.out, "metadata.csv"), "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=cols)
        w.writeheader()
        w.writerows(rows)

    # stats
    total_min = sum(r["duration"] for r in rows) / 60.0
    by_lang = Counter()
    for r in rows:
        by_lang[lang_short(r["language"])] += r["duration"] / 60.0
    emo = Counter(r["emotion"] for r in rows)
    emo_by_lang = {"hi": Counter(), "en": Counter()}
    for r in rows:
        emo_by_lang[lang_short(r["language"])][r["emotion"]] += 1
    speakers = sorted({r["speaker"] for r in rows if r["speaker"]})

    write_card(args.out, rows, total_min, by_lang, emo, emo_by_lang, speakers)
    print(f"Packaged {len(rows)} clips, {total_min:.1f} min -> {args.out}")
    print(f"  by language (min): " + ", ".join(f"{k}={v:.1f}" for k, v in by_lang.items()))
    print(f"  emotions: " + ", ".join(f"{k}={v}" for k, v in emo.most_common()))

    if args.push:
        if not args.repo or not args.token:
            print("ERROR: --push needs --repo and --token (or HF_TOKEN).")
            sys.exit(1)
        from huggingface_hub import HfApi, create_repo
        create_repo(args.repo, repo_type="dataset", token=args.token,
                    exist_ok=True, private=False)
        HfApi(token=args.token).upload_folder(
            folder_path=args.out, repo_id=args.repo, repo_type="dataset",
            commit_message="Add Indian English + Hindi TTS dataset")
        print(f"Pushed (public) -> https://huggingface.co/datasets/{args.repo}")


def write_card(out, rows, total_min, by_lang, emo, emo_by_lang, speakers):
    n = len(rows)
    emo_rows = "\n".join(
        f"| {e} | {emo_by_lang['hi'].get(e,0)} | {emo_by_lang['en'].get(e,0)} | {c} |"
        for e, c in emo.most_common())
    src_lines = "\n".join(
        f"- **{s}**" for s in speakers)
    card = f"""---
license: other
language:
- hi
- en
task_categories:
- text-to-speech
- automatic-speech-recognition
tags:
- audio
- speech
- tts
- indian-languages
- hindi
- indian-english
- emotion
pretty_name: Indian English + Hindi TTS Dataset (emotion-tagged)
size_categories:
- n<1K
---

# Indian English + Hindi TTS Dataset (emotion-tagged)

A curated, single-speaker-per-clip speech dataset for **Text-to-Speech** research,
covering **Indian English** and **Hindi**. Every clip is sourced from YouTube,
transcribed with **Sarvam Saaras v3**, and **emotion-tagged via acoustic cues + a Sarvam LLM**.

- **Total:** {n} clips, **{total_min:.1f} minutes**
- **Hindi:** {by_lang.get('hi',0):.1f} min &nbsp;|&nbsp; **Indian English:** {by_lang.get('en',0):.1f} min
- **Audio:** mono, 24 kHz, 16-bit WAV
- **Single speaker per clip**, clean (no background music / overlapping speakers)

## Schema
| field | description |
|---|---|
| `audio` | the waveform (24 kHz mono) |
| `transcript` | source-language transcript (Sarvam Saaras v3, `mode=transcribe`) |
| `emotion` | style/emotion label (acoustic cues + Sarvam LLM; 8-label taxonomy) |
| `language` | `hi-IN` or `en-IN` |
| `speaker` | source speaker |
| `speaker_gender` | speaker gender |
| `style` | content style |
| `duration` | seconds |
| `snr_db` | estimated SNR (QC) |
| `source_url` | original YouTube URL |
| `license` | per-clip source license |

## Emotion distribution
| emotion | hi | en | total |
|---|---|---|---|
{emo_rows}

## Speakers / sources
{src_lines}

## How it was built
1. **Source vetting** — candidate YouTube channels were probed and rejected when they
   turned out to be AI two-host "audiobooks", laughter-heavy standup, or skits with
   background music. Only genuine, clean, single-human narration was kept.
2. **Download & segment** — `yt-dlp` + `ffmpeg silencedetect` cut audio at natural
   pauses into <=18s sub-clips.
3. **QC** — per-clip SNR / clipping / silence metrics auto-flag bad clips.
4. **Diarization** — Sarvam Batch API extracted a single speaker's turns from a
   2-speaker podcast.
5. **Transcription** — Saaras v3 (`mode=transcribe`, source language), kept clips only,
   cached (never billed twice).
6. **Merge** — consecutive clean sub-clips merged into ~30-50s clips by re-cutting one
   continuous span from the source; transcripts concatenated (no extra ASR).
7. **Emotion** — auto-tagged via acoustic energy/dynamics + a Sarvam LLM (8-label
   taxonomy). A custom **offline audition tool** (in the repo) supports human
   keep/reject + emotion refinement.
8. **Packaging** — attributed and published here.

See the project repository for the full pipeline, scripts, and an iteration log.

## Intended use & limitations
- Intended for **research / educational** TTS and ASR experimentation.
- Audio is sourced from YouTube; rights remain with the original creators
  (per-clip `license` + `source_url` are included for attribution).
- Emotion labels are **auto-generated** (acoustic cues + LLM) and may be imperfect;
  treat as weak supervision, refine with the audition tool if needed.
"""
    with open(os.path.join(out, "README.md"), "w", encoding="utf-8") as f:
        f.write(card)


if __name__ == "__main__":
    main()
