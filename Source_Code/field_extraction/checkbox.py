"""Commercial check boxes of the CHP 215 notice: "Commercial  [ ]Y [ ]N".

Owner rule (2026-12-10): only Y checked -> "Y". N checked, both checked or neither checked -> "N".
Boxes not found (another layout) -> blank.
(The separate "Commercial Vehicle" box is a different field and is not read.)
A checked box is filled in; an empty one shows an enclosed white hole. The boxes are found from the printed word "Commercial" and
sit at fixed distances from it (measured on 300 DPI scans, relative to the caption's top-left corner).
"""
import re

# Montebello-type notice (2026-12-14): "Time [ ] AM / [ ] PM" and "Commercial [ ] Yes [ ] No". The OCR often drops the box
# symbol, so the square boxes are found on the image: a square outline next to the printed word, ticked or empty inside.
SQUARE_MIN, SQUARE_MAX = 0.30, 0.85    # box side as a share of the printed line's height (a box is about 30 px at 500 DPI)
TICK_INK = 0.05                        # a ticked box has at least this share of dark pixels inside (an empty one about 0)
AM_PM = re.compile(r"^\W*\S?\s*(AM|PM)\W*$", re.I)

Y_BOX, N_BOX = (32, 45), (91, 45)     # centre of each box: (dx, dy) from the caption top-left, at 300 DPI
REFERENCE_WIDTH = 2555                # page width at 300 DPI, to scale the distances (line heights vary too much)
REACH_X, REACH_Y = 14, 12              # the look-out around the expected centre (a box measures about 18 x 16 px)
MIN_HOLE = 25                         # an empty box shows an enclosed white hole at least this many pixels big;
                                      # a checked one is filled in (what is left white inside is a few specks)


def _caption(lines):
    """The exact "Commercial" caption with the "Insurance" caption beside it (this layout only), or None."""
    for line in lines:
        if line.text.strip().strip(":").lower() != "commercial":
            continue
        for other in lines:
            if other is not line and re.search(r"nsu|surance|date of birth", other.text, re.I) \
                    and abs(other.top - line.top) < line.height and 0 < other.left - line.right < 12 * line.height:
                return line
    return None


def _checked(gray, cx, cy):
    """(checked, hole size). Checked when no enclosed white hole of MIN_HOLE pixels lies inside the box area."""
    import cv2
    import numpy as np

    x0, y0 = max(0, int(round(cx)) - REACH_X), max(0, int(round(cy)) - REACH_Y)
    white = (gray[y0: int(round(cy)) + REACH_Y + 1, x0: int(round(cx)) + REACH_X + 1] >= 128).astype(np.uint8)
    if white.size == 0:
        return False, 0
    count, labels, stats, _ = cv2.connectedComponentsWithStats(white, connectivity=4)
    height, width = white.shape
    holes = [stats[i, cv2.CC_STAT_AREA] for i in range(1, count)
             if stats[i, cv2.CC_STAT_LEFT] > 0 and stats[i, cv2.CC_STAT_TOP] > 0
             and stats[i, cv2.CC_STAT_LEFT] + stats[i, cv2.CC_STAT_WIDTH] < width
             and stats[i, cv2.CC_STAT_TOP] + stats[i, cv2.CC_STAT_HEIGHT] < height]
    biggest = int(max(holes, default=0))
    return biggest < MIN_HOLE, biggest


def read_commercial(gray, lines):
    """(value, detail). value "Y" or "N", or "" when the boxes are not found. detail: {} when the layout was not found, else the size of the white hole in each box."""
    caption = _caption(lines)
    if caption is None:
        return read_commercial_boxes(gray, lines)
    scale = gray.shape[1] / REFERENCE_WIDTH
    y, y_hole = _checked(gray, caption.left + Y_BOX[0] * scale, caption.top + Y_BOX[1] * scale)
    n, n_hole = _checked(gray, caption.left + N_BOX[0] * scale, caption.top + N_BOX[1] * scale)
    return ("Y" if y and not n else "N"), {"y_hole": y_hole, "n_hole": n_hole, "y": y, "n": n}


def _square_boxes(gray, x0, y0, x1, y1, line_height, max_fill=0.75, max_side=SQUARE_MAX, min_side=SQUARE_MIN, open_ok=False,
                  min_edge=0.85):
    """[(x, y, side)] of the square outlines (an empty or a ticked box) inside the window, left to right."""
    import cv2
    import numpy as np

    x0, y0 = max(0, int(x0)), max(0, int(y0))
    ink = (gray[y0:int(y1), x0:int(x1)] < 128).astype(np.uint8)
    if ink.size == 0:
        return []
    count, _labels, stats, _ = cv2.connectedComponentsWithStats(ink, connectivity=8)
    height, width = ink.shape
    found = []
    for i in range(1, count):
        x, y, w, h, area = (int(v) for v in stats[i])
        touches = x <= 0 or y <= 0 or x + w >= width or y + h >= height   # cut by the window: a line or a letter
        if touches or not (min_side * line_height <= w <= max_side * line_height) or not (min_side * line_height <= h <= max_side * line_height) or not 0.75 <= w / h <= 1.35:
            continue
        if area > max_fill * w * h:   # a solid blob (a full stop, a letter bar), not an outline
            continue
        cut = ink[y:y + h, x:x + w]   # the outline is a few pixels thick and may lean a little: look at a 3-pixel edge band
        edges = (cut[:3].max(axis=0).mean(), cut[-3:].max(axis=0).mean(), cut[:, :3].max(axis=1).mean(),
                 cut[:, -3:].max(axis=1).mean())
        if sorted(edges)[1 if open_ok else 0] < min_edge:   # all four sides drawn (boxes measure 0.6 or more, rounded corners included; letters at most 0.4); open_ok: one side may be missing (a gap in the scan)
            continue
        found.append((x0 + x, y0 + y, (w + h) // 2, w, h))
    return sorted(found)


def _ticked_box(gray, box):
    """True when the box holds a tick: the share of dark pixels in its inner part (outline excluded)."""
    x, y, _side, w, h = box
    inset_x, inset_y = max(3, int(w * 0.22)), max(3, int(h * 0.22))
    inner = gray[y + inset_y: y + h - inset_y, x + inset_x: x + w - inset_x]
    return inner.size > 0 and float((inner < 128).mean()) >= TICK_INK


def read_ampm(gray, lines):
    """(value, detail): "A" when only the AM box is ticked, "P" when only the PM box is, else "" (both, neither, not found)."""
    time = [l for l in lines if l.text.strip().strip(":").lower() == "time"]
    ticks = {}
    for line in lines:
        match = AM_PM.match(line.text.strip())
        if not match or not any(0 < line.left - t.right < 12 * t.height and -1.5 * t.height < line.top - t.top < 4 * t.height
                                for t in time):
            continue
        height = line.height
        cy = (line.top + line.bottom) / 2
        boxes = _square_boxes(gray, line.left - 1.5 * height, cy - 0.55 * height, line.left + 1.0 * height,
                              cy + 0.55 * height, height)
        if len(boxes) != 1:   # the Los Angeles County notice (2026-12-18): solid ticked boxes, rounded corners, faint outlines
            boxes = _square_boxes(gray, line.left - 1.5 * height, cy - 0.75 * height, line.left + 1.3 * height,
                                  cy + 0.75 * height, height, max_side=0.98, min_side=0.6, max_fill=0.92, min_edge=0.55, open_ok=True)
        if len(boxes) != 1:   # small faint boxes (about 30 px, batch 2628SC): the same loose search, small sizes allowed
            boxes = _square_boxes(gray, line.left - 1.5 * height, cy - 0.55 * height, line.left + 1.0 * height,
                                  cy + 0.55 * height, height, max_fill=0.92, min_edge=0.55, open_ok=True)
        if len(boxes) == 1:
            ticks[match[1].upper()] = _ticked_box(gray, boxes[0])
    detail = {"am": ticks.get("AM"), "pm": ticks.get("PM")}
    if set(ticks) != {"AM", "PM"}:
        return "", {}
    if ticks["AM"] != ticks["PM"]:
        return ("A" if ticks["AM"] else "P"), detail
    return "", detail


def _is_commercial(text):
    """"Commercial", or the word misread by one or two letters ("Comimércial", "Commérclal"; Glendale, 2026-12-22)."""
    import unicodedata
    word = "".join(c for c in unicodedata.normalize("NFD", text) if not unicodedata.combining(c)).strip().strip(":").lower()
    if word == "commercial":
        return True
    return bool(re.fullmatch(r"[a-z]{8,12}", word)) and _distance(word, "commercial") <= 2


def _distance(a, b):
    row = list(range(len(b) + 1))
    for i, x in enumerate(a, 1):
        new = [i]
        for j, y in enumerate(b, 1):
            new.append(min(row[j] + 1, new[j - 1] + 1, row[j - 1] + (x != y)))
        row = new
    return row[-1]


def _caption_age(lines):
    """The "Commercial" caption with the "Age" caption beside it (the Montebello-type notice), or the misread
    "Commercial" with "Insurance" beside it (Glendale form), or None."""
    for line in lines:
        if not _is_commercial(line.text):
            continue
        for other in lines:
            if other is not line and other.text.strip().lower() in ("age", "birth date", "insurance")                     and abs(other.top - line.top) < line.height and 0 < other.left - line.right < 12 * line.height:
                return line
    return None


def _yes_no_row(gray, caption, depth=3.2, single=False):
    """The Yes and No boxes of the Los Angeles County notice (2026-12-18): the row may sit a line or two below the caption
    ("Commercial" over "[ ] Yes [ ] No", or the class text wraps and pushes the row down). The long table lines are
    taken out first, so that a ticked box touching a line is still found. [] when there is not exactly one pair on a row."""
    import cv2
    import numpy as np

    h = caption.height
    x0, y0 = max(0, int(caption.left - 2.2 * h)), max(0, int(caption.bottom - 0.1 * h))
    x1, y1 = int(caption.right + 0.5 * h), int(caption.bottom + depth * h)
    ink = (gray[y0:y1, x0:x1] < 128).astype(np.uint8)
    if ink.size == 0:
        return []
    long = int(1.6 * h)
    lines = cv2.morphologyEx(ink, cv2.MORPH_OPEN, np.ones((1, long), np.uint8)) | \
        cv2.morphologyEx(ink, cv2.MORPH_OPEN, np.ones((long, 1), np.uint8))
    clean = (gray[y0:y1, x0:x1].copy())
    clean[cv2.dilate(lines, np.ones((3, 3), np.uint8)) > 0] = 255
    boxes = _square_boxes(clean, 0, 0, clean.shape[1], clean.shape[0], h, max_side=1.3, min_side=0.6, open_ok=True, max_fill=0.92, min_edge=0.55)
    boxes = [(x + x0, y + y0, side, w, hh) for x, y, side, w, hh in boxes]
    pairs = [(a, b) for i, a in enumerate(boxes) for b in boxes[i + 1:]
             if abs(a[1] - b[1]) < 0.5 * h and abs(a[3] - b[3]) < 0.2 * h and 1.2 * h < b[0] - a[0] < 5 * h]
    if single:
        return boxes
    return list(pairs[0]) if len(pairs) == 1 else []


def _caption_from_age(lines):
    """When the OCR did not read the word "Commercial" but read "Age" and "Birth Date" in the same row (the Los Angeles County
    notice, 2026-12-18): a stand-in caption where "Commercial" is printed, 5.8 line heights left of "Age"."""
    from types import SimpleNamespace
    for line in lines:
        if line.text.strip().lower() == "age" and any(o is not line and o.text.strip().lower() == "birth date"
                                                      and abs(o.top - line.top) < line.height for o in lines):
            h = line.height
            return SimpleNamespace(left=line.left - 5.8 * h, right=line.left - 1.4 * h, top=line.top, bottom=line.bottom, height=h)
    return None


def read_commercial_boxes(gray, lines):
    """(value, detail) for "Commercial [ ] Yes [ ] No" printed under the caption: Y when only Yes is ticked, else N
    (the same owner rule as the CHP form). ("", {}) when the two boxes are not found."""
    caption = _caption_age(lines) or _caption_from_age(lines)
    if caption is None:
        return "", {}
    height = caption.height
    boxes = _square_boxes(gray, caption.left - 0.9 * height, caption.bottom - 0.1 * height, caption.right + 0.4 * height,
                          caption.bottom + 1.3 * height, height)
    for below in (1.2, 1.15, 1.1, 1.05, 1.25):   # the Los Angeles County notice (2026-12-18): bigger boxes, and the table line
        if len(boxes) == 2:                           # below touches the ticked one, so the window's bottom edge is tried a few times
            break
        boxes = _square_boxes(gray, caption.left - 0.9 * height, caption.bottom - 0.1 * height, caption.right + 0.4 * height,
                              caption.bottom + below * height, height, max_side=0.98, min_side=0.6, max_fill=0.92, min_edge=0.55)
    if len(boxes) != 2:
        boxes = _yes_no_row(gray, caption)
    if len(boxes) != 2:   # motorcycle notice: the class text takes three lines and pushes the row further down
        boxes = _yes_no_row(gray, caption, depth=6.0)
    if len(boxes) != 2:
        # the empty Yes box is broken in the scan and only the No box is found: a ticked No is "N" whatever Yes holds
        alone = _yes_no_row(gray, caption, single=True)
        middle = (caption.left + caption.right) / 2
        if len(alone) == 1 and alone[0][0] + alone[0][3] / 2 > middle - 0.3 * height and _ticked_box(gray, alone[0]):
            return "N", {"y": None, "n": True}
        return "", {}
    y, n = _ticked_box(gray, boxes[0]), _ticked_box(gray, boxes[1])
    return ("Y" if y and not n else "N"), {"y": y, "n": n}
