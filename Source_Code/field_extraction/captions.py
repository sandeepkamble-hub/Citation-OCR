"""Printed captions that locate each field.

These variants are ASSUMPTIONS: they have not yet been checked against the real forms. The counts printed by a test
run ("pages with caption") show which ones are actually found.
"""
import re

# internal key -> variants. "RaceEthnicity" feeds both Race and Ethnicity.
CAPTIONS = {
    "CitationNo": ("Citation Number", "Citation No", "Citation #", "Citation"),
    "DateOfViolation": ("Date of Violation", "Violation Date", "Date of Offense", "Date of Volation"),   # the Culver City form prints "Volation"
    "Time": ("Time of Violation", "Violation Time", "Time"),
    "AMPM": ("AM/PM",),
    "Sex": ("Sex", "Gender"),
    "Hair": ("Hair Color", "Hair"),
    "Eyes": ("Eye Color", "Eyes"),
    "Height": ("Height", "Hgt", "Ht"),
    "Weight": ("Weight", "Wgt", "Wt"),
    "RaceEthnicity": ("Race/Ethnicity", "Race/Eth", "Race", "Ethnicity"),
    "YearOfVeh": ("Year of Vehicle", "Vehicle Year", "Veh Year", "Year of Veh", "Yr of Veh", "R of Veh", "Of Veh", "Of Ven", "Year", "Yr"),   # "Yr. of veh." is often read as ", of veh."
    "Make": ("Vehicle Make", "Veh Make", "Make"),
    "Model": ("Vehicle Model", "Veh Model", "Model"),
    "BodyStyle": ("Body Style", "Body Type", "BodyStyle"),
    "Color": ("Vehicle Color", "Veh Color", "Color", "Cator"),   # "Cator": a misread printed "Color" (Glendale, 2026-12-22)
    "VehicleType": ("Vehicle Type", "Veh Type"),  # the only approved captions for this field
    "Class": ("License Class", "Lic Class", "Class"),
}

# Other printed labels. They are never values and they end the value before them.
OTHER_LABELS = (
    "Date of Birth", "Birth Date", "DOB", "Name", "Address", "City", "State", "Zip", "License No", "License Number",
    "Drivers License", "License", "Lic No", "Plate", "Court Date", "Court", "Officer", "Location", "Violation",
    "Speed", "Signature", "Phone", "Date", "Commercial", "Accident",
    "Registered Owner", "Veh Lic No", "Vehicle License", "Code and Section", "Description", "Location of Violation", "City/County of Occurrence",
)


_FOLD = str.maketrans("ÀÁÂÃÄÅàáâãäåÈÉÊËèéêëÌÍÎÏìíîïÒÓÔÕÖòóôõöÙÚÛÜùúûü", "AAAAAAaaaaaaEEEEeeeeIIIIiiiiOOOOOoooooUUUUuuuu")


def _pattern(variant):
    parts = [r"\s*/\s*".join(re.escape(p) for p in word.split("/")) for word in variant.split()]
    # not inside a longer word; digits may follow directly ("HT511")
    return re.compile(r"(?<![A-Za-z0-9])" + r"[\s.·•]*".join(parts) + r"(?![A-Za-z])", re.IGNORECASE)


_ALL = [(key, variant, _pattern(variant)) for key, variants in CAPTIONS.items() for variant in variants]
_ALL += [(None, label, _pattern(label)) for label in OTHER_LABELS]


def find_captions(text):
    """[(start, end, key, variant)] for the labels in one OCR line, left to right.

    end includes any following ":", "." or "#". Where labels overlap the longest wins. A label counts only at the
    start of the line, after another accepted label, or when a colon follows it, so that words inside a sentence are
    not taken as captions.
    """
    text = text.translate(_FOLD)   # same length, so positions stay valid
    found = [(m.start(), m.end(), key, variant) for key, variant, pattern in _ALL for m in pattern.finditer(text)]
    found.sort(key=lambda item: (item[0], -(item[1] - item[0])))
    accepted, taken_to = [], 0
    for start, end, key, variant in found:
        if start < taken_to:
            continue
        tail = re.match(r"\s*[.:#]*", text[end:]).group()
        if not (accepted or not re.search(r"[A-Za-z0-9]", text[:start]) or ":" in tail):
            continue
        accepted.append((start, end + len(tail), key, variant))
        taken_to = end + len(tail)
    return accepted
