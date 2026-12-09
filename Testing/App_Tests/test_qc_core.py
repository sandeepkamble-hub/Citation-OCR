"""QC logic tests with made-up CSV files and images."""
import csv
import hashlib
import sys
from pathlib import Path

import pytest
from PIL import Image

SRC = Path(__file__).resolve().parents[2] / "Source_Code"
sys.path[:0] = [str(SRC / s) for s in ("core", "review_application")]
import app_config as cfg  # noqa: E402
import qc_core as qc  # noqa: E402


def make_csv(path, rows):
    with open(path, "w", newline="", encoding="utf-8-sig") as h:
        w = csv.DictWriter(h, fieldnames=cfg.COLUMNS)
        w.writeheader()
        for r in rows:
            w.writerow({c: r.get(c, "") for c in cfg.COLUMNS})


def rows3():
    return [{"BatchNumber": "B1", "ImageNumber": f"S_1_{n}", "CitationNo": f"AB12345{n}", "DateOfViolation": "071326",
             "Time": "0230", "AMPM": "A", "Sex": "M", "Height": "511", "Weight": "216"} for n in (1, 2, 3)]


def test_load_and_refuse_wrong_header(tmp_path):
    make_csv(tmp_path / "a.csv", rows3())
    assert len(qc.load_ocr_csv(tmp_path / "a.csv")) == 3
    (tmp_path / "bad.csv").write_text("x,y\n1,2\n", encoding="utf-8")
    with pytest.raises(qc.QcError):
        qc.load_ocr_csv(tmp_path / "bad.csv")


def test_find_image_case_insensitive(tmp_path):
    Image.new("1", (10, 10)).save(tmp_path / "S_1_1.TIF")
    Image.new("1", (10, 10)).save(tmp_path / "s_1_2.tif")
    idx = qc.image_index(tmp_path)
    assert qc.find_image(idx, "S_1_1").name == "S_1_1.TIF" and qc.find_image(idx, "S_1_2").name == "s_1_2.tif"
    assert qc.find_image(idx, "S_1_9") is None


def test_save_creates_separate_files_and_never_touches_ocr_csv(tmp_path):
    ocr = tmp_path / "ocr" / "B1.csv"
    ocr.parent.mkdir()
    make_csv(ocr, rows3())
    before = hashlib.sha256(ocr.read_bytes()).hexdigest()
    ocr_rows = qc.load_ocr_csv(ocr)
    qc_rows, resumed = qc.start_rows(ocr_rows, tmp_path / "QC_Over" / "B1_QC_Over.csv")
    assert not resumed
    qc_rows[1]["Weight"] = "215"
    qcp, chp, _prog = qc.qc_paths(tmp_path / "QC_Over", "B1")
    assert qcp.name == "B1_QC_Over.csv"
    assert qc.save_qc(qcp, chp, ocr_rows, qc_rows) == 1
    assert hashlib.sha256(ocr.read_bytes()).hexdigest() == before
    saved = qc.load_ocr_csv(qcp)
    assert saved[1]["Weight"] == "215" and saved[0]["Weight"] == "216" and len(saved) == 3
    assert qcp.read_bytes().startswith(b"\xef\xbb\xbf")
    ch = list(csv.DictReader(open(chp, encoding="utf-8-sig")))
    assert ch == [{"ImageNumber": "S_1_2", "Field": "Weight", "OCRValue": "216", "QCValue": "215"}]


def test_resume_from_saved_qc_file(tmp_path):
    ocr = tmp_path / "B1.csv"
    make_csv(ocr, rows3())
    ocr_rows = qc.load_ocr_csv(ocr)
    qcp, chp, _prog = qc.qc_paths(tmp_path / "QC_Over", "B1")
    work, _ = qc.start_rows(ocr_rows, qcp)
    work[0]["Sex"] = "F"
    qc.save_qc(qcp, chp, ocr_rows, work)
    again, resumed = qc.start_rows(ocr_rows, qcp)
    assert resumed and again[0]["Sex"] == "F"


def test_progress_round_trip(tmp_path):
    names = ["S_1_1", "S_1_2"]
    state = qc.load_progress(tmp_path / "p.csv", names)
    assert not state["S_1_1"]["reviewed"]
    state["S_1_2"].update(reviewed=True, at="2026-12-07 10:00:00")
    qc.save_progress(tmp_path / "p.csv", state)
    again = qc.load_progress(tmp_path / "p.csv", names)
    assert again["S_1_2"] == state["S_1_2"] and not again["S_1_1"]["reviewed"]


def test_tree_groups():
    names = ["SAMPLE_1_1", "SAMPLE_1_2", "SAMPLE_2_1", "ODD"]
    assert qc.tree_groups(names) == [("SAMPLE_1", [0, 1]), ("SAMPLE_2", [2]), ("Images", [3])]
