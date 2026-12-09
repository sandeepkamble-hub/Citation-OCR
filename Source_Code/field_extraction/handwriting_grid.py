"""Where the filled-in boxes of the Phase 1 section are, found from the form's printed rules (no OCR needed).

Layout "LAPD citation": the Phase 1 section is a table whose 10 horizontal rules lie at fixed distances above the
"CITATION DETAILS" line (measured on 5 pages of batch 20261207_2480SC: the distances differ by 1-3 pixels). The
vertical rules inside a row are found on the page and used when they are near the expected place. If the rules are not
where this layout expects them, nothing is cut out (the page is simply not handled by the handwriting step).

Pure functions on a boolean ink image (True = black): no files, nothing printed.
"""
import numpy as np

LAYOUT = "LAPD citation"
# Horizontal rules: distance from the top of the "CITATION DETAILS" line (pixels, negative = above).
RULES = (-598, -528, -462, -397, -332, -269, -201, -136, -73, -6)
RULE_TOLERANCE = 12          # a rule is accepted this many pixels from its expected place
MIN_RULES = 9                # of the 10
# Field -> (row between rule `row` and rule `row + 1`, left edge, right edge) as shares of the page width.
CELLS = {
    "DateOfViolation": (0, 0.017, 0.282),
    "Time": (0, 0.282, 0.448),
    "Class": (0, 0.828, 0.891),
    "RaceEthnicity": (4, 0.017, 0.268),
    "Sex": (4, 0.268, 0.388),
    "Hair": (4, 0.388, 0.549),
    "Eyes": (4, 0.549, 0.700),
    "Height": (4, 0.700, 0.842),
    "Weight": (4, 0.842, 0.981),
    "YearOfVeh": (5, 0.699, 0.842),
    "Make": (5, 0.842, 0.981),
    "Model": (6, 0.699, 0.842),
    "BodyStyle": (6, 0.842, 0.981),
    "Color": (7, 0.840, 0.980),
}
CAPTION_SHARE = 0.38         # the printed caption fills about the top 38% of a box; the writing is read below it
SNAP = 0.02                  # a vertical rule is used when it is within this share of the page width of the expected one


def _runs(flags):
    """[(start, end)] of consecutive True values."""
    d = np.diff(np.concatenate(([0], np.asarray(flags, dtype=np.int8), [0])))
    return list(zip(np.where(d == 1)[0], np.where(d == -1)[0]))


def find_rules(ink, end_y):
    """The y of each of the 10 horizontal rules (None where not found), or None when the layout does not fit."""
    height, width = ink.shape
    found = []
    for expected in RULES:
        centre = int(end_y + expected)
        best = None
        for y in range(max(0, centre - RULE_TOLERANCE), min(height, centre + RULE_TOLERANCE + 1)):
            runs = _runs(ink[y])
            longest = max((e - s for s, e in runs), default=0)
            if longest > 0.5 * width and (best is None or longest > best[1]):
                best = (y, longest)
        found.append(None if best is None else best[0])
    if sum(y is not None for y in found) < MIN_RULES:
        return None
    # fill a missing rule from the expected distance
    return [y if y is not None else int(end_y + e) for y, e in zip(found, RULES)]


def _verticals(ink, y0, y1):
    """x positions (as shares of the width) of vertical rules between two rows."""
    seg = ink[y0 + 4:y1 - 3]
    if seg.shape[0] < 10:
        return []
    columns = seg.sum(axis=0) > 0.8 * seg.shape[0]
    return [((s + e) / 2) / ink.shape[1] for s, e in _runs(columns)]


def cell_box(ink, rules, field):
    """(left, top, right, bottom) in pixels of the area where the writing for a field is, below its printed caption."""
    row, left, right = CELLS[field]
    y0, y1 = rules[row], rules[row + 1]
    width = ink.shape[1]
    verticals = _verticals(ink, y0, y1)

    def snap(expected):
        near = [v for v in verticals if abs(v - expected) <= SNAP]
        return min(near, key=lambda v: abs(v - expected)) if near else expected

    x0, x1 = snap(left) * width, snap(right) * width
    top = y0 + (y1 - y0) * CAPTION_SHARE
    return int(x0 + 5), int(top), int(x1 - 5), int(y1 - 3)


def ink_box(ink, box, min_pixels=60):
    """The tight box around the writing inside `box`, or None when there is (almost) nothing written."""
    x0, y0, x1, y1 = box
    part = ink[y0:y1, x0:x1]
    if part.sum() < min_pixels:
        return None
    rows, cols = np.where(part.any(axis=1))[0], np.where(part.any(axis=0))[0]
    return x0 + cols.min(), y0 + rows.min(), x0 + cols.max() + 1, y0 + rows.max() + 1
