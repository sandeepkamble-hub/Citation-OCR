"""Commercial check boxes of the CHP 215 notice: "Commercial  [ ]Y [ ]N".

Owner rule (2026-12-09): Y checked -> "Y". N checked -> blank. Both checked -> blank. Neither -> blank.
(The separate "Commercial Vehicle" box is a different field and is not read.)
A checked box is filled in; an empty one shows an enclosed white hole. The boxes are found from the printed word "Commercial" and
sit at fixed distances from it (measured on 300 DPI scans, relative to the caption's top-left corner).
"""
import re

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
    """(value, detail). value "Y" or "". detail: {} when the layout was not found, else the size of the white hole in each box."""
    caption = _caption(lines)
    if caption is None:
        return "", {}
    scale = gray.shape[1] / REFERENCE_WIDTH
    y, y_hole = _checked(gray, caption.left + Y_BOX[0] * scale, caption.top + Y_BOX[1] * scale)
    n, n_hole = _checked(gray, caption.left + N_BOX[0] * scale, caption.top + N_BOX[1] * scale)
    return ("Y" if y and not n else ""), {"y_hole": y_hole, "n_hole": n_hole, "y": y, "n": n}
