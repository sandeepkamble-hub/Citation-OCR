"""Second look at a blank field: read its own box again with the scan specks removed (2026-12-10).

Why (Quality Gap analysis of batch 2516SC): small dirt specks next to a one-letter value were read as part of it
("B." / "7" / "F.H"), and sometimes the nearest text was a neighbour's value ("Reg. Exp.", the Eyes value under the
Height caption). When a field is blank although its caption was found, the box under the caption is cut out, every
mark smaller than a letter is removed, and only what is left is read again.

Only blank fields are looked at again, so a value read the first time is never changed. The box is found from the
caption alone: from the caption's left edge to the next caption on the same row, down to the next row of captions.
"""
import code_lists
import extractor
import normalization as norm

# Fields printed in their own box under a caption (CHP 215 and similar layouts). Make and Model are not here:
# their blanks come from the code list, not from reading.
FIELDS = ("Sex", "Hair", "Eyes", "Height", "Weight", "Race", "BodyStyle", "Color", "VehicleType", "YearOfVeh")
RULE = "cell_reread"
INK = 128                 # darker than this is ink
MIN_LETTER = 0.40         # a mark lower than this share of the caption line height is a speck, not a letter
MAX_LETTER = 1.50         # a mark higher than this share is a table line
SAME_HEIGHT = 0.80        # a mark lower than this share of the tallest letter is a speck too
BOX_DEPTH = 1.30          # how far below the caption the box reaches, in caption line heights
PAD = 10                  # white border around the cleaned value, in pixels


def _caption_left(line, start):
    per_char = (line.right - line.left) / max(1, len(line.text))
    return line.left + per_char * start


def caption_spots(lines, key):
    """[(caption left x, caption line, variant)] for every occurrence of a field's caption."""
    return [(_caption_left(line, start), line, variant)
            for line in lines for start, _end, found_key, variant in line.found if found_key == key]


def cell_box(lines, x, line, page_size):
    """(left, top, right, bottom) of the box a value is printed in, under the caption at x on `line`."""
    h = line.height
    right = x + 6 * h
    for other in lines:
        if not other.found or min(other.bottom, line.bottom) - max(other.top, line.top) < 0.5 * min(h, other.height):
            continue
        for start, *_ in other.found:   # the next caption on the same row ends the box
            left = _caption_left(other, start)
            if left > x + 0.5 * h:
                right = min(right, left)
    bottom = line.bottom + BOX_DEPTH * h
    for other in lines:   # any text of the next row ends it too (a caption such as "Reg. Exp." is not always known)
        if other.top > line.bottom + 0.8 * h and min(other.right, right) - max(other.left, x) > 0:
            bottom = min(bottom, other.top)
    width, height = page_size
    return (int(max(0, x - 0.3 * h)), int(min(height, line.bottom + 1)),
            int(min(width, right - 0.1 * h)), int(min(height, bottom - 1)))


def cleaned_value_image(gray, box, line_height):
    """The value in `box` on white, without specks and table lines, as a 3-channel image; None when it is empty."""
    import cv2
    import numpy as np

    left, top, right, bottom = box
    if right - left < 4 or bottom - top < 4:
        return None
    ink = (gray[top:bottom, left:right] < INK).astype(np.uint8)
    count, labels, stats, _ = cv2.connectedComponentsWithStats(ink, connectivity=8)
    tallest = min(MAX_LETTER * line_height, 0.85 * (bottom - top))   # taller: a table line crossing the box
    keep = [i for i in range(1, count)
            if MIN_LETTER * line_height <= stats[i, cv2.CC_STAT_HEIGHT] <= tallest
            and stats[i, cv2.CC_STAT_WIDTH] <= 4 * line_height]
    if not keep:
        return None
    letter = max(stats[i, cv2.CC_STAT_HEIGHT] for i in keep)   # the values are capitals: all about the same height
    keep = [i for i in keep if stats[i, cv2.CC_STAT_HEIGHT] >= SAME_HEIGHT * letter]
    mask = np.isin(labels, keep)
    ys, xs = np.nonzero(mask)
    y0, y1, x0, x1 = ys.min(), ys.max() + 1, xs.min(), xs.max() + 1
    clean = np.full((y1 - y0 + 2 * PAD, x1 - x0 + 2 * PAD), 255, dtype=np.uint8)
    clean[PAD:PAD + y1 - y0, PAD:PAD + x1 - x0][mask[y0:y1, x0:x1]] = 0
    return np.repeat(clean[:, :, None], 3, axis=2)


def _value(field, variant, text):
    """(value, ethnicity, rule) of a re-read text, by the same rules as the first reading."""
    text = extractor._clean(text)
    if field == "Race":
        (race, ethnicity), rule = norm.race_ethnicity(variant, {"0": "O", "8": "B"}.get(text, text))
        return race, ethnicity, rule
    value, rule = norm.parse(field, text)
    if value and field in code_lists.FIELDS:
        value = code_lists.to_code(field, value)
        rule = "" if value else "not_in_valid_code_list"
    return value, "", rule


def fill_blanks(results, lines, page_size, gray, recognize, min_score=extractor.MIN_SCORE):
    """Read the box of every blank field again (see the module text). results is changed in place.

    gray: the page as a 2-D array; recognize([image]) -> [(text, score)]. Returns {field: re-read text} for the record.
    """
    done = {}
    for field in FIELDS:
        result = results.get(field)
        if result is None or result.value or not result.caption_found:
            continue
        key = "RaceEthnicity" if field == "Race" else field
        for x, line, variant in caption_spots(lines, key):
            box = cell_box(lines, x, line, page_size)
            image = cleaned_value_image(gray, box, line.height)
            if image is None:
                continue
            text, score = recognize([image])[0]
            value, ethnicity, rule = _value(field, variant, text)
            result.candidates.append({"text": text, "line_text": text, "score": score, "value": value,
                                      "rule": rule or RULE, "box": [[box[0], box[1]], [box[2], box[1]],
                                                                    [box[2], box[3]], [box[0], box[3]]]})
            result.raw.append(text)
            done[field] = text
            if value and score >= min_score:
                result.value, result.reason = value, ""
                if field == "Race" and ethnicity and not results["Ethnicity"].value:
                    results["Ethnicity"].value, results["Ethnicity"].reason = ethnicity, ""
                break
    return done
