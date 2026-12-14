"""Finds the left part of a two-part page: the form on the left, camera photos (or other pictures) on the right.

Only the left part is read. The two parts are separated by an (almost) empty vertical band in the middle of the page.
A page without such a band (a full-width form) is read as a whole. Pure function on a grey image: nothing is written.
"""
import numpy as np

SEARCH_FROM, SEARCH_TO = 0.35, 0.70     # where the band may be, as shares of the page width
MIN_BAND = 0.005                        # the band must be at least this wide (share of the width); a stray line may narrow it
MAX_BAND_INK = 0.004                    # ... and nearly empty (share of dark pixels in a band column)
MIN_LEFT_INK = 0.03                     # the left part must hold a form (share of dark pixels)
MIN_RIGHT_INK = 0.03                    # the right part must hold something (a page with an empty right side is not split)
BLOCK_INK, MIN_BLOCK_SHARE = 0.25, 0.10   # a picture has solid dark blocks: at least 10% of the page height in 50 slices
                                          # of the right part must be more than 25% dark (text columns never are)
FRAME_RUN, MIN_FRAMES = 0.40, 4         # light pictures have no dark blocks but a frame: at least 4 horizontal lines
                                        # (two pictures = four edges) as long as 40% of the right part's width


def frame_lines(ink):
    """Number of long horizontal lines (picture frame edges) in a boolean image: rows holding a dark run as long as
    FRAME_RUN of the width, counted once per group of neighbouring rows. Text lines never make such a run."""
    need = int(ink.shape[1] * FRAME_RUN)
    count, previous = 0, -99
    for index, row in enumerate(ink[::2]):
        flags = np.concatenate(([0], row.view(np.int8), [0]))
        change = np.diff(flags)
        starts, ends = np.where(change == 1)[0], np.where(change == -1)[0]
        if len(starts) and (ends - starts).max() >= need:
            if index - previous > 4:
                count += 1
            previous = index
    return count


def find_left_part(gray):
    """(x limit in pixels, info) where x limit is the right edge of the left part, or (None, info) when the page is
    not a two-part page. gray: 2-D array, 0 = black."""
    height, width = gray.shape
    rows = slice(int(height * 0.04), int(height * 0.96))
    ink = (gray[rows] < 128)
    column = ink.mean(axis=0)
    lo, hi = int(width * SEARCH_FROM), int(width * SEARCH_TO)
    empty = column[lo:hi] <= MAX_BAND_INK
    best, start = None, None
    for i, flag in enumerate(np.append(empty, False)):
        if flag and start is None:
            start = i
        elif not flag and start is not None:
            if best is None or i - start > best[1] - best[0]:
                best = (start, i)
            start = None
    info = {"split": False}
    if best is None or (best[1] - best[0]) < MIN_BAND * width:
        return None, info
    band_start, band_end = lo + best[0], lo + best[1]
    left, right = column[:band_start].mean(), column[band_end:].mean()
    info.update(band=[band_start, band_end], left_ink=round(float(left), 4), right_ink=round(float(right), 4))
    right_part = ink[:, band_end:]
    slices = right_part[: right_part.shape[0] // 50 * 50].reshape(50, -1).mean(axis=1)
    info["dark_block_share"] = round(float((slices > BLOCK_INK).mean()), 3)
    if left < MIN_LEFT_INK or right < MIN_RIGHT_INK:
        return None, info
    if info["dark_block_share"] < MIN_BLOCK_SHARE:           # no dark photo: look for light pictures (frames)
        info["frames"] = frame_lines(right_part)
        if info["frames"] < MIN_FRAMES:
            return None, info
    info["split"] = True
    return int(band_start), info
