# RavenEdge Short-Video Editing Playbook (Google Colab Edition)

Follow these exact rules when editing a talking-head or YouTube clip using `src/engine.py` in Google Colab.

## 1. Output Spec
- **Vertical Shorts/Reels (`9:16`):** `1080×1920`, `30 fps`, H.264 + AAC, Rec.709 (`bt709`). Also supports `1:1` (`1080×1080`) and `16:9` (`1920×1080`).
- **Loudness:** `-14 LUFS` integrated (within ±1 LU), True Peak `< -1 dBTP`.
- **Safe Area:** Keep all captions and graphics above `y = 1540` (bottom 20%) and left of `x = 950` (right 12%) so platform UI never covers them.

## 2. Theme Tokens
| Token | `green` (default) | `red` | Use |
|---|---|---|---|
| `accent` | `#12965A` | `#E23B2E` | active-word highlight box, pill icon squares |
| `accent2` | `#3DE08A` | `#F26A21` | punch titles, end-card logo, accent text |
| `text` | `#F7F5F2` | `#F7F5F2` | captions, watermark logo, pill labels |
| `ink` | `#06100B` | `#0A0708` | shadows, end-card backdrop, vignette |
| `panel` | `#0C1C14` | `#1F1D1D` | pill backgrounds |

- Keep skin tones natural; the theme lives in graphics, not in a heavy color tint.
- For HDR (`arib-std-b67` / `smpte2084`) clips, `src/engine.py` automatically applies `zscale` + `tonemap=hable` to Rec.709.

## 3. Cut & Pacing Rules
- **Remove:** leading/trailing dead air, pauses `>= 0.35 s` (keep ~60–80 ms room tone on each side so words never clip), false starts (*"but wait"*), fillers (*"um"*, *"uh"*, *"bro"*), and retakes (keep the last/best take).
- **Keep:** short dramatic pauses (~0.4 s) before a payoff word (e.g. *"sorted"*).
- **Visual cadence:** aim for `2.5–3.5 s` between visual changes. Split long continuous takes into contiguous pieces with different zoom levels (`1.00×` ↔ `1.12×` ↔ `1.04×` ↔ `1.15×`, never above `1.20×`).
- **Zoom anchor:** anchor near the top/upper-center of the head so tight shots do not push the head under top graphics.

## 4. Transcription & Brand Spelling
- Use `faster-whisper` (`small.en` or `large-v3` on T4 GPU) with `word_timestamps=True`, `condition_on_previous_text=False`, and `initial_prompt` containing `RavenEdge` and key domain terms.
- Always fix ASR misspellings of **RavenEdge** (`revenue`, `Raven Edge`, `Ravanesh` → `RavenEdge`).
- Hinglish / mixed-language speech: keep the speaker's natural words; never translate unless asked.

## 5. Graphics, Captions & RavenEdge Logo
- **Captions:** `2–4` words per chunk (never `> 5`), placed below the chin/chest (`~y=1310` on `1080×1920`), active word highlighted in `accent` (`#12965A`), `1` keyword emphasized per chunk. Never cover the mouth or face.
- **Logo watermark:** `assets/ravenedge-logo.svg` placed top-center (`~top 6%`) in white (`#F7F5F2`) during speech.
- **Pills & Punch titles:**
  - Use **pills** for service lists or 3–4 item checklists (pop in on the exact spoken word, wrapped rows above head).
  - Use **punch titles** (1–2 short lines, big `accent2` keyword) only for the 2–4 strongest moments (e.g. *"LOSING"*, *"24×7"*, *"SORTED ✓"*).
  - **Max on screen at once:** Logo watermark + 1 graphic group (pills OR punch title, never both) + captions.
- **End card (last `2.4 s`):** freeze & blur the last frame with dark `ink` overlay, large `#3DE08A` RavenEdge logo, 2-line headline (e.g. *"Let's grow / smarter."*), and outlined services pill.

## 6. Music & SFX
- Synthesize original 112 BPM music via `src/engine.py` (no copyrighted downloads) unless the user provides a track.
- **Level:** `-18 dB` under voice during speech, ramping up to `-7 dB` on the end card.
- **Structure:** sparse/calm during the hook/problem, riser into the **drop** at the payoff line, full beat through the CTA, final chord on the end card.
- **SFX:** subtle whoosh on cuts, pop on pills, sub hit on the biggest punch words.

## 7. Mandatory Quality Control
Run `engine.qc(video_path, cfg)` after rendering and check:
1. Resolution, `30 fps`, H.264 + AAC, expected duration.
2. Integrated loudness near `-14 LUFS` (within ±1 LU), true peak `< -1 dBTP`.
3. Inspect `*_qc.jpg` contact sheet: no graphic overlaps face/mouth, logo is clean, colors match the chosen theme.
