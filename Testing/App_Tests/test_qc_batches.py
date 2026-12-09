"""QC: finding batches, CSVs, QC Over folders and OCR details in the shared Citations_new layout."""
import csv
import json
import sys
from datetime import datetime
from pathlib import Path

from PIL import Image

SRC = Path(__file__).resolve().parents[2] / "Source_Code"
sys.path[:0] = [str(SRC / "core"), str(SRC / "review_application")]
import app_config as cfg  # noqa: E402
import qc_batches as qb  # noqa: E402
import qc_core as qc  # noqa: E402


def make_csv(path, batch, count=2):
    path.parent.mkdir(parents=True, exist_ok=True)
    rows = [{c: "" for c in cfg.COLUMNS} for _ in range(count)]
    for n, r in enumerate(rows, 1):
        r.update(BatchNumber=batch, ImageNumber=f"S_{n}", Sex="M", Weight="216")
    with open(path, "w", newline="", encoding="utf-8-sig") as h:
        w = csv.DictWriter(h, fieldnames=cfg.COLUMNS)
        w.writeheader()
        w.writerows(rows)


def make_images(folder, count=2):
    folder.mkdir(parents=True, exist_ok=True)
    for n in range(1, count + 1):
        Image.new("1", (400, 600), 1).save(folder / f"S_{n}.TIF")


def test_newest_date_folder_wins_and_reports_are_ignored(tmp_path):
    make_csv(tmp_path / "ocr" / "2026-12-07" / "B1.csv", "B1")
    make_csv(tmp_path / "ocr" / "2026-12-08" / "B1.csv", "B1")
    make_csv(tmp_path / "ocr" / "2026-12-08" / "B2.csv", "B2")
    (tmp_path / "ocr" / "2026-12-08" / "OCR_Time_Report_20261208_101010.csv").write_text("x")
    found = qb.find_ocr_csvs(tmp_path / "ocr")
    assert set(found) == {"B1", "B2"} and found["B1"][0] == "2026-12-08"


def test_available_batches_ready_and_missing_parts(tmp_path):
    make_csv(tmp_path / "ocr" / "2026-12-08" / "1.csv", "1")
    make_csv(tmp_path / "ocr" / "2026-12-08" / "10.csv", "10")
    make_csv(tmp_path / "ocr" / "2026-12-08" / "2.csv", "2")
    make_images(tmp_path / "img" / "1")
    make_images(tmp_path / "img" / "2")
    make_images(tmp_path / "img" / "3")            # images but no CSV
    entries = qb.available_batches(tmp_path / "ocr", tmp_path / "img", tmp_path / "qc")
    assert [e["batch"] for e in entries] == ["1", "2", "3", "10"]
    ready = {e["batch"]: e["ready"] for e in entries}
    assert ready == {"1": True, "2": True, "3": False, "10": False}
    assert entries[0]["status"] == "Not started"


def test_qc_folder_is_todays_date_unless_earlier_work_exists(tmp_path):
    today = datetime(2026, 12, 8)
    assert qb.qc_dir_for(tmp_path / "qc", "B1", today) == tmp_path / "qc" / "2026-12-08"
    earlier = tmp_path / "qc" / "2026-12-05"
    earlier.mkdir(parents=True)
    (earlier / "B1_QC_Over.csv").write_text("x")
    assert qb.qc_dir_for(tmp_path / "qc", "B1", today) == earlier        # continue where it was saved
    assert qb.qc_dir_for(tmp_path / "qc", "B2", today) == tmp_path / "qc" / "2026-12-08"


def test_field_rectangle_from_details(tmp_path):
    logs = tmp_path / "logs" / "B1_20261208_100000" / "internal"
    logs.mkdir(parents=True)
    box = [[50, 60], [250, 60], [250, 100], [50, 100]]
    (logs / "S_1.json").write_text(json.dumps({
        "raw_ocr": [{"text": "Time 8:07 AM", "box": box}],
        "fields": {"Time": {"candidates": [{"line_text": "Time 8:07 AM", "value": "0807", "rule": ""}]}}}))
    details = qb.load_details(qb.find_details_dir(tmp_path / "logs", "B1"), "S_1")
    assert qb.field_rectangles(details, "Time", "0807") == [(50, 60, 250, 100)]
    assert qb.field_rectangles(details, "Time", "") == [] and qb.load_details(None, "S_1") is None
