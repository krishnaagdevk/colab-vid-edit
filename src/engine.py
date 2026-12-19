# ENGINE
"""All editing logic. Paste-safe: no notebook magics. Heavy imports are lazy."""
import base64, glob, hashlib, json, math, os, re, shutil, subprocess, wave
import numpy as np
from PIL import Image, ImageDraw, ImageFont

FFMPEG, FFPROBE = "ffmpeg", "ffprobe"
SR = 48000
SIZES = {"9:16": (1080, 1920), "1:1": (1080, 1080), "16:9": (1920, 1080)}
VIDEO_EXT = (".mp4", ".mov", ".m4v", ".mkv", ".webm", ".avi")
AUDIO_EXT = (".mp3", ".wav", ".m4a", ".aac", ".flac", ".ogg")
IMAGE_EXT = (".png", ".jpg", ".jpeg", ".webp")
FOLDERS = ("raw", "reference", "skills", "brand", "brand/fonts", "music", "broll", "exports", "exports/_cache")
RED_STYLE = {"accent": "#E23B2E", "accent2": "#F26A21", "text": "#F7F5F2", "ink": "#0A0708", "panel": "#1F1D1D"}
GREEN_STYLE = {"accent": "#12965A", "accent2": "#3DE08A", "text": "#F7F5F2", "ink": "#06100B", "panel": "#0C1C14"}
THEMES = {"red": RED_STYLE, "green": GREEN_STYLE}
REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEFAULT_LOGO = os.path.join(REPO_ROOT, "assets", "ravenedge-logo.svg")
ZOOM_CYCLE = [1.0, 1.08, 1.14, 1.04, 1.0, 1.12]
HDR_VF = ("zscale=t=linear:npl=203,format=gbrpf32le,zscale=p=bt709,tonemap=hable:desat=0,"
          "zscale=t=bt709:m=bt709:r=tv,format=yuv420p")
BT709 = ["-color_primaries", "bt709", "-color_trc", "bt709", "-colorspace", "bt709"]


def resolve_font(font=None):
    if font and os.path.exists(font):
        return font
    candidates = [
        "/content/ArchivoBlack-Regular.ttf",
        os.path.join(REPO_ROOT, "assets", "ArchivoBlack-Regular.ttf"),
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
        "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
        "C:/Windows/Fonts/ariblk.ttf",
        "C:/Windows/Fonts/arialbd.ttf",
    ]
    return next((c for c in candidates if os.path.exists(c)), None)


def default_cfg(**over):
    cfg = dict(DRIVE_ROOT="/content/drive/MyDrive/VideoEditor", OUTPUTS="9:16,1:1,16:9",
               WHISPER_MODEL="large-v3", LANGUAGE="en", GEMINI_MODEL="gemini-2.5-flash",
               LLM_MODEL="claude-sonnet-4-20250514", FPS=30,
               TARGET_LUFS=-14.0, MAX_GAP=0.35, OUTRO=2.4, THEME="green",
               GRADE_VF="eq=contrast=1.06:saturation=0.96:gamma=1.04,unsharp=5:5:0.4",
               WORK="/content/work", FONT=None, ENCODER=None, FFMPEG_DIR=None)
    cfg.update(over)
    if not cfg.get("FONT"):
        cfg["FONT"] = resolve_font()
    return cfg


def p(cfg, *parts):
    return os.path.join(cfg["DRIVE_ROOT"], *parts)


def make_folders(cfg):
    for d in FOLDERS:
        os.makedirs(p(cfg, d), exist_ok=True)
    os.makedirs(cfg["WORK"], exist_ok=True)


def files_in(folder, exts=None):
    return sorted(f for f in glob.glob(os.path.join(glob.escape(folder), "*"))
                  if os.path.isfile(f) and (not exts or f.lower().endswith(exts)))


def read_json(path, default=None):
    if not os.path.exists(path):
        return default
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def write_text(path, text):
    with open(path, "w", encoding="utf-8") as f:
        f.write(text)


def write_json(path, data):
    write_text(path, json.dumps(data, indent=1, ensure_ascii=False))


# ---------- ffmpeg ----------
def sh(args, cwd=None):
    r = subprocess.run([str(a) for a in args], cwd=cwd, capture_output=True)
    r.stderr = r.stderr.decode("utf-8", "replace")
    if r.returncode:
        raise RuntimeError(f"{os.path.basename(str(args[0]))} failed:\n{r.stderr[-3000:]}")
    return r


def ff(*args, cwd=None):
    return sh([FFMPEG, "-y", "-hide_banner", "-v", "error", *args], cwd=cwd)


def probe(path):
    out = sh([FFPROBE, "-v", "error", "-show_streams", "-show_format", "-of", "json", path]).stdout
    d = json.loads(out)
    v = next((s for s in d["streams"] if s["codec_type"] == "video"), None)
    if v is None:
        raise ValueError(f"{os.path.basename(path)} has no video picture.")
    rot = 0
    for sd in v.get("side_data_list", []):
        rot = int(float(sd.get("rotation", rot)))
    rot = rot or int(float(v.get("tags", {}).get("rotate", 0)))
    w, h = int(v["width"]), int(v["height"])
    if abs(rot) % 180 == 90:
        w, h = h, w
    num, den = (v.get("avg_frame_rate") or "0/1").split("/")
    return {"dur": float(d["format"].get("duration") or v.get("duration") or 0), "w": w, "h": h,
            "fps": float(num) / float(den or 1) if float(den or 1) else 0.0,
            "hdr": v.get("color_transfer") in ("arib-std-b67", "smpte2084"), "rotation": rot,
            "audio": any(s["codec_type"] == "audio" for s in d["streams"])}


def pick_encoder(force=None):
    nv = ["h264_nvenc", "-preset", "p5", "-cq", "19"]
    x264 = ["libx264", "-preset", "medium", "-crf", "18"]
    if force:
        return nv if "nvenc" in force else x264
    try:
        ff("-f", "lavfi", "-i", "color=s=256x256:r=30", "-frames:v", "1", "-c:v", "h264_nvenc", "-f", "null", "-")
        return nv
    except (RuntimeError, OSError):
        return x264


def finish_setup(cfg):
    """Runs after every restart: ffmpeg path, font, and video encoder."""
    global FFMPEG, FFPROBE
    if cfg.get("FFMPEG_DIR"):
        FFMPEG = os.path.join(cfg["FFMPEG_DIR"], "ffmpeg")
        FFPROBE = os.path.join(cfg["FFMPEG_DIR"], "ffprobe")
    if not cfg.get("FONT") or not os.path.exists(cfg["FONT"]):
        cfg["FONT"] = resolve_font(cfg.get("FONT"))
    cfg["ENCODER"] = pick_encoder()
    print("ffmpeg:", shutil.which(FFMPEG) or FFMPEG, "| video encoder:", cfg["ENCODER"][0], "| font:", cfg["FONT"])


# ---------- ingest + transcribe ----------
def ingest(cfg):
    src = files_in(p(cfg, "raw"), VIDEO_EXT)
    if not src:
        raise ValueError(f"No videos found. Put your clips in {p(cfg, 'raw')}")
    dest = os.path.join(cfg["WORK"], "raw")
    os.makedirs(dest, exist_ok=True)
    clips = []
    for f in src:
        local, size = os.path.join(dest, os.path.basename(f)), os.path.getsize(f)
        if not os.path.exists(local) or os.path.getsize(local) != size:
            shutil.copy(f, local)
        info = probe(local)
        if not info["audio"]:
            raise ValueError(f"{os.path.basename(f)} has no sound. This editor needs speech; remove it from raw/.")
        clips.append(dict(info, name=os.path.basename(f), path=local, size=size))
    return clips


def brand_text(cfg):
    files = files_in(p(cfg, "brand"), (".md", ".txt"))
    return "\n".join(open(f, encoding="utf-8", errors="replace").read() for f in files)


def brand_name(text):
    m = re.search(r"(?im)^\W*brand(?:\s*name)?\s*[:=]\s*\**([^\n*]{2,40})", text or "")
    if m:
        return m.group(1).strip()
    m = re.search(r"(?m)^#\s+(.+)$", text or "")
    if m and "brand kit" not in m.group(1).lower() and len(m.group(1)) <= 30:
        return m.group(1).strip()
    return ""


def hint_words(cfg):
    text = brand_text(cfg)
    names = [brand_name(text)] + re.findall(r"\b[A-Z][a-z]+[A-Z][A-Za-z]+\b", text)
    names += [os.path.splitext(os.path.basename(f))[0] for f in files_in(p(cfg, "skills"))]
    return ", ".join(dict.fromkeys(n for n in names if n))[:400]


def cuda_available():
    try:
        import ctranslate2
        return ctranslate2.get_cuda_device_count() > 0
    except Exception:
        return False


def transcribe(path, model_name, language="en", prompt="", device=None):
    from faster_whisper import WhisperModel
    device = device or ("cuda" if cuda_available() else "cpu")

    def run(dev):
        model = WhisperModel(model_name, device=dev, compute_type="float16" if dev == "cuda" else "int8")
        segments, _ = model.transcribe(path, word_timestamps=True, vad_filter=True,
                                       condition_on_previous_text=False,
                                       language=None if language == "auto" else language,
                                       initial_prompt=prompt or None)
        return [{"s": round(w.start, 3), "e": round(w.end, 3), "w": w.word.strip(), "p": round(w.probability, 3)}
                for seg in segments for w in seg.words if w.word.strip()]
    try:
        return run(device)
    except Exception as err:
        if device != "cuda":
            raise
        print("GPU transcription failed:", err,
              "\nFix: run  pip install nvidia-cublas-cu12 nvidia-cudnn-cu12==9.*  , add their lib folders to LD_LIBRARY_PATH and restart."
              "\nUsing the CPU for now (slower).")
        return run("cpu")


def transcribe_all(cfg, clips):
    device = "cuda" if cuda_available() else "cpu"
    model = cfg["WHISPER_MODEL"]
    if device == "cpu" and model.startswith("large"):
        model = "small"
    words = []
    os.makedirs(p(cfg, "exports", "_cache"), exist_ok=True)
    for ci, c in enumerate(clips):
        cache = p(cfg, "exports", "_cache", f"{c['name']}_{c['size']}_{model}_{cfg['LANGUAGE']}.json")
        ws = read_json(cache)
        if ws is None:
            print(f"Transcribing {c['name']} ({model}, {device})...")
            ws = transcribe(c["path"], model, cfg["LANGUAGE"], hint_words(cfg), device)
            write_json(cache, ws)
        words += [dict(w, i=len(words) + k, clip=ci) for k, w in enumerate(ws)]
    if not words:
        raise ValueError("No speech was found in the clips.")
    return words


# ---------- audio / reference analysis ----------
def parse_loudnorm(stderr):
    blocks = re.findall(r"\{[^{}]*\}", stderr)
    if not blocks:
        raise ValueError("Could not read the loudness result.")
    d = json.loads(blocks[-1])
    return {"i": float(d["input_i"]), "tp": float(d["input_tp"]), "lra": float(d["input_lra"]),
            "thresh": float(d["input_thresh"]), "offset": float(d.get("target_offset", 0))}


def loudness(path, target=-14.0):
    r = sh([FFMPEG, "-hide_banner", "-nostats", "-i", path, "-vn",
            "-af", f"loudnorm=I={target}:TP=-1.5:LRA=11:print_format=json", "-f", "null", "-"])
    return parse_loudnorm(r.stderr)


def detect_cuts(path):
    raw = sh([FFMPEG, "-v", "error", "-i", path, "-vf", "fps=10,scale=64:114,format=gray",
              "-f", "rawvideo", "-"]).stdout
    frames = np.frombuffer(raw, np.uint8)[:len(raw) // 7296 * 7296].reshape(-1, 7296).astype(np.float32)
    if len(frames) < 3:
        return []
    diff = np.abs(np.diff(frames, axis=0)).mean(axis=1)
    cuts = []
    for i in np.where(diff > diff.mean() + 2.5 * diff.std())[0]:
        t = (i + 1) / 10
        if not cuts or t - cuts[-1] > 0.25:
            cuts.append(round(float(t), 1))
    return cuts


def analyze_reference(path, sheet, model="small"):
    info = probe(path)
    ff("-i", path, "-vf", f"fps={min(1.0, 24 / max(info['dur'], 1)):.4f},scale=180:-1,tile=4x6",
       "-frames:v", "1", sheet)
    cuts = detect_cuts(path)
    out = {"name": os.path.basename(path), "seconds": round(info["dur"], 1), "size": [info["w"], info["h"]],
           "fps": round(info["fps"], 1), "cuts": cuts,
           "seconds_per_change": round(info["dur"] / (len(cuts) + 1), 2), "sheet": sheet}
    if info["audio"]:
        try:
            out["lufs"] = loudness(path)["i"]
        except ValueError:
            pass
        try:
            ws = transcribe(path, model, "auto")
            if ws:
                out["words_per_minute"] = round(len(ws) / max(info["dur"], 1) * 60)
        except Exception as err:
            print("Speech check skipped for", out["name"], ":", err)
    return out


def analyze_references(cfg):
    files = files_in(p(cfg, "reference"), VIDEO_EXT)
    key = [[os.path.basename(f), os.path.getsize(f)] for f in files]
    cache = p(cfg, "exports", "_cache", "refs.json")
    old = read_json(cache)
    if old and old["key"] == key and all(os.path.exists(r["sheet"]) for r in old["refs"]):
        return old["refs"]
    os.makedirs(os.path.dirname(cache), exist_ok=True)
    model = "small"
    refs = [analyze_reference(f, p(cfg, "exports", "_cache", f"ref_{n}.jpg"), model) for n, f in enumerate(files)]
    write_json(cache, {"key": key, "refs": refs})
    return refs


def face_anchor(clip):
    """(cx, cy, face_height) as fractions of the frame."""
    # ponytail: one static anchor per clip; per-segment tracking if subject moves
    fallback = (0.5, 0.40, 0.22)
    try:
        import cv2
    except ImportError:
        return fallback
    casc = cv2.CascadeClassifier(cv2.data.haarcascades + "haarcascade_frontalface_default.xml")
    w = 480
    h = int(round(clip["h"] * w / clip["w"] / 2)) * 2
    found = []
    for k in range(5):
        raw = sh([FFMPEG, "-v", "error", "-ss", clip["dur"] * (k + 0.5) / 5, "-i", clip["path"],
                  "-frames:v", "1", "-vf", f"scale={w}:{h},format=gray", "-f", "rawvideo", "-"]).stdout
        if len(raw) < w * h:
            continue
        faces = casc.detectMultiScale(np.frombuffer(raw[:w * h], np.uint8).reshape(h, w), 1.1, 5, minSize=(40, 40))
        if len(faces):
            x, y, fw, fh = max(faces, key=lambda f: f[2] * f[3])
            found.append(((x + fw / 2) / w, (y + fh / 2) / h, fh / h))
    return tuple(float(v) for v in np.median(found, axis=0)) if found else fallback


# ---------- planning ----------
FILLERS = {"um", "uh", "umm", "hmm", "er", "ah", "bro", "matlab"}


def norm(w):
    return re.sub(r"[^\w]", "", str(w).lower())


def chunk_words(idx, words, fixes=None):
    """Split kept word indices into caption chunks of at most 4 words."""
    fixes = fixes or {}
    chunks, cur = [], []
    for i in idx:
        if cur:
            a = words[cur[-1]]
            if (len(cur) >= 4 or re.search(r"[.,!?;:।]$", a["w"]) or words[i]["clip"] != a["clip"]
                    or words[i]["s"] - a["e"] > 0.3 or i != cur[-1] + 1):
                chunks.append(cur)
                cur = []
        cur.append(i)
    return chunks + ([cur] if cur else [])


def keyword_of(chunk, words):
    for i in chunk:
        if re.search(r"\d", words[i]["w"]):
            return i
    best = max(chunk, key=lambda i: len(norm(words[i]["w"])))
    return best if len(norm(words[best]["w"])) >= 6 else None


def to_ranges(idx):
    out = []
    for i in idx:
        if out and i == out[-1][1] + 1:
            out[-1][1] = i
        else:
            out.append([i, i])
    return out


def heuristic_plan(words, clips, brand=""):
    idx = [w["i"] for w in words if norm(w["w"]) not in FILLERS]
    tok = [norm(words[i]["w"]) for i in idx]
    keep, k = [], 0
    while k < len(idx):
        j = next((j for j in range(k + 1, min(k + 16, len(idx) - 2)) if tok[j:j + 3] == tok[k:k + 3]), None)
        if j is None:
            keep.append(idx[k])
            k += 1
        else:
            k = j  # retake: drop the earlier attempt
    captions, zooms, nkey = [], [], 0
    for ch in chunk_words(keep, words):
        key = keyword_of(ch, words)
        captions.append({"from": ch[0], "to": ch[-1], "keywords": [] if key is None else [key]})
        if key is not None:
            if nkey % 2 == 0:
                zooms.append({"word": key, "scale": 1.15})
            nkey += 1
    name = brand_name(brand)
    style = dict(GREEN_STYLE if "green" in (brand or "").lower() else RED_STYLE)
    first_key = next((c["keywords"][0] for c in captions if c["keywords"]), keep[0] if keep else 0)
    title = " ".join(words[i]["w"] for i in keep[:6])
    return {"title": title[:60], "keep": to_ranges(keep), "fixes": {}, "captions": captions, "zooms": zooms,
            "overlays": [], "music": {"mood": "upbeat", "drop": None, "tension": None}, "style": style,
            "end_card": {"headline": name or "Thanks for", "accent": "" if name else "watching.",
                         "tagline": "Follow for more", "seconds": None},
            "thumbnail": {"word": first_key,
                          "text": " ".join(words[i]["w"] for i in keep[:3]).strip(".,!?")[:40]},
            "notes": "Made by the simple rule-based editor (no AI)."}


def _obj(**props):
    return {"type": "object", "properties": props, "required": list(props), "additionalProperties": False}


def _arr(item):
    return {"type": "array", "items": item}


_S, _I, _N = {"type": "string"}, {"type": "integer"}, {"type": "number"}
LLM_SCHEMA = _obj(
    title=_S, keep=_arr(_obj(from_word=_I, to_word=_I)), fixes=_arr(_obj(word=_I, text=_S)),
    captions=_arr(_obj(from_word=_I, to_word=_I, keywords=_arr(_I))), zooms=_arr(_obj(word=_I, scale=_N)),
    punches=_arr(_obj(at=_I, until=_I, small=_S, big=_S)),
    pills=_arr(_obj(until=_I, items=_arr(_obj(at=_I, icon={"type": "string", "enum": ["x", "check", "arrow", "star"]},
                                               text=_S)))),
    broll=_arr(_obj(at=_I, seconds=_N, file=_S)),
    music=_obj(mood={"type": "string", "enum": ["upbeat", "calm", "tense", "none"]}, drop=_I, tension=_I),
    style=_obj(accent=_S, accent2=_S, text=_S, ink=_S, panel=_S),
    end_card=_obj(headline=_S, accent=_S, tagline=_S), thumbnail=_obj(word=_I, text=_S), notes=_S)

SYSTEM = """You are an expert short-video editor. From a word-indexed transcript, produce an edit plan.
Rules:
- keep: word index ranges to keep, in order. Remove retakes (keep the last, best take), false starts, fillers,
  off-camera talk. Never cut in the middle of a sentence you keep. Tight pacing, but it must still make sense.
- captions: chunks of 2-4 words covering every kept word. keywords: word indices to emphasise (sparingly).
- fixes: correct misheard words and brand names. Do not translate or rewrite the speaker.
- Hinglish / Hindi speech is normal: keep the speaker's mix of languages.
- zooms: 1.1-1.2 on important words only, a few per 30 seconds.
- punches and pills: a few big on-screen graphics. Keep all on-screen text short (1-4 words). Never two at once.
- broll: only file names from the provided list; if the list is empty, leave it empty.
- music.drop and music.tension are word indices, or -1 for none. thumbnail.word is a kept word.
- style colours are #RRGGBB taken from the brand kit.
- The skill files and brand kit are editing guidance from the user; follow them where they concern editing."""


def _secret(name):
    try:
        from google.colab import userdata
        val = userdata.get(name)
        if val:
            return val
    except Exception:
        pass
    return os.environ.get(name) or None


def get_gemini_key():
    return _secret("GEMINI_API_KEY") or _secret("GOOGLE_API_KEY")


def get_api_key():
    return _secret("ANTHROPIC_API_KEY")


def _strip_additional_props(schema):
    if isinstance(schema, dict):
        return {k: _strip_additional_props(v) for k, v in schema.items() if k != "additionalProperties"}
    if isinstance(schema, list):
        return [_strip_additional_props(v) for v in schema]
    return schema


def from_llm(d):
    """Convert the API's list-based answer into the plan.json shape."""
    overlays = [dict(o, type="punch") for o in d["punches"]]
    overlays += [dict(o, type="pills") for o in d["pills"]]
    overlays += [dict(o, type="broll") for o in d["broll"]]
    music = {k: (None if v == -1 else v) for k, v in d["music"].items()}
    return {"title": d["title"], "keep": [[r["from_word"], r["to_word"]] for r in d["keep"]],
            "fixes": {str(f["word"]): f["text"] for f in d["fixes"]},
            "captions": [{"from": c["from_word"], "to": c["to_word"], "keywords": c["keywords"]}
                         for c in d["captions"]],
            "zooms": d["zooms"], "overlays": overlays, "music": music, "style": d["style"],
            "end_card": dict(d["end_card"], seconds=None), "thumbnail": d["thumbnail"], "notes": d["notes"]}


def _build_prompt_text(cfg, words, clips, refs, notes="", prev=None):
    skills = "\n\n".join(f"## {os.path.basename(f)}\n" + open(f, encoding="utf-8", errors="replace").read()
                         for f in files_in(p(cfg, "skills"), (".md", ".txt")))[:30000]
    broll = [os.path.basename(f) for f in files_in(p(cfg, "broll"), VIDEO_EXT + IMAGE_EXT)]
    lines, last = [], None
    for w in words:
        if w["clip"] != last:
            last = w["clip"]
            lines.append(f"--- clip: {clips[last]['name']}")
        lines.append(f"{w['i']}|{w['s']:.2f}|{w['w']}")
    stats = [{k: v for k, v in r.items() if k != "sheet"} for r in refs]
    text = (f"Editing skills:\n{skills or '(none)'}\n\nBrand kit:\n{brand_text(cfg)[:20000] or '(none)'}\n\n"
            f"Reference video stats (contact sheets):\n{json.dumps(stats)}\n\nB-roll files: {json.dumps(broll)}\n\n"
            "Transcript (index|start seconds|word):\n" + "\n".join(lines))
    if notes:
        text += f"\n\nPrevious plan:\n{json.dumps(prev, ensure_ascii=False)}\n\nInstructions / Notes:\n{notes}"
    return text


def gemini_plan(cfg, words, clips, refs, key, notes="", prev=None):
    from google import genai
    from google.genai import types
    text = _build_prompt_text(cfg, words, clips, refs, notes, prev)
    contents = []
    for r in refs[:4]:
        with open(r["sheet"], "rb") as f:
            contents.append(types.Part.from_bytes(data=f.read(), mime_type="image/jpeg"))
    contents.append(text)
    client = genai.Client(api_key=key)
    model = cfg.get("GEMINI_MODEL", "gemini-2.5-flash")
    resp = client.models.generate_content(
        model=model,
        contents=contents,
        config=types.GenerateContentConfig(
            system_instruction=SYSTEM,
            response_mime_type="application/json",
            response_schema=_strip_additional_props(LLM_SCHEMA),
            temperature=0.2,
        ),
    )
    return from_llm(json.loads(resp.text))


def llm_plan(cfg, words, clips, refs, key, notes="", prev=None):
    import anthropic
    content = []
    for r in refs[:4]:
        with open(r["sheet"], "rb") as f:
            content.append({"type": "image", "source": {"type": "base64", "media_type": "image/jpeg",
                                                        "data": base64.b64encode(f.read()).decode()}})
    content.append({"type": "text", "text": _build_prompt_text(cfg, words, clips, refs, notes, prev)})
    client = anthropic.Anthropic(api_key=key)
    with client.messages.stream(model=cfg["LLM_MODEL"], max_tokens=64000, system=SYSTEM,
                                thinking={"type": "adaptive"},
                                output_config={"format": {"type": "json_schema", "schema": LLM_SCHEMA}},
                                messages=[{"role": "user", "content": content}]) as stream:
        msg = stream.get_final_message()
    if msg.stop_reason in ("refusal", "max_tokens"):
        raise RuntimeError(f"AI stopped early ({msg.stop_reason})")
    return from_llm(json.loads(next(b.text for b in msg.content if b.type == "text")))


def make_plan(cfg, words, clips, refs=(), notes="", prev=None):
    gkey = get_gemini_key()
    if gkey:
        try:
            plan = gemini_plan(cfg, words, clips, list(refs), gkey, notes, prev)
            print("Plan made by Gemini:", cfg.get("GEMINI_MODEL", "gemini-2.5-flash"))
            return plan
        except Exception as err:
            print(f"Gemini planning failed ({type(err).__name__}: {err}). Checking fallback...")
    key = get_api_key()
    if key:
        try:
            plan = llm_plan(cfg, words, clips, list(refs), key, notes, prev)
            print("Plan made by AI:", cfg["LLM_MODEL"])
            return plan
        except Exception as err:
            print(f"AI planning failed ({type(err).__name__}: {err}). Using the simple rule-based editor.")
    else:
        print("No GEMINI_API_KEY or ANTHROPIC_API_KEY found. Using rule-based editor + instructions.md.")
    return heuristic_plan(words, clips, brand_text(cfg))


def _int(x):
    if isinstance(x, bool):
        return None
    try:
        f = float(x)
        return int(f) if f == int(f) else None
    except (TypeError, ValueError, OverflowError):
        return None


def _num(x, lo, hi, default):
    try:
        f = float(x)
    except (TypeError, ValueError):
        return default
    return default if math.isnan(f) or isinstance(x, bool) else min(hi, max(lo, f))


def _str(x, n=40):
    return " ".join(str(x).split())[:n] if isinstance(x, (str, int, float)) else ""


def _list(x):
    return x if isinstance(x, list) else []


def _dict(x):
    return x if isinstance(x, dict) else {}


def pieces(keep, words, clips, max_gap):
    """Kept word ranges -> [clip, start, end] source times, padded, split at pauses and clip borders."""
    out = []
    for a, b in keep:
        group = [a]
        groups = [group]
        for i in range(a + 1, b + 1):
            if words[i]["clip"] != words[i - 1]["clip"] or words[i]["s"] - words[i - 1]["e"] > max_gap:
                group = []
                groups.append(group)
            group.append(i)
        for g in groups:
            first, last = words[g[0]], words[g[-1]]
            c = first["clip"]
            lo, hi = 0.0, clips[c]["dur"]
            # padding must not reach into a neighbouring word that is not part of this piece
            if g[0] > 0 and words[g[0] - 1]["clip"] == c:
                lo = max(lo, min(words[g[0] - 1]["e"], first["s"]))
            if g[-1] + 1 < len(words) and words[g[-1] + 1]["clip"] == c:
                hi = min(hi, max(words[g[-1] + 1]["s"], last["e"]))
            s, e = max(lo, first["s"] - 0.08), min(hi, last["e"] + 0.08)
            if out and out[-1][0] == c and s <= out[-1][2] + 1e-6 and s >= out[-1][1]:
                out[-1][2] = max(out[-1][2], e)
            elif e > s:
                out.append([c, s, e])
    return out


def validate_plan(plan, words, clips, broll_dir, max_gap=0.35):
    """Return (clean_plan, warnings). Raises ValueError when the plan cannot be used."""
    if not isinstance(plan, dict):
        raise ValueError("The plan must be a JSON object ({ ... }).")
    warn, n = [], len(words)
    keep = []
    for r in _list(plan.get("keep")):
        a, b = (_int(r[0]), _int(r[1])) if isinstance(r, (list, tuple)) and len(r) == 2 else (None, None)
        if a is None or b is None:
            warn.append(f"Ignored a bad keep range: {r!r}")
            continue
        if a > b:
            a, b = b, a
            warn.append(f"Swapped a reversed keep range {a}-{b}.")
        if b < 0 or a >= n:
            warn.append(f"Keep range {a}-{b} is outside the transcript; ignored.")
            continue
        keep.append([max(0, a), min(n - 1, b)])
    merged = []
    for a, b in sorted(keep):
        if merged and a <= merged[-1][1] + 1:
            merged[-1][1] = max(merged[-1][1], b)
        else:
            merged.append([a, b])
    if not merged:
        raise ValueError("The plan keeps no words. Add ranges to \"keep\".")
    if sum(e - s for _, s, e in pieces(merged, words, clips, max_gap)) < 1.0:
        raise ValueError("The plan keeps less than 1 second of video.")
    kept = [i for a, b in merged for i in range(a, b + 1)]
    kset = set(kept)

    def kw(x):
        i = _int(x)
        return i if i in kset else None

    def until(x, at):
        u = _int(x)
        return max([i for i in kept if u is not None and at <= i <= u], default=at)

    raw_fixes = plan.get("fixes")
    if isinstance(raw_fixes, list):
        raw_fixes = {str(f.get("word")): f.get("text") for f in raw_fixes if isinstance(f, dict)}
    fixes = {}
    for k, v in _dict(raw_fixes).items():
        i = _int(k)
        if i is not None and 0 <= i < n and isinstance(v, str):
            fixes[str(i)] = _str(v)
        else:
            warn.append(f"Ignored a bad fix: {k!r}")

    captions, used = [], set()
    if "captions" not in plan:
        captions = [{"from": c[0], "to": c[-1], "keywords": []} for c in chunk_words(kept, words)]
    for c in _list(plan.get("captions")):
        c = _dict(c)
        a, b = _int(c.get("from")), _int(c.get("to"))
        idx = [i for i in kept if a is not None and b is not None and min(a, b) <= i <= max(a, b) and i not in used]
        if not idx:
            warn.append(f"Dropped a caption on removed words ({a}-{b}).")
            continue
        if idx[0] != min(a, b) or idx[-1] != max(a, b):
            warn.append(f"Trimmed caption {a}-{b} to the kept words.")
        used.update(idx)
        keys = {_int(k) for k in _list(c.get("keywords"))}
        for k in range(0, len(idx), 8):
            part = idx[k:k + 8]
            captions.append({"from": part[0], "to": part[-1], "keywords": [i for i in part if i in keys]})
    captions.sort(key=lambda c: c["from"])
    if used and len(used) < len(kset):
        warn.append(f"{len(kset) - len(used)} kept words have no caption.")

    zooms = [{"word": kw(z.get("word")), "scale": _num(z.get("scale"), 1.0, 1.2, 1.15)}
             for z in map(_dict, _list(plan.get("zooms"))) if kw(z.get("word")) is not None]

    overlays = []
    for o in map(_dict, _list(plan.get("overlays"))):
        t = o.get("type")
        if t == "pills":
            items = [{"at": kw(it.get("at")), "icon": _str(it.get("icon"), 10), "text": _str(it.get("text"))}
                     for it in map(_dict, _list(o.get("items")))
                     if kw(it.get("at")) is not None and _str(it.get("text"))]
            if items:
                items.sort(key=lambda it: it["at"])
                overlays.append({"type": t, "until": until(o.get("until"), items[-1]["at"]), "items": items[:6]})
                continue
        at = kw(o.get("at"))
        if t == "punch" and at is not None and _str(o.get("big")):
            overlays.append({"type": t, "at": at, "until": until(o.get("until"), at),
                             "small": _str(o.get("small")), "big": _str(o.get("big"))})
            continue
        if t == "broll" and at is not None:
            name = o.get("file")
            if (isinstance(name, str) and name not in ("", ".", "..") and not re.search(r"[/\\:\x00]", name)
                    and name.lower().endswith(VIDEO_EXT + IMAGE_EXT) and os.path.isfile(os.path.join(broll_dir, name))):
                overlays.append({"type": t, "at": at, "seconds": _num(o.get("seconds"), 0.5, 6.0, 2.0), "file": name})
                continue
        warn.append(f"Dropped an overlay ({t}): missing word, text or file.")

    m = _dict(plan.get("music"))
    mood = m.get("mood") if m.get("mood") in ("upbeat", "calm", "tense", "none") else "upbeat"
    style = dict(RED_STYLE)
    for k, v in _dict(plan.get("style")).items():
        if k in style:
            if isinstance(v, str) and re.fullmatch(r"#[0-9a-fA-F]{6}", v):
                style[k] = v
            else:
                warn.append(f"Bad colour for {k}; using the default.")
    e = _dict(plan.get("end_card"))
    th = _dict(plan.get("thumbnail"))
    return {"title": _str(plan.get("title"), 80), "keep": merged, "fixes": fixes, "captions": captions,
            "zooms": zooms, "overlays": overlays,
            "music": {"mood": mood, "drop": kw(m.get("drop")), "tension": kw(m.get("tension"))}, "style": style,
            "end_card": {"headline": _str(e.get("headline")), "accent": _str(e.get("accent")),
                         "tagline": _str(e.get("tagline"), 60),
                         "seconds": None if e.get("seconds") is None else _num(e.get("seconds"), 0, 4, None)},
            "thumbnail": {"word": kept[0] if kw(th.get("word")) is None else kw(th.get("word")),
                          "text": _str(th.get("text"))},
            "notes": _str(plan.get("notes"), 2000)}, warn


def load_plan(cfg, words, clips):
    path = p(cfg, "exports", "plan.json")
    try:
        raw = read_json(path)
    except json.JSONDecodeError as err:
        raise ValueError(f"plan.json has a typo on line {err.lineno}: {err.msg}. Fix it, or re-run step 6 with REPLAN.")
    if raw is None:
        raise ValueError("There is no plan yet. Run step 6 first.")
    return validate_plan(raw, words, clips, p(cfg, "broll"), cfg["MAX_GAP"])


def plan_stage(cfg, words, clips, refs=(), notes="", replan=False):
    """Keep a hand-edited plan.json unless asked to change it or the raw clips changed."""
    path, meta = p(cfg, "exports", "plan.json"), p(cfg, "exports", "plan_meta.json")
    finger = hashlib.sha1(json.dumps([[c["name"], c["size"]] for c in clips] +
                                     [[w["s"], w["w"]] for w in words]).encode()).hexdigest()
    same = (read_json(meta) or {}).get("fingerprint") == finger
    if os.path.exists(path) and same and not notes and not replan:
        print("Using your existing plan.json (type notes or tick REPLAN to change it).")
        return load_plan(cfg, words, clips)
    prev = None
    if os.path.exists(path):
        shutil.copy(path, p(cfg, "exports", "plan.previous.json"))
        if same:
            try:
                prev = read_json(path)
            except json.JSONDecodeError:
                pass
    plan = make_plan(cfg, words, clips, refs, notes, prev)
    plan, warn = validate_plan(plan, words, clips, p(cfg, "broll"), cfg["MAX_GAP"])
    write_json(path, plan)
    write_json(meta, {"fingerprint": finger})
    return plan, warn


def apply_fixes(plan, words, text):
    """CAPTION_FIXES: 'old -> new, old two words -> new'."""
    kept = [i for a, b in plan["keep"] for i in range(a, b + 1)]
    toks = [norm(plan["fixes"].get(str(i), words[i]["w"])) for i in kept]
    for pair in text.split(","):
        if "->" not in pair:
            continue
        old, new = (s.strip() for s in pair.split("->", 1))
        want = [norm(w) for w in old.split()]
        hits = 0
        for k in range(len(kept) - len(want) + 1):
            if want and toks[k:k + len(want)] == want:
                last = plan["fixes"].get(str(kept[k + len(want) - 1]), words[kept[k + len(want) - 1]]["w"])
                tail = re.search(r"[.,!?]*$", last).group()
                plan["fixes"][str(kept[k])] = new + tail
                for j in range(1, len(want)):
                    plan["fixes"][str(kept[k + j])] = ""
                hits += 1
        if not hits:
            print(f"Caption fix not found in the video: {old!r}")
    return plan


# ---------- timeline ----------
class Timeline:
    def __init__(self, segs, fps):
        self.segs, self.fps = segs, fps
        self.speech_frames = sum(g["frames"] for g in segs)

    def at(self, clip, t):
        for g in self.segs:
            if g["clip"] == clip and g["s"] - 0.02 <= t <= g["e"] + 0.02:
                return max(0.0, g["from"] / self.fps + t - g["s"])
        raise ValueError(f"{t} in clip {clip} is in a removed range")

    def word(self, w):
        """(start, end) of a source word on the edited timeline, or None."""
        for g in self.segs:
            if g["clip"] == w["clip"] and g["s"] - 0.02 <= w["s"] < g["e"]:
                base = g["from"] / self.fps - g["s"]
                return max(0.0, base + w["s"]), base + min(max(w["e"], w["s"]), g["e"])
        return None


def build_timeline(plan, words, clips, cfg):
    fps, segs, cur = cfg["FPS"], [], 0
    for c, s, e in pieces(plan["keep"], words, clips, cfg["MAX_GAP"]):
        n = round((e - s) * fps)
        if n < 2:
            continue
        segs.append({"clip": c, "s": s, "e": s + n / fps, "frames": n, "from": cur})
        cur += n
    return Timeline(segs, fps)


def chunks_of(plan, words, tl):
    """Caption chunks on the edited timeline."""
    out = []
    for c in plan["captions"]:
        ws = []
        for i in range(c["from"], c["to"] + 1):
            text = plan["fixes"].get(str(i), words[i]["w"]).strip()
            t = tl.word(words[i])
            if text and t:
                ws.append({"i": i, "w": text, "s": t[0], "e": t[1], "key": i in c["keywords"], "clip": words[i]["clip"]})
        if ws:
            out.append({"words": ws, "start": ws[0]["s"]})
    end = tl.speech_frames / tl.fps
    for k, c in enumerate(out):
        nxt = out[k + 1]["start"] if k + 1 < len(out) else end
        c["end"] = max(c["start"] + 0.05, min(nxt, c["words"][-1]["e"] + 1.0))
    return out


def srt_time(t):
    ms = int(round(t * 1000))
    return f"{ms // 3600000:02}:{ms // 60000 % 60:02}:{ms // 1000 % 60:02},{ms % 1000:03}"


def srt(plan, words, tl):
    return "".join(f"{n}\n{srt_time(c['start'])} --> {srt_time(c['end'])}\n{' '.join(w['w'] for w in c['words'])}\n\n"
                   for n, c in enumerate(chunks_of(plan, words, tl), 1))


def ass_text(s):
    return str(s).replace("\\", "/").replace("{", "(").replace("}", ")").replace("\n", " ").replace("\r", " ")


def ass_colour(hex_):
    return f"&H{hex_[5:7]}{hex_[3:5]}{hex_[1:3]}&".upper()


def ass_time(t):
    cs = int(round(t * 100))
    return f"{cs // 360000}:{cs // 6000 % 60:02}:{cs // 100 % 60:02}.{cs % 100:02}"


def font_family(path):
    family, style = ImageFont.truetype(path, 20).getname()
    return family if style in ("Regular", "Book") else f"{family} {style}"


def overlay_times(o, words, tl):
    """(start, end) of an overlay on the edited timeline, or None."""
    first = tl.word(words[o["items"][0]["at"] if o["type"] == "pills" else o["at"]])
    if not first:
        return None
    if o["type"] == "broll":
        return first[0], min(first[0] + o["seconds"], tl.speech_frames / tl.fps)
    last = tl.word(words[o["until"]])
    end = (last[1] if last else first[1]) + 0.3
    return first[0], min(max(end, first[0] + 0.8), tl.speech_frames / tl.fps)


def captions_ass(plan, words, tl, cfg, W, H, cap_y):
    """cap_y: {clip index: y of the caption top}."""
    st, fs = plan["style"], round(0.076 * min(W, H))
    ink, accent, paper = ass_colour(st["ink"]), ass_colour(st["accent"]), ass_colour(st["text"])
    margin = round(W * 0.07)
    name = font_family(cfg["FONT"])
    head = (f"[Script Info]\nScriptType: v4.00+\nPlayResX: {W}\nPlayResY: {H}\nWrapStyle: 0\n"
            "ScaledBorderAndShadow: yes\n\n[V4+ Styles]\n"
            "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, "
            "Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, "
            "MarginR, MarginV, Encoding\n"
            f"Style: C,{name},{fs},&H00FFFFFF,&H00FFFFFF,&H00{ink[2:-1]},&H80000000,0,0,0,0,100,100,0,0,1,"
            f"{max(2, round(fs * 0.07))},{max(1, round(fs * 0.04))},8,{margin},{margin},0,1\n\n"
            "[Events]\nFormat: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text\n")
    ev = []

    def event(a, b, text):
        if b - a >= 0.01:
            ev.append(f"Dialogue: 0,{ass_time(a)},{ass_time(b)},C,,0,0,0,,{text}\n")

    for c in chunks_of(plan, words, tl):
        ws = c["words"]
        for k, active in enumerate(ws):
            end = ws[k + 1]["s"] if k + 1 < len(ws) else c["end"]
            parts = []
            for j, w in enumerate(ws):
                size = round(fs * 1.2) if w["key"] else fs
                scale = 106 if j == k else 100
                anim = (rf"\fscx86\fscy86\t(0,220,\fscx{scale}\fscy{scale})" if k == 0
                        else rf"\fscx{scale}\fscy{scale}")
                colour = accent if j == k else paper
                alpha = r"\alpha&H70&" if j > k else r"\alpha&H00&"
                parts.append(rf"{{\fs{size}\1c{colour}{alpha}{anim}}}{ass_text(w['w'])}")
            event(active["s"], min(end, c["end"]),
                  rf"{{\an8\pos({W // 2},{cap_y[active['clip']]})}}" + " ".join(parts))
    for o in plan["overlays"]:
        t = overlay_times(o, words, tl) if o["type"] == "punch" else None
        if not t:
            continue
        big = ass_text(o["big"].upper())
        small = ass_text(o["small"].upper())
        bfs = min(round(min(W, H) * 0.17), int(W * 0.86 / max(1, len(big)) / 0.8), int(H * 0.13))
        sfs = min(round(bfs * 0.4), int(W * 0.86 / max(1, len(small)) / 0.75))
        text = rf"{{\an5\pos({W // 2},{int(H * 0.205)})\fscx70\fscy70\t(0,220,\fscx100\fscy100)}}"
        if small:
            text += rf"{{\fs{sfs}\1c{paper}}}{small}\N"
        event(t[0], t[1], text + rf"{{\fs{bfs}\1c{accent}}}{big}")
    return head + "".join(ev)


# ---------- graphics ----------
def rgb(hex_, a=255):
    return tuple(int(hex_[i:i + 2], 16) for i in (1, 3, 5)) + (a,)


def fit_font(path, text, size, max_w):
    f = ImageFont.truetype(path, int(size))
    w = f.getlength(text)
    return ImageFont.truetype(path, max(8, int(size * max_w / w))) if w > max_w else f


def canvas(W, H, colour=(0, 0, 0, 0)):
    img = Image.new("RGBA", (W, H), colour)
    return img, ImageDraw.Draw(img)


def pill_layout(n, W, H, avail):
    """Boxes (x, y, w, h) for n pills, two per row, fitting between y=11% and the face."""
    u = min(W, H) / 1080
    rows = (n + 1) // 2
    top, h, gap = int(H * 0.11), int(100 * u), int(18 * u)
    need = rows * h + (rows - 1) * gap
    k = max(0.6, min(1.0, (avail - top) / need))
    h, gap = int(h * k), int(gap * k)
    bw = int(min(W * 0.44, 520 * u))
    boxes = []
    for i in range(n):
        alone = i == n - 1 and i % 2 == 0
        x = (W - bw) // 2 if alone else W // 2 - bw - gap // 2 + (i % 2) * (bw + gap)
        boxes.append((x, top + (i // 2) * (h + gap), bw, h))
    return boxes


def draw_pill(W, H, font, text, icon, box, style):
    img, d = canvas(W, H)
    x, y, w, h = box
    pad = h // 6
    side = h - 2 * pad
    f = fit_font(font, text.upper(), h * 0.4, w - side - 4 * pad)
    used = side + int(f.getlength(text.upper())) + 4 * pad
    x += (w - used) // 2
    d.rounded_rectangle([x, y, x + used, y + h], radius=h // 4, fill=rgb(style["panel"], 240))
    ix, iy = x + pad, y + pad
    d.rounded_rectangle([ix, iy, ix + side, iy + side], radius=side // 4, fill=rgb(style["accent"]))
    # icons are drawn as shapes so they never depend on the font
    pt = lambda a, b: (ix + a * side, iy + b * side)
    lw, col = max(3, side // 9), rgb(style["text"])
    shapes = {"x": [[(.3, .3), (.7, .7)], [(.7, .3), (.3, .7)]],
              "check": [[(.24, .53), (.43, .71), (.77, .31)]],
              "arrow": [[(.22, .5), (.76, .5)], [(.55, .28), (.77, .5), (.55, .72)]]}
    star = [[(.5, .22), (.5, .78)], [(.26, .36), (.74, .64)], [(.74, .36), (.26, .64)]]
    for line in shapes.get(icon, star):
        d.line([pt(*q) for q in line], fill=col, width=lw, joint="curve")
    d.text((ix + side + 1.5 * pad, y + h / 2), text.upper(), font=f, fill=col, anchor="lm")
    return img


def load_logo(cfg):
    files = [f for f in files_in(p(cfg, "brand"), (".png", ".svg")) if "logo" in os.path.basename(f).lower()]
    files = files or files_in(p(cfg, "brand"), (".png", ".svg"))
    if not files and os.path.exists(DEFAULT_LOGO):
        files = [DEFAULT_LOGO]
    if not files:
        return None
    path = files[0]
    try:
        if path.lower().endswith(".svg"):
            out = os.path.join(cfg["WORK"], "logo.png")
            os.makedirs(cfg["WORK"], exist_ok=True)
            if shutil.which("rsvg-convert"):
                sh(["rsvg-convert", "-w", "1200", "-o", out, path])
            else:
                import cairosvg
                cairosvg.svg2png(url=path, write_to=out, output_width=1200)
            path = out
        return Image.open(path).convert("RGBA")
    except (OSError, RuntimeError, ImportError) as err:
        print("Logo skipped:", err)
        return None


def paste_scaled(img, logo, max_w, max_h, cy):
    k = min(max_w / logo.width, max_h / logo.height)
    small = logo.resize((max(1, int(logo.width * k)), max(1, int(logo.height * k))), Image.LANCZOS)
    img.alpha_composite(small, ((img.width - small.width) // 2, max(0, int(cy - small.height / 2))))


def draw_logo(W, H, logo):
    img, _ = canvas(W, H)
    paste_scaled(img, logo, min(W, H) * 0.28, H * 0.06, H * 0.06)
    return img


def draw_endcard(W, H, font, card, style, logo=None):
    img, d = canvas(W, H, rgb(style["ink"], 219))
    u, mw = min(W, H) / 1080, W * 0.86
    if logo:
        paste_scaled(img, logo, W * 0.72, H * 0.16, H * 0.3)
    y = H * (0.48 if logo else 0.40)
    for text, colour in ((card["headline"], style["text"]), (card["accent"], style["accent"])):
        if text:
            f = fit_font(font, text, 90 * u, mw)
            d.text((W / 2, y), text, font=f, fill=rgb(colour), anchor="mm")
            y += 110 * u
    tag = card["tagline"].upper()
    if tag:
        f = fit_font(font, tag, 36 * u, mw - 100 * u)
        y += 70 * u
        half = f.getlength(tag) / 2 + 46 * u
        d.rounded_rectangle([W / 2 - half, y - 46 * u, W / 2 + half, y + 46 * u], radius=int(46 * u),
                            outline=rgb(style["accent"]), width=max(2, int(3 * u)))
        d.text((W / 2, y), tag, font=f, fill=rgb(style["text"]), anchor="mm")
    return img


def draw_thumbnail(frame, font, text, style, logo=None):
    img = frame.convert("RGBA")
    W, H = img.size
    over, d = canvas(W, H)
    u = min(W, H) / 1080
    words = text.upper().split()
    lines = [" ".join(words[:(len(words) + 1) // 2]), " ".join(words[(len(words) + 1) // 2:])]
    y = H * 0.70
    for n, line in enumerate(l for l in lines if l):
        f = fit_font(font, line, 150 * u, W * 0.9)
        d.text((W / 2, y), line, font=f, fill=rgb(style["accent" if n else "text"]), anchor="mm",
               stroke_width=max(2, int(8 * u)), stroke_fill=rgb(style["ink"]))
        y += 160 * u
    img.alpha_composite(over)
    if logo:
        img.alpha_composite(draw_logo(W, H, logo))
    return img.convert("RGB")


# ---------- sound ----------
def _t(d):
    return np.arange(max(1, int(d * SR))) / SR


def add(bus, t, sig, gain=1.0):
    i = int(t * SR)
    if 0 <= i < len(bus):
        sig = sig[:len(bus) - i]
        bus[i:i + len(sig)] += sig * gain


def lowpass(x, fc):
    X = np.fft.rfft(x)
    return np.fft.irfft(X / (1 + (np.fft.rfftfreq(len(x), 1 / SR) / fc) ** 4), len(x))


def highpass(x, fc):
    return x - lowpass(x, fc)


def rms(x):
    return float(np.sqrt(np.mean(x ** 2)) + 1e-12) if len(x) else 1e-12


def db(x):
    return 10 ** (x / 20)


def synth_music(N, T, drop, tension, end, mood="upbeat"):
    """Original music generated here (no third-party audio)."""
    music = np.zeros(N)
    if mood == "none":
        return music
    rng = np.random.default_rng(7)
    beat = 60 / {"upbeat": 112, "calm": 84, "tense": 96}.get(mood, 112)
    bar = beat * 4
    hz = lambda m: 440 * 2 ** ((m - 69) / 12)

    def kick():
        t = _t(0.32)
        return np.sin(2 * np.pi * (48 * t + 90 * 0.035 * (1 - np.exp(-t / 0.035)))) * np.exp(-t / 0.11)

    def clap():
        t = _t(0.22)
        env = np.exp(-t / 0.06) * (0.4 + 0.6 * (np.sin(2 * np.pi * 90 * t) > 0) * (t < 0.03) + (t >= 0.03))
        return highpass(lowpass(rng.standard_normal(len(t)), 5000), 900) * env

    def hat(d=0.04):
        t = _t(d * 4)
        return highpass(rng.standard_normal(len(t)), 7000) * np.exp(-t / d)

    def pluck(m, d=0.35):
        t = _t(d)
        s = sum(np.sin(2 * np.pi * hz(m) * k * t) * np.exp(-t * (6 + 5 * k)) / k for k in range(1, 6))
        return s * np.minimum(1, t / 0.004)

    def pad(notes, d):
        t = _t(d)
        s = sum(np.sin(2 * np.pi * hz(m) * (1 + det) * t + k)
                for k, m in enumerate(notes) for det in (-0.003, 0, 0.003))
        return s * np.clip(np.minimum(t / 0.4, (d - t) / 0.4), 0, 1) / (len(notes) * 3)

    def bass(m, d):
        t = _t(d)
        f = hz(m)
        return np.tanh(1.6 * (np.sin(2 * np.pi * f * t) + 0.3 * np.sin(4 * np.pi * f * t))) * \
            np.clip(np.minimum(t / 0.008, (d - t) / 0.03), 0, 1)

    prog = [(45, [57, 60, 64]), (41, [53, 57, 60]), (48, [55, 60, 64]), (43, [55, 59, 62])]
    if drop is None:
        drop = min(bar, end / 3)
    build_from = tension if tension is not None and tension < drop else drop
    kicks = []
    t0 = drop - math.ceil(drop / bar) * bar  # a downbeat lands exactly on the drop
    for b in range(int((T - t0) / bar) + 1):
        start = t0 + b * bar
        root, chord = prog[b % 4]
        add(music, max(0, start), pad(chord, bar + 0.3), 0.20)
        for k in range(8):
            t = start + k * beat / 2
            if t < 0 or t > T - 0.3:
                continue
            full = mood == "upbeat" and drop - 0.01 <= t < end + 1.2
            build = build_from - 0.01 <= t < drop - 0.01
            add(music, t, pluck(chord[[0, 1, 2, 1, 0, 2, 1, 2][k]] + 12), 0.20 if full else 0.13)
            if build:
                add(music, t, hat(0.025), 0.05 + 0.15 * (t - build_from) / (drop - build_from))
                continue
            if mood == "calm":
                if k % 4 == 0:
                    add(music, t, bass(root, beat * 0.9), 0.18)
                continue
            if k % 2 == 0 and (full or mood == "tense" or k in (0, 4)):
                add(music, t, kick(), 0.85 if full else 0.55)
                kicks.append(t)
            if k in (2, 6) and full:
                add(music, t, clap(), 0.40)
            add(music, t, hat(), (0.13 if k % 2 else 0.08) * (1 if full else 0.6))
            if full or k % 4 == 0:
                add(music, t, bass(root - 12 if k % 2 == 0 else root, beat / 2 * 0.9), 0.30 if full else 0.22)
    if drop - build_from > 0.2:
        r = _t(drop - build_from)
        add(music, build_from, highpass(rng.standard_normal(len(r)), 2500) * (r / r[-1]) ** 2, 0.16)
    if T - end - 1.2 > 0.2:
        add(music, end + 1.2, pad([45, 57, 60, 64, 71], T - end - 1.2), 0.55)
    duck = np.ones(N)
    for k in kicks:
        t = _t(0.25)
        i = int(k * SR)
        seg = (0.55 + 0.45 * np.minimum(1, t / 0.22))[:max(0, N - i)]
        duck[i:i + len(seg)] = np.minimum(duck[i:i + len(seg)], seg)
    return music * duck


def decode_mono(path, af=None):
    args = [FFMPEG, "-v", "error", "-i", path, "-vn", "-ac", "1", "-ar", str(SR)]
    args += ["-af", af] if af else []
    return np.frombuffer(sh(args + ["-f", "f32le", "-"]).stdout, np.float32).astype(float)


def duck_envelope(spans, T, end):
    """Music gain (linear) at 100 Hz: -18 dB under words, -8 dB in pauses, -7 dB outro then fade."""
    n = int(T * 100) + 2
    target = np.full(n, -8.0)
    prev = None
    for a, b in sorted(spans):
        lo = prev if prev is not None and a - prev <= 0.4 else a
        target[int(lo * 100):int(b * 100) + 1] = -18.0
        prev = b
    target[int(end * 100):] = -7.0
    env, cur = np.empty(n), target[0]
    for i, x in enumerate(target):
        tau = 0.12 if x < cur else 0.30
        cur += (x - cur) * (1 - math.exp(-0.01 / tau))
        env[i] = cur
    t = np.arange(n) / 100
    return 10 ** (env / 20) * np.clip((T - t) / min(0.9, max(0.1, T - end)), 0, 1)


def mix_audio(cfg, plan, words, clips, tl, T):
    N, fps = int(T * SR), cfg["FPS"]
    chain = ("highpass=f=80,afftdn=nf=-28,acompressor=threshold=-20dB:ratio=3:attack=8:release=120:makeup=2,"
             "loudnorm=I=-14:TP=-2:LRA=7,aresample=48000")
    src = {c: decode_mono(clips[c]["path"], chain) for c in {g["clip"] for g in tl.segs}}
    voice = np.zeros(N)
    fade = int(0.012 * SR)
    for g in tl.segs:
        i0, ln = int(g["s"] * SR), int(g["frames"] / fps * SR)
        c = src[g["clip"]][i0:i0 + ln].copy()
        f = min(fade, len(c) // 2)
        if f:
            c[:f] *= np.linspace(0, 1, f)
            c[-f:] *= np.linspace(1, 0, f)
        add(voice, g["from"] / fps, c)

    end = tl.speech_frames / fps
    mood = plan["music"]["mood"]
    own = files_in(p(cfg, "music"), AUDIO_EXT)
    when = lambda i: None if i is None or not tl.word(words[i]) else tl.word(words[i])[0]
    music = np.zeros(N)
    if mood != "none":
        track = decode_mono(own[0]) if own else np.zeros(0)
        if len(track):
            music = np.resize(track, N)  # loops to length
        else:
            music = synth_music(N, T, when(plan["music"]["drop"]), when(plan["music"]["tension"]), end, mood)
    kept = [i for a, b in plan["keep"] for i in range(a, b + 1)]
    spans = [t for t in (tl.word(words[i]) for i in kept) if t]
    loud = voice[np.abs(voice) > db(-40)]
    if rms(music) > 1e-6:
        music *= (rms(loud) if len(loud) else 0.1) / rms(music[:max(1, int(end * SR))])
        env = duck_envelope(spans, T, end)
        music *= np.interp(np.arange(N) / SR, np.arange(len(env)) / 100, env)

    rng = np.random.default_rng(11)
    sfx = np.zeros(N)
    t = _t(0.28)
    whoosh = highpass(lowpass(rng.standard_normal(len(t)), 3500), 400) * np.sin(np.pi * t / t[-1]) ** 2
    t = _t(0.4)
    hit = np.sin(2 * np.pi * 58 * t) * np.exp(-t / 0.12)
    t = _t(0.08)
    pop = np.sin(2 * np.pi * (1200 * t - 5000 * t ** 2)) * np.exp(-t / 0.02)
    for g in tl.segs[1:]:
        add(sfx, max(0, g["from"] / fps - 0.14), whoosh, 0.22)
    for o in plan["overlays"]:
        if o["type"] == "punch" and when(o["at"]) is not None:
            add(sfx, when(o["at"]), hit, 0.30)
        if o["type"] == "pills":
            for it in o["items"]:
                if when(it["at"]) is not None:
                    add(sfx, when(it["at"]), pop, 0.18)

    mix = np.tanh((voice + music + sfx) * 0.9) / 0.9
    raw, out = os.path.join(cfg["WORK"], "mix_raw.wav"), os.path.join(cfg["WORK"], "mix.wav")
    with wave.open(raw, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes((np.clip(mix, -1, 1) * 32767).astype(np.int16).tobytes())
    target = cfg["TARGET_LUFS"]
    m = loudness(raw, target)
    ff("-i", raw, "-af", f"loudnorm=I={target}:TP=-1.5:LRA=11:measured_I={m['i']}:measured_TP={m['tp']}:"
       f"measured_LRA={m['lra']}:measured_thresh={m['thresh']}:offset={m['offset']}:linear=true",
       "-ar", SR, "-ac", "2", out)
    return out


# ---------- render ----------
def framing(clip, anchor, W, H):
    """Cover-scale and crop so the face sits near 38% of the output height."""
    k = max(W / clip["w"], H / clip["h"])
    sw, sh_ = math.ceil(clip["w"] * k / 2) * 2, math.ceil(clip["h"] * k / 2) * 2
    cx, cy, fh = anchor
    x = int(min(max(cx * sw - W / 2, 0), sw - W))
    y = int(min(max(cy * sh_ - 0.38 * H, 0), sh_ - H))
    return {"sw": sw, "sh": sh_, "x": x, "y": y, "fx": min(max(cx * sw - x, 0), W),
            "fy": min(max(cy * sh_ - y, 0), H), "fh": fh * sh_}


def caption_y(fr, W, H):
    if W > H:
        return int(0.80 * H)
    bottom = fr["fy"] + fr["fh"] / 2 * 1.2
    return int(min(max(bottom + 0.06 * H, 0.62 * H), 0.80 * H))


def segment_vf(cfg, clip, fr, W, H, k, punches):
    base = ZOOM_CYCLE[k % len(ZOOM_CYCLE)]
    bump = "".join(f"+if(between(t,{a:.3f},{a + 0.5:.3f}),{s - 1:.3f}*sin(PI*(t-{a:.3f})/0.5),0)" for a, s in punches)
    z = f"min(1.2,{base}*(1{bump}))"
    vf = [f"fps={cfg['FPS']}"] + ([HDR_VF] if clip["hdr"] else [])
    vf += [f"scale={fr['sw']}:{fr['sh']}:flags=lanczos", f"crop={W}:{H}:{fr['x']}:{fr['y']}", "setsar=1"]
    vf += [cfg["GRADE_VF"]] if cfg["GRADE_VF"] else []
    vf += [f"scale=w='trunc({W}*{z}/2)*2':h='trunc({H}*{z}/2)*2':eval=frame",
           f"crop={W}:{H}:x='{fr['fx']:.1f}*({z}-1)':y='{fr['fy']:.1f}*({z}-1)'", "setsar=1"]
    if k:
        vf.append("eq=brightness='0.18*max(0,1-t/0.13)':eval=frame")
    vf += ["tpad=stop_mode=clone:stop_duration=1", "format=yuv420p"]
    return ",".join(vf)


def render_base(cfg, plan, words, clips, tl, anchors, W, H, work):
    """Cut, grade, crop and zoom every segment, then join them."""
    listing = []
    for k, g in enumerate(tl.segs):
        clip = clips[g["clip"]]
        start = g["from"] / tl.fps
        punches = []
        for z in plan["zooms"]:
            t = tl.word(words[z["word"]])
            if t and words[z["word"]]["clip"] == g["clip"] and start <= t[0] < start + g["frames"] / tl.fps:
                punches.append((t[0] - start, z["scale"]))
        vf = segment_vf(cfg, clip, framing(clip, anchors[g["clip"]], W, H), W, H, k, punches)
        ff("-ss", f"{g['s']:.3f}", "-i", clip["path"], "-vf", vf, "-frames:v", g["frames"], "-an",
           "-c:v", "libx264", "-preset", "ultrafast", "-crf", "12", *BT709, f"seg{k}.mp4", cwd=work)
        listing.append(f"file 'seg{k}.mp4'\n")
    write_text(os.path.join(work, "list.txt"), "".join(listing))
    ff("-f", "concat", "-safe", "0", "-i", "list.txt", "-c", "copy", "base.mp4", cwd=work)


def render(cfg, plan, words, clips, aspect):
    """Render one output shape. Returns the paths written."""
    W, H = SIZES[aspect]
    fps, style = cfg["FPS"], plan["style"]
    if not cfg.get("FONT") or not os.path.exists(cfg["FONT"]):
        raise ValueError("Font file not found. Run the setup cell again.")
    encoder = cfg.get("ENCODER") or pick_encoder()
    tl = build_timeline(plan, words, clips, cfg)
    if not tl.segs:
        raise ValueError("Nothing left to render; check \"keep\" in the plan.")
    end = tl.speech_frames / fps
    seconds = plan["end_card"]["seconds"]
    outro = cfg["OUTRO"] if seconds is None else seconds
    total = tl.speech_frames + round(outro * fps)
    T = total / fps

    work = os.path.join(cfg["WORK"], "render_" + aspect.replace(":", "x"))
    shutil.rmtree(work, ignore_errors=True)
    os.makedirs(os.path.join(work, "fonts"))
    shutil.copy(cfg["FONT"], os.path.join(work, "fonts"))

    anchors = {c: face_anchor(clips[c]) for c in {g["clip"] for g in tl.segs}}
    frames = {c: framing(clips[c], anchors[c], W, H) for c in anchors}
    render_base(cfg, plan, words, clips, tl, anchors, W, H, work)
    cap_y = {c: caption_y(fr, W, H) for c, fr in frames.items()}
    write_text(os.path.join(work, "subs.ass"), captions_ass(plan, words, tl, cfg, W, H, cap_y))
    mix = mix_audio(cfg, plan, words, clips, tl, T)
    logo = load_logo(cfg)

    inputs, graph = ["-i", "base.mp4"], []
    blur = max(2, int(min(W, H) * 0.02))
    head = f"[0:v]tpad=stop_mode=clone:stop_duration={outro + 0.5:.3f}"
    if outro > 0:
        head += f",boxblur={blur}:2:enable='gte(t,{end:.3f})'"
    graph.append(head + "[v0]")
    last, n = "v0", 0

    def overlay(args, chain, enable):
        nonlocal last, n
        inputs.extend(args)
        n += 1
        graph.append(f"[{n}:v]{chain}[o{n}]")
        graph.append(f"[{last}][o{n}]overlay=0:0:eof_action=pass:enable='{enable}'[v{n}]")
        last = f"v{n}"

    def png(img, name, a, b, fade=0.15):
        img.save(os.path.join(work, name))
        chain = f"format=rgba,fade=t=in:st={a:.3f}:d={fade}:alpha=1"
        if b < T - 0.01:
            chain += f",fade=t=out:st={max(a, b - fade):.3f}:d={fade}:alpha=1"
        overlay(["-loop", "1", "-framerate", str(fps), "-t", f"{T:.3f}", "-i", name], chain,
                f"between(t,{a:.3f},{b:.3f})")

    for o in plan["overlays"]:
        t = overlay_times(o, words, tl) if o["type"] == "broll" else None
        if not t:
            continue
        src = os.path.abspath(p(cfg, "broll", o["file"]))
        still = src.lower().endswith(IMAGE_EXT)
        args = (["-loop", "1", "-framerate", str(fps)] if still else []) + ["-t", f"{o['seconds']:.2f}", "-i", src]
        overlay(args, f"scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},setsar=1,fps={fps},"
                      f"setpts=PTS-STARTPTS+{t[0]:.3f}/TB", f"between(t,{t[0]:.3f},{t[1]:.3f})")
    if logo:
        draw_logo(W, H, logo).save(os.path.join(work, "logo.png"))
        overlay(["-loop", "1", "-framerate", str(fps), "-t", f"{T:.3f}", "-i", "logo.png"], "format=rgba",
                f"lt(t,{end:.3f})")
    face_top = min(fr["fy"] - fr["fh"] / 2 * 1.2 for fr in frames.values())
    k = 0
    for o in plan["overlays"]:
        t = overlay_times(o, words, tl) if o["type"] == "pills" else None
        if not t:
            continue
        for it, box in zip(o["items"], pill_layout(len(o["items"]), W, H, face_top)):
            w = tl.word(words[it["at"]])
            if w:
                png(draw_pill(W, H, cfg["FONT"], it["text"], it["icon"], box, style), f"pill{k}.png", w[0], t[1])
                k += 1
    card = plan["end_card"]
    if outro > 0 and (logo or card["headline"] or card["accent"] or card["tagline"]):
        png(draw_endcard(W, H, cfg["FONT"], card, style, logo), "end.png", end, T + 1, min(0.4, outro / 2))
    graph.append(f"[{last}]ass=subs.ass:fontsdir=fonts,format=yuv420p[out]")

    stem = os.path.splitext(clips[0]["name"])[0] + "_" + aspect.replace(":", "x")
    exports = p(cfg, "exports")
    os.makedirs(exports, exist_ok=True)
    out = {"video": os.path.join(exports, stem + ".mp4"), "srt": os.path.join(exports, stem + ".srt"),
           "thumb": os.path.join(exports, stem + "_thumb.jpg")}
    graph = ";".join(graph)
    if len(graph) < 20000:
        filt = ["-filter_complex", graph]
    else:
        write_text(os.path.join(work, "graph.txt"), graph)
        filt = ["-/filter_complex", "graph.txt"]
    ff(*inputs, "-i", os.path.abspath(mix), *filt, "-map", "[out]", "-map", f"{n + 1}:a",
       "-frames:v", total, "-t", f"{T:.3f}", "-r", fps, "-c:v", *encoder, "-pix_fmt", "yuv420p", *BT709,
       "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", "final.mp4", cwd=work)
    shutil.copy(os.path.join(work, "final.mp4"), out["video"])
    write_text(out["srt"], srt(plan, words, tl))

    t = tl.word(words[plan["thumbnail"]["word"]])
    ff("-ss", f"{min(t[0] + 0.1, end - 2 / fps) if t else 0:.3f}", "-i", "base.mp4", "-frames:v", "1",
       "frame.png", cwd=work)
    draw_thumbnail(Image.open(os.path.join(work, "frame.png")), cfg["FONT"],
                   plan["thumbnail"]["text"], style, logo).save(out["thumb"], quality=92)
    return out


# ---------- review + QC ----------
def storyboard(plan, words, segs, fps=30):
    tl = Timeline(segs, fps)
    zoomed = {z["word"] for z in plan["zooms"]}
    rows = []
    for c in chunks_of(plan, words, tl):
        idx = {w["i"] for w in c["words"]}
        gfx = []
        for o in plan["overlays"]:
            if o["type"] == "pills":
                gfx += ["pill: " + it["text"] for it in o["items"] if it["at"] in idx]
            elif o["at"] in idx:
                gfx.append(f"big text: {o['small']} {o['big']}" if o["type"] == "punch" else "b-roll: " + o["file"])
        rows.append({"time": f"{c['start']:.1f}s", "words": f"{c['words'][0]['i']}-{c['words'][-1]['i']}",
                     "caption": " ".join(w["w"] for w in c["words"]), "zoom": "yes" if idx & zoomed else "",
                     "graphics": ", ".join(gfx)})
    return rows


def qc(path, cfg):
    info, loud = probe(path), loudness(path, cfg["TARGET_LUFS"])
    sheet = os.path.splitext(path)[0] + "_qc.jpg"
    rate = min(1.0, 30 / max(info["dur"], 1))  # long videos: 30 evenly spaced frames
    ff("-i", path, "-vf", f"fps={rate:.5f},scale=240:-1,tile=6x5", "-frames:v", "1", sheet)
    warnings = []
    if abs(loud["i"] - cfg["TARGET_LUFS"]) > 1:
        warnings.append(f"Loudness is {loud['i']} LUFS, target {cfg['TARGET_LUFS']}.")
    if loud["tp"] > -1:
        warnings.append(f"Peaks are high ({loud['tp']} dBTP).")
    text = (f"{os.path.basename(path)}: {info['w']}x{info['h']} {info['fps']:.0f}fps {info['dur']:.2f}s "
            f"audio={info['audio']} | {loud['i']} LUFS, peak {loud['tp']} dBTP, range {loud['lra']} LU")
    text += "".join("\n  WARNING: " + w for w in warnings)
    return {"text": text, "sheet": sheet, "warnings": warnings, "lufs": loud["i"], "info": info}


def parse_instructions(text):
    """Extract structured overrides (theme, brand, outputs, lufs, max_gap, outro, end_card, fixes) from instructions.md."""
    out = {}
    if not text:
        return out
    for m in re.finditer(r"(?im)^\s*[-*]?\s*(theme|brand|outputs|lufs|max_gap|outro|headline|accent|tagline|fixes)\s*:\s*(.+?)\s*$", text):
        k, v = m.group(1).lower(), m.group(2).strip()
        if k in ("lufs", "max_gap", "outro"):
            try:
                out[k] = float(v)
            except ValueError:
                pass
        else:
            out[k] = v
    if "theme" not in out:
        low = text.lower()
        if "green" in low and "red" not in low:
            out["theme"] = "green"
        elif "red" in low and "green" not in low:
            out["theme"] = "red"
    return out


def apply_instructions(cfg, plan, words, text):
    """Apply parsed instructions.md overrides to cfg and plan (works with or without an API key)."""
    inst = parse_instructions(text)
    if inst.get("theme") in THEMES:
        cfg["THEME"] = inst["theme"]
        plan["style"] = dict(THEMES[inst["theme"]])
    if "outputs" in inst:
        cfg["OUTPUTS"] = inst["outputs"]
    if "lufs" in inst:
        cfg["TARGET_LUFS"] = inst["lufs"]
    if "max_gap" in inst:
        cfg["MAX_GAP"] = inst["max_gap"]
    if "outro" in inst:
        cfg["OUTRO"] = inst["outro"]
    ec = plan.setdefault("end_card", {})
    if "headline" in inst:
        ec["headline"] = inst["headline"]
    if "accent" in inst:
        ec["accent"] = inst["accent"]
    if "tagline" in inst:
        ec["tagline"] = inst["tagline"]
    if "fixes" in inst:
        plan = apply_fixes(plan, words, inst["fixes"])
    return plan


if __name__ == "__main__" and "cfg" in globals():  # inside the notebook, after the setup cell
    finish_setup(cfg)  # noqa: F821
