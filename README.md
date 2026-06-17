# Indian English + Hindi TTS Dataset — pipeline & curation

A small, **quality-first** pipeline that builds a clean, **single-speaker**,
**emotion-tagged** Text-to-Speech dataset (~60 min: Indian English + Hindi) from
YouTube, using **Sarvam APIs** (Saaras v3 ASR, Batch diarization) for transcription
and speaker separation.

- 🤗 **Dataset:** https://huggingface.co/datasets/Abhi29112005/sarvam-indian-eng-hin-tts
- 📄 **Report:** [`docs/REPORT.pdf`](docs/REPORT.pdf) — pipeline, iterations, decisions.
- 📝 **Iteration log:** [`docs/quality-iteration-log.md`](docs/quality-iteration-log.md)

> **This was treated as a data-curation problem, not a scripting problem.** The interesting
> work is in *rejecting* bad sources (AI two-host "audiobooks", laughter-heavy standup,
> music-laden skits, 2-speaker podcasts) and keeping only clean, single-human narration —
> verified by **listening to every clip**.

## Pipeline
```
YouTube ──yt-dlp──▶ raw audio ──ffmpeg loudnorm──▶ working WAV (mono 24 kHz)
   ├─ ffmpeg silencedetect ─▶ segment at natural pauses (≤18 s sub-clips)
   ├─ audio_qc.py ──────────▶ per-clip SNR / clipping / silence (auto-flag)
   ├─ review.html ──────────▶ HUMAN audition: keep/reject + tag emotion by ear
   ├─ Sarvam Saaras v3 ─────▶ transcribe sub-clips (cached, source language)
   ├─ merge_clips.py ───────▶ merge into ~30–50 s clips (reuse transcripts, natural audio)
   ├─ Sarvam Batch diarize ─▶ extract one speaker's turns from a 2-speaker podcast
   └─ build_dataset.py ─────▶ metadata + dataset card ─▶ push to HuggingFace
```

## Scripts
| script | what it does |
|---|---|
| `scripts/audio_qc.py` | per-clip QC metrics (SNR, clipping, silence) — no API |
| `scripts/segment.py` | silence-based segmentation into clean ≤18 s clips |
| `scripts/build_audition.py` | generates the offline audition+tagging tool (`review.html`) |
| `scripts/sarvam_common.py` | Sarvam client (Saaras v3 transcribe, chat) + key loading |
| `scripts/transcribe_keepers.py` | transcribes only kept clips, **caches** every result |
| `scripts/diarize.py` | Sarvam Batch diarization → single-speaker clips (+ transcripts) |
| `scripts/build_dataset.py` | packages audio+metadata, writes the card, pushes to the Hub |
| `scripts/sources.json` | per-source attribution (speaker, URL, license) |

## Reproduce
```bash
# env (Python 3.12 via uv) + local ffmpeg; Sarvam key in .env (gitignored)
python scripts/segment.py work/raw_wav/<id>.wav work/segments/<id> <id>
python scripts/build_audition.py work/segments/review.html work/segments/<id>
#   -> open review.html, curate by ear, Export decisions_*.json
python scripts/transcribe_keepers.py --decisions decisions_hi.json decisions_en.json
python scripts/diarize.py --audio work/raw/<chunk>.wav --source <id> --lang en-IN --out-dir work/segments/<id>
python scripts/build_dataset.py --push --repo <user>/<name> --token <hf_token>
```

## Sources (final)
- **Hindi:** Sandeep Maheshwari — solo seminar monologue (clean, expressive, no music).
- **Indian English:** pronabesh das — Satyajit Ray story narration (CC-BY); Raj Shamani
  podcast — single speaker extracted via **diarization**.

## Credit discipline (Sarvam, ₹100 budget)
Transcription runs **only on kept clips** and is **cached** (never billed twice).
Segmentation, QC, and the entire audition are free/local. Source vetting was done by
listening on YouTube, not by spending ASR on rejects. Diarization returns transcripts,
so diarized clips cost no extra ASR.

## Layout
```
scripts/   pipeline code
docs/      REPORT + iteration log
dataset/   packaged audio + metadata.csv + dataset card (generated)
work/      intermediate audio (gitignored)
```

_Audio is sourced from YouTube for research/education; per-clip `source_url` + `license`
are included for attribution._
