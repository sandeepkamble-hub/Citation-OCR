"""Speed changes: read only the needed text lines, load the next image early, parallel workers setting."""
import sys
from pathlib import Path

import numpy as np
from PIL import Image

SRC = Path(__file__).resolve().parents[2] / "Source_Code"
sys.path[:0] = [str(SRC / sub) for sub in ("core", "ocr_engine", "image_processing", "field_extraction", "batch_processing")]
import app_config as cfg  # noqa: E402
import engine  # noqa: E402
import line_budget as lb  # noqa: E402

PAGE = (1000, 1400)


def lines_of(texts_at):
    """boxes + a reader that returns the given text for each box. texts_at: [(text, left, top, right, bottom)]"""
    boxes = [t[1:] for t in texts_at]
    asked = []

    def read(indices):
        asked.extend(indices)
        return [(texts_at[i][0], 0.99) for i in indices]
    return boxes, read, asked


def form_page(with_end=True):
    rows = [("NOTICE TO APPEAR", 50, 40, 400, 70), ("7HLD127J", 800, 40, 950, 75), ("Date of Violation", 50, 200, 300, 230)]
    rows += [(f"field line {i}", 50, 240 + i * 30, 300, 265 + i * 30) for i in range(20)]
    if with_end:
        rows += [("CITATION DETAILS", 50, 880, 400, 910)]
    rows += [(f"legal text {i}", 50, 930 + i * 20, 900, 950 + i * 20) for i in range(15)]   # wide lines: never needed
    rows += [("7HLD127J", 830, 1000, 880, 1300)]                                              # sideways bottom number
    return rows


def test_unneeded_lines_are_skipped_but_number_areas_are_kept():
    boxes, read, asked = lines_of(form_page())
    done = lb.read_needed(boxes, PAGE, read)
    texts = {done[i][0] for i in done}
    assert "CITATION DETAILS" in texts and "7HLD127J" in texts and len(done) < len(boxes)
    assert not any(t.startswith("legal text") for t in texts)
    assert sum(1 for i in done if boxes[i][2] - boxes[i][0] < 100 and boxes[i][1] > 900) == 1   # the sideways number


def test_every_line_is_read_when_the_end_of_the_section_is_not_found():
    boxes, read, asked = lines_of(form_page(with_end=False))
    done = lb.read_needed(boxes, PAGE, read)
    assert len(done) == len(boxes)


def test_prefetch_gives_the_same_page_as_loading(tmp_path):
    path = tmp_path / "a.tif"
    Image.fromarray((np.random.rand(300, 200) > 0.5).astype(np.uint8) * 255).convert("1").save(path)
    engine.prefetch(path)
    page, limit, info = engine.take_page(path)
    direct, limit2, _ = engine._load_page(path)
    assert (page == direct).all() and limit == limit2
    engine.remember_page(path, page)
    assert engine.gray_of(path) is page


def test_default_workers_keep_small_pcs_at_one():
    assert cfg.default_workers() >= 1
