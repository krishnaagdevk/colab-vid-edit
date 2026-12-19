# RavenEdge AI Video Editor (Colab-Ready)

[![Open In Colab](https://colab.research.google.com/assets/colab-badge.svg)](https://colab.research.google.com/github/YOUR_ORG/ravenedge-video-editor/blob/main/colab_runner.ipynb)

Self-contained, automated short-video editing pipeline for talking-head clips (vertical `9:16`, square `1:1`, or landscape `16:9`). Removes dead air and retakes, tone-maps HDR (HLG/PQ) footage to Rec.709, adds word-by-word animated captions, punch-in framing, pills/punch titles, RavenEdge logo watermark & end card, synthesized background music + SFX, and `-14 LUFS` loudness normalization.

## Repository Structure

```text
ravenedge-video-editor/
├── colab_runner.ipynb       # One-click Google Colab notebook (Setup, Input, Render, Keep-Alive)
├── make_colab_runner.py     # Generator script for colab_runner.ipynb
├── requirements.txt         # Python dependencies
├── instructions.example.md  # Example custom editing instructions
├── src/
│   ├── __init__.py
│   ├── engine.py            # Core editing, transcription, planning, rendering & QC engine
│   └── keep_alive.py        # Python background keep-alive + JS/bookmarklet helper
├── assets/
│   └── ravenedge-logo.svg   # Default RavenEdge vector logo
└── tests/
    └── test_pipeline.py     # Offline self-test suite (logic, notebook, zoom, smoke render)
```

## Quick Start on Google Colab

1. Click the **Open in Colab** badge above (after pushing this repo to GitHub and replacing `YOUR_ORG` in the badge URL).
2. Enable GPU in Colab: **Runtime → Change runtime type → T4 GPU** (CPU `libx264` fallback is automatic if no GPU is attached).
3. Run the **Keep-Alive** cell first so long renders do not disconnect.
4. Run **Cell 1 — One-Click Setup** to install FFmpeg (`zscale`/`ass`/`tonemap`), `librsvg2-bin`, fonts, and Python packages.
5. Run **Cell 2 — Input Configuration** to upload your video(s) (or mount Google Drive) and supply `instructions.md` or inline instructions.
6. Run **Cell 3 — Edit, Render & Export** to generate the storyboard, render the video(s), run QC (`ffprobe` + `ebur128` + contact sheet), and download/save the result.

## Free AI Planning (Google Gemini Free Tier)

1. Get a free API key from [Google AI Studio](https://aistudio.google.com/) (`GEMINI_API_KEY`).
2. Either add `GEMINI_API_KEY` in Colab's **Secrets** panel (key icon on the left) or paste it into `GEMINI_API_KEY` in **Cell 2**.
3. Uses `gemini-2.5-flash` (free tier) to plan cuts, captions, zooms, pills, and punch titles from your transcript and `instructions.md`.
4. Without any API key, the built-in rule-based planner + `instructions.md` parser still runs everything automatically (silence removal, green/red theme, RavenEdge logo, captions, music/SFX, and `-14 LUFS` loudness).

## Local Testing

```bash
pip install -r requirements.txt
python tests/test_pipeline.py
```
