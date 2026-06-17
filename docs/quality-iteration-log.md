# Quality & Iteration Log

> Running log of curation decisions, quality findings, and iterations.
> This is the raw material for the final PDF report.

## 0. Setup
- Pipeline runs locally on Windows. Python 3.12 venv (via `uv`); Sarvam = cloud (no local ML).
- Tools: `yt-dlp` (download), local static `ffmpeg` 8.1.1 (segment/convert), Sarvam APIs (ASR `saaras:v3`, diarization, LLM emotion), HuggingFace `datasets` (publish).

## 1. Language choice
- Second language = **Hindi** (most clean single-speaker content; candidate can judge quality).

## 2. Licensing strategy
- Decision: **Hybrid** — prefer Creative Commons / public-domain; use top-quality Standard-license clips only when CC quality is insufficient; document source URL + license per clip.
- Rationale: cleanest single-speaker content on YouTube is often Standard-License; pure-CC pool is smaller/lower quality. Transparency in the dataset card mitigates risk.

## 3. Source discovery
- Verified yt-dlp can read YouTube `license` field -> CC-BY filter works (`&sp=EgIwAQ%3D%3D`).
- **Hindi (CC-BY): "Aaj Ki Kahani"** -- 40+ classic-literature audiobooks (Premchand, Manto, R.K. Narayan, Ismat Chughtai, Renu). Single narrator (consistent voice), 10-23 min each, strong emotional range. Primary Hindi source.
- **Indian English (CC-BY):**
  - NPTEL (`nptelhrd`) -- clean single-professor lectures -> formal/neutral.
  - pronabesh das -- Satyajit Ray story narration -> expressive.
  - CC English expressive pool is thin -> may add 1 top-quality Standard-license source.
- **Excluded / suspicious:** "Learn English"/"book review" channels -- likely AI/TTS voices (unfit for a TTS *training* set). To verify by listening.

## 4. API choices & credit budget (Sarvam, Rs 100 free credits)
- STT endpoint: `POST https://api.sarvam.ai/speech-to-text`, header `api-subscription-key`, multipart (`model`, `mode`, `language_code`, `file`).
- Model: **Saaras v3** (`model="saaras:v3"`, `mode="transcribe"`) -> transcript in the ORIGINAL language (Saarika v2.5 is being deprecated). `mode="translate"` would force English -> NOT used.
- Diarization is via a **batch** API (timestamps + speaker labels). Plan: use it as single-speaker QC / intrusion detection on representative slices, not on every minute (cost control).
- Pricing: STT Rs 30/hr (Rs 0.5/min); STT+diarization Rs 45/hr; LLM ~free (Rs 2.5-16 / 1M tok).
- Budget plan: segment locally (ffmpeg, free) -> sync transcribe curated clips (~60-85 min => Rs 30-43) -> diarization spot-checks (~Rs 10) -> LLM emotion tags (~Rs 2). Cache every result; never re-transcribe the same clip.

## 5. Sample audition (listen-to-your-data)
- Downloaded ~90s mid-video samples (mono 24kHz WAV) for human listening + objective QC.
- Objective QC (scripts/audio_qc.py):
  - Hindi (Aaj Ki Kahani) usnekahatha / boodhikaki: SNR ~60/59 dB, RMS -18.9/-19.8 dBFS, clip 0% -> **studio-clean, well levelled**.
  - en NPTEL: SNR 34 dB, RMS -28.4 (quiet), 39% silence (lecture pauses) -> clean but quiet.
  - en pronabesh: SNR 31 dB, RMS -34.3 (**very quiet**) -> needs loudness normalization.
- Decision: all clips will be loudness-normalized to a common target (e.g. -20 LUFS) at packaging.
- _Listening verdict (speaker count / music / human-vs-AI / clarity): TBD from candidate._

## 6. Iterations

### Iteration 1 - REJECTED primary Hindi source "Aaj Ki Kahani" (critical catch)
- Symptom: QC SNR suspiciously high (~60 dB, artificially clean). Transcribing two samples revealed a **two-speaker Q&A/discussion** structure, NOT single-narrator audiobook:
  - boodhikaki: "...yah ek bahut hi shaandaar sawaal hai. dekhiye... achha, matlab wo sirf niyamon se darti thi? haan." (questioner + explainer)
  - usnekahatha: "ye log apna hausla kaise banaye rakhte hain? ... are waah, kya baat hai." (question + reaction)
- Diagnosis: despite titles ("Hindi Audiobook | Classic Literature"), content is a **two-host conversational discussion, almost certainly AI-generated** (NotebookLM-style). Unfit for a TTS training set: (a) violates single-speaker, (b) training TTS on synthetic TTS audio is invalid.
- Lesson: titles/metadata lie; transcript + ear + acoustic signature (too-clean SNR) catch it. **Verify EVERY source by transcript before bulk download.**
- Action: drop Aaj Ki Kahani; find a genuine single-HUMAN-narrator Hindi source (prefer older uploads / named human narrator). English (NPTEL human lecture + pronabesh das human story narration) provisionally PASS - transcripts read as coherent single voice; confirm by ear.

### Iteration 2 - Hindi pivot to expressive single-speakers + segmentation tuning
- Candidate raised a sharp emotion concern: plain narration => flat tags (weak dataset). Pivoted Hindi to expressive single-speakers: **Anubhav Bassi + Zakir Khan** (storytelling comedy). Rejected Bhuvan Bam (background music/SFX under speech) and Harsh Beniwal (multi-actor skits); dropped Amish (flat) per candidate.
- Reality from the data: standup has constant crowd noise => few true silences; first segmentation hard-cut mid-sentence (every clip pinned at the 21.5s max). Tuned silencedetect to the crowd-noise floor: -35dB found 59 pauses vs -26dB 122. Re-segmented at -26dB / 0.2s, max 18s, target 11s => Bassi 56 clips (mean 12.8s, natural cuts), Zakir 57 clips.
- QC: comedy is hot (peaks ~0 dBFS, slight clipping 0.01-0.29%) with crowd ambiance (SNR ~21-27 dB) - less clean than studio narration. Cleanliness now hinges on per-clip audition.
- Built an **offline audition tool** (scripts/build_audition.py -> review.html): play each clip, keep/reject, tag emotion by ear, auto-flag bad clips, live kept-minutes, export decisions.json. Zero credits. This is the human curation gate ("listen to your data").

### Iteration 3 - Standup REJECTED after audition (background laughter)
- Candidate auditioned the 113 Bassi+Zakir clips and found MOST contain audience laughter overlapping the speech => not clean single-speaker. This confirms the QC crowd-noise signal (SNR ~21-27 dB). Standup is not feasible for a clean TTS set.
- Decision: pivot to **narration** (no live audience). Candidate suggested checking creator channels (BB Ki Vines, Ashish Chanchlani, Harsh Beniwal) and Beer Biceps Hindi videos.
- Engineering note: skit channels (BB/Ashish/Harsh) carry background music + SFX + multi-character voices => likely fail "clean single-speaker". Solo monologue/podcast (Beer Biceps) is the more promising lead. Verifying by probe (no credits, candidate judges by ear).

### Iteration 4 - Landed on clean expressive narration (Sandeep + pronabesh + Raj via diarization)
- Hindi -> **Sandeep Maheshwari** solo seminars: famous, human, NO music, single speaker, genuinely expressive (calm->intense). Candidate listened and approved ("clear voice, expressive, perfect").
- English -> **pronabesh das** (Satyajit Ray story narration, CC-BY) + **Raj Shamani podcast**. The podcast is 2-speaker, so we used **Sarvam Batch diarization** to extract only the dominant speaker's clean turns (SNR 30-50 dB; it correctly isolated Raj - "my viewers..."). This satisfies the brief's diarization requirement and gives famous, expressive English.
- Rejected with evidence: Bhuvan Bam/Ashish/Harsh (music + multi-actor), Beer Biceps/Raj *podcasts* as-is (2-speaker), NPTEL (zero-emotion lecture), flat audiobook narration, AI "Voice 3.0" story channels.

### Iteration 5 - Clip length: merged short clips into ~30-50s (reviewer feedback)
- First segmentation produced 5-18s clips. Candidate flagged that tiny fragments make a "noisy" dataset and the brief implies ~30s / ~1min samples.
- Fix WITHOUT re-spending ASR credits: cut at natural pauses into <=18s **sub-clips** (transcribed via Saaras v3's 30s REST limit), then **merge consecutive kept sub-clips** by re-cutting ONE continuous span from the source (natural pauses intact) and **concatenating the already-paid-for transcripts**. Result: ~82 clips averaging ~42s, single-speaker, clean. Zero extra ASR.
