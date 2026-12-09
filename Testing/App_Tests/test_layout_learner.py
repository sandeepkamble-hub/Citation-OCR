"""Layout learning works from the image alone: two pages of one form (one scanned a little lower) are one layout."""
import sys
from pathlib import Path

import numpy as np
from PIL import Image

SRC = Path(__file__).resolve().parents[2] / "Source_Code"
sys.path[:0] = [str(SRC / "layout_learning")]
import layout_learner as ll  # noqa: E402


def form(path, shift=0, rules=(300, 500, 700, 900, 1100, 1300), width=1500, box=True):
    page = np.full((1800, width), 255, dtype=np.uint8)
    for y in rules:
        page[y + shift:y + shift + 3, 100:1300] = 0          # a rule 1200 px (4 inches at 300 DPI) long
    page[300 + shift:1300 + shift, 100:103] = 0               # a vertical rule
    if box:
        page[620 + shift:640 + shift, 400:420] = 0           # a 20 px box (0.067 in)... with an empty inside
        page[624 + shift:636 + shift, 404:416] = 255
    Image.fromarray(page).convert("1").save(path, dpi=(300, 300))


def test_same_form_scanned_twice_and_a_different_form(tmp_path):
    a, b, c = tmp_path / "a.tif", tmp_path / "b.tif", tmp_path / "c.tif"
    form(a)
    form(b, shift=12)                                         # the same form, scanned 12 px (0.04 in) lower
    form(c, rules=(250, 420, 610, 1000, 1250, 1500))          # another form
    result = ll.learn([a, b, c])
    sizes = sorted(item["images"] for item in result["layouts"])
    assert sizes == [1, 2]
    two = next(item for item in result["layouts"] if item["images"] == 2)
    assert len(two["horizontal_rules"]) == 6 and two["scan_shift_in"]["max"] - two["scan_shift_in"]["min"] >= 0.03


def test_save_keeps_the_previous_file(tmp_path):
    result = {"layouts": [], "images": 0, "unreadable": []}
    ll.save(result, tmp_path)
    ll.save(result, tmp_path)
    assert (tmp_path / "learned_layouts.json").exists() and len(list(tmp_path.glob("*.bak.json"))) == 1
