"""Chooses the value of a handwritten field from the readings the handwriting model proposed. Pure functions.

The model gives several candidate readings with a chance each. The first candidate (best chance first) that has the shape
the field needs is used, and it is then normalised by the same approved rules as printed values (normalization.py).
A field with no fitting candidate stays blank. Free-text fields (Hair, Eyes, Make, Model, BodyStyle, Color) take the best
candidate that is made of letters and digits.
"""
import re

import normalization as norm

SHAPES = {   # field -> regular expression the cleaned reading must match
    "DateOfViolation": r"\d{1,2}[/.\-]\d{1,2}[/.\-](?:\d{2}|\d{4})|\d{6}",
    "Time": r"\d{1,2}[:.]?\d{2}",
    "Class": r"[A-Za-z]",
    "RaceEthnicity": r"[A-Za-z]{1,2}",
    "Sex": r"[MFmf]",
    "Height": r"\d['\"]?\d{1,2}['\"]?|\d{3}",
    "Weight": r"\d{2,3}",
    "YearOfVeh": r"\d{2}|(?:19|20)\d{2}",
    "Hair": r"[A-Za-z]{2,12}",
    "Eyes": r"[A-Za-z]{2,12}",
    "Make": r"[A-Za-z0-9\-]{2,14}",
    "Model": r"[A-Za-z0-9\-]{1,14}",
    "BodyStyle": r"[A-Za-z0-9\-]{2,12}",
    "Color": r"[A-Za-z]{2,12}",
}


def clean(text):
    """The reading without spaces (the model puts spaces between the digits of a number)."""
    return re.sub(r"\s+", "", text).strip(".,-:;'\"")


def _six_digit_date(text):
    return f"{text[:2]}/{text[2:4]}/{text[4:]}" if re.fullmatch(r"\d{6}", text) else text


def usable(field, text):
    """(value, reason): the normalised value for a reading, or '' and why it cannot be used."""
    text = clean(text)
    if not re.fullmatch(SHAPES[field], text):
        return "", "wrong_shape"
    if field == "DateOfViolation":
        return norm.parse(field, _six_digit_date(text))
    if field == "Time":
        value, _ampm, reason, _ = norm.split_time(text.replace(".", ":"))
        return (value, "") if value else ("", reason or "unsupported_format")
    if field == "RaceEthnicity":
        return "", "see_race"           # handled by the caller (needs the caption variant)
    return norm.parse(field, text)


def choose(field, candidates):
    """(raw reading, value, chance) of the best fitting candidate, or ('', '', 0.0).
    candidates: [(text, chance)] in any order."""
    for text, chance in sorted(candidates, key=lambda c: -c[1]):
        if field == "RaceEthnicity":
            text_clean = clean(text)
            if re.fullmatch(SHAPES[field], text_clean):
                (race, ethnicity), reason = norm.race_ethnicity("Race/Ethnicity", text_clean)
                if not reason:
                    return text, (race, ethnicity), chance
            continue
        value, reason = usable(field, text)
        if value and not reason:
            return text, value, chance
    return "", "", 0.0
