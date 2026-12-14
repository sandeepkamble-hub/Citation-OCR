"""Fixes from the Quality Gap analysis of batch 2516SC (2026-12-10): specks beside a letter, a blank field's box read
again without specks, a letter misread as a digit in a coded field, and no line-orientation step in the engine."""
import sys
from pathlib import Path

import numpy as np

SRC = Path(__file__).resolve().parents[2] / "Source_Code"
sys.path[:0] = [str(SRC / sub) for sub in ("core", "ocr_engine", "field_extraction", "batch_processing")]
import cell_reread  # noqa: E402
import code_lists  # noqa: E402
import extractor  # noqa: E402

SIZE = (2555, 3339)


def line(text, x, y, w=120, h=34):
    return extractor.Line(text, [[x, y], [x + w, y], [x + w, y + h], [x, y + h]], 0.99)


def captions_row():
    names = {"Sex": 706, "Hair": 822, "Eyes": 956, "Height": 1102, "Weight": 1269, "Race / Ethnicity": 1430,
             "State": 1320}
    return [line(t, x, 955 if t != "State" else 1030, 80 if t != "Race / Ethnicity" else 170) for t, x in names.items()]


def test_a_speck_after_the_race_letter_is_dropped():
    lines = captions_row() + [line("B.", 1500, 990, 40)]
    results, _ = extractor.extract(lines, SIZE)
    assert results["Race"].value == "B"


def test_letters_misread_as_digits_in_coded_fields():
    assert code_lists.to_code("Eyes", "8RN") == "BRO"
    assert code_lists.to_code("Hair", "8LK") == "BLK"
    assert code_lists.to_code("Color", "8LK") == "BLK"
    assert code_lists.to_code("Eyes", "123") == ""


def page_with_letter_and_specks():
    gray = np.full((SIZE[1], SIZE[0]), 255, dtype=np.uint8)
    gray[995:1021, 1500:1518] = 0              # the letter: 26 px high
    for x, y in ((1460, 1000), (1475, 1012), (1530, 996)):
        gray[y:y + 3, x:x + 3] = 0               # specks
    gray[960:1040, 1422:1425] = 0               # the box's left table line: taller than a letter
    return gray


def test_cleaned_box_keeps_the_letter_and_drops_specks_and_table_lines():
    import cv2
    lines = captions_row()
    x, cap, _ = cell_reread.caption_spots(lines, "RaceEthnicity")[0]
    box = cell_reread.cell_box(lines, x, cap, SIZE)
    assert box[0] < 1500 and box[2] > 1518 and box[1] <= 990 and box[3] > 1021
    image = cell_reread.cleaned_value_image(page_with_letter_and_specks(), box, cap.height)
    count, _, stats, _ = cv2.connectedComponentsWithStats((image[:, :, 0] < 128).astype(np.uint8))
    assert count == 2 and stats[1, cv2.CC_STAT_HEIGHT] == 26     # only the letter is left


def test_blank_race_is_read_again_from_its_box():
    lines = captions_row() + [line("7", 1456, 990, 30)]           # specks read as "7": rejected the first time
    results, _ = extractor.extract(lines, SIZE)
    assert results["Race"].value == ""
    seen = []

    def recognize(images):
        seen.append(images[0].shape)
        return [("B", 0.98)]

    done = cell_reread.fill_blanks(results, lines, SIZE, page_with_letter_and_specks(), recognize)
    assert results["Race"].value == "B" and done == {"Race": "B"} and len(seen) == 1
    assert results["Race"].candidates[-1]["rule"] == cell_reread.RULE


def test_a_value_read_the_first_time_is_never_read_again():
    lines = captions_row() + [line("H", 1500, 990, 30)]
    results, _ = extractor.extract(lines, SIZE)
    done = cell_reread.fill_blanks(results, lines, SIZE, page_with_letter_and_specks(), lambda im: [("", 0.0)])
    assert results["Race"].value == "H" and "Race" not in done
    assert not any(c["rule"] == cell_reread.RULE for c in results["Race"].candidates)


def test_an_empty_box_stays_blank():
    lines = captions_row()
    results, _ = extractor.extract(lines, SIZE)
    blank = np.full((SIZE[1], SIZE[0]), 255, dtype=np.uint8)
    done = cell_reread.fill_blanks(results, lines, SIZE, blank, lambda im: [("X", 0.99)])
    assert done == {} and results["Race"].value == ""


def test_engine_has_no_line_orientation_step():
    text = (SRC / "ocr_engine" / "engine.py").read_text(encoding="utf-8")
    assert '"Global.use_cls": False' in text and "cls_and_rotate(" not in text
