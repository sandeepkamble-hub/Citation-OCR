"""Valid codes (owner rule, 2026-12-09): Hair, Eyes, Make, Model, BodyStyle and Color are written as the code of the
master list ("Brown" -> BRO, "Green" -> GRN, "4 Door" -> 4D).

Source: Masters.xlsx in the "Valid Code list" folder, read on every run, so an edited list is used at once. If the file
cannot be read, the copy kept with the program (valid_codes.json) is used.
Rule for a value: already a code of the list -> kept. The full name of a code -> the code. A known spelling variant
(ALIASES, printed on the form but different from the list) -> the list's code. Anything else -> BLANK (owner decision:
a value that is not in the list and is not a known spelling variant is left blank).
"""
import json
import difflib
import re
from pathlib import Path

import app_config as cfg

FIELDS = ("Hair", "Eyes", "Make", "Model", "BodyStyle", "Color")
import sys
BUNDLED = (Path(getattr(sys, "_MEIPASS", "")) / "valid_codes.json") if getattr(sys, "frozen", False)     else Path(__file__).resolve().parents[1] / "core" / "valid_codes.json"
MASTERS = cfg.DATA_DIR / "Valid Code list" / "Masters.xlsx"
# printed spelling -> list code, per field. Learned from the real forms and Final output files.
ALIASES = {
    "Hair": {"BRN": "BRO", "AUB": "RED", "GRAY": "GRY", "GREY": "GRY", "BLOND": "BLN", "BLONDE": "BLN",
             "GRAY OR PARTIALLY GRAY": "GRY"},   # the printed name on the Montebello notice
    "Eyes": {"BRN": "BRO", "HZL": "HAZ", "GRAY": "GRY"},
    "Color": {"WHI": "WHT", "GREY": "GRY", "GRAY": "GRY"},
    "BodyStyle": {}, "Model": {},
    # full names printed on the Montebello notice (2026-12-14, from the Final output of batch 2506SC)
    "Make": {"CHEVROLET": "CHEVY", "GENERAL MOTORS": "GMC", "GENERAL": "GMC", "MITSUBISHI": "MITSU"},
}
DIGIT_AS_LETTER = str.maketrans("80", "BO")   # Hair, Eyes and Color codes are letters only: "8RN" is BRN


def _rows(workbook, name):
    return list(workbook[name].iter_rows(values_only=True))[1:]


def load_from_excel(path=MASTERS):
    """{field: {code: full name}}"""
    import openpyxl
    book = openpyxl.load_workbook(path, read_only=True, data_only=True)
    try:
        lists = {
            "Hair": {r[1]: r[0] for r in _rows(book, "HAIR") if r[0] and r[1]},
            "Eyes": {r[1]: r[0] for r in _rows(book, "EYES") if r[0] and r[1]},
            "Color": {r[1]: r[0] for r in _rows(book, "VEHICLECOLOR") if r[0] and r[1]},
            "BodyStyle": {r[1]: r[2] for r in _rows(book, "BODY_STYLE") if r[1] and r[2]},
            "Make": {r[1]: r[0] for r in _rows(book, "VEHICLEMAKE") if r[0] and r[1]},
            "Model": {},
        }
        for name, code in ((r[0], r[1]) for r in _rows(book, "VEHICLEMODEL")):
            if name and code:
                lists["Model"].setdefault(str(code), str(name))   # one name per code is enough to check a code
        lists["ModelNames"] = {}
        for name, code in ((r[0], r[1]) for r in _rows(book, "VEHICLEMODEL")):
            if name and code:
                lists["ModelNames"].setdefault(str(name).upper(), str(code))
    finally:
        book.close()
    return {field: {str(k): str(v) for k, v in values.items()} for field, values in lists.items()}


def save_bundled(lists, path=BUNDLED):
    Path(path).write_text(json.dumps(lists, ensure_ascii=False, indent=0), encoding="utf-8")


_cache = {}


def lists():
    """The lists, loaded once per run (the Excel file first, then the bundled copy)."""
    if not _cache:
        try:
            _cache["lists"] = load_from_excel()
        except Exception:
            try:
                _cache["lists"] = json.loads(BUNDLED.read_text(encoding="utf-8"))
            except OSError:
                _cache["lists"] = {}
    return _cache["lists"]


def _key(text):
    return re.sub(r"[^A-Z0-9]", "", text.upper())


def _is_subsequence(short, long):
    it = iter(long)
    return all(ch in it for ch in short)


def to_code(field, text, valid=None):
    """The list's code for a written value, or "" when there is none (see the module text)."""
    valid = lists() if valid is None else valid
    codes = valid.get(field)
    value = " ".join(text.upper().split())
    if not codes or not value:
        return ""
    if value in codes:
        return value
    alias = ALIASES.get(field, {}).get(value)
    if alias is None and field == "Make":   # one letter misread in a long printed name: "HITSUBISHI"
        alias = next((c for a, c in ALIASES["Make"].items() if len(a) >= 7 and len(a) == len(value)
                      and sum(x != y for x, y in zip(a, value)) <= 1), None)
    if alias in codes:
        return alias
    names = {n.upper(): c for c, n in codes.items()}
    if field == "Model":
        names = valid.get("ModelNames", {})
    if value in names:
        return names[value]
    if field == "BodyStyle":   # "4Door", "4 Door Hatchback"
        found = re.search(r"\b([234])\s*-?\s*(?:DO+[AR]{1,2}|DR|D)\b", value) or re.match(r"([234])DOOR", value.replace(" ", ""))
        return found[1] + "D" if found and found[1] + "D" in codes else ""
    if field in ("Hair", "Eyes", "Color"):   # a full name with extra words: "BLOND OR STRAWBERRY"
        letters = value.translate(DIGIT_AS_LETTER)
        if letters != value:   # "8RN": a letter misread as a digit (these codes have no digits), 2026-12-10
            return to_code(field, letters, valid)
        return ""
    short = _key(value)
    if field == "Make":
        pool = {c: _key(c) for c in codes} | {c: _key(n) for c, n in codes.items()}
        hits = {c for c, key in pool.items() if len(short) >= 3 and key.startswith(short[:3])
                and (key.startswith(short) or short.startswith(key) or (len(short) >= 4 and _is_subsequence(short, key)))}
        return hits.pop() if len(hits) == 1 else ""
    if field == "Model":
        hits = {c for n, c in names.items() if len(short) >= 3 and _key(n).startswith(short)}
        return hits.pop() if len(hits) == 1 else ""
    return ""


# Body Style boxes sometimes hold the full model name ("Utility", "Pick up Truck"). Owner rule 2026-12-14: when that
# name is in the VEHICLEMODEL sheet, it is the Model. These short names are written by the form for the list's general codes.
BODY_AS_MODEL = {"UTILITY": "UTI", "PICKUPTRUCK": "PK", "PICKUP": "PK", "VAN": "VN", "STATIONWAGON": "STA",
                 "WAGON": "WAG", "TRUCK": "TK", "TRACTOR": "TR", "TRAILER": "TRA"}


BODY_ONLY = {"COUPE", "SEDAN", "HATCHBACK", "CONVERTIBLE", "SEDANSPORT"}   # real body styles, never a model


def model_from_body_style(text, valid=None):
    """The Model code when the Body Style text is a vehicle model name of the list, else ""."""
    valid = lists() if valid is None else valid
    key = re.sub(r"[^A-Z]", "", text.upper())
    if len(key) < 3 or key in BODY_ONLY:
        return ""
    codes = valid.get("Model", {})
    keys = dict(BODY_AS_MODEL)
    for name, code in valid.get("ModelNames", {}).items():
        keys.setdefault(re.sub(r"[^A-Z]", "", name), code)
    code = keys.get(key)
    if code is None and len(key) >= 5:   # one or two letters misread: "UTILLTY", "PLCKUPTRUCK"
        near = difflib.get_close_matches(key, [k for k in keys if len(k) >= 5], n=2, cutoff=0.8)
        if near and (len(near) == 1 or keys[near[0]] == keys[near[1]] or
                     difflib.SequenceMatcher(None, key, near[0]).ratio() - difflib.SequenceMatcher(None, key, near[1]).ratio() >= 0.03):
            code = keys[near[0]]
    return code if code in codes else ""


def apply(results):
    """Replace the written value of each coded field by its code, in place. Returns {field: [written, code]}."""
    changes = {}
    for field in FIELDS:
        result = results.get(field)
        if result is None or not result.value:
            continue
        code = to_code(field, result.value)
        if code != result.value:
            changes[field] = [result.value, code]
            result.value = code
            if not code:
                result.reason = "not_in_valid_code_list"
    model, body = results.get("Model"), changes.get("BodyStyle")
    if model is not None and not model.value and body is not None:   # the Body Style box holds the model name
        code = model_from_body_style(body[0])
        if code:
            model.value, model.reason = code, ""
            changes["Model"] = [body[0] + " (Body Style)", code]
    return changes
