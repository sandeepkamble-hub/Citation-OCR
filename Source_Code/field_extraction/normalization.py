"""Turns the text found for a field into a CSV value, or says why it cannot.

The approved rules in Testing/Evaluation/Phase1b/src/field_scoring.py are imported and not changed. Extraction
differs from them in two documented ways:
- AM/PM: only A, AM, P and PM are accepted (owner instruction for Step 1).
- Free text: a slash is kept, never removed (owner instruction for Step 1).
No length limits are applied to free-text or Class values.
"""
import datetime
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "Testing" / "Evaluation" / "Phase1b" / "src"))
import field_scoring as rules  # noqa: E402

FREE_TEXT = rules.FREE_TEXT_FIELDS
UNSUPPORTED, NOT_COVERED, BAD_CHARACTERS = "unsupported_format", "no_approved_rule", "unsupported_characters"
CLASS_NON_COMMERCIAL = "class_non_commercial_left_blank"
PRINTED_CHOICES = "conflicting_values"
AMPM_VALUES = {"A": "A", "AM": "A", "P": "P", "PM": "P"}
AMPM_LIKE = r"[AaPp]\.?(?:\s?[Mm]\.?)?"   # looks like AM/PM; only AMPM_VALUES are accepted


def ampm(text):
    """'A' or 'P' for exactly A, AM, P or PM (ignoring case), otherwise ''."""
    return AMPM_VALUES.get(text.strip().upper(), "")


def looks_like_ampm(text):
    return bool(re.fullmatch(AMPM_LIKE, text.strip()))


def split_time(text):
    """(time, ampm, time reason, ampm reason). An unsupported AM/PM form does not stop the time being used."""
    found = re.fullmatch(r"(\d{1,2}\s?[:.]?\s?\d{2})\s*(.*)", text.strip())   # a full stop for the colon: "10.57" (2026-12-18)
    if not found or not re.fullmatch(rf"(?:\s*/?\s*{AMPM_LIKE})*", found[2]):
        return "", "", UNSUPPORTED, ""
    value = rules.normalize("Time", re.sub(r"\s", "", found[1]).replace(".", ":"))
    if value == rules.NOT_COVERED:   # owner 2026-12-22: a 24-hour time is kept as printed (15:17 -> 1517), AMPM blank
        digits = re.sub(r"\D", "", found[1])
        return digits.zfill(4), "", "", ""
    if not value:
        return "", "", UNSUPPORTED, ""
    marks = re.findall(AMPM_LIKE, found[2])
    if len(marks) > 1:
        return value, "", "", PRINTED_CHOICES
    mark = ampm(marks[0]) if marks else ""
    return value, mark, "", UNSUPPORTED if marks and not mark else ""


def _free_text(text):
    cleaned = re.sub("[\"'’‘“”,.]", "", text)  # approved: quotes, apostrophes, commas, periods
    cleaned = " ".join(cleaned.split())
    if not re.search(r"[A-Za-z0-9]", cleaned):
        return "", UNSUPPORTED
    if re.search(r"[^A-Za-z0-9\-/ ]", cleaned):
        return "", BAD_CHARACTERS  # no rule for it: recorded, never removed silently
    return cleaned, ""


def _weight_unit(text):
    """'180 LBS' misread by one letter (for example '180 LRS') becomes '180'. Anything else is returned as it is."""
    found = re.fullmatch(r"(\d{2,3})\s*([A-Za-z]{3})", text)
    return found[1] if found and rules.edit_distance(found[2].upper(), "LBS") <= 1 else text


def parse(field, text):
    """(value, reason) for a single field. Not used for Time, AMPM, Race/Ethnicity or CitationNo."""
    text = text.strip()
    if field in ("Hair", "Eyes") and re.match(r"(FEMALE|MALE)[A-Za-z]{3,}", text, re.I):   # Sex printed in front: "FEMALEBROWN"
        text = re.sub(r"^(FEMALE|MALE)", "", text, flags=re.I)
    if field == "BodyStyle":   # "4 door Automob!te": the door count is the body style
        door = re.match(r"\s*([234])\s*-?\s*DO+[RA]{1,2}\b", text, re.I)
        if door:
            return door[1] + "D", ""
    if field in FREE_TEXT:
        return _free_text(text)
    if field in ("Weight", "DateOfViolation", "Height"):
        text = text.strip(" -_.:|,;")   # table lines and specks the OCR reads next to a value ("160-")
    if field == "Weight":
        text = _weight_unit(text)
    if field == "Sex":   # owner 2026-12-18: a text that starts with FEMALE or MALE is F or M ("FEMALEBROWN" -> F)
        word = re.match(r"\W*(FEMALE|MALE)", text, re.I)
        if word:
            return word[1][0].upper(), ""
    if field == "Class" and re.match(r"\W*[Il|]?\s*C\s*NON", text, re.I):
        return "", CLASS_NON_COMMERCIAL   # owner 2026-12-18: "C NON COM" / "C NON-COMMERCIAL" printed -> Class stays blank
    if field == "Height":   # "5.08" for 5-08
        text = re.sub(r"^([3-8])\s*\.\s*(\d{1,2})$", r"\1-\2", text)
    if field == "Class":   # owner 2026-12-22: two characters are kept ("M1", "ID"); "CM1" is M1
        short = re.sub(r"[^A-Za-z0-9]", "", text).upper()
        if re.fullmatch(r"C?M[12]", short):
            return short[-2:], ""
        if re.fullmatch(r"[A-Z]\d", short) or short == "ID":
            return short, ""
        # owner 2026-12-23: a class letter is only a letter that is written on its own ("C", "D Commercial"); the first letter of a
        # word ("Age", "State", "CA", a name) is never a class
        if not re.match(r"\W*[A-Za-z](?![A-Za-z0-9])", text):
            return "", UNSUPPORTED
    value = rules.normalize(field, text)  # Class: first alphabetic character, as approved
    if field == "DateOfViolation" and (not value or value == rules.NO_DATE) and re.search(r"\d\.\d", text):
        value = rules.normalize(field, re.sub(r"(?<=\d)\.(?=\d)", "", text))   # "1.1/18/26": a speck inside a digit pair
    if not value or (field == "DateOfViolation" and value == rules.NO_DATE):
        return "", UNSUPPORTED
    return value, ""


def not_future_year(value, today=None):
    """Owner rule 2026-12-21: the year of the date of violation is never in the future. A later year (a misread such as
    28 for 26) becomes the current year. value is MMDDYY; "" when the date does not exist in the current year."""
    year = (today or datetime.date.today()).year
    if not re.fullmatch(r"\d{6}", value) or value == rules.NO_DATE or int(value[4:]) <= year % 100:
        return value
    try:
        datetime.date(year, int(value[:2]), int(value[2:4]))
    except ValueError:
        return ""
    return value[:4] + f"{year % 100:02d}"


RACE_WORDS = {"WHITE": "W", "HISPANIC": "S", "ASIAN": "A", "OTHER": "O", "BLACK": "B"}   # owner 2026-12-22 (Glendale prints the word)


def race_word(text):
    """The race letter for a printed word ("White" -> W), allowing one or two misread letters; '' when it is not such a word."""
    word = re.sub(r"[^A-Za-z]", "", text).upper()
    if len(word) < 5:
        return ""
    for name, letter in RACE_WORDS.items():
        if rules.edit_distance(word, name) <= (2 if len(name) >= 7 else 1):
            return letter
    return ""


def race_ethnicity(variant, text):
    """((race, ethnicity), reason). variant is the caption as listed in captions.py."""
    letter = race_word(text)
    if letter:
        return (letter, ""), ""
    race, ethnicity = rules.split_race_ethnicity(variant, text)
    if race == rules.NOT_COVERED:
        return ("", ""), NOT_COVERED
    return (race, ethnicity), "" if race else UNSUPPORTED
