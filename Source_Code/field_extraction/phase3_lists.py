"""Phase 3 valid codes (owner, 2026-12-17): "CITATIONS_PHASE3 MASTER.xlsx" in the "Valid Code list" folder.

Sheets used: VIOLATIONCITYCODE (city name -> code), TBL_COURT_CITY (extra printed spellings of a city),
AREAOFOCCURANCE (area name -> code), OFFICERNAME (officer last name and badge number).
The workbook is read on every run (an edited list is used at once). If it cannot be read, the copy kept with the program
(phase3_codes.json) is used. Lookups only ever return a code of the list, or "" when nothing matches.
"""
import difflib
import json
import re
import sys
from pathlib import Path

import app_config as cfg

MASTER = cfg.DATA_DIR / "Valid Code list" / "CITATIONS_PHASE3 MASTER.xlsx"
BUNDLED = (Path(getattr(sys, "_MEIPASS", "")) / "phase3_codes.json") if getattr(sys, "frozen", False) \
    else Path(__file__).resolve().parents[1] / "core" / "phase3_codes.json"


def _rows(book, name):
    return list(book[name].iter_rows(values_only=True))[1:]


def load_from_excel(path=MASTER):
    import openpyxl
    book = openpyxl.load_workbook(path, read_only=True, data_only=True)
    try:
        cities = {str(r[0]).strip(): str(r[1]).strip() for r in _rows(book, "VIOLATIONCITYCODE") if r[0] and r[1]}
        spellings = {}   # printed spelling -> code, from the court table ("Los Angeles, LA, LA CO" -> LA)
        for r in _rows(book, "TBL_COURT_CITY"):
            if r[2] and r[3] and str(r[3]).strip() != "CTY":
                for word in str(r[2]).split(","):
                    spellings.setdefault(word.strip(), str(r[3]).strip())
        areas = {str(r[0]).strip(): str(r[1]).strip() for r in _rows(book, "AREAOFOCCURANCE") if r[0] and r[1]}
        officers = [[str(r[1]).strip(), str(r[2]).strip()] for r in _rows(book, "OFFICERNAME") if r[1] and r[2]]
        divisions = {}   # printed name or short form -> DivisionCode (sheet DIVISION_OFFICER_AREA_MASTER, owner 2026-12-23)
        for r in _rows(book, "DIVISION_OFFICER_AREA_MASTER"):
            if r[0] and str(r[0]).strip() != "99":
                for word in (r[1], r[2]):
                    if word:
                        divisions.setdefault(" ".join(str(word).upper().split()), str(r[0]).strip())
    finally:
        book.close()
    return {"cities": cities, "spellings": spellings, "areas": areas, "officers": officers, "divisions": divisions}


def save_bundled(data, path=BUNDLED):
    Path(path).write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")


_cache = {}


def lists():
    """The lists, loaded once per run (the Excel file first, then the bundled copy; empty when neither can be read)."""
    if not _cache:
        try:
            _cache["lists"] = load_from_excel()
        except Exception:
            try:
                _cache["lists"] = json.loads(BUNDLED.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                _cache["lists"] = {"cities": {}, "spellings": {}, "areas": {}, "officers": []}
    return _cache["lists"]


def _key(text):
    return re.sub(r"[^A-Z0-9]", "", text.upper())


def _lookup_table(names_to_code):
    return {_key(n): c for n, c in names_to_code.items() if _key(n)}


def _match(text, table, cutoff=0.86):
    """Exact (letters and digits only) match, else one close match for a name of 5+ letters (one or two misread letters)."""
    key = _key(text)
    if not key:
        return ""
    if key in table:
        return table[key]
    if len(key) >= 5:
        near = difflib.get_close_matches(key, [k for k in table if len(k) >= 5], n=2, cutoff=cutoff)
        if near and (len(near) == 1 or table[near[0]] == table[near[1]]):
            return table[near[0]]
    return ""


def city_code(text, valid=None, strict=False):
    """The ViolationCity code of a printed city ('Compton' -> COM, 'Torrance/Los Angeles' -> TOR), or ''.
    A line with two names ('CULVER CITY/LOS ANGELES') is tried by its first name first; a first name that is one or two
    letters off ('L?NG BE?CH') still wins over the county after the slash. strict = exact names only (no misread letters)."""
    valid = lists() if valid is None else valid
    cities, spellings = valid.get("cities", {}), valid.get("spellings", {})
    if not cities or not text or not text.strip():
        return ""
    table = _lookup_table(cities)
    extra = _lookup_table(spellings)
    codes = {_key(c) for c in cities.values()}
    parts = [p for p in re.split(r"\s*/\s*", text.strip()) if p.strip()]

    def exact(candidate):
        key = _key(candidate)
        if key in table:
            return table[key]
        if key in extra:
            return extra[key]
        return key if 2 <= len(key) <= 4 and key in codes else ""

    first = exact(parts[0]) if parts else ""
    if first:
        return first
    if not strict and parts and len(_key(parts[0])) >= 7:
        near = _match(parts[0], table, cutoff=0.8)
        if near:
            return near
    for candidate in [*parts[1:], text.strip()]:
        found = exact(candidate)
        if found:
            return found
    return ""


def city_in_text(text, valid=None):
    """A city at the end of a longer line ('... WEST OF ALAMEDA LOS AngeleS' -> LA) or after 'City of' ('City of Beverly
    Hills' -> BH). The last one to three words are tried; a code is only taken from a name of the list."""
    valid = lists() if valid is None else valid
    words = re.sub(r"[^A-Za-z ]", " ", text or "").split()
    found = re.search(r"\bcity\s+of\s+([A-Za-z ]+)", " ".join(words), re.I)
    if found:
        code = city_code(found[1], valid, strict=True)
        if code:
            return code
    for n in (3, 2, 1):
        if len(words) > n:
            code = city_code(" ".join(words[-n:]), valid, strict=n == 1)
            if code and (n > 1 or len(words[-1]) >= 5):
                return code
    return ""


def area_code(text, valid=None):
    """The Area code of a printed area name ('CENTRAL' -> 01); a two-digit code that is in the list is kept; else ''."""
    valid = lists() if valid is None else valid
    areas = valid.get("areas", {})
    value = " ".join((text or "").upper().split())
    if not areas or not value:
        return ""
    if value in areas.values():
        return value
    return _match(value, _lookup_table(areas), cutoff=0.8)


def division_code(text, valid=None):
    """The Division code of a printed division ('HOLLYWOOD' or 'HWD' -> 06); a code that is in the list is kept; else ''."""
    valid = lists() if valid is None else valid
    divisions = valid.get("divisions", {})
    value = " ".join(re.sub(r"[^A-Za-z0-9 ]", " ", text or "").upper().split())
    if not divisions or not value:
        return ""
    if value in divisions:
        return divisions[value]
    if value in divisions.values():
        return value
    return _match(value, _lookup_table(divisions), cutoff=0.86)


def _officer_index(valid):
    if "_index" not in valid:
        by_badge, by_name = {}, {}
        for name, badge in valid.get("officers", []):
            by_badge.setdefault(badge.lstrip("0"), set()).add(name.upper())
            by_name.setdefault(name.upper(), set()).add(badge)
        valid["_index"] = (by_badge, by_name)
    return valid["_index"]


NAME_PREFIXES = {"MC", "DE", "DI", "LA", "LE", "EL", "AL", "ST"}   # real two-letter surname starts (MAC is three letters: MACBRANNIC is cut by no rule)


def correct_officer(name, badge, valid=None):
    """(last name, badge) checked against the officer list (owner's valid code list, 2026-12-17).
    The owner's rule is "key the name as seen", and the list can hold a different spelling of a real name (GRIGORYAN is
    printed, GRIGORIAN is listed), so a name is never replaced by a similar one. The only correction: one or two stray
    letters stuck in front of a name that is not in the list ("GRJIMENEZ", "RJIMENEZ") are dropped when what remains is a
    listed name. The badge is never changed (a name can have several badges in the list)."""
    valid = lists() if valid is None else valid
    if not valid.get("officers") or not name:
        return name, badge
    _, by_name = _officer_index(valid)
    key = name.upper()
    if key not in by_name:
        for cut in (1, 2):
            if cut == 2 and key[:2] in NAME_PREFIXES:   # "MCBRANNIC" is a real surname, not "BRANNIC" with stray letters
                continue
            if len(key) - cut >= 4 and key[cut:] in by_name:
                return key[cut:], badge
    return name, badge
