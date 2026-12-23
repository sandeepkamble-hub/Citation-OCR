"""Field extraction from the OCR lines of one page. Pure functions: no files, nothing printed.

A value is taken from (1) the rest of the caption's own line, otherwise (2) the nearest line to the right on the same
row and the nearest line below. If these disagree, or nothing fits, the field stays blank with a reason.
Every candidate considered is kept in the result, including low-confidence and rejected ones.
Position comes from the box coordinates, so the order of the lines does not matter.
"""
import re
from dataclasses import dataclass, field

import captions
import chp_layout
import normalization as norm

TEXT_FIELDS = (
    "CitationNo", "DateOfViolation", "Time", "AMPM", "Sex", "Hair", "Eyes", "Height", "Weight", "Race", "Ethnicity",
    "YearOfVeh", "Make", "Model", "BodyStyle", "Color", "VehicleType", "Class",
)
DEFERRED = ("Commercial", "Traffic", "NonTraffic")
SIMPLE = ("DateOfViolation", "Sex", "Hair", "Eyes", "Height", "Weight", "YearOfVeh", "Make", "Model", "BodyStyle",
          "Color", "VehicleType", "Class")

# Thresholds are first-version assumptions, not approved rules. MIN_SCORE can be changed per run.
MIN_SCORE = 0.5          # OCR recognition score below this is not written to the CSV (the candidate is kept)
MAX_RIGHT_GAP = 6.0      # in caption line heights
MAX_BELOW_GAP = 1.5      # in caption line heights
# Citation number (owner: top section, and at the bottom under the barcode). Shares of page height / width.
# The barcode itself is not detected; these areas stand in for it. "right" starts at 0.35 to include top centre.
TOP_REGION, BOTTOM_REGION, RIGHT_REGION = 0.20, 0.60, 0.35
NON_COMMERCIAL = re.compile(r"(?<![A-HJ-Za-z])[Il|]?C\s*NON(?![A-Za-z])", re.I)   # "C NON-COMMERCIAL", "C NON COM"
CLASS_M1 = re.compile(r"&(?:\s*AMP\s*;)?\s*(M1)\b|\b(M1)\s+MOTORCYCLE", re.I)   # motorcycle notice: "& M1 MOTORCYCLE", "&AMP ; M1"
CLASS_OTHER_CODE = re.compile(r"&(?:\s*AMP\s*;)?\s*([A-Z]\d)\b", re.I)   # any other code printed after the "&": kept (owner 2026-12-23)
# text burnt into the camera picture of a double-side page; its time stamp is not the time of violation
CAMERA_OVERLAY = re.compile(r"Elapsed\s*Time|Time\s*into\s*phase|Vehic\w+\s*Speed|Time:\s*\d{1,2}:\d\d:\d\d", re.I)
FORMAT_HINT = r"\((?:[A-Za-z]{1,2}[/\-]){2}[A-Za-z]{2,4}\)?"   # a printed "(MM/DD/YY)" is not a value
BANDS = ("right_top", "right_middle", "right_bottom", "left_half")

MISSING_CAPTION, MISSING_VALUE = "caption_not_found", "no_value_near_caption"
LOW_CONFIDENCE, CONFLICT = "low_confidence", "conflicting_values"
OUTSIDE, NOT_APPLICABLE = "outside_approved_regions", "one_letter_or_race_only"
BOTTOM_ONLY = "bottom_only_unverified"   # citation number taken from the lower area because no top number was found
STATUSES = ("field_not_found", "no_value", "low_confidence", "rejected_by_rule", "conflict", "other")
_STATUS = {MISSING_CAPTION: "field_not_found", MISSING_VALUE: "no_value", LOW_CONFIDENCE: "low_confidence",
           CONFLICT: "conflict", norm.UNSUPPORTED: "rejected_by_rule", norm.NOT_COVERED: "rejected_by_rule",
           norm.BAD_CHARACTERS: "rejected_by_rule"}


def status(reason):
    """The group a blank's reason belongs to."""
    return _STATUS.get(reason, "other")


@dataclass
class Line:
    text: str
    box: list          # four [x, y] corners
    score: float = 1.0

    def __post_init__(self):
        xs, ys = [p[0] for p in self.box], [p[1] for p in self.box]
        self.left, self.right, self.top, self.bottom = min(xs), max(xs), min(ys), max(ys)
        self.height = max(1.0, self.bottom - self.top)
        self.found = captions.find_captions(self.text)


@dataclass
class Result:
    value: str = ""
    reason: str = ""
    raw: list = field(default_factory=list)          # raw OCR text considered, kept internally
    caption_found: bool = False
    candidates: list = field(default_factory=list)   # text, line_text, score, value, rule
    note: str = ""                                   # internal warning, never a CSV column


def _clean(text):
    text = re.sub(r"[^ -~]", "", text)   # stray non-ASCII marks (e.g. "B、") are never part of a value
    return text.strip().strip(":|_[]").strip().rstrip(";,").strip()


def _is_label(line):
    return bool(line.found) and not re.search(r"[A-Za-z0-9]", line.text[:line.found[0][0]])


def caption_candidates(lines, key):
    """For each occurrence of the caption: (variant, [candidate (text, score, line)])."""
    for line in lines:
        for i, (start, end, found_key, variant) in enumerate(line.found):
            if found_key != key:
                continue
            until = line.found[i + 1][0] if i + 1 < len(line.found) else len(line.text)
            rest = _clean(re.sub(FORMAT_HINT, " ", line.text[end:until]))
            if key == "DateOfViolation" and len(re.sub(r"\W", "", rest)) < 3:
                rest = ""   # a stray mark after the caption ("(mm/dd/yy)1") is not a date; look below (owner 2026-12-22)
            if rest:  # the value is on the caption's own line: do not look elsewhere
                yield variant, [(rest, line.score, line)]
                continue
            # approximate horizontal position of the caption inside its line
            per_char = (line.right - line.left) / max(1, len(line.text))
            left, right = line.left + per_char * start, line.left + per_char * end
            race = key == "RaceEthnicity"
            # Race: its wide caption also overlaps the Sex box, so take the line nearest the caption's centre
            span = (line.left, line.right) if race else (left - line.height * 0.5, right + line.height)
            under = [o for o in lines if o is not line and not _is_label(o)
                     and min(o.right, span[1] + (line.height if race else 0))
                     - max(o.left, span[0] - (line.height if race else 0)) > 0
                     and -0.4 * line.height <= o.top - line.bottom <= MAX_BELOW_GAP * line.height]
            if race:
                # the nearest row first (a line two rows down is never the value), then the one nearest the centre
                chosen = min(under, key=lambda o: (round((o.top - line.bottom) / (0.6 * line.height)),
                                                   abs((o.left + o.right) / 2 - (left + right) / 2)), default=None)
            else:
                # the nearest row first (tops within 0.6 line heights are one row), then the one nearest the caption's left
                # edge: "2017" beside "CHEVROLET" is the year under "Yr. of Veh." (2026-12-14, double-side batch)
                chosen = min(under, key=lambda o: (round(o.top / (0.6 * line.height)), abs(o.left - left)), default=None)
            # a value printed below the caption wins; text to the right is read only when there is nothing below
            if chosen is None and i + 1 == len(line.found):
                beside = [o for o in _beside(lines, line) if not _is_label(o)]
                chosen = min(beside, key=lambda o: o.left, default=None)
            yield variant, [(_clean(chosen.text), chosen.score, chosen)] if chosen is not None else []


def _candidate(text, source, score, value, rule):
    return {"text": text, "line_text": source.text, "score": score, "value": value, "rule": rule,
            "box": source.box}   # where on the page it was read (used by the QC application)


def _pick_reason(reasons, caption_found):
    """Why a field is blank: a usable but low-confidence candidate first, then a rule rejection."""
    if not caption_found:
        return MISSING_CAPTION
    if LOW_CONFIDENCE in reasons:
        return LOW_CONFIDENCE
    return sorted(reasons)[0] if reasons else MISSING_VALUE


def _decide(values, reasons, caption_found, candidates):
    """One value from all candidates: the same value everywhere, otherwise blank with a reason."""
    raw = [c["text"] for c in candidates]
    if len(set(values)) == 1:
        return Result(values[0], "", raw, caption_found, candidates)
    reason = CONFLICT if values else _pick_reason(reasons, caption_found)
    return Result("", reason, raw, caption_found, candidates)


def _collect(lines, key, parse, min_score):
    """Apply parse(variant, text) -> (value, reason) to every candidate of a caption."""
    values, reasons, candidates, used, found = [], [], [], [], False
    for variant, near in caption_candidates(lines, key):
        found = True
        for text, score, source in near:
            value, rule = parse(variant, text)
            candidates.append(_candidate(text, source, score, value, rule))
            if rule:
                reasons.append(rule)
            elif score < min_score:
                reasons.append(LOW_CONFIDENCE)
            else:
                values.append(value)
                used.append(source)
    return values, reasons, candidates, used, found


def _beside(lines, source):
    return [o for o in lines if o is not source
            and min(o.bottom, source.bottom) - max(o.top, source.top) >= 0.5 * min(o.height, source.height)
            and -0.5 * source.height <= o.left - source.right <= MAX_RIGHT_GAP * source.height]


def _time_and_ampm(lines, min_score):
    suffixes = []   # (mark, reason) written after each accepted time

    def parse(_variant, text):
        value, mark, reason, mark_reason = norm.split_time(text)
        suffixes.append((mark, mark_reason))
        return value, reason

    values, reasons, candidates, sources, found = _collect(lines, "Time", parse, min_score)
    time = _decide(values, reasons, found, candidates)

    marks, mark_reasons, mark_candidates = [], [], []

    def consider(text, source, score, mark, rule):
        mark_candidates.append(_candidate(text, source, score, mark, rule))
        if rule:
            mark_reasons.append(rule)
        elif score < min_score:
            mark_reasons.append(LOW_CONFIDENCE)
        else:
            marks.append(mark)

    if time.value:
        for item, (mark, mark_reason) in zip(candidates, suffixes):
            if item["value"] == time.value and (mark or mark_reason):
                if mark_reason == CONFLICT:
                    marks.extend(["A", "P"])   # both choices printed
                else:
                    source = next(o for o in lines if o.text == item["line_text"])
                    consider(item["text"], source, item["score"], mark, mark_reason)
        for source in sources:
            for other in _beside(lines, source):
                if norm.looks_like_ampm(other.text):
                    mark = norm.ampm(other.text)
                    consider(other.text, other, other.score, mark, "" if mark else norm.UNSUPPORTED)

    def parse_mark(_variant, text):
        mark = norm.ampm(text)
        return mark, "" if mark else norm.UNSUPPORTED

    captioned, extra_reasons, extra, _, mark_caption = _collect(lines, "AMPM", parse_mark, min_score)
    marks += captioned
    mark_reasons += extra_reasons
    am_pm = _decide(marks, mark_reasons, mark_caption or time.caption_found, mark_candidates + extra)
    return time, am_pm


def _race_and_ethnicity(lines, min_score):
    def parse(variant, text):   # a single "0" or "8" is the letter O or B misread (race codes are letters only)
        text = text.strip(" .,:;'`_-")   # a speck read beside the letter ("B."), 2026-12-10
        return norm.race_ethnicity(variant, {"0": "O", "8": "B"}.get(text, text))

    values, reasons, candidates, _, found = _collect(lines, "RaceEthnicity", parse, min_score)
    pair = _decide(values, reasons, found, candidates)
    race, ethnicity = pair.value or ("", "")
    split = [[{**c, "value": c["value"][i]} for c in candidates] for i in (0, 1)]
    ethnicity_reason = pair.reason or ("" if ethnicity else NOT_APPLICABLE)
    return (Result(race, pair.reason, pair.raw, found, split[0]),
            Result(ethnicity, ethnicity_reason, pair.raw, found, split[1]))


def citation_like(text):
    """The text as a citation number, or '' if it does not look like one."""
    text = text.strip().strip("*").strip()
    if text.count(" ") > 2:
        return ""
    compact = text.replace(" ", "")
    if re.search(r"[A-Za-z]\s+[A-Za-z]{2}\s+\d{5}$", text):
        return ""  # city, state and postal code
    chp_format = re.fullmatch(r"\d[A-Za-z]{3}\d[A-Za-z]{3}", compact)   # 7HCL0HBR: only two digits (owner 2026-12-22)
    if not re.fullmatch(r"[A-Za-z0-9\-]{5,20}", compact) or (sum(c.isdigit() for c in compact) < 3 and not chp_format):
        return ""
    if re.fullmatch(r"\d{1,2}-\d{1,2}-\d{2,4}|\d{5}-\d{4}|\d{3}-\d{3}-\d{4}|\d{3}-\d{4}", compact):
        return ""  # date, postal code or telephone number
    if re.fullmatch(r"TR-?\d{2,3}", compact, re.I):
        return ""  # the printed Judicial Council form number ("TR-115"), never a citation number (2026-12-18)
    return compact


def _band(line, page_size):
    width, height = page_size
    x, y = (line.left + line.right) / 2 / width, (line.top + line.bottom) / 2 / height
    if x < RIGHT_REGION:
        return "left_half", x, y
    return ("right_top" if y <= TOP_REGION else "right_bottom" if y >= BOTTOM_REGION else "right_middle"), x, y


def _relation(top, other):
    """'equal', 'related' or '': whether a lower-area text can be a copy of the top number.

    Related: one contains the other (4+ characters), or at most 2 edits apart (5+ characters), or the same length with
    at most half the characters different. Anything else is unrelated printed text, for example a table number.
    """
    a, b = top.upper(), other.upper()
    if a == b:
        return "equal"
    shortest = min(len(a), len(b))
    distance = norm.rules.edit_distance(a, b)
    if shortest >= 4 and (a in b or b in a):
        return "related"
    if shortest >= 5 and distance <= 2:
        return "related"
    if len(a) == len(b) >= 5 and distance <= len(a) // 2:
        return "related"
    return ""


def _lower_copy(top, values):
    """The lower-area value to compare with the top number: an equal one first, else the closest related one."""
    equal = [v for v in values if _relation(top, v) == "equal"]
    if equal:
        return equal[0]
    related = sorted((norm.rules.edit_distance(top.upper(), v.upper()), v) for v in values if _relation(top, v))
    return related[0][1] if related else ""


PIN_LABEL = re.compile(r"(?<![A-Za-z])P\.?I\.?N(?![A-Za-z])", re.I)


def _drop_pin(lines):
    """The lines as the citation number sees them: the PIN label and the PIN number are removed.

    Owner rule: a PIN number printed on the page is never the citation number. Text before a PIN label is kept
    (a line can read "Citation Number: X PIN Number:"); a line that starts with the label, or holds only the label,
    is dropped. If the number is on its own line right of, or just under, a label with nothing after it, that line
    is dropped too.
    """
    labels, kept = [], []
    for line in lines:
        match = PIN_LABEL.search(line.text)
        if not match:
            kept.append(line)
            continue
        labels.append((line, line.text[match.end():].strip(" :#.-")))
        before = line.text[:match.start()].strip()
        if before.strip(" :#.-"):
            kept.append(Line(before, line.box, line.score))
    empty = [line for line, rest in labels if not rest]
    def is_pin_value(other):
        for label in empty:
            same_row = abs((other.top + other.bottom) / 2 - (label.top + label.bottom) / 2) <= label.height * 0.7
            right = 0 <= other.left - label.right <= MAX_RIGHT_GAP * label.height
            below = 0 < other.top - label.bottom <= MAX_BELOW_GAP * label.height and other.left < label.right
            if (same_row and right) or below:
                return True
        return False
    return [line for line in kept if not is_pin_value(line)]


def _trailing_numbers(lines):
    """The number at the end of a long line, as a line of its own ("NOTICE TO APPEAR Automated Traffic Enforcement 100000BA",
    2026-12-18). Only a number that cannot be a postal code: letters and 4+ digits, or 6+ digits."""
    extra = []
    for line in lines:
        if line.text.count(" ") <= 2 or citation_like(line.text):
            continue
        token = line.text.split()[-1].strip("*:#.")
        digits = sum(c.isdigit() for c in token)
        if not re.fullmatch(r"[A-Za-z]{0,2}\d{4,}[A-Za-z]{0,3}", token) or not (digits >= 6 or (digits >= 4 and digits < len(token))):
            continue
        width = (line.right - line.left) * len(token) / max(1, len(line.text))
        extra.append(Line(token, [[line.right - width, line.top], [line.right, line.top], [line.right, line.bottom],
                                  [line.right - width, line.bottom]], line.score))
    return extra


OFFICER_LABEL = re.compile(r"(?<![A-Za-z])(SERIAL\s*NO|I\.?\s?D\.?\s*NO|BADGE)", re.I)
DRIVER_LICENCE_LABEL = re.compile(r"driver|d\.?\s?l\.?\s*(no|number)", re.I)


def _drop_officer_and_licence(lines):
    """Owner 2026-12-22: the officer Serial No. / I.D. No. and the driver's licence number are never the citation number.
    A line printed just above an officer label, or just below a driver's-licence label, is removed for the citation number."""
    officer = [l for l in lines if OFFICER_LABEL.search(l.text)]
    licence = [l for l in lines if DRIVER_LICENCE_LABEL.search(l.text) and re.search(r"[a-zü]icen[sc]e", l.text, re.I)]

    def overlaps(a, b):
        return min(a.right, b.right) - max(a.left, b.left) > 0

    def drop(o):
        if any(o is l for l in officer + licence) or not re.search(r"\d", o.text):
            return False
        if any(overlaps(o, l) and -0.5 * l.height <= l.top - o.bottom <= 2.0 * l.height for l in officer):
            return True
        return any(overlaps(o, l) and -0.6 * l.height <= o.top - l.bottom <= 2.5 * l.height for l in licence)

    return [o for o in lines if not drop(o)]


def _citation(lines, page_size, min_score):
    """(Result, log code). Top-right and bottom-right of the page are compared, as approved.

    The top number is the value whenever one exists. The lower area is compared with it only through texts that can be
    a copy of it (_relation); other lower-area text is kept in the candidates but is not a lower number.
    """
    lines = _drop_officer_and_licence(_drop_pin(lines))
    captioned = {id(source): text for _, near in caption_candidates(lines, "CitationNo") for text, _, source in near}
    caption_found = any(key == "CitationNo" for line in lines for _, _, key, _ in line.found)

    lines = lines + _trailing_numbers(lines)
    candidates = []   # every citation-like text anywhere, with its position, for later evaluation
    for line in lines:
        text = captioned.get(id(line), line.text)
        number = citation_like(text)
        if number or id(line) in captioned:
            band, x, y = _band(line, page_size)
            candidates.append({**_candidate(text, line, line.score, number, "" if number else norm.UNSUPPORTED),
                               "band": band, "x": round(x, 3), "y": round(y, 3), "captioned": id(line) in captioned})

    regions, reasons, ambiguous, goods = {}, [], False, {}
    for name in ("top", "bottom"):
        here = [c for c in candidates if c["band"] == f"right_{name}"]
        chosen = [c for c in here if c["captioned"] and c["value"]] or [c for c in here if c["value"]]
        good = {c["value"].upper(): c["value"] for c in chosen if c["score"] >= min_score}
        if len(good) > 1:   # a 5-digit postal code printed just under the number is not a second citation number (2026-12-18)
            lettered = {k: v for k, v in good.items() if not re.fullmatch(r"\d{5}", v)}
            good = lettered or good
        if name == "top" and len(good) > 1:
            # Glendale form (owner 2026-12-22): the driver's licence number (letter + digits, a caption of its own) is printed far
            # below the citation number at the very top. When the caption was not read, the number far above the rest wins.
            ranked = sorted((c for c in chosen if c["score"] >= min_score and c["value"].upper() in good), key=lambda c: c["y"])
            if ranked and all(c["y"] - ranked[0]["y"] > 0.05 for c in ranked[1:]) \
                    and all(re.fullmatch(r"[A-Za-z]\d{6,7}", c["value"]) for c in ranked):
                good = {ranked[0]["value"].upper(): ranked[0]["value"]}
        goods[name] = list(good.values())
        reasons += [LOW_CONFIDENCE for c in chosen if c["score"] < min_score]
        reasons += [c["rule"] for c in here if c["rule"]]
        ambiguous |= len(good) > 1
        regions[name] = next(iter(good.values())) if len(good) == 1 else ""
    if regions["top"]:
        regions["bottom"] = _lower_copy(regions["top"], goods["bottom"])
        for c in candidates:   # kept for later evaluation: how each lower-area text relates to the top number
            if c["band"] == "right_bottom" and c["value"]:
                c["relation"] = _relation(regions["top"], c["value"]) or "unrelated"
    value, code = norm.rules.choose_citation(regions["top"], regions["bottom"])
    note = BOTTOM_ONLY if value and not regions["top"] else ""
    if value:
        reason = ""
    elif ambiguous:
        reason = CONFLICT
    elif reasons:
        reason = _pick_reason(reasons, True)
    elif any(c["value"] for c in candidates):
        reason = OUTSIDE
    else:
        reason = MISSING_VALUE if caption_found else MISSING_CAPTION
    return Result(value, reason, [c["text"] for c in candidates], caption_found, candidates, note), code


def has_plain_date_caption(lines):
    """True if a line carries a bare "Date" caption, which is deliberately not assigned to any field."""
    return any(key is None and variant == "Date" for line in lines for _, _, key, variant in line.found)


def _date_without_caption(result, lines, page_size, min_score):
    """The caption "Date of Violation" is sometimes misread ("JDate of Violation"). Then the first date written as
    mm/dd/yyyy in the top part of the page is the date of violation (2026-12-18). A caption that was found is never overruled."""
    if result.value or result.caption_found:
        return
    dates = [o for o in lines if o.bottom / page_size[1] <= 0.25 and o.score >= min_score
             and re.fullmatch(r"\W*\d{1,2}\s*/\s*\d{1,2}\s*/\s*\d{2,4}\W*", o.text)]
    if not dates:
        return
    chosen = min(dates, key=lambda o: (round(o.top / (0.6 * o.height)), o.left))
    value, rule = norm.parse("DateOfViolation", _clean(chosen.text))
    result.candidates.append(_candidate(chosen.text, chosen, chosen.score, value, rule))
    result.raw.append(chosen.text)
    if value:
        result.value, result.reason, result.note = value, "", "date_found_without_caption"


def _missing_make_caption(lines, page_size):
    """"Make" was not read although "Yr. of veh." beside it was: a stand-in caption where the form prints it (2026-12-21)."""
    if any(key == "Make" for line in lines for _, _, key, _ in line.found):
        return []
    year = next((o for o in lines if re.fullmatch(r"(?i)\W*yr\.?\s*of\s*veh\W*", o.text)), None)
    if year is None:
        return []
    left, top, bottom = year.left + 0.131 * page_size[0], year.top, year.bottom
    right = left + 2.0 * year.height
    return [Line("Make", [[left, top], [right, top], [right, bottom], [left, bottom]], 1.0)]


def extract(lines, page_size, min_score=MIN_SCORE):
    """({field: Result} for the 18 text fields, citation log code). page_size is (width, height)."""
    results = {}
    lines = [o for o in lines if not CAMERA_OVERLAY.search(o.text)]
    results["CitationNo"], log_code = _citation(lines, page_size, min_score)
    lines = chp_layout.add_missing_captions(lines, page_size, lambda text, box: Line(text, box, 1.0))
    lines = lines + _missing_make_caption(lines, page_size)
    for name in SIMPLE:
        where = lines
        if name == "Class":   # the licence State "CA" is printed just left of Class and was read as class C (2026-12-21)
            where = [o for o in lines if o.text.strip(" .,:;|_-").upper() != "CA"]
        values, reasons, candidates, _, found = _collect(
            where, name, lambda _v, text, name=name: norm.parse(name, text), min_score)
        results[name] = _decide(values, reasons, found, candidates)
    # owner 2026-12-21: where "C NON-COMMERCIAL" is printed, Class stays blank, whatever else was read near the caption
    printed = next((o for o in lines if NON_COMMERCIAL.search(o.text)), None)
    if printed is not None and results["Class"].caption_found and not re.fullmatch(r"[A-Z]\d", results["Class"].value):
        results["Class"] = Result("", norm.CLASS_NON_COMMERCIAL, [printed.text], True, results["Class"].candidates)
    # owner 2026-12-21: where "& M1 MOTORCYCLE" is printed, Class is M1 (also beside "C NON-COMMERCIAL")
    motor = next((o for o in lines if (CLASS_M1.search(o.text) or CLASS_OTHER_CODE.search(o.text)) and o.score >= min_score), None)
    if motor is not None and results["Class"].caption_found:
        found = CLASS_M1.search(motor.text) or CLASS_OTHER_CODE.search(motor.text)
        code = next(g for g in found.groups() if g).upper()
        results["Class"] = Result(code, "", [motor.text], True, results["Class"].candidates)
    _date_without_caption(results["DateOfViolation"], lines, page_size, min_score)
    results["Time"], results["AMPM"] = _time_and_ampm(lines, min_score)
    results["Race"], results["Ethnicity"] = _race_and_ethnicity(lines, min_score)
    return {name: results[name] for name in TEXT_FIELDS}, log_code


def csv_value(name, result):
    """The cell written to the CSV."""
    if name == "DateOfViolation":
        return result.value or norm.rules.NO_DATE
    return result.value
