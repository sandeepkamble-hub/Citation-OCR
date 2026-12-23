"""CHP 215 notice: captions put back from the layout, Commercial from its Y / N check boxes, noise cleaned."""
import sys
from pathlib import Path

import numpy as np

SRC = Path(__file__).resolve().parents[2] / "Source_Code"
sys.path[:0] = [str(SRC / sub) for sub in ("core", "field_extraction", "batch_processing")]
import checkbox  # noqa: E402
import extractor  # noqa: E402
import normalization as norm  # noqa: E402

SIZE = (2555, 3339)


def line(text, x, y, w=120, h=34):
    return extractor.Line(text, [[x, y], [x + w, y], [x + w, y + h], [x, y + h]], 0.99)


def sex_row(missing=()):
    names = {"Sex": 706, "Hair": 822, "Eyes": 956, "Height": 1102, "Weight": 1269, "Race / Ethnicity": 1430}
    caps = [line(t, x, 955, 80) for t, x in names.items() if t not in missing]
    vals = [line("F", 746, 990, 30), line("BLK", 850, 988, 70), line("BRN", 990, 988, 70), line("5'02\"", 1144, 988, 80),
            line("115", 1319, 988, 60), line("A", 1508, 988, 30)]
    return caps + vals


def test_missing_or_misread_caption_is_put_back():
    lines = [line("Har", 823, 955, 55)] + [l for l in sex_row(missing=("Hair",))]
    result, _ = extractor.extract(lines, SIZE)
    assert result["Hair"].value == "BLK" and result["Sex"].value == "F" and result["Race"].value == "A"


def test_other_layouts_are_not_touched():
    lines = [line("Hair", 100, 100, 80), line("BRN", 100, 140, 60)]   # not the CHP columns: normal rules only
    result, _ = extractor.extract(lines, SIZE)
    assert result["Hair"].value == "BRN" and result["Eyes"].value == ""


def test_race_letter_misread_as_digit_and_stray_mark():
    lines = sex_row()
    lines[-1] = line("8", 1508, 988, 30)
    assert extractor.extract(lines, SIZE)[0]["Race"].value == "B"
    lines[-1] = line("B、", 1508, 988, 40)
    assert extractor.extract(lines, SIZE)[0]["Race"].value == "B"


def test_date_and_weight_noise():
    assert norm.parse("DateOfViolation", "1.1/18/26")[0] == "111826"
    assert norm.parse("Weight", "160-")[0] == "160"


def box(gray, x, y, checked):
    gray[y - 8:y + 8, x - 9:x + 9] = 0                 # an 18 x 16 px box with a 4 px border
    if not checked:
        gray[y - 4:y + 4, x - 5:x + 5] = 255            # the empty inside


def commercial_page(y_checked, n_checked, shift=0):
    gray = np.full((3339, 2555), 255, dtype=np.uint8)
    top, left = 890, 1305
    box(gray, left + 32 + shift, top + 45, y_checked)
    box(gray, left + 91 + shift, top + 45, n_checked)
    lines = [line("Commercial", left, top, 140), line("Insurance", 1468, top + 2, 115)]
    return gray, lines


def test_commercial_rule():
    for y, n, expected in ((True, False, "Y"), (False, True, "N"), (True, True, "N"), (False, False, "N")):
        gray, lines = commercial_page(y, n)
        value, detail = checkbox.read_commercial(gray, lines)
        assert value == expected and detail, (y, n)
    value, _ = checkbox.read_commercial(*commercial_page(True, False, shift=4))   # a scan shifted a few pixels
    assert value == "Y"


def test_commercial_layout_not_found_is_blank():
    gray, _ = commercial_page(True, False)
    assert checkbox.read_commercial(gray, [line("Commercial Vehicle", 1624, 965, 240)]) == ("", {})


# ---- valid codes of the master list -------------------------------------------------------------------------------
import code_lists  # noqa: E402


def test_full_names_become_codes_and_unknown_values_are_blank():
    to = code_lists.to_code
    assert to("Hair", "Brown") == "BRO" and to("Eyes", "BROWN") == "BRO" and to("Color", "Green") == "GRN"
    assert to("BodyStyle", "4Door") == "4D" and to("BodyStyle", "4 Door Hatchback") == "4D"
    assert to("Hair", "BRN") == "BRO" and to("Eyes", "HZL") == "HAZ" and to("Color", "WHI") == "WHT"
    assert to("Hair", "WHI") == "WHI"                          # white hair is WHI in the Hair list
    assert to("Make", "TOYT") == "TOYOTA" and to("Make", "TOYOTA") == "TOYOTA"
    assert to("Model", "CAMRY") == "CAM"
    assert to("BodyStyle", "4T") == "" and to("Hair", "XYZ") == "" and to("Model", "ZZQQ") == "" and to("Model", "TACOMA") == "TAC"


def test_apply_changes_results_in_place():
    results = {"Hair": extractor.Result("BROWN"), "Color": extractor.Result("PURPLE?"), "Eyes": extractor.Result("")}
    changes = code_lists.apply(results)
    assert results["Hair"].value == "BRO" and results["Color"].value == "" and changes["Hair"] == ["BROWN", "BRO"]
    assert results["Color"].reason == "not_in_valid_code_list"
