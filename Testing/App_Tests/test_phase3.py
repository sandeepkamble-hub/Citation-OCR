"""Phase 3 OCR (owner's sheet "Phase 3 field-MUMBAI", 2026-12-16): parsers, location split, officer, check boxes, rows."""
import csv
import sys
from pathlib import Path

import numpy as np

SRC = Path(__file__).resolve().parents[2] / "Source_Code"
sys.path[:0] = [str(SRC / sub) for sub in ("core", "ocr_engine", "field_extraction", "batch_processing", "validation")]
import extractor  # noqa: E402
import phase3  # noqa: E402
import phase3_boxes  # noqa: E402
import phase3_step  # noqa: E402
import phases  # noqa: E402
import run_batch  # noqa: E402


def line(text, x, y, w=300, h=30):
    return extractor.Line(text, [[x, y], [x + w, y], [x + w, y + h], [x, y + h]], 0.99)


def test_twenty_fields_in_the_owners_order():
    assert phases.PHASE3_FIELDS[0] == "ViolationCity" and phases.PHASE3_FIELDS[-1] == "AddressOfTheCourt"
    assert len(phases.PHASE3_FIELDS) == 20
    assert phases.PHASE3_COLUMNS[:2] == ("BatchNumber", "ImageNumber") and len(phases.PHASE3_COLUMNS) == 22


def test_dates_are_mmddyy():
    assert phase3.parse_date("DATE: 10/26/2026") == "102626"
    assert phase3.parse_date("11 / 18 / 26") == "111826"
    assert phase3.parse_date("02/30/2026") == ""           # not a real date
    assert phase3.parse_date("nothing") == ""


def test_time_is_12_hour_four_digits():
    assert phase3.parse_time("AT_08:30") == "0830"
    assert phase3.parse_time("DATE: 10/26/2026 08:30AM".split("2026")[1]) == "0830"
    assert phase3.parse_time("13:05") == "0105"
    assert phase3.parse_time("") == ""


def test_location_is_split_at_the_dividers():
    assert phase3.split_location("E 6TH ST / MATEO ST") == ("E 6TH", "ST", "MATEO", "ST")
    assert phase3.split_location("N.SANTA MONICA BLVD AT ALPINE DR") == ("N SANTA MONI", "BL", "ALPINE", "DR")
    assert phase3.split_location("SOUTH SR2 NORTH OF SAN FERNANDO")[:1] == ("SOUTH SR 2",)
    assert phase3.split_location("WEST 120TH ST WILMINGTON AVE") == ("WEST 120TH", "ST", "WILMINGTON", "AV")
    assert phase3.split_location("4500 E CARSON ST") == ("4500", "", "E CARSON", "ST")


def test_street_type_words_and_the_twelve_character_limit():
    street, kind = phase3.street_and_type("WEST VICTORYBOULEVARD")
    assert (street, kind) == ("WEST VICTORY", "BL")
    assert len(phase3.street_and_type("A VERY LONG STREET NAME INDEED")[0]) <= 12
    assert phase3.street_and_type("SANTA FE FREEWAY")[1] == ""       # only AV BLDG BL DR PL RD ST are street types


def test_officer_last_name_and_badge():
    assert phase3.officer_last_name("32961 - LOCKHART. ROBERT") == "LOCKHART"
    assert phase3.officer_last_name("Jeannette St Onge") == "STONGE"
    assert phase3.officer_last_name("Officer Joel Givens") == "GIVENS"
    assert phase3.officer_last_name("M.A PERLA") == "PERLA"
    assert phase3.officer_last_name("") == ""
    assert phase3.officer_badge("023673") == "023673"


def test_extract_reads_date_time_location_and_defaults():
    lines = [line("APPEAR IN COURT AT_08:30", 100, 100, 400), line("DATE: 10/26/2026", 100, 160, 300),
             line("Date of Violation", 100, 400, 250), line("Location of Violation", 100, 800, 300),
             line("E 6TH ST / MATEO ST", 100, 850, 400), line("City/County of Occurrence", 100, 950, 400)]
    result = phase3.extract(lines, (2500, 3300))
    assert result["AppearDate"].value == "102626" and result["AppearInCourtAt"].value == "0830"
    assert (result["ViolationSt"].value, result["StreetType"].value) == ("E 6TH", "ST")
    assert (result["ViolationCrossSt"].value, result["CrossStreetType"].value) == ("MATEO", "ST")
    assert result["ViolationCity"].value == "CTY"            # no master list yet: never blank
    assert result["CourtLocation"].value == "Y" and result["NightCourt"].value == "N"


def test_appear_date_from_the_when_line_at_the_bottom():
    assert phase3.parse_long_date("WHEN: Tuesday, March 30, 2027") == "033027"
    assert phase3.parse_long_date("Sept. 5th 2026") == "090526" and phase3.parse_long_date("Feb 30, 2026") == ""
    page = (2500, 3300)
    same_line = [line("WHEN: Tuesday, March 30, 2027", 100, 2900, 700), line("Location of Violation", 100, 2800, 300)]
    assert phase3.extract(same_line, page)["AppearDate"].value == "033027"
    split = [line("WHEN:", 100, 2900, 120), line("Tuesday, March 30,2027", 260, 2905, 600)]       # caption and date apart
    assert phase3.extract(split, page)["AppearDate"].value == "033027"
    under = [line("WHEN:", 100, 2900, 120), line("Tuesday, March 30, 2027", 100, 2950, 600)]       # date on the next line
    assert phase3.extract(under, page)["AppearDate"].value == "033027"
    top_wins = [line("DATE: 10/26/2026", 100, 160, 300), line("WHEN: Tuesday, March 30, 2027", 100, 2900, 700)]
    assert phase3.extract(top_wins, page)["AppearDate"].value == "102626"      # the top date is used when it is there


def test_appear_date_under_respond_to_citation_before_in_the_top_box():
    page = (2500, 3300)
    same = [line("RESPOND TO CITATION BEFORE: DATE 03/30/2027", 100, 120, 800), line("Date of Violation", 100, 400, 250)]
    assert phase3.extract(same, page)["AppearDate"].value == "033027"
    split = [line("RESPOND TO CITATION BEFORE:", 100, 120, 600), line("DATE", 720, 122, 100), line("03/30/2027", 840, 120, 250)]
    assert phase3.extract(split, page)["AppearDate"].value == "033027"
    under = [line("RESPOND TO CITATION BEFORE", 100, 120, 600), line("03/30/2027", 110, 170, 250)]
    assert phase3.extract(under, page)["AppearDate"].value == "033027"
    words = [line("APPEAR DATE", 100, 120, 300), line("March 30, 2027", 100, 170, 300)]
    assert phase3.extract(words, page)["AppearDate"].value == "033027"
    assert phase3.extract([line("DOB 01/02/1990", 100, 120, 300)], page)["AppearDate"].value == "999999"     # a birth date is not it


def test_badge_keeps_a_trailing_letter():                          # batch 2628SC: the badge is printed 001P
    assert phase3.officer_badge("001P") == "001P" and phase3.officer_badge("002P") == "002P"
    assert phase3.officer_badge("J1234") == "J1234" and phase3.officer_badge("000 123") == "000123"
    assert phase3.officer_badge("32961 - LOCKHART, ROBERT") == "32961" and phase3.officer_badge("") == ""


def test_street_type_read_as_bivd_is_a_boulevard():                # small L read as capital I
    assert phase3.street_and_type("N MONTEBELLO BIVD") == ("N MONTEBELLO", "BL")
    assert phase3.split_location("N. Montebello BIvd & Paramount BIvd (WB)") == ("N MONTEBELLO", "BL", "PARAMOUNT", "BL")
    assert phase3.split_location("Garfield Ave and Beverly BIvd (EB)") == ("GARFIELD", "AV", "BEVERLY", "BL")


def test_month_misread_by_a_letter_is_still_a_date():
    for text in ("WHEN: Date: Friday, Aoril 2, 2027", "WHEN: Date: Friday, Apri! 2, 2027", "WHEN: Date: Friday, Apri) 2, 2027"):
        assert phase3.parse_long_date(text) == "040227"
    assert phase3.parse_long_date("Mailing 13 2026") == ""             # not a month


def test_captions_misread_by_a_letter_and_the_officer_row_without_its_caption():
    page = (2150, 5550)
    for caption in ("Localion of violation at", "_ocation of violation at"):      # batch 2628SC images 2, 33 and 18, 49
        lines = [line(caption, 250, 2150, 900), line("N. Garfield and Via Campo (EB)", 250, 2198, 800),
                 line("City/Counly of Occurrence", 1190, 2150, 800), line("Montebello/Los Angeles", 1190, 2198, 700)]
        got = phase3.extract(lines, page)
        assert (got["ViolationSt"].value, got["ViolationCrossSt"].value) == ("N GARFIELD", "VIA CAMPO")
        assert got["ViolationCity"].value != "" and got["ViolationCity"].reason in ("", "city_not_found")
    caption_missing = [line("Sam TESTER", 600, 2640, 400), line("001P", 1758, 2646, 120), line("ID NO.", 1750, 2724, 150),
                       line("12/03/2026", 255, 2640, 300)]                      # no DECLARANT line: name is on the badge's row
    got = phase3.extract(caption_missing, page)
    assert got["OfficerLastName"].value == "TESTER" and got["OfficerBadge"].value == "001P"


def test_missing_date_is_999999():
    assert phase3.extract([line("Location of Violation", 100, 800)], (2500, 3300))["AppearDate"].value == "999999"


def draw_box(gray, x, y, side=30, ticked=False):
    gray[y:y + 3, x:x + side] = 0
    gray[y + side - 3:y + side, x:x + side] = 0
    gray[y:y + side, x:x + 3] = 0
    gray[y:y + side, x + side - 3:x + side] = 0
    if ticked:
        for i in range(side - 12):
            gray[y + 6 + i:y + 9 + i, x + 6 + i:x + 9 + i] = 0
            gray[y + side - 9 - i:y + side - 6 - i, x + 6 + i:x + 9 + i] = 0


def test_check_boxes_ticked_and_empty():
    gray = np.full((600, 900), 255, dtype=np.uint8)
    draw_box(gray, 60, 100, 30, ticked=False)       # appear box
    draw_box(gray, 60, 200, 30, ticked=True)        # respond box
    lines = [line("APPEAR IN COURT AT", 100, 100, 300, 30), line("RESPOND TO CITATION BEFORE:", 100, 200, 350, 30)]
    results = {n: extractor.Result() for n in phases.PHASE3_FIELDS}
    results["AppearInCourt"].value = results["RespondToCitationBefore"].value = "0"
    phase3_boxes.fill(results, lines, gray, (900, 600))
    assert results["AppearInCourt"].value == "0" and results["RespondToCitationBefore"].value == "1"
    assert results["NameOfTheCourt"].value == "" and results["AddressOfTheCourt"].value == ""   # no court block on the page


def test_header_row_is_blank_except_batch_and_image(tmp_path):
    row, record = phase3_step.process_image(lambda *a, **k: None, tmp_path / "00000000.TIF", "B1")
    assert row["BatchNumber"] == "B1" and row["ImageNumber"] == "00000000"
    assert not any(row[name] for name in phases.PHASE3_FIELDS)       # no CTY, 999999 or 0 on the header image
    assert record["document_type"] == "batch_header"


def test_a_phase3_row_has_exactly_the_phase3_columns_and_is_upper_case(tmp_path):
    def reader(path, only_needed=True):
        assert only_needed == "phase3"                     # the top strip and the bottom block, not only the Phase 1 lines
        cands = [{"text": "Location of Violation", "box": [[100, 800], [400, 800], [400, 830], [100, 830]],
                  "recognition_score": 0.99},
                 {"text": "e 6th st / mateo st", "box": [[100, 850], [500, 850], [500, 880], [100, 880]],
                  "recognition_score": 0.99}]
        return cands, (2500, 3300)

    row, record = run_batch.process_image(reader, tmp_path / "SAMPLE_1_1.TIF", "B1", phase="Phase 3")
    assert list(row) == list(phases.PHASE3_COLUMNS)
    assert row["ViolationSt"] == "E 6TH" and row["ViolationCrossSt"] == "MATEO"
    assert record["phase"] == "Phase 3"


def test_phase3_csv_is_saved_in_its_own_folder_and_name(tmp_path):
    folder = run_batch.phase_folder(tmp_path, phase="Phase 3")
    assert folder.name == "Phase 3" and folder.parent.parent == tmp_path
    assert run_batch.csv_file_name("2516SC", "Phase 3") == "2516SC_Phase 3.csv"
    blank = run_batch.blank_row("2516SC", "00000001", "Phase 3")
    assert list(blank) == list(phases.PHASE3_COLUMNS)


# ---------------------------------------------------------------- master lists (owner's valid code list, 2026-12-17)
import phase3_lists  # noqa: E402

VALID = {"cities": {"Los Angeles": "LA", "Long Beach": "LB", "Torrance": "TOR", "Culver City": "CC",
                    "Beverly Hills": "BH", "Compton": "COM"},
         "spellings": {"LA CO": "LA"}, "areas": {"CENTRAL": "01", "HOLLENBECK": "04"},
         "officers": [["JIMENEZ", "21122"], ["GRIGORIAN", "1234"]]}


def test_city_code_from_the_printed_city():
    code = lambda text, **kw: phase3_lists.city_code(text, VALID, **kw)  # noqa: E731
    assert code("Compton") == "COM" and code("COMPTON") == "COM"
    assert code("Torrance/Los Angeles") == "TOR" and code("CULVER CITY/LOS ANGELES") == "CC"
    assert code("LüNG BEüCH / LOS ANGELES") == "LB"      # first name two letters off still wins over the county
    assert code("LOS ANGELES") == "LA" and code("Unknown Place/Los Angeles") == "LA"
    assert code("Nowhere") == "" and code("") == ""
    assert code("LONG BEQCH", strict=True) == ""                   # strict = no misread letters allowed


def test_city_at_the_end_of_a_line_or_after_city_of():
    assert phase3_lists.city_in_text("EAST I-10 WEST OF ALAMEDA LOS AngeleS", VALID) == "LA"
    assert phase3_lists.city_in_text("City of Beverly Hills", VALID) == "BH"
    assert phase3_lists.city_in_text("EAST I-10 WEST OF ALAMEDA", VALID) == ""


def test_area_code_and_officer_correction():
    assert phase3_lists.area_code("CENTRAL", VALID) == "01" and phase3_lists.area_code("01", VALID) == "01"
    assert phase3_lists.area_code("530", VALID) == ""                # a CHP beat number is not an area name
    assert phase3_lists.correct_officer("GRJIMENEZ", "21122", VALID) == ("JIMENEZ", "21122")
    assert phase3_lists.correct_officer("GRIGORYAN", "1234", VALID) == ("GRIGORYAN", "1234")   # a printed spelling is never replaced
    assert phase3_lists.correct_officer("PERLA", "023673", VALID) == ("PERLA", "023673")
    assert phase3_lists.correct_officer("", "21122", VALID) == ("", "21122")


def test_extract_uses_the_city_list_and_keeps_cty_without_one():
    lines = [line("Location of Violation", 50, 100), line("MAIN ST", 50, 140),
             line("City/County of Occurrence", 800, 100, 400), line("Compton", 800, 140)]
    phase3_lists._cache["lists"] = VALID
    try:
        assert phase3.extract(lines, (1300, 900))["ViolationCity"].value == "COM"
        assert phase3.extract(lines, (1300, 900), master_city=None)["ViolationCity"].value == "CTY"
    finally:
        phase3_lists._cache.clear()


# ---------------------------------------------------------------- phase-wise QC and accuracy (owner, 2026-12-17)
def _phase3_csv(path, batch, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", newline="", encoding="utf-8-sig") as handle:
        writer = csv.DictWriter(handle, fieldnames=phases.PHASE3_COLUMNS)
        writer.writeheader()
        for n, extra in enumerate(rows, 1):
            row = {c: "" for c in phases.PHASE3_COLUMNS}
            row.update(BatchNumber=batch, ImageNumber=f"S_{n}", ViolationCity="CTY", AppearDate="999999", **extra)
            writer.writerow(row)


def test_qc_and_accuracy_work_phase_wise(tmp_path):
    sys.path.insert(0, str(SRC / "accuracy_analysis"))
    sys.path.insert(0, str(SRC / "review_application"))
    import accuracy_core as ac
    import qc_batches as qb
    import qc_core as qc
    ocr, qcroot = tmp_path / "ocr", tmp_path / "qc"
    # Phase 3 CSV in <date>\Phase 3; a Phase 1 CSV of the same batch in <date>\Phase 1
    _phase3_csv(ocr / "2026-12-17" / "Phase 3" / "B1_Phase 3.csv", "B1", [{"ViolationSt": "MAIN"}, {"ViolationSt": "ELM"}])
    (ocr / "2026-12-17" / "Phase 1").mkdir(parents=True)
    import shutil
    shutil.copy(ocr / "2026-12-17" / "Phase 3" / "B1_Phase 3.csv", ocr / "2026-12-17" / "Phase 1" / "B1_Phase 1.csv")
    assert set(qb.find_ocr_csvs(ocr, "Phase 3")) == {"B1"}
    assert qb.find_ocr_csvs(ocr, "Phase 3")["B1"][1].parent.name == "Phase 3"
    assert qb.find_ocr_csvs(ocr)["B1"][1].parent.name == "Phase 1"          # Phase 1 is still the default
    assert qb.qc_dir_for(qcroot, "B1", today=__import__("datetime").datetime(2026, 12, 17), phase="Phase 3") == \
        qcroot / "2026-12-17" / "Phase 3"
    assert qb.qc_dir_for(qcroot, "B1", today=__import__("datetime").datetime(2026, 12, 17)) == qcroot / "2026-12-17"
    # the Phase 3 file is read with its own 20 fields, and saved back with 22 columns
    rows = qc.load_ocr_csv(ocr / "2026-12-17" / "Phase 3" / "B1_Phase 3.csv")
    assert tuple(rows[0]) == phases.PHASE3_COLUMNS and qc.fields_of("Phase 3") == phases.PHASE3_FIELDS
    corrected = [dict(r) for r in rows]
    corrected[1]["ViolationSt"], corrected[0]["Area"] = "ELM", "01"
    folder = qb.qc_dir_for(qcroot, "B1", phase="Phase 3")
    qc_csv, changes_csv, _ = qc.qc_paths(folder, "B1")
    assert qc.save_qc(qc_csv, changes_csv, rows, corrected) == 1                 # only Area changed
    assert tuple(qc.load_ocr_csv(qc_csv)[0]) == phases.PHASE3_COLUMNS
    # accuracy: found only in the Phase 3 folders, compared on the 20 fields
    pairs = {e["batch"]: e for e in ac.available_pairs(ocr, qcroot, tmp_path, final_root=tmp_path, phase="Phase 3")}
    assert pairs["B1"]["ready"] and not pairs["B1"]["ready_final"]              # no Final output file for B1 in this folder
    assert not any(e["ready"] for e in ac.available_pairs(ocr, qcroot, tmp_path, final_root=tmp_path))   # Phase 1: no QC file yet
    result = ac.load_pair(pairs["B1"])
    stats = {s["field"]: s for s in ac.field_stats(result["pairs"])}
    assert len(stats) == 20 and stats["Area"]["changed"] == 1 and stats["ViolationSt"]["changed"] == 0


def test_via_misread_as_vla():
    assert phase3.street_and_type("VLA CAMPO")[0] == "VIA CAMPO"
    assert phase3.street_and_type("VLADIMIR ST")[0] == "VLADIMIR"
