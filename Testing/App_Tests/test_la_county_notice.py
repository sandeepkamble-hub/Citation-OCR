"""Rules added 2026-12-18 for the Los Angeles County notice (owner decisions)."""
import sys
from pathlib import Path

sys.path[:0] = [str(Path(__file__).resolve().parents[2] / "Source_Code" / d) for d in ("core", "field_extraction")]
import code_lists  # noqa: E402
import extractor  # noqa: E402
import normalization as norm  # noqa: E402


def test_sex_word_and_joined_hair():
    assert norm.parse("Sex", "FEMALEBROWN") == ("F", "")
    assert norm.parse("Sex", "MALE") == ("M", "")
    assert norm.parse("Sex", "X")[0] == ""
    assert norm.parse("Hair", "FEMALEBROWN")[0] == "BROWN"


def test_class_non_commercial_is_blank():
    for text in ("C NON COM", "C NON-COMMERCIAL", "|C NON-COMMERCIAL", "C NON C"):
        assert norm.parse("Class", text)[0] == ""
    assert norm.parse("Class", "A")[0] == "A"


def test_time_and_height_with_full_stop():
    assert norm.split_time("10.57")[0] == "1057"
    assert norm.parse("Height", "5.08")[0] == "508"


def test_body_style_code_that_is_a_model():
    valid = {"Model": {"UTI": "Utility", "PK": "Pickup"}, "BodyStyle": {"4D": "4 Door"}, "ModelNames": {}}
    assert code_lists.model_from_body_style("UT", valid) == "UTI"
    assert code_lists.model_from_body_style("PK", valid) == "PK"
    assert code_lists.model_from_body_style("SV", valid) == ""


def test_citation_number_at_end_of_title_line():
    box = lambda x0, x1, y: [[x0, y], [x1, y], [x1, y + 50], [x0, y + 50]]
    lines = [extractor.Line("NOTICE TO APPEAR Automated Traffic Enforcement 100000BA", box(166, 1869, 558)),
             extractor.Line("TR-115", box(1898, 2045, 4023))]
    result, _ = extractor._citation(lines, (2082, 5566), 0.5)
    assert result.value == "100000BA"


def test_zip_code_under_the_number_and_form_number():
    box = lambda x0, x1, y: [[x0, y], [x1, y], [x1, y + 50], [x0, y + 50]]
    lines = [extractor.Line("MA100001", box(1751, 2000, 430)), extractor.Line("90022", box(1700, 1850, 1060)),
             extractor.Line("TR-115", box(1917, 2100, 3880))]
    result, code = extractor._citation(lines, (2162, 5550), 0.5)
    assert result.value == "MA100001"
    only_form = [extractor.Line("TR-115", box(1917, 2100, 3880))]
    assert extractor._citation(only_form, (2162, 5550), 0.5)[0].value == ""


def test_body_style_van_is_vn_and_codes():
    valid = {"Model": {"UTI": "Utility", "PK": "Pickup", "VN": "Van", "VAN": "Van x"}, "BodyStyle": {"4D": "4 Door"},
             "ModelNames": {"VAN": "VN"}}
    assert code_lists.model_from_body_style("Van", valid) == "VN"
    assert code_lists.model_from_body_style("PK", valid) == "PK"


def test_make_hair_variants():
    valid = {"Make": {"FREIGHT": "FREIGHTLINER", "BMW": "BMW"}, "Hair": {"BRO": "BROWN", "BLN": "BLOND"}}
    assert code_lists.to_code("Make", "FREIGHTUNER", valid) == "FREIGHT"
    assert code_lists.to_code("Make", "8MW", valid) == "BMW"
    assert code_lists.to_code("Hair", "BROWI", valid) == "BRO"
    assert norm.parse("BodyStyle", "4 door Automob!te") == ("4D", "")


def test_class_blank_when_state_ca_sits_left_of_non_commercial():
    box = lambda x0, x1, y: [[x0, y], [x1, y], [x1, y + 56], [x0, y + 56]]
    lines = [extractor.Line("Class", box(741, 874, 1220)), extractor.Line("CA", box(700, 760, 1280)),
             extractor.Line("C NON-COMMERCIAL", box(765, 1250, 1280))]
    assert extractor.extract(lines, (2124, 5575))[0]["Class"].value == ""
    lines[2] = extractor.Line("A COMMERCIAL", box(765, 1100, 1280))
    assert extractor.extract(lines, (2124, 5575))[0]["Class"].value == "A"


BOX = lambda x0, x1, y: [[x0, y], [x1, y], [x1, y + 56], [x0, y + 56]]


def test_class_m1_printed_beside_non_commercial():
    lines = [extractor.Line("Class", BOX(741, 874, 1220)), extractor.Line("C NON-COMMERCIAL", BOX(700, 1250, 1270)),
             extractor.Line("&AMP; M1", BOX(703, 900, 1330))]
    assert extractor.extract(lines, (2093, 5505))[0]["Class"].value == "M1"


def test_camera_picture_time_stamp_is_ignored():
    lines = [extractor.Line("Time", BOX(605, 700, 610)), extractor.Line("04:36", BOX(602, 700, 668)),
             extractor.Line("Date: Thursday 03 December 2026 Time: 04:36:40", BOX(2237, 3600, 599))]
    assert extractor.extract(lines, (4248, 5507))[0]["Time"].value == "0436"


def test_values_move_to_the_list_that_holds_them():
    valid = {"Make": {"MERCU": "Mercury", "NISSA": "Nissan"}, "Model": {"RAM": "Rambler", "UTI": "Utility Truck"},
             "BodyStyle": {"4D": "4 Door"}, "ModelNames": {"RAMBLER": "RAM"}}
    result = lambda value="", raw=(): extractor.Result(value, "", list(raw), True, [])
    results = {"Make": result(raw=["RAM"]), "Model": result(), "BodyStyle": result(raw=["VA"])}
    code_lists.cross_fill(results, valid)
    assert (results["Model"].value, results["Make"].value, results["BodyStyle"].value) == ("RAM", "", "")
    results = {"Make": result(raw=["NISS"]), "Model": result(), "BodyStyle": result(raw=["LIGHT", "UT"])}
    code_lists.cross_fill(results, valid)
    assert results["Model"].value == "UTI"
    results = {"Make": result(), "Model": result(raw=["MERC"]), "BodyStyle": result(raw=["4 DOOR"])}
    code_lists.cross_fill(results, valid)
    assert results["Make"].value == "MERCU"


def test_new_make_spellings():
    valid = {"Make": {"MERCU": "Mercury", "GMC": "GMC"}}
    assert code_lists.to_code("Make", "MERC", valid) == "MERCU"
    assert code_lists.to_code("Make", "GVC", valid) == "GMC"


def test_date_of_violation_year_is_never_in_the_future():
    import datetime
    today = datetime.date(2026, 12, 21)
    assert norm.not_future_year("071328", today) == "071326"
    assert norm.not_future_year("071326", today) == "071326"
    assert norm.not_future_year("071325", today) == "071325"
    assert norm.not_future_year("999999", today) == "999999"
    assert norm.not_future_year("022928", today) == ""   # 29 February does not exist in 2026
