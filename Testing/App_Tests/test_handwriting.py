"""Handwriting step: field choice from the model's candidates, form grid, and the step inside process_image (fake reader)."""
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

SRC = Path(__file__).resolve().parents[2] / "Source_Code"
sys.path[:0] = [str(SRC / sub) for sub in ("core", "ocr_engine", "field_extraction", "validation", "batch_processing")]
import handwriting_fields as hf  # noqa: E402
import handwriting_grid as grid  # noqa: E402
import run_batch as rb  # noqa: E402
import app_config as cfg  # noqa: E402


def test_choose_takes_the_best_fitting_candidate():
    cands = [("1 1/21 1 261", 0.9), ("11/21/26", 0.4), ("99/99/99", 0.3)]
    raw, value, chance = hf.choose("DateOfViolation", cands)
    assert value == "112126" and chance == 0.4                      # the first (best chance) that is a real date
    assert hf.choose("DateOfViolation", [("99/99/99", 0.9), ("hello", 0.5)]) == ("", "", 0.0)
    assert hf.choose("DateOfViolation", [("112126", 0.5)])[1] == "112126"
    assert hf.choose("Time", [("1 0 : 53", 0.6)])[1] == "1053"
    assert hf.choose("Time", [("25:99", 0.6)])[1] == ""              # not a real time
    assert hf.choose("Sex", [("x", 0.9), ("f", 0.2)])[1] == "F"
    assert hf.choose("Height", [("5'11\"", 0.7)])[1] == "511"
    assert hf.choose("YearOfVeh", [("2018", 0.5)])[1] == "18"
    assert hf.choose("Weight", [("1", 0.5), ("216", 0.4)])[1] == "216"


FORM_RULES = [598 - 0, 528, 462, 397, 332, 269, 201, 136, 73, 6]      # distances above the CITATION DETAILS line


def made_up_form(width=1284, height=2105, end_y=990):
    """A blank form image with the 10 printed rules and the left / right frame lines, plus 'writing' in two boxes."""
    image = Image.new("1", (width, height), 1)
    draw = ImageDraw.Draw(image)
    rules = [end_y - d for d in FORM_RULES]
    for y in rules:
        draw.line([(20, y), (width - 20, y)], fill=0, width=3)
    for x in (20, width - 20):
        draw.line([(x, rules[0]), (x, rules[-1])], fill=0, width=3)
    return image, rules


def test_grid_finds_the_boxes_and_ink(tmp_path):
    image, rules = made_up_form()
    ink = np.array(image) == 0
    found = grid.find_rules(ink, 990)
    assert found is not None and all(abs(a - b) <= 2 for a, b in zip(found, rules))
    box = grid.cell_box(ink, found, "Sex")
    assert grid.ink_box(ink, box) is None                           # nothing written yet
    ImageDraw.Draw(image).text((box[0] + 20, box[1] + 5), "FFFF", fill=0)
    assert grid.ink_box(np.array(image) == 0, box) is not None
    assert grid.find_rules(np.zeros((2105, 1284), dtype=bool), 990) is None   # a page without the form: no grid


class FakeReader:
    def candidates(self, image, field, count=5):
        return {"Sex": [("m", 0.2), ("f", 0.6)], "DateOfViolation": [("11/21/26", 0.5)]}.get(field, [("", 0.1)])


def test_step_inside_process_image(tmp_path):
    image, rules = made_up_form()
    d = ImageDraw.Draw(image)
    for field in ("Sex", "DateOfViolation"):
        box = grid.cell_box(np.array(image) == 0, rules, field)
        d.text((box[0] + 20, box[1] + 8), "XXXX", fill=0)
    path = tmp_path / "B_1.TIF"
    image.save(path)
    cap = [{"text": "CITATION DETAILS", "box": [[20, 990], [300, 990], [300, 1020], [20, 1020]],
            "recognition_score": 0.99},
           {"text": "NOTICE TO", "box": [[20, 100], [200, 100], [200, 130], [20, 130]], "recognition_score": 0.99}]
    read = lambda p: (cap, (1284, 2105))  # noqa: E731
    row, record = rb.process_image(read, path, "B", hand=FakeReader())
    assert row["Sex"] == "F" and row["DateOfViolation"] == "112126"
    assert record["handwriting"]["fields"]["Sex"]["chosen"] == "f"
    assert any("handwriting" in w for w in record["warnings"])      # flagged: to be looked at in QC
    off, _ = rb.process_image(read, path, "B")                      # handwriting off: printed path only
    assert off["Sex"] == "" and off["DateOfViolation"] == cfg.NO_DATE
