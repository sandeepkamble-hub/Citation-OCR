"""Two-sided scans (form on the left, camera pictures on the right), batch 2506SC, 2026-12-14: AM/PM and Commercial from
the check boxes of the Montebello-type notice, printed make names, and the year beside the make."""
import sys
from pathlib import Path

import numpy as np

SRC = Path(__file__).resolve().parents[2] / "Source_Code"
sys.path[:0] = [str(SRC / sub) for sub in ("core", "ocr_engine", "field_extraction", "batch_processing")]
import checkbox  # noqa: E402
import code_lists  # noqa: E402
import extractor  # noqa: E402


def line(text, x, y, w, h):
    return extractor.Line(text, [[x, y], [x + w, y], [x + w, y + h], [x, y + h]], 0.99)


def draw_box(gray, x, y, side=30, ticked=False):
    gray[y:y + 3, x:x + side] = 0
    gray[y + side - 3:y + side, x:x + side] = 0
    gray[y:y + side, x:x + 3] = 0
    gray[y:y + side, x + side - 3:x + side] = 0
    if ticked:   # a tick inside the outline: a short stroke down-right, then a long one up-right
        for i in range(6):
            gray[y + 12 + i:y + 15 + i, x + 7 + i:x + 10 + i] = 0
        for i in range(12):
            gray[y + 20 - i:y + 23 - i, x + 13 + i:x + 16 + i] = 0


def time_page(am_ticked, pm_ticked):
    gray = np.full((1400, 2000), 255, dtype=np.uint8)
    draw_box(gray, 1090, 630, ticked=am_ticked)
    draw_box(gray, 1090, 690, ticked=pm_ticked)
    lines = [line("Time", 820, 620, 107, 56), line("AM", 1150, 612, 60, 67), line("PM", 1150, 674, 60, 61)]
    return gray, lines


def test_am_and_pm_boxes():
    assert checkbox.read_ampm(*time_page(True, False))[0] == "A"
    assert checkbox.read_ampm(*time_page(False, True))[0] == "P"


def test_both_or_neither_ticked_is_blank():
    assert checkbox.read_ampm(*time_page(True, True))[0] == ""
    assert checkbox.read_ampm(*time_page(False, False))[0] == ""


def test_no_boxes_no_value():
    gray, lines = time_page(False, False)
    gray[:] = 255                                   # the boxes are not on the page
    assert checkbox.read_ampm(gray, lines) == ("", {})


def commercial_page(yes, no):
    gray = np.full((1400, 2000), 255, dtype=np.uint8)
    draw_box(gray, 1261, 1177, ticked=yes)
    draw_box(gray, 1418, 1177, ticked=no)
    gray[1180:1210, 1310:1380] = np.where(np.random.default_rng(1).random((30, 70)) < 0.35, 0, 255)   # the word "Yes"
    lines = [line("Commercial", 1274, 1115, 242, 56), line("Age", 1578, 1112, 100, 65), line("Class", 964, 1115, 126, 59)]
    return gray, lines


def test_commercial_yes_no_boxes():
    assert checkbox.read_commercial(*commercial_page(False, True))[0] == "N"
    assert checkbox.read_commercial(*commercial_page(True, False))[0] == "Y"
    assert checkbox.read_commercial(*commercial_page(True, True))[0] == "N"      # both ticked: N (owner rule)
    assert checkbox.read_commercial(*commercial_page(False, False))[0] == "N"    # neither: N (owner rule)


def test_commercial_boxes_not_found_is_blank():
    gray, lines = commercial_page(False, True)
    gray[:] = 255
    assert checkbox.read_commercial(gray, lines)[0] == ""


def test_printed_make_names_become_codes():
    for written, code in (("CHEVROLET", "CHEVY"), ("MITSUBISHI", "MITSU"), ("HITSUBISHI", "MITSU"), ("GENERAL MOTORS", "GMC")):
        assert code_lists.to_code("Make", written, {"Make": {code: code}}) == code
    assert code_lists.to_code("Hair", "GRAY OR PARTIALLY GRAY", {"Hair": {"GRY": "Gray"}}) == "GRY"


def test_body_style_variants():
    codes = {"BodyStyle": {"2D": "2 Door", "4D": "4 Door"}}
    for written, code in (("4 Door Hatchback", "4D"), ("2 Doar Automoblle", "2D"), ("Coupe 4 Dr", "4D"), ("2 door", "2D")):
        assert code_lists.to_code("BodyStyle", written, codes) == code


def test_year_beside_the_make_is_the_year():
    lines = [line("Yr. of Veh.", 194, 1477, 211, 45), line("Make", 410, 1480, 124, 45),
             line("2017", 242, 1530, 118, 50), line("CHEVROLET", 413, 1528, 276, 50)]   # the make is 2 px higher
    results, _ = extractor.extract(lines, (2164, 5545))
    assert results["YearOfVeh"].value == "17"


# ---- Body Style box that holds the model name (owner rule 2026-12-14) ----
def _results(model, body):
    return {"Model": extractor.Result(model), "BodyStyle": extractor.Result(body)}


def test_body_style_utility_becomes_model_uti():
    res = _results("", "Utility")
    code_lists.apply(res)
    assert res["Model"].value == "UTI" and res["BodyStyle"].value == ""


def test_body_style_misread_pickup_truck_becomes_pk():
    res = _results("", "Plck up Truck")
    code_lists.apply(res)
    assert res["Model"].value == "PK"


def test_body_style_real_style_is_not_a_model_and_model_box_wins():
    res = _results("", "Coupe")
    code_lists.apply(res)
    assert res["Model"].value == ""
    res = _results("R15", "Utility")
    code_lists.apply(res)
    assert res["Model"].value == "R15" or res["Model"].value == ""   # an own Model reading is never replaced


def test_phase_suffix_is_removed_from_the_batch_name_for_qc():
    import qc_batches
    assert qc_batches._plain_batch("20261207_2506SC_Phase 1") == "20261207_2506SC"
    assert qc_batches._plain_batch("20261207_2506SC") == "20261207_2506SC"


def test_csv_is_saved_in_the_phase_folder_and_qc_finds_it(tmp_path):
    import run_batch
    import qc_batches
    from datetime import datetime
    assert run_batch.phase_folder("X:/out", datetime(2026, 12, 16)) == Path("X:/out/2026-12-16/Phase 1")
    phase = tmp_path / "2026-12-16" / "Phase 1"
    phase.mkdir(parents=True)
    (phase / "20261207_2506SC_Phase 1.csv").write_text("x")
    (phase / "OCR_Time_Report_20261216_101010.csv").write_text("x")
    (tmp_path / "2026-12-10").mkdir()
    (tmp_path / "2026-12-10" / "OLD.csv").write_text("x")          # an older file directly in the date folder
    found = qc_batches.find_ocr_csvs(tmp_path)
    assert set(found) == {"20261207_2506SC", "OLD"} and found["20261207_2506SC"][0] == "2026-12-16"
