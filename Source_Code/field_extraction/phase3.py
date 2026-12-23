"""Phase 3 field extraction (owner's Excel "Phase 3 field-MUMBAI", 2026-12-16). Pure functions: no files, nothing printed.

Phase 3 fields are the court / location / officer part of the citation. Every field is found from a printed caption (the
same idea as Phase 1) and, for check boxes and the signature, from the image itself. Fields the owner's sheet marks as
"No" in all samples (Area, Division) and fields that need a master list that is not available yet (Violation City
code, Area) are left as described in the sheet:

* ViolationCity: from a master list when it exists; else the letters before "/" of "City/County of Occurrence" ("LA/CA" -> "LA");
  when nothing is found "CTY" (owner's instruction: never blank).
* CourtLocation "Y" and NightCourt "N" are fixed (owner's sheet: default / "N" in every sample).
* AppearDate is mmddyy (owner, 2026-12-16); 999999 when missing or invalid.
"""
import difflib
import re
import unicodedata
from datetime import date

import extractor
import normalization as norm
import phase3_lists
import section
from extractor import Line, Result

CITY_DEFAULT, NO_DATE = "CTY", "999999"
DIVIDERS = ("W/OF", "S/OF", "N/OF", "E/OF", "BTWN", "FROM", "TO", "@", "/", "-")   # owner's list (sheet row 2)
STREET_TYPES = {   # written word or abbreviation -> the abbreviation that is keyed (owner's sheet rows 3 and 5: AV BLDG BL DR PL RD ST)
    "AVENUE": "AV", "AVE": "AV", "AV": "AV", "BOULEVARD": "BL", "BLVD": "BL", "BL": "BL", "STREET": "ST", "ST": "ST",
    "BIVD": "BL", "BVD": "BL", "DRV": "DR", "B1VD": "BL", "8LVD": "BL", "BLVO": "BL", "BIVO": "BL", "BLVD.": "BL",
    "DRIVE": "DR", "DR": "DR", "ROAD": "RD", "RD": "RD", "PLACE": "PL", "PL": "PL", "BLDG": "BLDG", "BUILDING": "BLDG",
}
OFFICER_CAPTION = ("ARRESTING OR CITING OFFICER", "ARRESTING OFFICER", "CITING OFFICER", "DECLARANT")
SERIAL_RE = re.compile(r"(?<!LIDAR )(?<!RADAR )\b(?:SERIAL\s*(?:NO|#|NUMBER)|[IT1L]\s?[.,]\s?[DO0]\s?[.,]|I\.?\s?D\.?\s*(?:NO|#)|ID\s*NO|BADGE)", re.I)
MAX_STREET = 12
LOCATION_CAPTION = re.compile(r"L.C.TION\s*OF\s*V|L.C\w{1,2}ION\s*OF\s*V|[_\W]?OC\w{1,2}ION\s*OF\s*V|VIOLATION\s*AT\b", re.I)
CITY_CAPTION = re.compile(r"C\w{2}Y\s*/\s*C\w{2}N\w{1,2}\s*[A-Z]{2}\s*OCC", re.I)   # "City/Counly of Occurrence", "Cily/County ..."


def _fold(text):
    text = "".join(c for c in unicodedata.normalize("NFKD", text) if not unicodedata.combining(c))   # "APPEAŘ" -> "APPEAR"
    return re.sub(r"[^A-Z0-9]", "", text.upper())


def _find(lines, words, after=None):
    """The first line (top to bottom) whose letters contain one of the words, optionally below `after`."""
    for line in sorted(lines, key=lambda l: (l.top, l.left)):
        if after is not None and line.top <= after.top:
            continue
        folded = _fold(line.text)
        if any(_fold(w) in folded for w in words):
            return line
    return None


def _above(lines, caption, gap=2.2, x_margin=0.5, overlap=0.3):
    """Lines directly above a caption (the value is printed or written on the line above it), nearest first.
    overlap: how far a line may reach into the caption's height (a name written tight over its caption)."""
    found = []
    for o in lines:
        if o is caption or o.bottom > caption.top + overlap * caption.height:
            continue
        if caption.top - o.bottom > gap * caption.height:
            continue
        if min(o.right, caption.right + x_margin * caption.height * 4) - max(o.left, caption.left - x_margin * caption.height * 4) <= 0:
            continue
        found.append(o)
    return sorted(found, key=lambda o: -o.bottom)


def _below(lines, caption, gap=3.0, overlap=0.3):
    found = [o for o in lines if o is not caption and o.top >= caption.bottom - overlap * caption.height
             and o.top - caption.bottom <= gap * caption.height
             and min(o.right, caption.right + caption.height * 12) - max(o.left, caption.left - caption.height) > 0]
    return sorted(found, key=lambda o: (o.top, o.left))


# ------------------------------------------------------------------ dates and times
def parse_date(text):
    """mmddyy from '10/13/26', '11 / 18 / 2026', '11-18-26'; '' if it is not a real date."""
    found = re.search(r"(\d{1,2})\s*[/\-.]\s*(\d{1,2})\s*[/\-.]\s*(\d{2}|\d{4})\b", text)
    if not found:
        return ""
    month, day, year = int(found[1]), int(found[2]), int(found[3])
    year = year + 2000 if year < 100 else year
    try:
        date(year, month, day)
    except ValueError:
        return ""
    return f"{month:02d}{day:02d}{year % 100:02d}"


MONTHS = ("JAN", "FEB", "MAR", "APR", "MAY", "JUN", "JUL", "AUG", "SEP", "OCT", "NOV", "DEC")
MONTH_WORDS = ("JANUARY", "FEBRUARY", "MARCH", "APRIL", "MAY", "JUNE", "JULY", "AUGUST", "SEPTEMBER", "OCTOBER", "NOVEMBER", "DECEMBER")
LONG_DATE = re.compile(r"\b([A-Z][A-Z!|)\]1]{2,8})\.?\s*(\d{1,2})(?:ST|ND|RD|TH)?\s*[,.]?\s*(\d{4})\b")


def _month_number(word):
    """1-12 for a month name as printed or as the OCR may read it ('March', 'Sept.', 'Apri!', 'Aoril'); 0 if it is not a month."""
    word = re.sub(r"[!|)\]1]", "L", word.upper()).replace("0", "O")
    for number, full in enumerate(MONTH_WORDS, 1):
        if len(word) >= 3 and full.startswith(word):
            return number
    near = difflib.get_close_matches(word, MONTH_WORDS, n=1, cutoff=0.7)
    return MONTH_WORDS.index(near[0]) + 1 if near and len(word) >= 4 else 0


def parse_long_date(text):
    """mmddyy from a date written with the month name: 'WHEN: Tuesday, March 30, 2027' -> 033027; '' if it is not a real date.
    Month words that the OCR misread by a letter ('Apri!', 'Aoril') are still understood."""
    for found in LONG_DATE.finditer(text.upper()):
        month = _month_number(found[1])
        if not month:
            continue
        day, year = int(found[2]), int(found[3])
        try:
            date(year, month, day)
        except ValueError:
            return ""
        return f"{month:02d}{day:02d}{year % 100:02d}"
    return ""


def parse_time(text):
    """hhmm (12 hour, no colon) from '08:30', '8:30 AM', '0830'; '' if none."""
    text = re.sub(r"(?<=\d)B(?=\s*:)", "8", re.sub(r"(?<![A-Z])B(?=\s*:\s*\d{2})", "8", text.upper()))   # "B:00", "0B:30" (a B for the 8)
    found = re.search(r"(?<!\d)(\d{1,2})\s*[:.]\s*(\d{2})(?!\d)", text)
    glued = re.search(r"(?<!\d)(\d{2})\s*:\s*(\d)(?=\s*[AP]M\b)", text, re.I)   # "08:0AM": the second minute digit is lost
    if found:
        hour, minute = int(found[1]), int(found[2])
    elif glued:
        hour, minute = int(glued[1]), int(glued[2]) * 10
    else:
        found = re.search(r"(?<!\d)(\d{2})(\d{2})(?!\d)", text)
        if not found:
            return ""
        hour, minute = int(found[1]), int(found[2])
    if hour == 0 and found and re.match(r"0\s*[:.]", found[0]):   # "0:00", "0:30": the 8 of "08:00" was lost under the underline (no court time is 12:xx: Final output 2026-12-23)
        hour = 8
    if not (0 <= hour <= 23 and 0 <= minute <= 59):
        return ""
    hour = hour - 12 if hour > 12 else hour
    return f"{hour or 12:02d}{minute:02d}"


# ------------------------------------------------------------------ location of violation
FREEWAY = re.compile(r"\b(I|SR|US|CA)\s*-?\s*(\d{1,3})\b")
DIRECTIONS = ("NORTH", "SOUTH", "EAST", "WEST")
DIVIDER_PATTERN = (r"\s*(?:\b(?:(?:[NSEW]|NORTH|SOUTH|EAST|WEST)\s*/?\s*OF|BTWN|BETWEEN|FROM|TO|ONTO|OFF|ON|AT|AND|NEAR)\b"
                   r"|@|/|\s-\s)\s*")


def split_location(text):
    """(street, street type, cross street, cross street type) from 'E 6TH ST / MATEO ST'. The text before the first divider
    is the violation street, the text after it the cross street (owner's sheet, rows 2-5)."""
    text = "".join(c for c in unicodedata.normalize("NFKD", text) if not unicodedata.combining(c))   # "AVENUÉ" -> "AVENUE"
    text = re.sub(r"\(\s*(?:1\s*)?-\s*(\d{2,3})\b", r" I \1 ", text)           # "(-10" is "I-10": its bracket is not a note
    text = " ".join(re.sub(r"\([^)]*\)?", " ", text.upper()).replace("&", "/").split())   # "(SMF)" notes are not keyed
    text = re.sub(r"\bINTERSECTION\s+OF\b", " ", text)                    # "AT INTERSECTION OF BURBANK BLVD": only the street is keyed
    text = re.sub(r"\b([NSEW])\s*/\s*O\b(?!\s*[A-Z]/)", r"\1 OF", text)     # "E/O KANAN", "W/O": east of, west of (O/C is a different code)
    text = re.sub(r"(\d|\b[NSEW]B)\s+J?([NSEW])O\s+(?=[A-Z])", r"\1 \2 OF ", text)   # "US-101 WO HAYVENHURST", "I-405 NO BURBANK", "SB JSO SHERMAN": the slash was lost
    text = re.sub(r"\bO/C\b", "OSLC", text)                                 # "RINALDI O/C" is one name, not a divider
    text = re.sub(r"\s+OFF$", "", text)                                      # "WOODMAN AVE OFF": the ramp word is not keyed
    text = re.sub(r"\b(?:[NSEW]\s*/?\s*B\s+)?(?:ON|OFF)[\s-]*RAMP\b", " ", text)   # "OFF-RAMP", "E/B ONRAMP" are not keyed
    text = re.sub(r"\b(NORTH|SOUTH|EAST|WEST|[NSEW]B)\s+1?\s*-\s*(\d{2,3})\b", r"\1 I \2", text)   # "SOUTH -110", "WEST 1-10": the I was lost
    text = re.sub(r"\s+LOS\s+ANGELE?S?\s*$", "", text)                    # the city printed after the cross street
    text = " ".join(text.split())
    text = re.sub(r"(\d)\s?POF\s+(?=(?:[NSEW]|NORTH|SOUTH|EAST|WEST)\s*/?\s*OF\b)", r"\1 ", text)   # "SR-60POF EAST OF I-10": P is a speck
    text = re.sub(r"(\d)\s?POF\b", r"\1 OF", text)                       # "SR-60POF" read for "SR-60 OF"
    text = re.sub(r"\b([NSEW])/B\b", r"\1B", text)                         # W/B is a direction, not a divider
    text = FREEWAY.sub(lambda m: f"{m[1]} {m[2]}", text)                    # "SR2", "I-110", "SR-60" -> "SR 2", "I 110"
    parts = re.split(DIVIDER_PATTERN, text, maxsplit=1)
    first, second = parts[0], parts[1] if len(parts) > 1 else ""
    if not second:   # no divider: a freeway name ends the street ("I 10 SANTA MONICA FWY SANTA FE"), or a route number ("SOUTH 710 ATLANTIC BL")
        found = re.match(r"^(.*?\b(?:FWY|FREEWAY))\s+(\S.*)$", first) or \
            re.match(r"^((?:NORTH|SOUTH|EAST|WEST|[NSEW]B)\s+(?:(?:I|SR|US|CA)\s+)?\d{1,3})\s+(?!(?:FWY|FREEWAY)\b)([A-Z]{3,}.*)$", first)
        if found:
            first, second = found[1], found[2]
    if not second:   # "WEST BURBANK I 405": the freeway at the end is the cross street (a freeway alone after a direction is the street)
        found = re.match(r"^((?:(?:NORTH|SOUTH|EAST|WEST)\s+)?[A-Z]{3,}(?:\s+[A-Z]{3,})*?)\s+((?:I|SR|US|CA)\s+\d{1,3})$", first)
        if found and not re.search(r"\b(?:FWY|FREEWAY)\b", first) and not re.fullmatch(r"(?:NORTH|SOUTH|EAST|WEST)\s+(?:I|SR|US|CA)\s+\d{1,3}", first):
            first, second = found[1], found[2]
    if not second:   # "WEST 120TH ST WILMINGTON AVE": a street type in the middle ends the first street
        words = first.split()
        for i, word in enumerate(words[:-1]):
            if i >= 1 and word.strip(".") in STREET_TYPES and len(words) - i - 1 >= 1:
                first, second = " ".join(words[:i + 1]), " ".join(words[i + 1:])
                break
    second = re.sub(r"^(?:(?:[NSEW]|NORTH|SOUTH|EAST|WEST)\s*/?\s*OF|AT|AND|@|NEAR|TO|ONTO|ON)\s+", "", second.strip())
    second = re.split(r"\b(?:[NSEW]|NORTH|SOUTH|EAST|WEST)\s*/?\s*OF\s+", second)[-1] if re.search(
        r"\b(?:[NSEW]|NORTH|SOUTH|EAST|WEST)\s*/?\s*OF\s+\S", second) else second   # "FROM MANCHESTER SOUTH OF MANCHESTER AVE": the last name
    if "/" in second:   # "SANTA FE/MAETO": the cross street is the last name
        second = second.rsplit("/", 1)[-1].strip()
    words = first.split()
    if len(words) > 2 and re.fullmatch(r"\d{1,6}", words[0]) and not second:   # "4500 E CARSON ST": number, then the street
        first, second = words[0], " ".join(words[1:])
    return (*street_and_type(first), *street_and_type(second))


def _unglue(text):
    """'WEST VICTORYBOULEVARD' -> 'WEST VICTORY BOULEVARD' (the OCR dropped the space before a long street type)."""
    for word in sorted((w for w in STREET_TYPES if len(w) >= 5), key=len, reverse=True):
        if text.endswith(word) and len(text) > len(word) + 2 and text[-len(word) - 1] != " ":
            return text[:-len(word)] + " " + word
    return text


# Spelling variants of street words (owner 2026-12-18): the OCR cannot tell a lower-case i from l (or t), so "VIA" is read "VLA".
# Whole-word replacements only; seen on the real pages of batch 2628SC.
STREET_WORD_VARIANTS = {"VLA": "VIA", "V1A": "VIA", "GARFLELD": "GARFIELD", "WHITTLER": "WHITTIER", "KOENLG": "KOENIG"}


def street_and_type(text):
    """('E 6TH', 'ST'): the street keyed without punctuation (at most 12 characters) and the street type abbreviation."""
    text = text.upper().replace("O/C", "OSLASHC").replace("OSLC", "OSLASHC")
    text = re.sub(r"(?<=\d)\.(?=\d)", "", text)                           # "0.25 MILES" is keyed 025: the point is removed, not a space
    text = _unglue(re.sub(r"[^A-Z0-9 ]", " ", text).strip())
    words = [STREET_WORD_VARIANTS.get(w, w) for w in text.split()]
    kind = ""
    if len(words) > 1 and words[-1] in STREET_TYPES:
        kind = STREET_TYPES[words[-1]]
        words = words[:-1]
    return " ".join(words).replace("OSLASHC", "O/C")[:MAX_STREET].strip(), kind


# ------------------------------------------------------------------ officer
SURNAME_PREFIXES = {"ST", "DE", "DEL", "LA", "LE", "VAN", "VON", "MC", "MAC", "SAN", "DI"}


def officer_last_name(text):
    """The officer's last name from '32961 - LOCKHART, ROBERT', 'Jeannette St Onge', 'Officer Joel Givens', 'LOPEZ, J'."""
    glued = re.fullmatch(r"\W*[A-Za-z]*?[a-z]{4,}[A-Z]?([A-Z][a-z]{2,})\W*", text.strip())   # "PeterZorbin", "PeterAZorbin": no space was read between the names
    if glued:
        return glued[1].upper()
    text = text.upper()
    had_badge = bool(re.match(r"^\s*[A-Z]?\d{3,}\b", text))
    text = re.sub(r"^[\s\d#\-.:]+", "", text)                    # a leading badge number
    text = re.sub(r"^(?:OFFICER|OFC\.?|DEPUTY|SGT\.?|DET\.?)\s+", "", text)
    text = re.sub(r"[^A-Z ,.'\-]", " ", text).strip(" .,-")
    if not text:
        return ""
    if "," in text:
        last = text.split(",")[0]
    else:
        words = [w for w in re.split(r"[\s.]+", text) if w]
        if had_badge and len(words) > 1:           # "badge - LAST FIRST"
            last = words[0]
        else:
            words = [w for w in words if len(w) > 1] or words
            last = words[-1] if words else ""
            if len(words) > 1 and words[-2] in SURNAME_PREFIXES:
                last = words[-2] + last                # "St Onge" -> STONGE
    return re.sub(r"[^A-Z']", "", last).strip()


def officer_badge(text):
    """The badge as printed: digits with an optional letter in front or behind ('001P', 'J1234', '000123')."""
    up = text.upper()
    joined = up.replace(" ", "")
    if re.fullmatch(r"[A-Z]?\d{3,}[A-Z]?", joined):      # the whole text is a badge (digits may be split by a space: "000 123")
        return joined
    found = re.search(r"(?<![A-Z\d])[A-Z]?\d{3,}[A-Z]?(?![A-Z\d])", up)
    if found:
        return found[0]
    found = re.search(r"[A-Z]?\d{3,}", joined)
    return found[0] if found else ""


# ------------------------------------------------------------------ the extraction
def _result(value, raw=(), found=True, reason=""):
    return Result(value, reason if not value else "", [r for r in raw if r], found)


def extract(lines, page_size, gray=None, master_city=phase3_lists.city_code):
    """{field: Result} for the 20 Phase 3 fields. gray = the page as a grey array (for check boxes and the signature).
    master_city(text) -> ViolationCity code or "" (the Phase 3 master list); None = no lists: city CTY, Area blank."""
    width, height = page_size
    results = {name: Result() for name in _FIELDS}
    clean = [l for l in lines if l.text.strip()]

    # --- appear date and time (top left, under "RESPOND TO CITATION BEFORE" / "DATE:" / "APPEAR IN COURT AT")
    top = [l for l in clean if l.top < 0.30 * height]
    date_line = None
    for l in sorted(clean, key=lambda l: (l.top, l.left)):      # "DATE: 12/07/2026" under RESPOND TO CITATION BEFORE
        if re.match(r"\s*date\s*[:;]", l.text, re.I) and parse_date(l.text):
            date_line, results["AppearDate"] = l, _result(parse_date(l.text), [l.text])
            break
    if date_line is None:   # the date under a caption: "RESPOND TO CITATION BEFORE: DATE", "APPEAR DATE", "WHEN: Tuesday, March 30, 2027"
        captions = [l for l in clean if re.search(r"RESPOND\s*TO\s*CITATION|APPEAR\s*DATE", l.text, re.I) and l.top < 0.30 * height
                    or re.search(r"\bWHEN\b", l.text, re.I)]
        for l in sorted(captions, key=lambda l: (l.top, l.left)):
            below = [o for o in clean if 0 < o.top - l.top < 2.5 * max(l.bottom - l.top, 1) and abs(o.left - l.left) < 0.2 * width]
            for o in [l] + list(extractor._beside(clean, l)) + sorted(below, key=lambda o: o.top):
                value = parse_long_date(o.text) or parse_date(o.text)
                if value and not re.search(r"birth|dob", o.text, re.I):
                    date_line, results["AppearDate"] = o, _result(value, [o.text])
                    break
            if date_line is not None:
                break
    for l in sorted(top, key=lambda l: (l.top, l.left)) if date_line is None else ():
        if re.search(r"Date\s*of\s*Violation", l.text, re.I):
            break
        value = parse_date(l.text) or parse_long_date(l.text)
        if value and not re.search(r"birth|dob", l.text, re.I):
            date_line, results["AppearDate"] = l, _result(value, [l.text])
            break
    if not results["AppearDate"].value:
        results["AppearDate"] = Result(NO_DATE, "date_not_found")
    at = _find(top, ("APPEAR IN COURT AT", "IN COURT AT"))
    if at is not None:
        value = parse_time(re.split(r"COURT\s*AT", at.text, maxsplit=1, flags=re.I)[-1] if re.search(r"COURT\s*AT", at.text, re.I) else at.text)
        if not value:   # the time may be a separate line to the right
            for o in extractor._beside(clean, at):
                value = value or parse_time(o.text)
        if not value and date_line is not None:      # "DATE: 10/26/2026 08:30AM": the time follows the date
            value = parse_time(re.sub(r"\d{1,2}\s*[/\-.]\s*\d{1,2}\s*[/\-.]\s*\d{2,4}", " ", date_line.text))
        results["AppearInCourtAt"] = _result(value, [at.text], True, "no_time")

    # --- location of violation: the text under the caption (up to two lines: street, then cross street)
    caption = next((l for l in sorted(clean, key=lambda l: (l.top, l.left))
                    if LOCATION_CAPTION.search(l.text) and len(l.text) < 45), None)
    city_caption = _find(clean, ("CITY/COUNTY OF OCCURRENCE", "CITY / COUNTY OF OCCURRENCE", "CITYCOUNTYOFOCC"))
    if city_caption is None:     # the caption misread by a letter
        city_caption = next((l for l in sorted(clean, key=lambda l: (l.top, l.left)) if CITY_CAPTION.search(l.text)), None)
    if caption is not None:
        under = [o for o in _below(clean, caption, 3.2, overlap=1.0) if o is not city_caption   # a first line printed tight under the caption (Glendale)
                 
                 and not re.search(r"city|unless indicated|comments|beat|area|perm", o.text, re.I)]
        under = [o for o in under if abs(o.left - caption.left) < 0.10 * width]   # the second line may be indented
        stop = [o.top for o in clean if o.top > caption.bottom and re.search(
            r"city\s*/?\s*county|^beat|comments|patrol|violations? not|declare|^perm|^area", o.text, re.I)]
        if stop:
            under = [o for o in under if o.top < min(stop) - 0.2 * o.height]
        value = under[0].text if under else ""
        if len(under) > 1 and re.match(r"\s*(?:AT|@)\s+\S", value, re.I):   # "at WEST HONOLULU AVENUE" over "AT LOWELL AVENUE"
            value = re.sub(r"^\s*(?:AT|@)\s+", "", value, flags=re.I) + " / " + under[1].text
        street, kind, cross, cross_kind = split_location(value)
        if not cross and len(under) > 1:             # the cross street printed on the next line
            value = value + " / " + under[1].text
            street, kind, cross, cross_kind = split_location(value)
        for name, text in (("ViolationSt", street), ("StreetType", kind), ("ViolationCrossSt", cross),
                           ("CrossStreetType", cross_kind)):
            results[name] = _result(text, [value], True, "no_value")
    # --- city
    city = ""
    if city_caption is not None:
        for o in [*[x for x in _below(clean, city_caption, 1.6)], *extractor._beside(clean, city_caption)]:
            text = o.text.strip()
            if master_city:
                city = master_city(text) or city
            if not city and "/" in text and len(text.split("/")[0].strip()) <= 4:
                city = re.sub(r"[^A-Z]", "", text.split("/")[0].upper())
            if city:
                break
        if not city and master_city:     # the city printed at the end of the location line
            for o in _below(clean, city_caption, 1.6):
                city = city or phase3_lists.city_in_text(o.text)
    if not city and master_city:         # not in the bottom block: the header at the top ("City of Beverly Hills")
        for o in sorted((l for l in clean if l.top < 0.30 * height and re.search(r"\bcity\s+of\b", l.text, re.I)),
                        key=lambda l: (l.top, l.left)):
            city = city or phase3_lists.city_in_text(o.text)
    results["ViolationCity"] = Result(city or CITY_DEFAULT, "" if city else "city_not_found")

    # --- officer and serial number (the value is on the line above its caption; some forms print it below)
    officer = _find(clean, OFFICER_CAPTION)
    serial = None
    for line in sorted(clean, key=lambda l: (l.top, l.left)):   # the first (citing officer's) serial caption
        if SERIAL_RE.search(line.text):
            serial = line
            break

    def _near(caption, wanted):
        for o in [*_above(clean, caption, overlap=0.9), *_below(clean, caption, 1.6)]:
            if o is not caption and wanted(o.text):
                return o.text
        return ""

    def _is_name(text):
        words = re.sub(r"[^A-Za-z ,.'\-]", " ", text).split()
        return 1 <= len(words) <= 5 and sum(len(w) for w in words) >= 3 and not SERIAL_RE.search(text) \
            and not re.search(r"date|issued|declar|signature|perjury|evidence|photograph|^area|officer$|arresting|citing|serial|perm|beat|vehicle", text, re.I)

    name_line = badge_text = ""
    if officer is not None:
        name_line = _near(officer, _is_name)
        results["OfficerLastName"] = _result(officer_last_name(name_line), [name_line], True, "no_value")
        badge_text = name_line if re.match(r"^\s*\d{3,}", name_line) else ""
    if officer is None and serial is not None:      # caption not read: the name is printed left of the badge, on its row
        row_badge = next((o for o in [*_above(clean, serial), *_below(clean, serial, 1.6)]
                          if o is not serial and officer_badge(o.text) and not re.search(r"\d{1,2}\s*[/\-]\s*\d", o.text)), None)
        if row_badge is not None:
            mates = [o for o in clean if o is not row_badge and o.right <= row_badge.left + 5 and _is_name(o.text)
                     and min(o.bottom, row_badge.bottom) - max(o.top, row_badge.top) >= 0.4 * min(o.height, row_badge.height)]
            if mates:
                name_line = max(mates, key=lambda o: o.right).text
                results["OfficerLastName"] = _result(officer_last_name(name_line), [name_line], True, "no_value")
    badge, text = "", ""
    if serial is not None:
        text = _near(serial, lambda t: bool(officer_badge(t)) and not re.search(r"\d{1,2}\s*[/\-]\s*\d", t))
        badge = officer_badge(text)
    if not badge and badge_text:
        badge = officer_badge(badge_text)
    if not badge and officer is not None:           # the number printed in the officer's row (caption not read)
        for o in clean:
            if o.left > officer.right and 0 < officer.top - o.bottom < 2.5 * officer.height \
                    and re.fullmatch(r"\s*[A-Z]?\d{3,}\s*", o.text):
                badge, text = officer_badge(o.text), o.text
                break
    if badge:
        results["OfficerBadge"] = _result(badge, [text, badge_text], True, "no_value")

    if master_city and (results["OfficerLastName"].value or results["OfficerBadge"].value):
        name, badge = phase3_lists.correct_officer(results["OfficerLastName"].value, results["OfficerBadge"].value)
        for field, new in (("OfficerLastName", name), ("OfficerBadge", badge)):
            if new != results[field].value:
                results[field].raw.append("list:" + results[field].value)
                results[field].value = new

    # --- area: the master list's code of the area name printed after "Area of Occurrence"
    if master_city:
        for caption in sorted((l for l in clean if re.search(r"area\s*of\s*occ|^\s*area\s*$", l.text, re.I)),
                              key=lambda l: (l.top, l.left)):
            code = ""
            for o in [*extractor._beside(clean, caption), *_below(clean, caption, 1.6)]:
                code = code or phase3_lists.area_code(o.text)
            if code:
                results["Area"] = Result(code, "", [caption.text], True)
                break

    # --- division: the master list's code of the division printed after the caption "Division" (owner 2026-12-23)
    if master_city:
        for caption in sorted((l for l in clean if _fold(l.text) in ("DIVISION", "DIV")), key=lambda l: (l.top, l.left)):
            code = ""
            for o in [*extractor._beside(clean, caption), *_below(clean, caption, 1.6)]:
                code = code or phase3_lists.division_code(o.text)
            if code:
                results["Division"] = Result(code, "", [caption.text], True)
                break

    # --- fixed values from the owner's sheet
    results["CourtLocation"] = Result("Y")
    results["NightCourt"] = Result("N")
    results["ToBeNotified"] = Result("N")
    results["Signature"] = Result("N")
    results["AppearInCourt"] = Result("0")
    results["RespondToCitationBefore"] = Result("0")
    results["NameOfTheCourt"] = Result("0")
    results["AddressOfTheCourt"] = Result("0")
    if gray is not None:
        import phase3_boxes
        phase3_boxes.fill(results, clean, gray, page_size)
    return results


_FIELDS = ("ViolationCity", "ViolationSt", "StreetType", "ViolationCrossSt", "CrossStreetType", "AppearDate",
           "AppearInCourtAt", "OfficerBadge", "OfficerLastName", "Area", "Division", "Details", "CourtLocation",
           "ToBeNotified", "Signature", "NightCourt", "AppearInCourt", "RespondToCitationBefore", "NameOfTheCourt",
           "AddressOfTheCourt")


def csv_value(name, result):
    return result.value
