"""The Phase 1 section of a page: where the 21 fields are printed.

Start (the earliest found): the "NOTICE TO" box, the "Date of Violation" label, or just below "See back for detailed
instructions". End: just above the label "CITATION DETAILS"; if the page has none, just above the first of
"Code and Section" / "Location of Violation at" (the next printed block). If no end is found the section runs to the
bottom of the page and a warning is recorded. The citation number is NOT limited to the section.
"""
import re
from difflib import SequenceMatcher
from functools import lru_cache

START_NOTICE = "NOTICETO"
START_DATE = "DATEOFVIOLATION"
START_SEE_BACK = "SEEBACKFORDETAILEDINSTRUCTIONS"
END_MAIN = "CITATIONDETAILS"
END_FALLBACK = ("CODEANDSECTION", "LOCATIONOFVIOLATIONAT")
THRESHOLD = 0.8
MARGIN = 0.5          # in line heights: a line this close above the start still counts as inside


def letters(text):
    return re.sub(r"[^A-Z]", "", text.upper())


@lru_cache(maxsize=50000)   # the same line is asked about again and again while the page is read in steps
def similarity(text, target):
    """0..1: how well the printed target appears inside the text (small OCR slips allowed)."""
    t = letters(text)
    if len(t) < len(target) - 3:
        return 0.0
    if target in t:
        return 1.0
    size = len(target)
    return max(SequenceMatcher(None, t[i:i + size], target).ratio() for i in range(max(1, len(t) - size + 1)))


def _first(lines, target, threshold=THRESHOLD, after=None):
    """The highest line (smallest y) that shows the target, below `after` if given."""
    found = [ln for ln in lines if similarity(ln.text, target) >= threshold and (after is None or ln.top > after)]
    return min(found, key=lambda ln: ln.top) if found else None


def find_section(lines, page_height):
    """(start_y, end_y, info). info: the anchors used and the warnings, for the internal record."""
    candidates = []
    notice, date, back = (_first(lines, START_NOTICE, 0.9), _first(lines, START_DATE), _first(lines, START_SEE_BACK))
    if notice:
        candidates.append(("notice_to", notice.top))
    if date:
        candidates.append(("date_of_violation", date.top))
    if back:
        candidates.append(("see_back", back.bottom))
    warnings = []
    if candidates:
        start_name, start_y = min(candidates, key=lambda c: c[1])
    else:
        start_name, start_y = "page_top", 0.0
        warnings.append("section:start_not_found")
    end = _first(lines, END_MAIN, THRESHOLD, after=start_y)
    end_name = "citation_details"
    if end is None:
        options = [x for x in (_first(lines, t, THRESHOLD, after=start_y) for t in END_FALLBACK) if x]
        end = min(options, key=lambda ln: ln.top) if options else None
        end_name = "next_block"
    if end is None:
        end_name, end_y = "page_bottom", float(page_height)
        warnings.append("section:end_not_found")
    else:
        end_y = end.top
    return start_y, end_y, {"start": start_name, "end": end_name, "start_y": start_y, "end_y": end_y,
                            "warnings": warnings}


def section_lines(lines, page_height):
    """(the lines inside the section, info)."""
    start_y, end_y, info = find_section(lines, page_height)
    inside = [ln for ln in lines if (ln.top + ln.bottom) / 2 >= start_y - MARGIN * ln.height
              and (ln.top + ln.bottom) / 2 < end_y]
    info["lines_inside"], info["lines_total"] = len(inside), len(lines)
    return inside, info
