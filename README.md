# RavenEdge AI Video Editor (Colab + Free Gemini)

Self-contained, automated short-video editing pipeline for talking-head clips (`9:16`, `1:1`, or `16:9`). Uses **Google Colab's free T4 GPU** + **Google Gemini's free tier (`gemini-2.5-flash`)** + FFmpeg + `faster-whisper` + Pillow/ASS to remove dead air/retakes, tone-map HDR footage, add word-by-word animated captions, punch-in framing, pills/punch titles, RavenEdge logo watermark & end card, synthesized music + SFX, and `-14 LUFS` loudness normalization.

## 1. Push This Repo to Your GitHub

Because the "Open in Colab" URL points to a real GitHub repository, push this folder (`ravenedge-video-editor/`) to your own GitHub account first:

```bash
cd ravenedge-video-editor
git remote add origin https://github.com/<YOUR_GITHUB_USERNAME>/ravenedge-video-editor.git
git push -u origin main
```

Then replace `<YOUR_GITHUB_USERNAME>` in the badge below (or open `colab_runner.ipynb` directly in [Google Colab](https://colab.research.google.com/) via **File → Upload notebook** or **GitHub** tab):

[![Open In Colab](https://colab.research.google.com/assets/colab-badge.svg)](https://colab.research.google.com/github/<YOUR_GITHUB_USERNAME>/ravenedge-video-editor/blob/main/colab_runner.ipynb)

## 2. How to Run in Google Colab (Free Tier)

1. **Enable Free GPU:** In Colab, go to **Runtime → Change runtime type → T4 GPU** (CPU `libx264` fallback is automatic if no GPU is selected).
2. **Get a Free Gemini API Key:** Create a free key at [Google AI Studio](https://aistudio.google.com/). Add it as `GEMINI_API_KEY` in Colab's **Secrets** panel (key icon on the left) or paste it into `GEMINI_API_KEY` in **Cell 2**.
3. **Run the Keep-Alive Cell (Optional for long videos):** Starts a Python background heartbeat + injects/prints the JS keep-alive script to prevent idle disconnects.
4. **Run Cell 1 — One-Click Setup:** Enter your `REPO_URL` (`https://github.com/<YOUR_GITHUB_USERNAME>/ravenedge-video-editor.git`) and run. It clones the repo, installs Python dependencies (`faster-whisper`, `google-genai`, etc.), installs FFmpeg (`zscale`, `ass`, `tonemap`), `librsvg2-bin`, and `ArchivoBlack-Regular.ttf`, and verifies GPU/CPU encoding.
5. **Run Cell 2 — Input Configuration:**
   - Choose `INPUT_MODE`: `upload` (direct browser upload), `drive_mount` (read from `MyDrive/VideoEditor/raw`), or `path`.
   - Write a simple prompt in `INLINE_INSTRUCTIONS` (or point `INSTRUCTIONS_FILE` to your `instructions.md`). Example:
     ```text
     theme: green
     brand: RavenEdge
     Prompt for Gemini: Make a fast-paced reel, cut pauses and retakes, highlight key words, and add a RavenEdge end card.
     ```
   - *(Without a `GEMINI_API_KEY`, the built-in rule-based planner + `instructions.md` parser still runs automatically.)*
6. **Run Cell 3 — Edit, Render & Export:** Transcribes with `faster-whisper`, generates the edit plan with `gemini-2.5-flash`, displays the storyboard, renders the video(s), runs `ffprobe` + `ebur128` QC + contact sheet preview, and downloads/saves the final MP4.

## Repository Structure

```text
ravenedge-video-editor/
├── colab_runner.ipynb       # One-click Google Colab notebook (Keep-Alive, Setup, Input, Render)
├── make_colab_runner.py     # Generator script for colab_runner.ipynb
├── requirements.txt         # Python dependencies
├── instructions.example.md  # Example custom editing instructions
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
