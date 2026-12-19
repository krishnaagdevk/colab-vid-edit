"""Generate colab_runner.ipynb for the consolidated RavenEdge AI Video Editor repo."""
import base64
import json
import os

HERE = os.path.dirname(os.path.abspath(__file__))


def _b64(rel_path):
    with open(os.path.join(HERE, rel_path), "rb") as f:
        return base64.b64encode(f.read()).decode("ascii")


INTRO = """# RavenEdge AI Video Editor — One-Click Colab Runner

Run the cells below in order (or **Runtime → Run all**):
1. **Keep-Alive** — prevents Colab idle disconnects during long renders.
2. **Cell 1 — One-Click Setup** — sets up the editor, detects GPU (`h264_nvenc` with `libx264` CPU fallback), and installs FFmpeg + Python packages.
3. **Cell 2 — Input Configuration** — upload your video(s) (or mount Google Drive), add your free `GEMINI_API_KEY`, and write a simple prompt.
4. **Cell 3 — Edit, Render & Export** — runs Gemini AI planning, rendering, QC, and downloads/saves the final video."""

KEEP_ALIVE_CELL = """#@title Keep-Alive (Prevent Colab Session Timeout)
import threading, time

JS_KEEP_ALIVE = r\"\"\"(function() {
    'use strict';
    if (window.__colabKeepAliveActive) return;
    window.__colabKeepAliveActive = true;
    setInterval(() => {
        const connectBtn = document.querySelector("#top-toolbar > colab-connect-button")
            ?.shadowRoot?.querySelector("#connect");
        if (connectBtn) {
            console.log("Colab Keep-Alive: Clicking connect button");
            connectBtn.click();
        }
    }, 60000); // Runs every 60 seconds
    console.log("Colab Keep-Alive: Started (60s interval)");
})();\"\"\"

def _python_keep_alive(interval=60):
    tick = 0
    while True:
        time.sleep(interval)
        tick += 1
        if tick % 5 == 0:
            print(f"[Keep-Alive] Runtime active ({tick * interval // 60}m elapsed)", flush=True)

if not any(t.name == "colab-keep-alive" for t in threading.enumerate()):
    threading.Thread(target=_python_keep_alive, daemon=True, name="colab-keep-alive").start()
    print("Python background keep-alive thread started.")
else:
    print("Python background keep-alive thread already running.")

try:
    from IPython.display import Javascript, display
    display(Javascript(JS_KEEP_ALIVE))
    print("Injected JS keep-alive into cell output.")
except Exception:
    pass

bookmarklet = "javascript:" + " ".join(line.strip() for line in JS_KEEP_ALIVE.splitlines())
print("\\nIf Colab's iframe sandbox blocks access to #top-toolbar, paste this into DevTools Console (F12) or save as a browser bookmarklet:\\n")
print(bookmarklet)"""

def build_setup_cell():
    bundle = {
        "requirements.txt": _b64("requirements.txt"),
        "src/__init__.py": _b64("src/__init__.py"),
        "src/engine.py": _b64("src/engine.py"),
        "src/keep_alive.py": _b64("src/keep_alive.py"),
        "assets/ravenedge-logo.svg": _b64("assets/ravenedge-logo.svg"),
    }
    bundle_json = json.dumps(bundle)
    return f"""#@title Cell 1 — One-Click Setup
REPO_URL = "" #@param {{type:"string"}}
REPO_DIR = "/content/ravenedge-video-editor" #@param {{type:"string"}}

import base64, json, os, shutil, subprocess, sys, tarfile, urllib.request

if os.path.exists(os.path.join(os.getcwd(), "src", "engine.py")):
    REPO_DIR = os.getcwd()
elif REPO_URL.strip():
    if not os.path.exists(os.path.join(REPO_DIR, ".git")):
        subprocess.run(["git", "clone", REPO_URL.strip(), REPO_DIR], check=True)
    else:
        subprocess.run(["git", "-C", REPO_DIR, "pull", "--ff-only"], check=False)
elif not os.path.exists(os.path.join(REPO_DIR, "src", "engine.py")):
    # Self-extract bundled repo files so Colab works immediately with zero configuration
    _BUNDLE = json.loads({bundle_json!r})
    for rel, b64 in _BUNDLE.items():
        dst = os.path.join(REPO_DIR, rel)
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        with open(dst, "wb") as f:
            f.write(base64.b64decode(b64))

if REPO_DIR not in sys.path:
    sys.path.insert(0, REPO_DIR)

req = os.path.join(REPO_DIR, "requirements.txt")
subprocess.run([sys.executable, "-m", "pip", "install", "-q", "-r", req], check=True)

if not shutil.which("rsvg-convert"):
    subprocess.run(["apt-get", "update", "-qq"], check=False)
    subprocess.run(["apt-get", "install", "-y", "-qq", "librsvg2-bin"], check=False)

def _has_filters(exe):
    if not shutil.which(exe):
        return False
    out = subprocess.run([exe, "-hide_banner", "-filters"], capture_output=True, text=True).stdout
    return " zscale " in out and " ass " in out and " tonemap " in out

ffmpeg_dir = None
if os.path.exists("/content/ffbin/ffmpeg"):
    ffmpeg_dir = "/content/ffbin"
elif not _has_filters("ffmpeg"):
    print("Installing static FFmpeg with zscale/ass/tonemap...")
    name = "ffmpeg-n7.1-latest-linux64-gpl-7.1.tar.xz"
    archive = "/content/" + name
    urllib.request.urlretrieve("https://github.com/BtbN/FFmpeg-Builds/releases/download/latest/" + name, archive)
    os.makedirs("/content/ffbin", exist_ok=True)
    with tarfile.open(archive) as tar:
        for member in tar.getmembers():
            base = os.path.basename(member.name)
            if base in ("ffmpeg", "ffprobe") and member.isfile():
                with tar.extractfile(member) as src, open("/content/ffbin/" + base, "wb") as dst:
                    shutil.copyfileobj(src, dst)
                os.chmod("/content/ffbin/" + base, 0o755)
    ffmpeg_dir = "/content/ffbin"

font_path = "/content/ArchivoBlack-Regular.ttf"
if not os.path.exists(font_path):
    try:
        urllib.request.urlretrieve("https://raw.githubusercontent.com/google/fonts/main/ofl/archivoblack/ArchivoBlack-Regular.ttf", font_path)
    except Exception:
        font_path = None

from src import engine as E
cfg = E.default_cfg(
    DRIVE_ROOT="/content/drive/MyDrive/VideoEditor" if os.path.exists("/content/drive/MyDrive") else "/content/VideoEditor",
    WORK="/content/work",
    FFMPEG_DIR=ffmpeg_dir,
    FONT=font_path,
)
E.finish_setup(cfg)

gpu = subprocess.run("nvidia-smi --query-gpu=name --format=csv,noheader", shell=True, capture_output=True, text=True)
print("GPU:", gpu.stdout.strip() if gpu.returncode == 0 else "none (CPU libx264 fallback active)")
print("Setup complete.")"""

CELL_2_INPUT = """#@title Cell 2 — Input Configuration
INPUT_MODE = "upload" #@param ["upload", "drive_mount", "path"]
VIDEO_PATH = "" #@param {type:"string"}
DRIVE_ROOT = "/content/drive/MyDrive/VideoEditor" #@param {type:"string"}
OUTPUTS = "9:16" #@param {type:"string"}
WHISPER_MODEL = "small.en" #@param ["large-v3", "medium", "small", "small.en"]
LANGUAGE = "en" #@param ["en", "hi", "auto"]
GEMINI_MODEL = "gemini-2.5-flash" #@param ["gemini-2.5-flash", "gemini-2.5-pro", "gemini-2.0-flash"]
GEMINI_API_KEY = "" #@param {type:"string"}
INSTRUCTIONS_FILE = "" #@param {type:"string"}
INLINE_INSTRUCTIONS = \"\"\"theme: green
brand: RavenEdge
outputs: 9:16
lufs: -14
headline: Let's grow
accent: smarter.
tagline: WEBSITES · APPS · SOFTWARE · AI · AUTOMATION
fixes: revenue -> RavenEdge, Raven Edge -> RavenEdge, Ravanesh -> RavenEdge

Prompt for Gemini: Edit this talking-head video into a tight, engaging green-themed short for RavenEdge. Remove dead air, pauses, false starts, and retakes. Highlight key words in captions, add punch titles and service pills where helpful, and finish with a 2.4s RavenEdge end card.\"\"\" #@param {type:"string"}

import glob, os, shutil

if GEMINI_API_KEY.strip():
    os.environ["GEMINI_API_KEY"] = GEMINI_API_KEY.strip()
cfg["GEMINI_MODEL"] = GEMINI_MODEL

if INPUT_MODE == "drive_mount":
    from google.colab import drive
    drive.mount("/content/drive")
    cfg["DRIVE_ROOT"] = DRIVE_ROOT
else:
    cfg["DRIVE_ROOT"] = "/content/VideoEditor"

cfg["OUTPUTS"] = OUTPUTS
cfg["WHISPER_MODEL"] = WHISPER_MODEL
cfg["LANGUAGE"] = LANGUAGE
E.make_folders(cfg)

raw_dir = E.p(cfg, "raw")
if INPUT_MODE == "upload":
    from google.colab import files
    print("Select one or more video files to upload...")
    uploaded = files.upload()
    for fname, data in uploaded.items():
        with open(os.path.join(raw_dir, os.path.basename(fname)), "wb") as f:
            f.write(data)
elif INPUT_MODE == "path":
    assert VIDEO_PATH and os.path.exists(VIDEO_PATH), f"Video not found: {VIDEO_PATH}"
    shutil.copy(VIDEO_PATH, os.path.join(raw_dir, os.path.basename(VIDEO_PATH)))

instructions_text = INLINE_INSTRUCTIONS.strip()
if INSTRUCTIONS_FILE and os.path.exists(INSTRUCTIONS_FILE):
    with open(INSTRUCTIONS_FILE, encoding="utf-8") as f:
        instructions_text = f.read()

# Save instructions into skills/ so the AI planner also sees them when ANTHROPIC_API_KEY is set
if instructions_text:
    E.write_text(E.p(cfg, "skills", "instructions.md"), instructions_text)

clips_found = E.files_in(raw_dir, E.VIDEO_EXT)
print(f"Configured {len(clips_found)} clip(s) in {raw_dir}:", [os.path.basename(x) for x in clips_found])"""

CELL_3_RENDER = """#@title Cell 3 — Edit, Render & Export
import gc, os
from IPython.display import display, Image as Picture, Video

clips = E.ingest(cfg)
print(f"[1/5] Ingested {len(clips)} clip(s). Transcribing...")
words = E.transcribe_all(cfg, clips)
gc.collect()

print("[2/5] Analyzing reference clips (if any)...")
refs = E.analyze_references(cfg)

print("[3/5] Building edit plan...")
plan, warnings = E.plan_stage(cfg, words, clips, refs, notes=instructions_text, replan=True)
if instructions_text:
    plan = E.apply_instructions(cfg, plan, words, instructions_text)
    E.write_json(E.p(cfg, "exports", "plan.json"), plan)

tl = E.build_timeline(plan, words, clips, cfg)
rows = E.storyboard(plan, words, tl.segs, cfg["FPS"])
try:
    import pandas
    display(pandas.DataFrame(rows))
except ImportError:
    for r in rows:
        print(r)

print(f"[4/5] Rendering outputs ({cfg['OUTPUTS']}) using {cfg['ENCODER'][0]}...")
outputs = []
for aspect in [a.strip() for a in cfg["OUTPUTS"].split(",") if a.strip()]:
    if aspect not in E.SIZES:
        print("Skipping unknown aspect:", aspect)
        continue
    out = E.render(cfg, plan, words, clips, aspect)
    outputs.append(out)
    print("  Saved:", out["video"])

print("[5/5] Running QC...")
results = [E.qc(o["video"], cfg) for o in outputs]
E.write_text(E.p(cfg, "exports", "report.txt"), "\\n".join(r["text"] for r in results) + "\\n")
for r in results:
    print(r["text"])
    display(Picture(filename=r["sheet"], width=720))

if outputs:
    display(Video(outputs[0]["video"], embed=True, width=320))
    if INPUT_MODE != "drive_mount":
        try:
            from google.colab import files
            files.download(outputs[0]["video"])
        except Exception as err:
            print("Auto-download skipped:", err)"""


def cell(kind, source):
    c = {"cell_type": kind, "metadata": {}, "source": source.splitlines(keepends=True)}
    if kind == "code":
        c.update(execution_count=None, outputs=[])
        if source.startswith("#@title"):
            c["metadata"] = {"cellView": "form"}
    return c


def build():
    cells = [
        cell("markdown", INTRO),
        cell("code", KEEP_ALIVE_CELL),
        cell("code", build_setup_cell()),
        cell("code", CELL_2_INPUT),
        cell("code", CELL_3_RENDER),
    ]
    return {
        "nbformat": 4,
        "nbformat_minor": 0,
        "cells": cells,
        "metadata": {
            "accelerator": "GPU",
            "colab": {"provenance": []},
            "kernelspec": {"name": "python3", "display_name": "Python 3"},
        },
    }


if __name__ == "__main__":
    out = os.path.join(HERE, "colab_runner.ipynb")
    with open(out, "w", encoding="utf-8", newline="\n") as f:
        json.dump(build(), f, indent=1, ensure_ascii=False)
    print("wrote", out)
