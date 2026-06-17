"""Reusable Sarvam API client (frugal: minimal calls, built-in retry).

Endpoints used:
  - Speech-to-Text (sync, <=30s): POST /speech-to-text  (Saaras v3, mode=transcribe)
  - Chat completion:               POST /v1/chat/completions

Auth header: `api-subscription-key`. Key is read from env SARVAM_API_KEY,
falling back to the repo-root .env file (which is gitignored).

CLI:
  python scripts/sarvam_common.py <file_or_dir ...>   # transcribe wavs (<=30s)
"""
import os
import sys
import time
import json
import glob

import requests

API_BASE = os.environ.get("SARVAM_API_BASE_URL", "https://api.sarvam.ai").rstrip("/")
_REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def get_key() -> str:
    k = os.environ.get("SARVAM_API_KEY")
    if k:
        return k.strip()
    envp = os.path.join(_REPO_ROOT, ".env")
    if os.path.exists(envp):
        with open(envp, encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if line.startswith("SARVAM_API_KEY="):
                    return line.split("=", 1)[1].strip().strip('"').strip("'")
    raise RuntimeError("SARVAM_API_KEY not found (env or .env)")


def _headers() -> dict:
    return {"api-subscription-key": get_key()}


def transcribe(path: str, language_code: str | None = None,
               model: str = "saaras:v3", mode: str = "transcribe",
               retries: int = 4) -> dict:
    """Transcribe a <=30s audio file. Returns the parsed JSON response."""
    url = f"{API_BASE}/speech-to-text"
    data = {"model": model, "mode": mode}
    if language_code:
        data["language_code"] = language_code
    last = None
    for attempt in range(retries):
        try:
            with open(path, "rb") as fh:
                files = {"file": (os.path.basename(path), fh, "audio/wav")}
                r = requests.post(url, headers=_headers(), data=data,
                                  files=files, timeout=180)
            if r.status_code == 200:
                return r.json()
            if r.status_code in (429, 503):
                last = f"{r.status_code}: {r.text[:200]}"
                time.sleep(2 * (attempt + 1))
                continue
            raise RuntimeError(f"STT {r.status_code}: {r.text[:300]}")
        except requests.RequestException as e:
            last = str(e)
            time.sleep(2 * (attempt + 1))
    raise RuntimeError(f"STT failed after {retries} retries: {last}")


def chat(messages: list, model: str = "sarvam-30b", temperature: float = 0.2,
         max_tokens: int | None = None, retries: int = 4,
         reasoning_effort: str | None = None, timeout: int = 120) -> str:
    """Chat completion. Returns the assistant message text."""
    url = f"{API_BASE}/v1/chat/completions"
    payload = {"model": model, "messages": messages, "temperature": temperature}
    if max_tokens:
        payload["max_tokens"] = max_tokens
    if reasoning_effort:
        payload["reasoning_effort"] = reasoning_effort
    headers = dict(_headers())
    headers["Content-Type"] = "application/json"
    last = None
    for attempt in range(retries):
        try:
            r = requests.post(url, headers=headers, json=payload, timeout=timeout)
            if r.status_code == 200:
                return r.json()["choices"][0]["message"]["content"]
            if r.status_code in (429, 503):
                last = f"{r.status_code}: {r.text[:200]}"
                time.sleep(2 * (attempt + 1))
                continue
            raise RuntimeError(f"chat {r.status_code}: {r.text[:300]}")
        except requests.RequestException as e:
            last = str(e)
            time.sleep(2 * (attempt + 1))
    raise RuntimeError(f"chat failed after {retries} retries: {last}")


def _lang_from_name(base: str) -> str | None:
    if base.startswith("hi_") or base.startswith("hi-"):
        return "hi-IN"
    if base.startswith("en_") or base.startswith("en-"):
        return "en-IN"
    return None


def _cli():
    args = sys.argv[1:]
    paths = []
    for a in args:
        if os.path.isdir(a):
            paths += sorted(glob.glob(os.path.join(a, "*.wav")))
        else:
            paths.append(a)
    out = []
    for p in paths:
        base = os.path.basename(p)
        lang = _lang_from_name(base)
        try:
            res = transcribe(p, language_code=lang)
            tr = res.get("transcript", "")
            lc = res.get("language_code")
            out.append({"file": base, "language_code": lc,
                        "transcript": tr, "chars": len(tr)})
            print(f"[OK] {base}  lang={lc}  chars={len(tr)}")
        except Exception as e:  # noqa
            out.append({"file": base, "error": str(e)})
            print(f"[ERR] {base}: {e}")
    if paths:
        d = os.path.dirname(paths[0]) or "."
        with open(os.path.join(d, "transcripts_test.json"), "w", encoding="utf-8") as f:
            json.dump(out, f, ensure_ascii=False, indent=2)
        with open(os.path.join(d, "transcripts_test.md"), "w", encoding="utf-8") as f:
            for o in out:
                f.write(f"### {o['file']}  (lang={o.get('language_code')})\n\n")
                f.write((o.get("transcript") or o.get("error", "")) + "\n\n")
        print("\nWrote transcripts_test.json / .md")


if __name__ == "__main__":
    _cli()
