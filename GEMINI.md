# RavenEdge Video Editing Agent Instructions

When editing any video in this repository (including via Google Colab Gemini chat):

1. **Read `EDITING_PLAYBOOK.md` and `assets/brand-kit.md` first.** Follow every rule on pacing, framing, captions, logo placement, theme colors, audio/music ducking, and QC.
2. **Use `src/engine.py`**, do not re-implement FFmpeg/Whisper pipelines from scratch unless customizing an overlay.
3. **Never modify raw input files.** Write all outputs to `exports/` (or `WORK/exports/`) with a new filename.
4. **Default theme:** `green` (`#12965A` / `#3DE08A` / `#06100B` / `#F7F5F2`) unless the user asks for `red`.
5. **Default brand:** **RavenEdge** (`assets/ravenedge-logo.svg`). Always fix ASR misspellings (`revenue`, `Raven Edge`, `Ravanesh` → `RavenEdge`).
6. **Mandatory QC:** After rendering, verify resolution/fps/duration (`ffprobe`), loudness (`-14 LUFS`, true peak `< -1 dBTP`), and inspect the generated `*_qc.jpg` contact sheet to confirm no graphic covers the face or mouth.
