# Building a Clean, Emotion-Tagged TTS Dataset for Indian English + Hindi

**Author:** Abhinav · **Tooling:** Sarvam APIs (Saaras v3 ASR, Batch diarization, LLM), yt-dlp, ffmpeg, HuggingFace `datasets`

**Dataset:** https://huggingface.co/datasets/Abhi29112005/sarvam-indian-eng-hin-tts

> This report documents *how* the dataset was built, the **iterations** that improved
> its quality, what worked and what didn't, and the judgment calls made along the way.
> The headline: **this was treated as a data-curation problem, not a scripting problem.**

---

## 1. What was built

A **public HuggingFace dataset** of **~56 minutes** of clean, single-speaker
speech — **~28.8 min Hindi** + **~26.8 min Indian English** — where every clip has:

- clean, single-speaker audio (mono, 24 kHz, 16-bit WAV),
- an accurate **transcript** (Sarvam Saaras v3, source language), and
- a **human-tagged emotion/style** label (tagged by ear).

Plus the full pipeline (this repo) and a running **iteration log**.

### Pipeline at a glance
```
YouTube ──yt-dlp──▶ raw audio ──ffmpeg loudnorm──▶ working WAV (mono 24k)
   │
   ├─ ffmpeg silencedetect ─▶ segment at natural pauses (≤18 s clips)
   ├─ audio_qc.py ──────────▶ per-clip SNR / clipping / silence (auto-flag)
   ├─ review.html ──────────▶ HUMAN audition: listen, keep/reject, tag emotion
   ├─ Sarvam Saaras v3 ─────▶ transcribe sub-clips (≤30s, cached, source language)
   ├─ merge_clips.py ───────▶ merge consecutive sub-clips into ~30–50s clips (reuse transcripts)
   ├─ Sarvam Batch diarize ─▶ extract single-speaker turns from a 2-speaker podcast
   ├─ Sarvam LLM ───────────▶ emotion/style tag (transcript + acoustic cues)
   └─ build_dataset.py ─────▶ metadata + dataset card ─▶ push to HuggingFace
```

Each stage is a small, inspectable script in `scripts/` (see `README.md`).

---

## 2. The core problem: *clean* vs *expressive* vs *single-speaker*

The hardest part was **source selection**, because three requirements pull against each other:

- **Clean** (no music, no overlapping speakers, low noise) ⇒ favours plain narration.
- **Expressive** (so emotion tags aren't all "neutral") ⇒ favours comedy / drama / podcasts.
- **Single-speaker** ⇒ rules out skits and interviews.

"Famous + expressive" content on YouTube almost always ships with **background music
and/or multiple speakers**. Most of the iteration below is about navigating this tension.

---

## 3. Iterations (how quality actually improved)

### Iteration 1 — Rejected an AI "audiobook" channel (caught via transcript)
The first Hindi candidate ("Aaj Ki Kahani") *looked* perfect — 40+ classic-literature
"audiobooks", single thumbnail voice. **QC flagged a tell: SNR ~60 dB — suspiciously
clean.** Transcribing a sample exposed the truth: the audio is a **two-host Q&A
discussion**, almost certainly **AI-generated** (NotebookLM-style):
> "...yah ek bahut hi shaandaar sawaal hai... achha, matlab wo sirf niyamon se darti thi? haan."

Two speakers + synthetic ⇒ unfit for a TTS *training* set. **Lesson: titles/metadata lie;
verify by transcript + ear + the acoustic signature (a too-clean SNR is a red flag).**

### Iteration 2 — Pivoted to expressive speakers; tuned segmentation to crowd noise
To avoid flat emotion, we moved to expressive single-speakers (Anubhav Bassi, Zakir
Khan — storytelling comedy). The **data immediately taught us something**: standup has
**constant crowd noise**, so the first segmentation found almost no silence and
hard-cut every clip mid-sentence at the 18 s cap. We measured the crowd-noise floor
(`silencedetect` at −35 dB found 59 pauses vs −26 dB found 122) and re-tuned the
threshold — clips then cut cleanly at natural pauses (mean ~12.8 s).

### Iteration 3 — Rejected standup after a full human audition (laughter)
Auditioning all 113 comedy clips, the **majority had audience laughter overlapping the
speech** — confirmed by the QC SNR (~21–27 dB) — so they fail "clean single-speaker."
We dropped standup entirely. *The audition tool earned its keep here.*

### Iteration 4 — Landed on clean expressive narration
- **Hindi → Sandeep Maheshwari** (solo seminar talks): famous, human, **no music**,
  single speaker, and genuinely expressive (calm → intense → emotional). The audience
  stays quiet (no laugh-track), so it's clean *and* expressive.
- **Indian English → pronabesh das** (Satyajit Ray story narration): clean, human,
  expressive single narrator (CC-BY licensed).
- For English variety we also used **Raj Shamani's podcast** — but a podcast is
  2-speaker, so we used **Sarvam Batch diarization** to extract only the dominant
  speaker's clean turns. (This is exactly what the diarization tool is for.)

Candidate suggestions that were investigated and **declined with evidence**: Bhuvan
Bam / Ashish Chanchlani / Harsh Beniwal (skits = music + multi-actor), Beer Biceps &
Raj Shamani *podcasts* (2-speaker — only usable via diarization), NPTEL (zero-emotion
lecture), flat audiobook narration.

---

## 4. Quality controls

**Objective (free, no API):** `audio_qc.py` computes per-clip duration, peak/RMS dBFS,
**clipping %**, an **SNR estimate**, and **silence %**, and auto-flags clips that are
clipped, low-SNR, too short/long, hot, or gappy.

**Subjective (the important one):** a purpose-built **offline audition tool**
(`build_audition.py` → `review.html`) plays every clip with its QC chips and supports
**keep/reject + emotion tagging by ear in one keypress**, with live "kept-minutes". This
tool drove the **source-level rejections** — it's what exposed the laughter problem in
the standup audio — and is shipped for per-clip human refinement.

**Emotion tagging:** tone is *acoustic*, so under the deadline the final labels are
produced **automatically** — coarse acoustic cues (energy, dynamics, brightness)
combined with a **Sarvam LLM** reading the transcript, mapped to an 8-label taxonomy
(this is the required "LLM calls" usage). It yields a varied, honest distribution
(serious/neutral/calm dominate, with genuine happy/excited/sad/angry/surprised). The
audition tool lets a human refine these by ear before submission.

---

## 5. Sarvam usage & credit discipline

The 100-credit budget was treated as scarce (per the brief).

- **ASR:** Saaras v3, `mode=transcribe` (source language). We deliberately *avoided*
  Saaras `translate` mode, which would have returned English for Hindi audio.
- **Frugality:** transcription runs **only on kept clips**, and every result is
  **cached** so no clip is ever billed twice. Segmentation, QC, and the entire audition
  are 100% free/local. Source vetting was done by *listening on YouTube*, not by burning
  ASR on rejects.
- **Diarization:** Sarvam **Batch API** (`with_diarization`) on a single podcast chunk
  to separate speakers — it returns transcripts too, so the diarized clips cost no extra
  ASR.
- **Estimated spend:** ~₹40 of the ₹100 free credits (transcription ₹27, diarization ₹7.5,
  sample tests ₹1, LLM emotion tagging ~₹4).

---

## 6. What worked / what didn't

**Worked**
- Transcript-based + acoustic detection of **AI / multi-speaker** sources (Iter 1).
- Tuning `silencedetect` to a measured noise floor instead of a guessed constant.
- The audition tool — fast human **source-level** curation (it caught the AI voices and
  the laughter that the metadata hid).
- Saaras v3 transcription quality on clean Indian English & Hindi.

**Didn't work / had to be abandoned**
- Standup comedy (laughter) and skit creators (music) — incompatible with "clean".
- Podcasts as-is (2-speaker) — only salvageable via diarization.
- Per-clip loudness normalization was avoided in favour of **source-level** loudnorm,
  which keeps levels consistent *across* clips of the same speaker.

---

## 7. Quality observations & decisions

- **Clip length ~30–50 s** (the brief's "30 s / 1 min" framing): clips are merged from
  natural-pause **sub-clips (≤18 s)** that were transcribed under Saaras v3's 30 s REST
  limit, then re-cut as **one continuous span from the source** — so transcripts are
  reused (no extra ASR) and the audio stays natural. Tiny 5–6 s fragments were rejected
  as too noisy for a useful dataset.
- **Format:** mono / 24 kHz / 16-bit, loudness-normalized at the source.
- **Single speaker per clip** is strictly enforced; the dataset spans a few clean
  speakers (one per source), which is ideal for TTS consistency.
- **Emotion distribution:** see the dataset card. Motivational/narration content skews
  toward neutral/serious/calm with genuine excited/happy/sad peaks — an honest,
  realistic distribution rather than a forced uniform one.

---

## 8. What I'd improve with more time

- **Word-level forced alignment** (e.g. MFA/WhisperX) for tighter clip boundaries and
  per-word timing.
- **Automatic music/laughter detection** (a small speech/music classifier) to pre-filter
  before human audition, raising yield on expressive sources.
- **Multi-annotator emotion labels** + an agreement score, and an acoustic
  emotion model to pre-suggest tags.
- **More speakers and a wider emotion balance** (target a fixed per-emotion minute quota).
- **Loudness/peak normalization audit** and de-clicking on the final clips.
- **Licensing:** lean fully CC / public-domain for redistribution safety.

---

## Appendix — reproduce
```
# 1. segment a source
python scripts/segment.py <wav> work/segments/<id> <id>
# 2. build the audition page, curate by ear, export decisions_*.json
python scripts/build_audition.py work/segments/review.html work/segments/<id> ...
# 3. transcribe keepers (cached)
python scripts/transcribe_keepers.py --decisions decisions_hi.json decisions_en.json
# 4. (optional) diarize a podcast chunk
python scripts/diarize.py --audio <chunk.wav> --source <id> --lang en-IN --out-dir work/segments/<id>
# 5. package + push
python scripts/build_dataset.py --push --repo <user>/<name> --token <hf_token>
```
