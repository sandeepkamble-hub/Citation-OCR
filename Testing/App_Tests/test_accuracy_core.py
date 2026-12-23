"""Accuracy Analysis: field level and character level accuracy, changed-image filter, finding the two CSVs."""
import csv
import sys
from pathlib import Path

SRC = Path(__file__).resolve().parents[2] / "Source_Code"
sys.path[:0] = [str(SRC / "core"), str(SRC / "review_application"), str(SRC / "accuracy_analysis")]
import accuracy_core as ac  # noqa: E402
import app_config as cfg  # noqa: E402
import qc_core as qc  # noqa: E402


def row(batch, image, **values):
    r = {c: "" for c in cfg.COLUMNS}
    r.update(BatchNumber=batch, ImageNumber=image, **values)
    return r


def write(path, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", newline="", encoding="utf-8-sig") as h:
        w = csv.DictWriter(h, fieldnames=cfg.COLUMNS)
        w.writeheader()
        w.writerows(rows)


def test_edit_distance():
    assert ac.edit_distance("", "") == 0 and ac.edit_distance("ABC", "ABC") == 0
    assert ac.edit_distance("", "ABC") == 3 and ac.edit_distance("ABC", "") == 3
    assert ac.edit_distance("KITTEN", "SITTING") == 3 and ac.edit_distance("216", "218") == 1


def sample_pairs():
    ocr = [row("B", "00000000"), row("B", "A_1", Weight="216", Sex="M", Make="TOYOTA"),
           row("B", "A_2", Weight="180", Sex="F", Make="FORD"), row("B", "A_3", Weight="150", Sex="M")]
    good = [row("B", "00000000"), row("B", "A_1", Weight="216", Sex="M", Make="TOYOTA"),
            row("B", "A_2", Weight="160", Sex="F", Make="FORD"), row("B", "A_3", Weight="150", Sex="M", Make="HONDA")]
    return ac.compare_batch("B", ocr, good)


def test_header_image_is_not_compared_and_changes_are_found():
    result = sample_pairs()
    assert result["skipped"]["header"] == 1 and len(result["pairs"]) == 3
    changed = {p["image"]: p["changed"] for p in result["pairs"]}
    assert changed == {"A_1": [], "A_2": ["Weight"], "A_3": ["Make"]}
    assert [p["image"] for p in ac.select_pairs(result["pairs"], True)] == ["A_2", "A_3"]
    assert len(ac.select_pairs(result["pairs"], False)) == 3


def test_field_and_character_accuracy():
    pairs = sample_pairs()["pairs"]
    stats = {s["field"]: s for s in ac.field_stats(pairs)}
    assert len(stats) == 21
    weight = stats["Weight"]                                   # 216/216, 180/160, 150/150
    assert (weight["compared"], weight["correct"], weight["changed"]) == (3, 2, 1)
    assert weight["field_accuracy"] == 66.67
    assert weight["char_accuracy"] == round(100 * (9 - 1) / 9, 2)    # one character wrong out of 9
    make = stats["Make"]                                       # TOYOTA, FORD ok; "" vs HONDA wrong
    assert make["field_accuracy"] == 66.67 and make["char_accuracy"] == round(100 * (15 - 5) / 15, 2)
    assert make["value_accuracy"] == 66.67                     # 3 values exist, 2 right
    assert stats["Color"]["field_accuracy"] == 100.0 and stats["Color"]["value_accuracy"] == 100.0   # blank = blank
    head = ac.summary(list(stats.values()), pairs)
    assert head["images"] == 3 and head["changed_images"] == 2 and head["changed_values"] == 2
    assert head["average_field_accuracy"] == round((66.67 * 2 + 100 * 19) / 21, 2)


def test_only_checked_images(tmp_path):
    ocr = [row("B", "A_1", Sex="M"), row("B", "A_2", Sex="F")]
    qcr = [row("B", "A_1", Sex="F"), row("B", "A_2", Sex="F")]
    result = ac.compare_batch("B", ocr, qcr, reviewed={"A_2"})
    assert [p["image"] for p in result["pairs"]] == ["A_2"] and result["skipped"]["not_checked"] == 1
    path = tmp_path / "B_QC_Over_progress.csv"
    assert ac.reviewed_images(path) is None
    qc.save_progress(path, {"A_1": {"reviewed": False, "at": ""}, "A_2": {"reviewed": True, "at": "x"}})
    assert ac.reviewed_images(path) == {"A_2"}


def test_images_missing_from_one_file_are_not_counted():
    result = ac.compare_batch("B", [row("B", "A_1"), row("B", "A_2")], [row("B", "A_1"), row("B", "A_9")])
    assert [p["image"] for p in result["pairs"]] == ["A_1"] and result["skipped"]["not_in_both"] == 2


def test_finding_pairs_and_loading(tmp_path):
    write(tmp_path / "ocr" / "2026-12-08" / "B1.csv", [row("B1", "A_1", Sex="M")])
    write(tmp_path / "ocr" / "2026-12-08" / "B2.csv", [row("B2", "A_1")])
    write(tmp_path / "qc" / "2026-12-08" / "B1_QC_Over.csv", [row("B1", "A_1", Sex="F")])
    write(tmp_path / "qc" / "2026-12-09" / "B1_QC_Over.csv", [row("B1", "A_1", Sex="F")])
    write(tmp_path / "qc" / "2026-12-09" / "B3_QC_Over.csv", [row("B3", "A_1")])
    (tmp_path / "qc" / "2026-12-09" / "B1_QC_Over_changes.csv").write_text("x")      # not a QC file
    entries = {e["batch"]: e for e in ac.available_pairs(tmp_path / "ocr", tmp_path / "qc", tmp_path / "img")}
    assert [k for k, e in entries.items() if e["ready"]] == ["B1"] and set(entries) == {"B1", "B2", "B3"}
    assert entries["B1"]["qc_date"] == "2026-12-09"
    result = ac.load_pair(entries["B1"])
    assert result["pairs"][0]["changed"] == ["Sex"]


def test_report_file(tmp_path):
    pairs = sample_pairs()["pairs"]
    stats = ac.field_stats(pairs)
    path = ac.write_report(tmp_path / "r" / "Accuracy.csv", {"B": stats}, stats, "Phase 3")
    again = ac.write_report(tmp_path / "r" / "Accuracy.csv", {"B": stats}, stats)
    assert again != path and path.read_bytes().startswith(b"\xef\xbb\xbf")
    with open(path, newline="", encoding="utf-8-sig") as h:
        lines = list(csv.DictReader(h))
    assert len(lines) == 22 and lines[-1]["Field"] == "AVERAGE OF ALL FIELDS"
    assert {l["Phase"] for l in lines} == {"Phase 3"}                  # the phase name is in every line
    assert lines[-1]["FieldAccuracyPercent"] == str(ac.summary(stats, pairs)["average_field_accuracy"])


def test_images_found_under_images_folder_or_directly_under_citations_root(tmp_path, monkeypatch):
    from PIL import Image
    monkeypatch.setattr(cfg, "CITATIONS_ROOT", tmp_path / "root")
    for batch in ("B1", "B2"):
        write(tmp_path / "ocr" / "2026-12-08" / f"{batch}.csv", [row(batch, "A_1")])
    (tmp_path / "root" / "B1").mkdir(parents=True)                       # images directly under Citations_new\B1
    Image.new("1", (50, 50), 1).save(tmp_path / "root" / "B1" / "A_1.TIF")
    (tmp_path / "img" / "B2").mkdir(parents=True)                        # images under the chosen images folder
    Image.new("1", (50, 50), 1).save(tmp_path / "img" / "B2" / "A_1.TIF")
    entries = {e["batch"]: e for e in ac.available_pairs(tmp_path / "ocr", tmp_path / "qc", tmp_path / "img")}
    assert entries["B1"]["images"] == tmp_path / "root" / "B1" and entries["B2"]["images"] == tmp_path / "img" / "B2"


# ---------------------------------------------------------------- Final output text file
def final_line(image, **fields):
    line = list(" " * ac.FINAL_RECORD_LENGTH)
    line[:12] = list(image.ljust(12))
    for name, value in fields.items():
        start, end = ac.FINAL_LAYOUT[name]
        line[start - 1:end] = list(value.ljust(end - start + 1)[: end - start + 1])
    return "".join(line)


def test_final_layout_matches_the_excel():
    excel = Path(__file__).resolve().parents[2] / "Requirements" / "CITATION_NEW_OUTPUT_Position_Final_2021.xlsx"
    if not excel.is_file():
        import pytest
        pytest.skip("layout Excel not found")
    import openpyxl
    sheet = openpyxl.load_workbook(excel, data_only=True)["Output Layout"]
    positions = {}
    for r in sheet.iter_rows(min_row=2, values_only=True):
        if r[0] and r[5]:
            a, b = r[5].split("-")
            positions[r[2]] = (int(a), int(b))
    expected = {"CitationNo": "CITATION_NUMBER", "DateOfViolation": "ISSUE_DATE (date of Vilation)",
                "Time": "OffenseTime", "AMPM": "AMPM", "Sex": "Gender", "Hair": "Hair", "Eyes": "Eyes",
                "Height": "Height Feet-Inches", "Weight": "WEIGHT", "Race": "Race/Descent/Ethnicity",
                "Ethnicity": "Etnicity", "YearOfVeh": "VEH_YEAR", "Make": "VEH_MAKE", "Model": "VEH_MODEL",
                "BodyStyle": "VEH_BODY_STYLE", "Color": "VEH_COLOR", "VehicleType": "Vehicle Type", "Class": "CLASS",
                "Commercial": "Commercial Driver's License (Y/N)"}
    for field, name in expected.items():
        assert ac.FINAL_LAYOUT[field] == positions[name], field
    assert max(b for _, b in positions.values()) == ac.FINAL_RECORD_LENGTH


def test_read_final_and_compare(tmp_path):
    lines = ["00000000.TIF".ljust(283),                                                  # batch header record
             final_line("00000001.TIF", CitationNo="J640555", DateOfViolation="112126", Time="1111", AMPM="A",
                        Sex="F", Hair="BRO", Height="411", Weight="000", Make="TOYOTAXX", Model="RAV4"),
             final_line("00000002.TIF", CitationNo="J640556", DateOfViolation="", Sex="M")]
    path = tmp_path / "2506SC.txt"
    path.write_bytes("\r\n".join(lines).encode("latin-1"))
    rows, skipped = ac.read_final(path, "20261207_2506SC")
    assert skipped == 1 and [r["ImageNumber"] for r in rows] == ["00000001", "00000002"]
    assert rows[0]["Hair"] == "BRO" and rows[0]["Make"] == "TOYOTAX" and rows[0]["Time"] == "1111"
    ocr = [row("20261207_2506SC", "00000001", CitationNo="J640555", DateOfViolation="112126", Time="1111", AMPM="A",
               Sex="F", Hair="BRN", Height="411", Make="TOYOTA", Model="RAV4"),
           row("20261207_2506SC", "00000002", CitationNo="J640556", DateOfViolation="999999", Sex="M")]
    result = ac.compare_batch("20261207_2506SC", ocr, rows, fields=ac.FINAL_FIELDS, normalizer=ac.final_compare_value)
    first, second = result["pairs"]
    assert first["changed"] == ["Hair", "Make"]       # BRN vs BRO; TOYOTA vs TOYOTAX (7 wide: TOYOTAX is the file's)
    assert second["changed"] == []                    # 999999 = blank date; both blank elsewhere
    assert first["ocr"]["Model"] == "RAV4" and ac.final_compare_value("Model", "RAV4") == "RAV"   # cut to 3 wide
    assert ac.final_compare_value("Weight", "000") == "" and ac.final_compare_value("DateOfViolation", "999999") == ""
    stats = {s["field"]: s for s in ac.field_stats(result["pairs"])}
    assert len(stats) == 19 and "Traffic" not in stats and stats["Hair"]["field_accuracy"] == 50.0
    assert ac.NOT_IN_FINAL == ("Traffic", "NonTraffic")


def test_phase3_final_output_uses_the_phase3_positions(tmp_path):
    import phases
    line = list(" " * ac.FINAL_RECORD_LENGTH)
    line[:12] = list("00000001.TIF")
    for name, value in dict(ViolationCity="LA", AppearDate="022227", OfficerLastName="TESTOZA", OfficerBadge="000123",
                            Area="99", ViolationSt="WEST I 10 SA", AppearInCourtAt="0830", NightCourt="N", Signature="Y").items():
        start, end = ac.FINAL_LAYOUT_PHASE3[name]
        line[start - 1:end] = list(value.ljust(end - start + 1))
    path = tmp_path / "2516SC.txt"
    path.write_bytes(("00000000.TIF".ljust(283) + "\r\n" + "".join(line)).encode("latin-1"))
    rows, skipped = ac.read_final(path, "2516SC", "Phase 3")
    assert skipped == 1 and tuple(rows[0]) == phases.PHASE3_COLUMNS
    assert rows[0]["ViolationCity"] == "LA" and rows[0]["AppearInCourtAt"] == "0830" and rows[0]["OfficerBadge"] == "000123"
    ocr = [dict.fromkeys(phases.PHASE3_COLUMNS, "") | {"BatchNumber": "2516SC", "ImageNumber": "00000001",
           "ViolationCity": "LA", "AppearDate": "022227", "OfficerLastName": "TESTOSA", "Area": "", "ViolationSt": "WEST I 10 SA"}]
    fields = ac.final_fields("Phase 3")
    result = ac.compare_batch("2516SC", ocr, rows, fields=fields, normalizer=lambda f, v: ac.final_compare_value(f, v, "Phase 3"))
    assert result["pairs"][0]["changed"] == ["AppearInCourtAt", "OfficerBadge", "OfficerLastName", "Signature", "NightCourt"]   # Area 99 = blank; city, date, street match
    assert ac.not_in_final("Phase 3") == ("CourtLocation", "AppearInCourt", "RespondToCitationBefore",
                                          "NameOfTheCourt", "AddressOfTheCourt")
    assert ac.final_compare_value("AppearDate", "999999", "Phase 3") == ""


def test_the_real_phase3_final_sample_is_readable():
    path = Path(__file__).resolve().parents[2] / "Requirements" / "Phase 3" / "Images & final output & Sample output" / "2516SC.txt"
    if not path.is_file():
        import pytest
        pytest.skip("Phase 3 sample not found")
    rows, skipped = ac.read_final(path, "2516SC", "Phase 3")
    assert skipped >= 1 and len(rows) > 50
    assert rows[0]["ViolationCity"] == "LA" and rows[0]["OfficerLastName"] and rows[0]["AppearInCourtAt"] == "0830"


def test_changed_images_report(tmp_path):
    ocr = [row("B1", "00000001", Hair="BRN", Make="TOYOTA"), row("B1", "00000002", Sex="M"), row("B1", "00000003", Eyes="BLU")]
    other = [row("B1", "00000001", Hair="BRO", Make="TOYOTA"), row("B1", "00000002", Sex="M"), row("B1", "00000003", Eyes="BRO")]
    pairs = ac.compare_batch("B1", ocr, other)["pairs"]
    path = ac.write_changes_report(tmp_path / "out" / "changed.csv", [p for p in pairs if p["changed"]], "Final output", "Phase 1")
    with open(path, newline="", encoding="utf-8-sig") as handle:
        lines = list(csv.reader(handle))
    assert lines[0] == ["BatchNumber", "ImageName", "Field", "OCRValue", "FinalOutputValue", "Phase"]
    assert lines[1:] == [["B1", "00000001", "Hair", "BRN", "BRO", "Phase 1"], ["B1", "00000003", "Eyes", "BLU", "BRO", "Phase 1"]]   # image 2 has no change
    again = ac.write_changes_report(tmp_path / "out" / "changed.csv", [], "QC")           # never overwrites
    assert again.name == "changed_2.csv" and again.read_text(encoding="utf-8-sig").startswith("BatchNumber,ImageName,Field,OCRValue,QCValue,Phase")


def test_final_batch_name_and_pairs(tmp_path):
    assert ac.final_batch_name("20261207_2506SC") == "2506SC" and ac.final_batch_name("2506SC") == "2506SC"
    write(tmp_path / "ocr" / "2026-12-09" / "20261207_2506SC.csv", [row("20261207_2506SC", "00000001")])
    write(tmp_path / "ocr" / "2026-12-09" / "20261207_2999SC.csv", [row("20261207_2999SC", "00000001")])
    (tmp_path / "final").mkdir()
    (tmp_path / "final" / "2506SC.txt").write_bytes(final_line("00000001.TIF").encode("latin-1"))
    entries = {e["batch"]: e for e in ac.available_pairs(tmp_path / "ocr", tmp_path / "qc", tmp_path / "img",
                                                           tmp_path / "final")}
    assert entries["20261207_2506SC"]["ready_final"] and not entries["20261207_2999SC"]["ready_final"]
    assert not entries["20261207_2506SC"]["ready"]          # no QC Over file: the QC mode is not ready


def test_the_real_final_files_are_readable():
    folder = Path(cfg.FINAL_OUTPUT_DIR)
    files = sorted(folder.glob("*.txt")) if folder.is_dir() else []
    if not files:
        import pytest
        pytest.skip("no Final output files on this PC")
    for path in files:
        rows, skipped = ac.read_final(path, path.stem)
        assert skipped >= 1 and len(rows) > 50 and all(len(r["ImageNumber"]) == 8 for r in rows)


def test_central_folder_keeps_ocr_csvs_directly_in_the_folder(tmp_path):
    """Central source (owner 2026-12-22): OCR Output holds <Batch>_Phase 1.csv without date or phase folders."""
    ocr, final, images = tmp_path / "OCR Output", tmp_path / "Final Output", tmp_path / "Images"
    for folder in (ocr, final, images / "20261218_3211SC"):
        folder.mkdir(parents=True)
    (ocr / "20261218_3211SC_Phase 1.csv").write_text("x", encoding="utf-8")
    (ocr / "20261218_3211SC_Phase 3.csv").write_text("x", encoding="utf-8")
    (ocr / "OCR_Time_Report_20261219_102430.csv").write_text("x", encoding="utf-8")
    (final / "3211SC.txt").write_text("x", encoding="latin-1")
    (images / "20261218_3211SC" / "00000001.TIF").write_bytes(b"x")
    one = ac.available_pairs(ocr, tmp_path / "QC Over", images, final, "Phase 1", local_images=False)
    assert [e["batch"] for e in one] == ["20261218_3211SC"]
    assert one[0]["ready_final"] and not one[0]["ready"] and one[0]["images"] == images / "20261218_3211SC"
    three = ac.available_pairs(ocr, tmp_path / "QC Over", images, final, "Phase 3", local_images=False)
    assert three[0]["ocr"].name == "20261218_3211SC_Phase 3.csv"


def test_day_summary_groups_by_csv_date_and_date_range():
    from datetime import date
    ocr1 = [row("B1", "1", Weight="216"), row("B1", "2", Weight="217")]
    qc1 = [row("B1", "1", Weight="216"), row("B1", "2", Weight="999")]
    ocr2 = [row("B2", "1", Weight="300")]
    pairs = ac.compare_batch("B1", ocr1, qc1)["pairs"] + ac.compare_batch("B2", ocr2, ocr2)["pairs"]
    day_of = {"B1": "2026-12-18", "B2": "2026-12-20"}
    out = ac.day_summary(pairs, day_of)
    assert [d["day"] for d in out["days"]] == ["2026-12-18", "2026-12-20"] and [d["images"] for d in out["days"]] == [2, 1]
    weight = lambda block: next(s for s in block["stats"] if s["field"] == "Weight")["field_accuracy"]
    assert weight(out["days"][0]) == 50.0 and weight(out["days"][1]) == 100.0 and weight(out["range"]) == 66.67
    only = ac.day_summary(pairs, day_of, date(2026, 12, 19), date(2026, 12, 31))
    assert [d["day"] for d in only["days"]] == ["2026-12-20"] and only["range"]["images"] == 1
    assert ac.day_summary(pairs, day_of, date(2027, 1, 1), None) == {"days": [], "range": None}
