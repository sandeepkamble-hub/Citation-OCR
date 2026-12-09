"""Captions the OCR could not read, put back from the fixed layout of the CHP 215 notice (2516SC form).

Why: on this form the OCR often misreads or drops a small printed caption ("Har", "Calor", "Body Styte", or nothing at
all), and then the value under it is never looked for. The captions sit in fixed columns of three rows. When enough
other captions of a row are found at their known places, a missing caption is added back at its own place and the
normal extraction continues unchanged (value under the caption, same rules). Pages of other layouts are untouched,
because a row is used only when at least MIN_ANCHORS of its captions are found at the expected places.
"""
import re

REFERENCE_WIDTH = 2555     # page width the positions below were measured on (300 DPI)
MIN_ANCHORS = 3
X_TOLERANCE = 0.03         # share of the page width
Y_TOLERANCE = 0.012        # share of the page height

# row -> [(field key, caption text written into the added line, caption left edge, pattern that finds it)]
ROWS = (
    (("DateOfViolation", "Date of Violation", 703, r"^Date\s*of\s*V|^Date\s*\(?\s*V"), ("Time", "Time", 1015, r"^Time\b"),
     (None, "Day of the Week", 1231, r"Day\s*of")),
    (("Sex", "Sex", 706, r"^Sex\b"), ("Hair", "Hair", 822, r"^H[a-z]{0,3}r?$|^Hair"), ("Eyes", "Eyes", 956, r"^Eyes"),
     ("Height", "Height", 1102, r"^Height|^Hei"), ("Weight", "Weight", 1269, r"^Weight|^Wei"),
     ("RaceEthnicity", "Race / Ethnicity", 1430, r"^Race")),
    (("YearOfVeh", "Year of Veh.", 705, r"^Year"), ("Make", "Make", 873, r"^Make"), ("Model", "Model", 1081, r"^Model"),
     ("BodyStyle", "Body Style", 1304, r"^Body"), ("Color", "Color", 1510, r"^C[a-z]{2,4}r?$|^Colo"),
     ("VehicleType", "Veh. Type", 1716, r"^Veh")),
)
LAST_WIDTH = 220           # width given to the last caption of a row


def _anchor(lines, spec, scale, page):
    """The line that is this caption, found at its expected place; None if there is none."""
    _key, _text, x, pattern = spec
    for line in lines:
        text = line.text.strip()
        if re.search(pattern, text, re.I) and abs(line.left - x * scale) <= X_TOLERANCE * page[0] and len(text) <= 40:
            return line
    return None


def add_missing_captions(lines, page_size, make_line):
    """lines plus one added caption line for each caption missing from a recognised row (make_line(text, box))."""
    width, height = page_size
    scale = width / REFERENCE_WIDTH
    added = []
    for row in ROWS:
        anchors = [(spec, _anchor(lines, spec, scale, page_size)) for spec in row]
        present = [(spec, line) for spec, line in anchors if line is not None]
        if len(present) < min(MIN_ANCHORS, len(row) - 1):
            continue
        ys = sorted(line.top for _, line in present)
        top = ys[len(ys) // 2]
        if max(ys) - min(ys) > Y_TOLERANCE * height * 2:
            continue                                   # not one row: do not trust it
        line_height = sorted(line.height for _, line in present)[len(present) // 2]
        for i, (spec, line) in enumerate(anchors):
            key, text, x, _ = spec
            if key is None:
                continue
            if any(found_key == key for other in lines for _, _, found_key, _ in other.found):
                continue                               # the caption was read, only in a different spot
            left = x * scale
            nxt = row[i + 1][2] * scale if i + 1 < len(row) else left + LAST_WIDTH * scale
            right = max(left + 60, nxt - 20 * scale)
            box = [[left, top], [right, top], [right, top + line_height], [left, top + line_height]]
            added.append(make_line(text, box))
    return lines + added
