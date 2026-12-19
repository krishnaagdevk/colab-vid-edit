# RavenEdge AI Video Editor (Colab + Gemini)

[![Open In Colab](https://colab.research.google.com/assets/colab-badge.svg)](https://colab.research.google.com/)

Self-contained short-video editing pipeline for talking-head & YouTube clips (`9:16`, `1:1`, or `16:9`). Runs on **Google Colab's free T4 GPU** using `src/engine.py` (FFmpeg + `faster-whisper` + Pillow/ASS) and our **RavenEdge Editing Playbook** (`EDITING_PLAYBOOK.md` + `GEMINI.md`).

---

## Option A — Edit Using Google Colab's Built-in Gemini Chat (Recommended)

1. Open [colab.research.google.com](https://colab.research.google.com/), create a new notebook, and turn on **Runtime → Change runtime type → T4 GPU**.
2. Clone your GitHub repo and install dependencies in the first cell:
   ```bash
   !git clone <YOUR_GITHUB_REPO_URL> /content/vid-editor
   !pip install -q -r /content/vid-editor/requirements.txt
   !apt-get install -y -qq librsvg2-bin
   ```
3. Upload your video (e.g. `my_video.mp4`) into `/content/vid-editor/raw/` (using Colab's left **Files** panel or Google Drive).
4. Open **Colab's Gemini Chat sidebar** and paste this prompt:
   > Read `/content/vid-editor/GEMINI.md`, `/content/vid-editor/EDITING_PLAYBOOK.md`, and `/content/vid-editor/assets/brand-kit.md`. Edit `/content/vid-editor/raw/my_video.mp4` using `/content/vid-editor/src/engine.py` in the **green** theme with the **RavenEdge** logo (`assets/ravenedge-logo.svg`). Show me the cut list and storyboard first, then render `9:16` at `-14 LUFS`, run `qc()`, and show the contact sheet.

Because `GEMINI.md`, `EDITING_PLAYBOOK.md`, `AGENTS.md`, and `assets/brand-kit.md` are right inside the repo, Colab's Gemini will follow the exact non-generic RavenEdge rules (pause/retake removal, contiguous zoom cuts, safe caption placement, green theme tokens, logo watermark + end card, `-18 dB` music ducking, and `-14 LUFS` QC).

---

## Option B — One-Click Notebook (`colab_runner.ipynb`)

1. Open [colab.research.google.com](https://colab.research.google.com/) → **GitHub** tab → paste this repo's URL → open **`colab_runner.ipynb`**.
2. Turn on **Runtime → Change runtime type → T4 GPU**.
3. Run the **Keep-Alive** cell → **Cell 1 (Setup)** → **Cell 2 (Upload video + optional free `GEMINI_API_KEY` + prompt)** → **Cell 3 (Edit, Render & Download)**.

---

## Repository Structure

```text
ravenedge-video-editor/
├── GEMINI.md                # Direct instructions for Colab Gemini / coding agents
├── AGENTS.md                # Repo-level agent rules
├── EDITING_PLAYBOOK.md      # Exact cut, framing, caption, logo, music & QC playbook
├── README.md                # Setup & Colab Gemini usage guide
├── colab_runner.ipynb       # Self-contained 1-click Google Colab notebook
├── make_colab_runner.py     # Generator script for colab_runner.ipynb
├── requirements.txt         # Python dependencies (Python 3.12+ / Colab compatible)
├── instructions.example.md  # Example custom editing prompt
├── src/
│   ├── __init__.py
│   ├── engine.py            # Core FFmpeg, Whisper, Gemini/Claude/rule-based planner, render & QC
│   └── keep_alive.py        # Python background keep-alive + JS/bookmarklet helper
├── assets/
│   ├── ravenedge-logo.svg   # Default RavenEdge vector logo
│   └── brand-kit.md         # Brand kit reference
└── tests/
    └── test_pipeline.py     # Offline self-test suite
```

## Local Testing

```bash
pip install -r requirements.txt
python tests/test_pipeline.py
```
