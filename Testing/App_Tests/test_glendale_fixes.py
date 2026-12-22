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
