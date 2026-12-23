"""Phase 3 check boxes and the signature, read from the page image (owner's sheet, 2026-12-16).

* AppearInCourt / RespondToCitationBefore: 1 when the box in front of the caption is ticked, else 0.
* ToBeNotified: "Y" when its box is ticked, else "N".
* NameOfTheCourt / AddressOfTheCourt (the box at the top right): 1 when one court box is ticked, 9 when more than one, 0 when none.
* Signature: "Y" when there is writing above the printed word SIGNATURE ("signed by driver"), else "N".
A ticked box is found like the AM/PM boxes of Phase 1 (checkbox._square_boxes / _ticked_box).
"""
import difflib
import re

import checkbox
import extractor

INK = 128
SIGNATURE_INK = 0.006   # share of dark pixels (long rules removed) above the word SIGNATURE that counts as a signature


TICK_SHARE = 0.30       # dark share of a box's inside: empty boxes measured 0.00-0.11, ticked ones 0.74-0.80 (batch 2516SC)


def _ticked(gray, box, share=TICK_SHARE):
    """True when the inside of the box is dark enough to hold a tick or a cross."""
    x, y, _side, w, h = box
    inset_x, inset_y = max(3, int(w * 0.22)), max(3, int(h * 0.22))
    inner = gray[y + inset_y: y + h - inset_y, x + inset_x: x + w - inset_x]
    return inner.size > 0 and float((inner < INK).mean()) >= share


def _fold(text):
    return re.sub(r"[^A-Z]", "", text.upper())


def _caption(lines, words):
    for line in sorted(lines, key=lambda l: (l.top, l.left)):
        folded = _fold(line.text)
        if any(w in folded for w in words):
            return line
    return None


def _box_before(gray, line):
    """True / False: is the box in front of (or inside the start of) the caption line ticked? None if no box was found."""
    import cv2
    import numpy as np

    h = line.height
    cy = (line.top + line.bottom) / 2
    boxes = checkbox._square_boxes(gray, line.left - 3.0 * h, cy - 0.9 * h, line.left + 1.2 * h, cy + 0.9 * h, 1.3 * h,
                                   max_fill=0.92)   # boxes can be a little larger than the text; a bold X fills much of it
    if boxes:
        nearest = min(boxes, key=lambda b: abs((b[0] + b[3] / 2) - line.left))
        return _ticked(gray, nearest)
    # a tick that runs over the outline joins the box into one tall shape: a box-sized, taller-than-wide shape left of the caption
    x0, y0 = max(0, int(line.left - 3.0 * h)), max(0, int(cy - 1.4 * h))
    x1 = int(line.left + 0.1 * h)
    ink = (gray[y0:int(cy + 1.4 * h), x0:x1] < 128).astype(np.uint8)
    if ink.size == 0:
        return None
    count, _labels, stats, _ = cv2.connectedComponentsWithStats(ink, connectivity=8)
    for i in range(1, count):
        x, y, w, hh, area = (int(v) for v in stats[i])
        if 0.7 * h <= w <= 1.6 * h and 1.15 <= hh / w <= 2.6 and area < 0.9 * w * hh and x + w < ink.shape[1] - 1:
            return True
    return None


def _court_boxes(gray, lines, size):
    """Number of ticked boxes in the court box at the top right (name and address of the court)."""
    width, height = size
    banner = _caption(lines, ("ACTBYTHISDATE",))
    where = _caption([l for l in lines if l.top < 0.25 * height], ("WHERE",))
    if banner is None and where is None:
        return None
    y1 = banner.top if banner is not None else where.top + 8 * where.height
    x0 = (banner.left if banner is not None else where.left) - 0.02 * width
    inside = [l for l in lines if l.bottom <= y1 + 0.2 * l.height and l.left >= x0 and l.top >= 0.01 * height
              and l.top >= (where.top - 2 * where.height if where is not None else 0.0)]
    if not inside:
        return None
    line_height = sorted(l.height for l in inside)[len(inside) // 2]
    y0 = min(l.top for l in inside) - 0.3 * line_height
    x1 = min(width, max(l.right for l in inside) + 0.5 * line_height)
    boxes = [b for b in checkbox._square_boxes(gray, x0 - 1.0 * line_height, y0, x1, y1, line_height)
             if b[2] >= 0.75 * line_height]       # a real box is as tall as the text; smaller squares are letters (o, D, a)
    return len(boxes), sum(_ticked(gray, b, 0.15) for b in boxes)


def _signed(gray, lines):
    """True when there is writing above the printed word SIGNATURE, False when the space is empty, None if not found."""
    import numpy as np

    promise = _caption(lines, ("PROMISETOACT", "WITHOUTADMITTINGGUILT"))
    caption = None
    for line in lines:
        folded = _fold(line.text)
        like = folded == "SIGNATURE" or (len(folded) >= 7 and (folded.endswith("SIGNATURE") or
                                                                difflib.SequenceMatcher(None, folded, "SIGNATURE").ratio() >= 0.75))
        # "SIGNATORE", "SIGNKTURE", "X Signature" (owner 2026-12-23: the word is often read with a letter wrong); below the promise line
        if like and (promise is None or line.top > promise.top) and (caption is None or line.top > caption.top):
            caption = line
    if caption is None and promise is not None:   # the word was not read at all: the space under the promise line
        h = promise.height
        band = gray[int(promise.bottom + 0.4 * h): int(promise.bottom + 5.0 * h), max(0, int(promise.left + 3 * h)): int(promise.right)] < INK
        band = band[band.mean(axis=1) < 0.5] if band.size else band
        return bool(band.size and float(band.mean()) >= SIGNATURE_INK)
    if caption is None:
        return None
    h = caption.height
    top = (promise.bottom if promise is not None and promise.bottom < caption.top else caption.top - 6 * h)
    x0 = promise.left if promise is not None else caption.left - 10 * h
    x1 = promise.right if promise is not None else caption.right + 10 * h
    band = gray[int(top + 0.4 * h): int(caption.top - 0.2 * h), max(0, int(x0)): int(x1)] < INK
    if band.size == 0:
        return None
    band = band[band.mean(axis=1) < 0.5]   # rows that are mostly ink are a printed rule, not writing
    return bool(band.size and float(band.mean()) >= SIGNATURE_INK)


DETAIL_LABELS = ("TE", "CI", "PT")


def read_details(gray, lines):
    """"TE", "CI" or "PT": the first of the three Details boxes that is ticked (owner's sheet: TE, then CI, then PT); "" when none is
    ticked or the Details boxes are not on the page. A box counts only when at least two of the three labels are printed as
    short labels of their own (so a word like "details" in a sentence never starts a reading)."""
    labels = {}
    for line in lines:
        key = _fold(line.text)
        if key in DETAIL_LABELS and len(line.text.strip()) <= 6 and key not in labels:
            labels[key] = line
    if len(labels) < 2:
        return ""
    for name in DETAIL_LABELS:
        if name in labels and _box_before(gray, labels[name]):
            return name
    return ""


def fill(results, lines, gray, size):
    """Sets the check-box fields and the signature in `results` (in place); a box that is not found keeps its default."""
    pairs = (("AppearInCourt", ("APPEARINC",), "1", "0"),
             ("RespondToCitationBefore", ("RESPONDTOC",), "1", "0"),
             ("ToBeNotified", ("TOBENOT", "TOBENOLIFIED"), "Y", "N"))
    for name, words, yes, no in pairs:
        line = _caption(lines, words)
        if line is None:
            continue
        ticked = _box_before(gray, line)
        if ticked is not None:
            results[name].value = yes if ticked else no
            results[name].caption_found = True
    court = _court_boxes(gray, lines, size)
    if court is None:       # no court block on the page (e.g. a camera notice): blank
        value = ""
    else:
        boxes, ticked = court   # no boxes: the court is printed (1); boxes: none ticked 0, one ticked 1, several 9
        value = "1" if boxes == 0 else "0" if ticked == 0 else "1" if ticked == 1 else "9"
    results["NameOfTheCourt"].value = results["AddressOfTheCourt"].value = value
    results["Details"].value = read_details(gray, lines)   # TE / CI / PT box ticked (owner 2026-12-23); blank when none
    signed = _signed(gray, lines)
    if signed is not None:
        results["Signature"].value = "Y" if signed else "N"
