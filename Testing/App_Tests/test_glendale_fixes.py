"""Rules added 2026-12-22 after the 2720SC / 2721SC / E901SC discrepancy review. All values are made up."""
import sys
from pathlib import Path

SRC = Path(__file__).resolve().parents[2] / "Source_Code"
sys.path[:0] = [str(SRC / s) for s in ("core", "field_extraction")]
import extractor as ex  # noqa: E402
import normalization as norm  # noqa: E402


def line(text, x, y, w=0.08, h=0.012, page=(2500, 3300)):
    W, H = page
    l, r, t, b = (x - w / 2) * W, (x + w / 2) * W, (y - h / 2) * H, (y + h / 2) * H
    return ex.Line(text, [[l, t], [r, t], [r, b], [l, b]], 1.0)


def test_time_24_hour_is_kept_and_ampm_blank():
    assert norm.split_time("15:17") == ("1517", "", "", "")
    assert norm.split_time("2:30 PM")[:2] == ("0230", "P")


def test_race_words_become_letters():
    assert norm.race_ethnicity("Race", "White") == (("W", ""), "")
    assert norm.race_ethnicity("Race", "Hispanic")[0] == ("S", "")
    assert norm.race_ethnicity("Race", "lispani")[0] == ("S", "")
    assert norm.race_ethnicity("Race", "Asian")[0][0] == "A"
    assert norm.race_ethnicity("Race/Ethnicity", "HE")[0] == ("H", "E")


def test_class_two_characters():
    assert norm.parse("Class", "ID") == ("ID", "")
    assert norm.parse("Class", "CM1") == ("M1", "")
    assert norm.parse("Class", "C") == ("C", "")
    assert norm.parse("Class", "D Commercial") == ("D", "")


def test_chp_citation_with_two_digits_is_accepted():
    assert ex.citation_like("7ABC0DEF") == "7ABC0DEF"
    assert ex.citation_like("ABCDEF1") == ""


def test_licence_and_serial_numbers_are_not_citation_numbers():
    lines = [line("G123456", 0.52, 0.08), line("Driver's License Number (all states)", 0.39, 0.178, w=0.2),
             line("D7654321", 0.355, 0.191), line("31047", 0.52, 0.66), line("SERIAL NO.", 0.53, 0.675)]
    result, code = ex._citation(lines, (2500, 3300), ex.MIN_SCORE)
    assert result.value == "G123456" and code == "bottom_unavailable"
    only_serial = [l for l in lines if l.text in ("31047", "SERIAL NO.")]
    result, code = ex._citation(only_serial, (2500, 3300), ex.MIN_SCORE)
    assert result.value == ""


def test_licence_number_far_below_the_top_number_loses_even_without_its_caption():
    lines = [line("G123456", 0.52, 0.08), line("F654321", 0.355, 0.191)]
    result, _ = ex._citation(lines, (2500, 3300), ex.MIN_SCORE)
    assert result.value == "G123456"


def test_stray_mark_after_the_date_caption_is_not_the_date():
    lines = [line("Date of Violation (mm/dd/yy)1", 0.2, 0.18, w=0.2), line("12/02/26", 0.15, 0.2)]
    results, _ = ex.extract(lines, (2500, 3300))
    assert results["DateOfViolation"].value == "120226"


def test_caption_variants_cator_and_body_dot_style():
    assert any(k == "Color" for _, _, k, _ in ex.captions.find_captions("Cator"))
    assert any(k == "BodyStyle" for _, _, k, _ in ex.captions.find_captions("Body·Style"))


def test_misread_commercial_word_is_recognised():
    import checkbox
    assert checkbox._is_commercial("Comimércial") and checkbox._is_commercial("Commercial")
    assert not checkbox._is_commercial("Insurance")


def test_hair_and_make_spelling_variants():
    import code_lists
    assert code_lists.ALIASES["Hair"]["BAL"] == "BLD" and code_lists.ALIASES["Make"]["PTRB"] == "PETER"


def _results(model, body):
    return {"Model": ex.Result(model, "", [model] if model else []), "BodyStyle": ex.Result(body, "", [body] if body else []),
            "Make": ex.Result("", "", [])}


def test_body_style_is_the_model_only_when_the_model_box_is_empty(monkeypatch):
    import code_lists
    valid = {"Model": {"UTI": "UTILITY", "TUS": "TUCSON"}, "BodyStyle": {"4D": "4 DOOR"}, "Make": {}}
    # the Model box holds text that is not in the list: the Body Style "UT" must not become the Model
    results = _results("ZZQQ", "UT")
    monkeypatch.setattr(code_lists, "lists", lambda: valid)
    code_lists.apply(results)
    code_lists.cross_fill(results, valid)
    assert results["Model"].value == ""
    # the Model box is empty: the Body Style "UT" is the model UTI
    results = _results("", "UT")
    code_lists.apply(results)
    code_lists.cross_fill(results, valid)
    assert results["Model"].value == "UTI"


def test_model_number_without_letters_and_spelling_variants():
    import code_lists
    valid = {"Model": {"250": "2500 SERIES", "300": "3000 ME", "330": "330 SERIES", "450": "450", "550": "550",
                       "COA": "CAROLLA", "TUS": "TUSCAN", "WRG": "WRANGLER", "TAC": "TACOIMA"},
             "ModelNames": {"RAM 2500 VAN": "V25"}}
    for written, code in (("S450", "450"), ("330CI", "330"), ("C300", "300"), ("GX550", "550"), ("RAM 250", "250"),
                          ("COROLLA", "COA"), ("TUSCON", "TUS"), ("TUSCAN", "TUS"), ("WRANGLE", "WRG"), ("TACOIMA", "TAC")):
        assert code_lists.to_code("Model", written, valid) == code
    assert code_lists.to_code("Model", "S999", valid) == ""        # the number must be in the master
    assert code_lists.to_code("Model", "C32 AMG", valid) == ""     # letters on both sides: no rule


def test_model_with_trailing_one_is_the_number_without_it():
    import code_lists
    valid = {"Model": {"320": "320 SERIES", "530": "530", "528": "528", "430": "430", "535": "535", "999": "999"}, "ModelNames": {}}
    for written, code in (("3201", "320"), ("5301", "530"), ("5281", "528"), ("4301", "430"), ("5351", "535")):
        assert code_lists.to_code("Model", written, valid) == code
    assert code_lists.to_code("Model", "7771", valid) == ""   # 777 is not in the master


def _class_of(*texts):
    caption = line("Class", 0.5, 0.18, w=0.04)
    value = [line(t, 0.5, 0.2 + 0.015 * i, w=0.2) for i, t in enumerate(texts)]
    results, _ = ex.extract([caption] + value, (2500, 3300))
    return results["Class"].value


def test_non_commercial_class_stays_blank_and_another_code_is_kept():
    assert _class_of("C NON-COMMERCIAL") == ""
    assert _class_of("C") == "C"                                    # no "NON-COMMERCIAL" printed: the class letter is kept
    assert _class_of("C NON-COMMERCIAL &AMP ; M1 MOTORCYCLE") == "M1"
    assert _class_of("C NON-COMMERCIAL &AMP; M1 MOTORCYCLE") == "M1"
    assert _class_of("C NON-COMMERCIAL & M1 MOTORCYCLE") == "M1"
    assert _class_of("C NON-COMMERCIAL & M2") == "M2"


def test_class_letter_must_be_written_on_its_own():
    for text, value in (("C", "C"), ("A", "A"), ("D Commercial", "D"), ("|C", "C"), ("M1", "M1"), ("CM1", "M1"), ("ID", "ID")):
        assert norm.parse("Class", text)[0] == value
    for text in ("Age", "State", "CA", "CCA", "CX", "PA", "ON", "Dominguez", "COMMERCIAL"):
        assert norm.parse("Class", text)[0] == ""


# ---- Phase 3 rules added 2026-12-23 (made-up values only)
def test_phase3_time_letter_for_digit_and_lost_digit():
    import phase3
    assert phase3.parse_time("AT0B:30 PM") == "0830"
    assert phase3.parse_time("AT B:00") == "0800"
    assert phase3.parse_time("08:0AM") == "0800"
    assert phase3.parse_time("9:45") == "0945"


def test_phase3_location_splitting():
    import phase3
    street, stype, cross, ctype = phase3.split_location("E 6TH ST / MATEO ST")
    assert (street, stype, cross, ctype) == ("E 6TH", "ST", "MATEO", "ST")
    assert phase3.split_location("AVENUÉ 20 / MAIN ST")[0].startswith("AVENUE")


def test_phase3_city_caption_tolerates_a_letter():
    import phase3
    assert phase3.CITY_CAPTION.search("City/County af Occurrence")


def test_phase3_officer_compound_surname_is_kept():
    import phase3_lists
    # a compound surname ("QUILLZORBIN") must not be cut down to a shorter listed name ("ZORBIN") (batch 2720SC, 2026-12-23)
    valid = {"officers": [("ZORBIN", "000111"), ("BRANNIC", "000222")]}
    monkey = phase3_lists._officer_index
    try:
        phase3_lists._officer_index = lambda v: (None, {"ZORBIN": ["000111"], "BRANNIC": ["000222"]})
        assert phase3_lists.correct_officer("QUILLZORBIN", "000111", valid)[0] == "QUILLZORBIN"
        assert phase3_lists.correct_officer("MCBRANNIC", "000222", valid)[0] == "MCBRANNIC"
    finally:
        phase3_lists._officer_index = monkey


def _page_with_detail_boxes(ticked):
    import numpy as np
    import cv2
    import extractor
    gray = np.full((300, 700), 255, np.uint8)
    lines = []
    for i, name in enumerate(("TE", "CI", "PT")):
        x = 100 + i * 150
        cv2.rectangle(gray, (x, 100), (x + 24, 124), 0, 2)
        if name == ticked:
            cv2.line(gray, (x + 3, 103), (x + 21, 121), 0, 3)
            cv2.line(gray, (x + 21, 103), (x + 3, 121), 0, 3)
        left, top = x + 32, 97
        lines.append(extractor.Line(name, [[left, top], [left + 30, top], [left + 30, top + 30], [left, top + 30]], 0.99))
    return gray, lines


def test_phase3_details_boxes():
    import phase3_boxes
    for ticked in ("TE", "CI", "PT", None):
        gray, lines = _page_with_detail_boxes(ticked)
        assert phase3_boxes.read_details(gray, lines) == (ticked or "")
    assert phase3_boxes.read_details(gray, lines[:1]) == ""   # one label alone is not the Details block


def test_phase3_division_code():
    import phase3_lists
    valid = {"divisions": {"HOLLYWOOD": "06", "HWD": "06", "77TH": "12", "WEST LOS ANGELES": "08", "WLA": "08"}}
    assert phase3_lists.division_code("Hollywood", valid) == "06"
    assert phase3_lists.division_code("WLA", valid) == "08"
    assert phase3_lists.division_code("77th", valid) == "12"
    assert phase3_lists.division_code("06", valid) == "06"
    assert phase3_lists.division_code("ZZQQXX", valid) == ""
    assert phase3_lists.division_code("", valid) == ""


# ---- Phase 3 batch 2720SC fixes (2026-12-23), made-up streets
def test_phase3_decimal_miles_and_dividers():
    import phase3
    sp = phase3.split_location
    assert sp("NORTH 170 0.25 MILES SOUTH OF MAIN WAY")[0] == "NORTH 170 02"
    assert sp("EAST US-101 WEST OF AAA ST TO E/O KANAN RD")[2:] == ("KANAN", "RD")
    assert sp("EAST DE SOTO 200 FEET EAST OF RINALDI O/C")[2] == "RINALDI O/C"
    assert sp("East US-101 WO HAYVEN")[2] == "HAYVEN"
    assert sp("South I-405 NO BURBANK")[2] == "BURBANK"
    assert sp("South SR-170 SB JSO SHERMAN WAY")[2:] == ("SHERMAN", "WAY") or sp("South SR-170 SB JSO SHERMAN WAY")[2] == "SHERMAN WAY"
    assert sp("SOUTH I-405 AT INTERSECTION OF BURBANK BLVD")[2:] == ("BURBANK", "BL")
    assert sp("WEST BURBANK I-405")[:1] + sp("WEST BURBANK I-405")[2:3] == ("WEST BURBANK", "I 405")
    assert sp("SOUTH I-405")[2] == ""
    assert sp("EAST US-101 WEST OF CHESEBRO DRV")[2:] == ("CHESEBRO", "DR")
    assert sp("EAST US-101 WEST OF WOODMAN AVE OFF")[2:] == ("WOODMAN", "AV")
    assert sp("SOUTH US-101 S/B NORTH OF TOPANGA CYN BVD")[2:] == ("TOPANGA CYN", "BL")


def test_phase3_time_lone_zero_hour_is_eight():
    import phase3
    assert phase3.parse_time("AT0:00 PM") == "0800"
    assert phase3.parse_time("AT_0:30") == "0830"
    assert phase3.parse_time("12:05 PM") == "1205"


def test_phase3_glued_officer_names():
    import phase3
    assert phase3.officer_last_name("PeterZorbin") == "ZORBIN"
    assert phase3.officer_last_name("PeterAZorbin") == "ZORBIN"
    assert phase3.officer_last_name("Anna McBrannic") == "MCBRANNIC"
    assert phase3.officer_last_name("Quill-Zorbin") == "QUILLZORBIN"
