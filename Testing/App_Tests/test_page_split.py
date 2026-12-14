"""Two-part pages (form on the left, pictures on the right): only the left part is read."""
import sys
from pathlib import Path

import numpy as np

SRC = Path(__file__).resolve().parents[2] / "Source_Code"
sys.path[:0] = [str(SRC / sub) for sub in ("core", "image_processing", "field_extraction", "batch_processing")]
import page_split as ps  # noqa: E402
import captions  # noqa: E402
import extractor  # noqa: E402


def page(width=1000, height=1400):
    return np.full((height, width), 255, dtype=np.uint8)


def text_block(g, x0, x1):
    """Text-like rows: dashes with gaps (about 11% dark overall, no solid blocks)."""
    for y in range(60, 1340, 12):
        for x in range(x0, x1, 12):
            g[y:y + 4, x:x + 4] = 0


def form_on_left(g):
    text_block(g, 40, 480)
    g[300:306, 40:480] = 0


def test_two_part_page_is_cut_at_the_gap():
    g = page()
    form_on_left(g)
    g[250:1300, 530:960] = 30                     # a dark photo on the right, a clear gap from x=480 to x=530
    limit, info = ps.find_left_part(g)
    assert limit is not None and 470 <= limit <= 490 and info["split"] and info["right_ink"] > 0.08


def test_full_width_form_is_read_whole():
    g = page()
    form_on_left(g)
    text_block(g, 520, 960)                       # text across the whole page
    assert ps.find_left_part(g)[0] is None        # ... even with a gutter between two columns: no pictures, no cut


def test_blank_or_text_only_right_side_is_not_a_picture():
    g = page()
    form_on_left(g)
    g[100:106, 600:900] = 0                       # a few text lines on the right (far less than a photo)
    assert ps.find_left_part(g)[0] is None        # the old single-part sample pages must keep their right side
    assert ps.find_left_part(page())[0] is None   # an empty page


def light_picture(g, top, bottom, x0=530, x1=960):
    """A light picture: only its frame (four thin edges) and a few marks inside, no dark blocks."""
    g[top:top + 6, x0:x1] = 0
    g[bottom:bottom + 6, x0:x1] = 0
    g[top:bottom, x0:x0 + 6] = 0
    g[top:bottom, x1:x1 + 6] = 0
    g[top + 40:top + 80, x0 + 60:x0 + 300] = 0     # a few marks inside


def test_light_pictures_with_frames_are_also_a_two_part_page():
    g = page()
    form_on_left(g)
    light_picture(g, 150, 600)
    light_picture(g, 700, 1250)
    limit, info = ps.find_left_part(g)
    assert limit is not None and 470 <= limit <= 490 and info["frames"] >= 4


def test_one_light_picture_or_a_stray_line_is_not_enough():
    g = page()
    form_on_left(g)
    g[300:306, 530:960] = 0                       # one long line on the right (a rule under a heading)
    g[800:806, 530:960] = 0
    assert ps.find_left_part(g)[0] is None


def test_narrow_gap_with_a_stray_line_is_still_found():
    g = page(2000, 1400)
    text_block(g, 40, 900)
    g[100:1300, 930:932] = 0                      # the form's own border line
    g[250:1300, 1050:1960] = 30                   # photo; the clear gap is only x=932..1050 (5.9% wide)
    g[:, 990:992] = 0                             # a stray vertical speck line splits the gap in two narrower ones
    limit, _ = ps.find_left_part(g)
    assert limit is not None


def lines(*texts):
    return [extractor.Line(t, [[10, 100 + 40 * i], [400, 100 + 40 * i], [400, 130 + 40 * i], [10, 130 + 40 * i]], 0.99)
            for i, t in enumerate(texts)]


def test_year_caption_with_dots_and_next_row_caption_is_not_a_value():
    found = captions.find_captions("Yr. of Veh.")
    assert [f[2] for f in found] == ["YearOfVeh"] and found[0][3] == "Yr of Veh"
    page_lines = lines("Yr. of Veh.", "2018", "Model", "Registered Owner or Lessee")
    results, _ = extractor.extract(page_lines, (1000, 1400))
    assert results["YearOfVeh"].value == "18"
    assert results["Model"].value == ""           # the empty Model box must not take the next row's caption
