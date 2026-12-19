"""Offline verification suite for the consolidated RavenEdge video editor repo."""
import json
import os
import shutil
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.dont_write_bytecode = True

from src import engine as E  # noqa: E402
from src import keep_alive as KA  # noqa: E402


def test_notebook():
    nb_path = os.path.join(ROOT, "colab_runner.ipynb")
    with open(nb_path, encoding="utf-8") as f:
        nb = json.load(f)
    assert nb["nbformat"] == 4
    assert nb["metadata"]["accelerator"] == "GPU"
    code_cells = ["".join(c["source"]) for c in nb["cells"] if c["cell_type"] == "code"]
    assert len(code_cells) == 4, f"expected 4 code cells, got {len(code_cells)}"
    for i, src in enumerate(code_cells):
        compile(src, f"colab_cell_{i}", "exec")
    assert "colab-connect-button" in code_cells[0]
    print("notebook: ok")


def test_instructions_and_themes():
    inst = """
    theme: green
    brand: RavenEdge
    outputs: 9:16
    lufs: -14
    headline: Let's grow
    accent: smarter.
    tagline: WEBSITES · APPS
    fixes: revenue -> RavenEdge
    """
    parsed = E.parse_instructions(inst)
    assert parsed["theme"] == "green"
    assert parsed["lufs"] == -14.0
    assert parsed["headline"] == "Let's grow"

    words = [{"i": 0, "clip": 0, "s": 0.2, "e": 0.5, "w": "Contact", "p": 1.0},
             {"i": 1, "clip": 0, "s": 0.6, "e": 1.0, "w": "revenue", "p": 0.4}]
    clips = [{"dur": 4.0, "w": 1080, "h": 1920, "name": "a.mp4"}]
    cfg = E.default_cfg()
    plan = E.heuristic_plan(words, clips, "green RavenEdge")
    plan = E.apply_instructions(cfg, plan, words, inst)
    assert plan["style"]["accent"] == "#12965A"
    assert plan["fixes"]["1"] == "RavenEdge"
    assert plan["end_card"]["headline"] == "Let's grow"
    cleaned = E._strip_additional_props(E.LLM_SCHEMA)
    assert "additionalProperties" not in json.dumps(cleaned)
    print("instructions & green theme: ok")


def test_keep_alive():
    t = KA.start_python_keep_alive(interval=1)
    assert t.is_alive()
    KA.stop_python_keep_alive()
    assert "colab-connect-button" in KA.JS_KEEP_ALIVE
    assert KA.BOOKMARKLET.startswith("javascript:")
    print("keep_alive: ok")


def test_smoke_render():
    tmp = tempfile.mkdtemp(prefix="re_repo_test_")
    try:
        cfg = E.default_cfg(DRIVE_ROOT=os.path.join(tmp, "drive"), WORK=os.path.join(tmp, "work"), OUTPUTS="9:16")
        cfg["ENCODER"] = E.pick_encoder("libx264")
        E.make_folders(cfg)
        E.ff("-f", "lavfi", "-i", "testsrc2=s=1080x1920:r=30:d=4", "-f", "lavfi", "-i", "sine=f=220:d=4",
             "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest",
             E.p(cfg, "raw", "clip.mp4"))
        clips = E.ingest(cfg)
        words = [{"i": 0, "clip": 0, "s": 0.3, "e": 0.7, "w": "Hello", "p": 1.0},
                 {"i": 1, "clip": 0, "s": 0.8, "e": 1.3, "w": "RavenEdge", "p": 1.0}]
        plan = E.heuristic_plan(words, clips, "green RavenEdge")
        out = E.render(cfg, plan, words, clips, "9:16")
        r = E.qc(out["video"], cfg)
        assert (r["info"]["w"], r["info"]["h"]) == (1080, 1920)
        assert os.path.getsize(out["video"]) > 0
        print("smoke render (with bundled SVG logo & green theme):", r["text"])
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    test_notebook()
    test_instructions_and_themes()
    test_keep_alive()
    test_smoke_render()
    print("ALL REPO TESTS PASSED")
