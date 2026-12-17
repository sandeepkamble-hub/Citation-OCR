"""Which text lines Phase 3 reads (owner, 2026-12-17: "data is extracted from the top and bottom area of the image").

Phase 3 fields sit in two places: the TOP strip (court date and time, court boxes, "to be notified") and the BOTTOM block that
starts at the "Location of Violation" caption (location, city, officer, badge, signature). The middle of the page (name,
address, vehicle, citation details) holds no Phase 3 field, and reading a text line is the slow part of the OCR.

The detector has already found every line box. This module decides which boxes are read:
  1. every line in the top strip;
  2. the page from the bottom upward, a few lines at a time, until the "Location of Violation" caption has been read,
     then the lines on the caption's own row and below it;
  3. a Los Angeles Police Department page prints "Area of Occurrence" in the middle of the page (owner's section sheet),
     so on that page the middle is read as well.
When the caption is never found, everything has been read, as before. Nothing here knows a page layout by position: the
boundary is found from the printed caption on each page.
"""
import re

TOP_SHARE = 0.26            # the top strip: the green boxes of the owner's section sheet end at 8-19 % of the page
CHUNK = 10                  # lines read per step while searching upward for the caption
CAPTION = re.compile(r"L.C.TION\s*OF\s*V|VIOLATION\s*AT\b", re.I)
LAPD = re.compile(r"LOS\s*ANGELES\s*POLICE|\bLAPD\b", re.I)


def read_needed(rects, size, read):
    """{index: (text, score)} of the lines Phase 3 needs. rects = [(x0, y0, x1, y1)] of the detected lines, size = (w, h),
    read(indices) -> [(text, score)] in the same order."""
    width, height = size
    done = {}

    def take(indices):
        indices = [i for i in indices if i not in done]
        for i, value in zip(indices, read(indices) if indices else []):
            done[i] = value

    order = sorted(range(len(rects)), key=lambda i: (rects[i][1], rects[i][0]))
    top = [i for i in order if rects[i][1] < TOP_SHARE * height]
    take(top)
    header = " ".join(done[i][0] for i in top)
    if LAPD.search(header):
        take(order)                       # LAPD: the area is in the middle of the page
        return done
    rest = [i for i in reversed(order) if i not in done]     # the lowest line first
    caption_top = None
    for start in range(0, len(rest), CHUNK):
        take(rest[start:start + CHUNK])
        found = [rects[i][1] for i in rest[:start + CHUNK] if i in done and CAPTION.search(done[i][0])]
        if found:
            caption_top = min(found)
            break
    if caption_top is not None:           # the caption's own row (the city caption stands beside it) and the lines just above
        row = [i for i in rest if rects[i][3] >= caption_top - 0.5 * (rects[i][3] - rects[i][1])]
        take(row)
    return done
