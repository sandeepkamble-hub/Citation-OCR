"""Character analysis of OCR values (look-alike characters, format checks, unexpected symbols, character counts).

Kept for the separate analysis application. The QC application no longer uses it.
"""
import re
from collections import Counter
from datetime import datetime

import app_config as cfg

EDITABLE = tuple(cfg.COLUMNS[2:])          # the 21 extraction fields


# What each field should hold. d = digits only, l = letters only, a = letters/digits (and - / space), n = number-like
FIELD_KIND = {
    "CitationNo": "a", "DateOfViolation": "d", "Time": "d", "AMPM": "l", "Sex": "l", "Hair": "l", "Eyes": "l",
    "Height": "d", "Weight": "d", "Race": "l", "Ethnicity": "l", "YearOfVeh": "d", "Make": "a", "Model": "a",
    "BodyStyle": "a", "Color": "a", "VehicleType": "a", "Class": "l", "Commercial": "l", "Traffic": "d",
    "NonTraffic": "d",
}
# Characters OCR often confuses. Letter seen where a digit belongs, and digit seen where a letter belongs.
LETTER_FOR_DIGIT = {"O": "0", "o": "0", "D": "0", "Q": "0", "I": "1", "l": "1", "i": "1", "|": "1", "Z": "2", "z": "2",
                    "S": "5", "s": "5", "G": "6", "b": "6", "B": "8", "g": "9"}
DIGIT_FOR_LETTER = {"0": "O", "1": "I", "2": "Z", "5": "S", "6": "G", "8": "B"}
OPTIONS = {
    "lookalike": "Look-alike characters (O/0, I/1, S/5, B/8 …)",
    "format": "Format check (date, time, M/F, year …)",
    "symbols": "Unexpected symbols",
    "counts": "Show character counts",
}


def char_class(ch):
    return "L" if ch.isalpha() else "D" if ch.isdigit() else "S" if ch.isspace() else "P"


def counts(value):
    c = Counter(char_class(ch) for ch in value)
    return {"letters": c["L"], "digits": c["D"], "spaces": c["S"], "symbols": c["P"]}


def _format_problem(field, value):
    if field == "CitationNo":
        return "no citation number" if not value else ("unusually short or long" if not 5 <= len(value) <= 20 else "")
    if field == "DateOfViolation":
        if value == cfg.NO_DATE:
            return "date not found (999999)"
        if not re.fullmatch(r"\d{6}", value):
            return "should be 6 digits (MMDDYY)"
        try:
            datetime.strptime(value, "%m%d%y")
        except ValueError:
            return "not a real calendar date"
        return ""
    if not value:
        return ""
    if field == "Time":
        if not re.fullmatch(r"\d{4}", value):
            return "should be 4 digits (HHMM)"
        return "" if 1 <= int(value[:2]) <= 12 and int(value[2:]) <= 59 else "not a valid 12-hour time"
    if field == "AMPM":
        return "" if value in ("A", "P") else "should be A or P"
    if field == "Sex":
        return "" if value in ("M", "F") else "should be M or F"
    if field == "YearOfVeh":
        return "" if re.fullmatch(r"\d{2}", value) else "should be 2 digits"
    if field == "Height":
        return "" if re.fullmatch(r"\d{3}", value) else "should be 3 digits (feet and inches, e.g. 511)"
    if field == "Weight":
        return "" if re.fullmatch(r"\d{2,3}", value) else "should be 2 or 3 digits"
    if field in ("Race", "Ethnicity", "Class"):
        return "" if re.fullmatch(r"[A-Za-z]", value) else "should be one letter"
    if field in ("Hair", "Eyes"):
        return "" if re.fullmatch(r"[A-Za-z]{1,4}", value) else "should be a short letter code"
    if field == "Commercial":
        return "" if value in ("Y", "N") else "should be Y or N"
    if field in ("Traffic", "NonTraffic"):
        return "" if value in ("0", "1") else "should be 0 or 1"
    return ""


def analyse_value(field, value, options):
    """A list of short messages about one value, for the options that are switched on."""
    messages = []
    kind = FIELD_KIND.get(field, "a")
    if "format" in options:
        problem = _format_problem(field, value)
        if problem:
            messages.append(problem)
    if "lookalike" in options and value:
        if kind == "d":
            for ch in sorted({c for c in value if c in LETTER_FOR_DIGIT}):
                messages.append(f"'{ch}' may be the digit {LETTER_FOR_DIGIT[ch]}")
        elif kind == "l":
            for ch in sorted({c for c in value if c in DIGIT_FOR_LETTER}):
                messages.append(f"'{ch}' may be the letter {DIGIT_FOR_LETTER[ch]}")
    if "symbols" in options and value:
        allowed = " " if kind != "a" else " -/"
        odd = sorted({c for c in value if not c.isalnum() and c not in allowed})
        if odd:
            messages.append("unexpected symbol " + " ".join(f"'{c}'" for c in odd))
    return messages


def analyse_row(row, options):
    """{field: [messages]} for the fields of one record that have something to check."""
    found = {}
    for field in EDITABLE:
        messages = analyse_value(field, row[field], options)
        if messages:
            found[field] = messages
    return found


def flagged_indexes(rows, options):
    return [i for i, row in enumerate(rows) if analyse_row(row, options)]


def batch_summary(rows):
    """One line per field: how many are filled, character mix, shortest/longest value, rare characters."""
    summary = []
    for field in EDITABLE:
        values = [r[field] for r in rows if r[field] != ""]
        freq = Counter(ch for v in values for ch in v)
        mix = counts("".join(values))
        rare = "".join(sorted(ch for ch, n in freq.items() if n == 1)) if len(values) > 5 else ""
        summary.append({
            "Field": field, "Filled": len(values), "Blank": len(rows) - len(values),
            "Letters": mix["letters"], "Digits": mix["digits"], "Symbols": mix["symbols"],
            "ShortestLength": min((len(v) for v in values), default=0),
            "LongestLength": max((len(v) for v in values), default=0),
            "DistinctValues": len(set(values)),
            "CharactersSeenOnce": rare,
        })
    return summary
