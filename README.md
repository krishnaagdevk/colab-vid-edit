# RavenEdge AI Video Editor (Colab + Free Gemini)

[![Open In Colab](https://colab.research.google.com/assets/colab-badge.svg)](https://colab.research.google.com/)

Automated short-video editing pipeline for talking-head clips (`9:16`, `1:1`, or `16:9`). Runs on **Google Colab's free T4 GPU** + **Google Gemini's free tier (`gemini-2.5-flash`)** + FFmpeg + `faster-whisper` + Pillow/ASS:
- Removes dead air, pauses, false starts, and retakes
- Tone-maps HDR (HLG/PQ) phone footage to Rec.709
- Adds word-by-word animated captions, punch-in framing, pills, punch titles, and the RavenEdge logo watermark & end card
- Generates original background music + SFX and normalizes audio to `-14 LUFS`

## How to Use in Google Colab (Zero Setup)

1. Click the **Open in Colab** badge above (or go to [colab.research.google.com](https://colab.research.google.com/)), select the **GitHub** tab, paste this repository's GitHub URL, and open **`colab_runner.ipynb`**.
2. Turn on free GPU: **Runtime → Change runtime type → T4 GPU** *(CPU `libx264` fallback is automatic if no GPU is selected)*.
3. Run the **Keep-Alive** cell (prevents Colab from disconnecting during long renders).
4. Run **Cell 1 — One-Click Setup** (self-extracts/loads the repo, installs FFmpeg + dependencies, checks GPU).
5. Run **Cell 2 — Input Configuration**:
   - Upload your video(s) directly (or mount Google Drive).
   - Paste your free `GEMINI_API_KEY` from [Google AI Studio](https://aistudio.google.com/) (or save it in Colab Secrets). *(Optional—works automatically with the built-in rule-based planner too.)*
   - Edit the simple prompt in `INLINE_INSTRUCTIONS` (or supply `instructions.md`).
6. Run **Cell 3 — Edit, Render & Export** to transcribe, plan with Gemini, render, run QC, and download your finished video.

## Repository Structure

```text
ravenedge-video-editor/
├── colab_runner.ipynb       # Self-contained 1-click Google Colab notebook
├── make_colab_runner.py     # Generator script for colab_runner.ipynb
├── requirements.txt         # Python dependencies
├── instructions.example.md  # Example editing prompt / instructions
├── src/
│   ├── __init__.py
│   ├── engine.py            # Core FFmpeg, Whisper, Gemini/Claude/rule-based planner, render & QC
│   └── keep_alive.py        # Python background keep-alive + JS/bookmarklet helper
├── assets/
│   └── ravenedge-logo.svg   # Default RavenEdge vector logo
└── tests/
    └── test_pipeline.py     # Offline self-test suite
```

## Local Testing

```bash
pip install -r requirements.txt
python tests/test_pipeline.py
```
