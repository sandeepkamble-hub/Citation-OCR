"""The handwriting step of one image: cut out the filled-in boxes of the Phase 1 section, read them with the local
handwriting model, and use a reading only when it fits the field. Printed values stay as they are where nothing fits.

Only the fields listed in app_config.HANDWRITING_FIELDS are read (the ones where the model was measured to help).
Everything the model proposed is kept in the image's internal record for QC and troubleshooting.
"""
import numpy as np
from PIL import Image

import app_config as cfg
import extractor
import handwriting_fields as hf
import handwriting_grid as grid


def _corners(box):
    x0, y0, x1, y1 = (int(v) for v in box)
    return [[x0, y0], [x1, y0], [x1, y1], [x0, y1]]


def apply(path, results, section_info, reader, record):
    """Replaces results[field] by the handwritten reading where one fits. Adds record["handwriting"]."""
    info = {"layout": grid.LAYOUT, "fields": {}}
    record["handwriting"] = info
    end_y = section_info.get("end_y")
    if end_y is None:
        record["warnings"].append("handwriting:section_end_not_found")
        return
    with Image.open(path) as image:
        gray = image.convert("L")
    ink = np.array(gray) < 128
    rules = grid.find_rules(ink, end_y)
    if rules is None:
        record["warnings"].append("handwriting:layout_not_recognised")
        return
    for field in cfg.HANDWRITING_FIELDS:
        box = grid.ink_box(ink, grid.cell_box(ink, rules, field))
        if box is None:                                   # nothing written there
            info["fields"][field] = {"written": False}
            continue
        candidates = reader.candidates(gray.crop(box), field)
        raw, value, chance = hf.choose(field, candidates)
        info["fields"][field] = {"written": True, "box": list(map(int, box)), "candidates": candidates,
                                 "chosen": raw, "value": value, "chance": chance}
        if value:
            results[field] = extractor.Result(
                value, "", [raw], True,
                [{"text": raw, "line_text": "handwriting", "score": chance, "value": value, "rule": "",
                  "box": _corners(box)}], "handwriting")
