# Push instructions (run on your PERSONAL device)

Your office account can't host public repos, so the final push happens on your
personal machine. Two artifacts to publish: the **GitHub repo** and the
**HuggingFace dataset**.

> ⚠️ **Before transferring:** delete `.env` (it holds the Sarvam API key). It is
> gitignored so it won't be pushed, but don't copy it to other machines.

## A. Publish the GitHub repo
The repo is provided as a single **git bundle**: `indian-english-hindi-tts.bundle` (all commits,
**no secrets, no audio** — small). On your personal device:

```bash
git clone indian-english-hindi-tts.bundle indian-english-hindi-tts-dataset
cd indian-english-hindi-tts-dataset
git branch -M main
# create an EMPTY public repo on your personal GitHub (no README/license), then:
git remote add origin https://github.com/<YOUR_USER>/<REPO_NAME>.git
git push -u origin main
```

(If you'd rather copy the folder instead of the bundle: delete `.env`, `.venv/`,
`tools/`, `work/` first, then `git remote add origin ... && git push -u origin main`.)

## B. Publish the HuggingFace dataset
The self-contained `dataset/` folder (audio + `metadata.csv` + `README.md` card)
is ready to push as a HuggingFace `audiofolder` dataset. **Folder upload** is used
(the Hub auto-detects the audiofolder — no local audio encoding needed).

```bash
pip install -U "huggingface_hub"
huggingface-cli login            # paste a WRITE token from hf.co/settings/tokens

# uploads the dataset/ contents to the repo root (auto-creates the public repo)
huggingface-cli upload <YOUR_USER>/<DATASET_NAME> dataset . --repo-type dataset
```

(Equivalently: `python scripts/build_dataset.py --push --repo <YOUR_USER>/<NAME> --token <hf_token>`.)

Then on the dataset page set visibility to **Public** (Settings → Visibility) if it
isn't already, and confirm the **dataset card** (README) rendered.

## C. Final submission checklist
- [x] HuggingFace dataset URL (public): https://huggingface.co/datasets/Abhi29112005/sarvam-indian-eng-hin-tts
- [ ] GitHub repo URL (public) — push this repo (step A)
- [x] `docs/REPORT.pdf` (the report)

Everything is reproducible from `README.md` and `scripts/`.
