# Brand Kit — "Signal Red" Editing Profile

**Status: PENDING APPROVAL — not yet applied to any edit.**

Derived from the two reference clips in `reference/` (12 Dec 2026). This is an original system: it takes the measured dynamics from the references and states them as reusable rules, it does not copy their content.

## Evidence base

| Metric | Ref 1 — "Like a $1,000 Editor" | Ref 2 — "Made This Edit" |
|---|---|---|
| Canvas | 720×1280 @ 25 fps, 20.9 s | 720×1280 @ 60 fps, 11.9 s |
| Speech | 75 words / 20.86 s = **216 WPM** | none — music bed only |
| Pauses | 8 gaps > 0.25 s, 1 gap > 0.5 s, max 0.60 s | n/a |
| Visual change events | 6 in 20.9 s → **~3.5 s cadence** | 4 in 11.9 s → **~3 s cadence** |
| Integrated loudness | **−17.8 LUFS**, LRA 2.2 LU, −2.3 dBTP | **−18.0 LUFS**, LRA 4.1 LU, −1.0 dBTP |
| Type | Heavy grotesque, sentence case; white + red active word; large red punch word | Heavy grotesque, all caps; white + orange accent, black pills |
| Placement | Captions flank the face at ~44–50 % height; punch word centred at ~76 % | Two stacked pills top-centre |
| Grade | Crushed blacks, warm key, deep red background, cool lens reflection | Warm wood/amber + teal-green screen glow, high contrast |

## 1. Canvas and typography

- **Master:** 1080×1920 @ 30 fps, 8-bit Rec.709. Review/delivery downscale 720×1280.
- **Caption face:** Inter Tight / Archivo Black, weight 800–900 (fallback Arial Black).
- **Case:** captions in sentence case (first word capitalised, rest lowercase). Punch words and badges ALL CAPS.
- **Sizes at 1080 width:** caption 81 px (7.5 %), line-height 0.95, tracking −2 %; punch word 150 px (14 %), tracking −3 %; badge 28 px (2.6 %), tracking +4 %.
- **Safe area:** action 10 %, title 20 %. Never place text outside it.

## 2. Caption system

- **Default placement:** split flanking — left block x 4–30 %, right block x 70–96 %, y 44–52 % of frame height. Max 2 lines per side, 4–6 words per line.
- **Punch placement:** centred, y 74–82 % of frame height, one word only, visible ≥ 0.5 s.
- **Active word:** #E23B2E Signal Red while spoken; all other words #F7F5F2 Paper White. Add a 1 px #0A0708 halo for legibility.
- The switch is driven by the word `start` timestamp from Whisper; a 60 ms ramp to 1.06× scale, then settle.

## 3. Palette

| Role | Hex | Use |
|---|---|---|
| Ink | `#0A0708` | near-black warm background, text halo |
| Signal Red | `#E23B2E` | active word, punch words, primary accent |
| Ember | `#F26A21` | icons, badge accent, practical light |
| Paper | `#F7F5F2` | caption body, badge headline |
| Slate | `#1F1D1D` | pill backgrounds, UI cards |
| Screen Teal | `#2FBF8F` | monitor/screen glow in grade |

## 4. Cut and pacing rules

- **Filler-pause removal threshold:** cut silences ≥ **0.25 s**; keep 80–120 ms of room tone on each side of a cut so it does not feel clipped. Pauses under 0.25 s are left alone.
- **Cut cadence:** average **3 s** between visual changes (range 2.5–3.5 s). Hard cuts at word boundaries; no crossfades for sentence-level cuts.
- **Audio continuity:** 2-frame J/L handle — video cuts on the word, audio continues through it.
- **Target speech rate:** ~200–220 WPM. If a passage runs below 180 WPM, tighten rather than padding with graphics.

## 5. Punch-in

- **Scale:** **1.15×** on keyword punches — measured ~1.17× on the reference face. Hard ceiling 1.20×.
- **Motion:** ease-out cubic, 0.45–0.7 s hold, return on the following word.
- **Anchor:** face centre at x 50 %, y 38 % of frame.
- **Triggers:** superlatives, numbers/prices, negations, and the single most important word in the sentence.

## 6. Motion graphics and overlays

- **Pills:** Slate background, 18 px radius @1080, 12 px padding, Ember asterisk icon, Paper bold caps.
- **UI cards:** `#2A2626`, 24 px radius, shadow `0 8px 24px rgba(0,0,0,.55)`. Screen-record cards fan ±6° in the upper third (y 14–34 %).
- **Text pops:** scale 0.86 → 1.0 spring, 220 ms, 4 % overshoot; hold ≥ 0.5 s.
- **Lower thirds:** no full-width bars. Use a compact pill plus a centred punch word.
- Max two graphic elements on screen at once; captions always win z-order.

## 7. Sound design

- **Whoosh** on card/screen-record entry: −18 dBFS, 180 ms, lowpass 8 kHz → 1.2 kHz.
- **Pop** on active-word switch: −20 dBFS, 80 ms, click 1.2 kHz → 400 Hz.
- **Sub hit** on a big punch word: −14 dBFS, 300 ms, 60 Hz thump.
- Never stack SFX under continuous speech except exactly on a cut point.

## 8. Audio mix

- **Voice:** −17.5 LUFS integrated, true peak ≤ −2 dBTP, LRA 2–3 LU (references measured −17.8/−18.0 LUFS, 2.2/4.1 LU).
- **Music bed:** duck **−16 dB** relative to voice during speech; 120 ms attack, 300 ms release. Under-voice bed ≈ −34 to −38 LUFS.
- **Room tone:** −50 dBFS to fill removed pauses.
- Final pass uses `loudnorm` with the targets above.

## 9. Colour grade

- Crush blacks: lift −2, gamma 0, gain +3; contrast +18.
- Saturation +12 overall, red channel +25, orange +20.
- Warm key 3200–3800 K on skin; cool fill in shadows; teal-green practical on screens.
- Vignette 12 %, grain 5 %. Keep skin midtones intact; do not clip the Signal Red accent.

## 10. Tool mapping

- **FFmpeg** — silence detection, slice/concat, loudnorm, final H.264 render.
- **Whisper (faster-whisper / whisper.cpp)** — word timestamps drive caption highlighting and cut points.
- **Remotion** — kinetic captions, punch words, UI-card compositions.
- **HyperFrames** — styled overlays, pills, lower thirds, card renders.

---

**Approval:** Required before this profile is used for any real edit. Nothing has been applied yet.
