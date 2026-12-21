"""Tests for: many batch folders in one run, the 00000000 header image, upper case data, the time report."""
import csv
import sys
from datetime import datetime, timedelta
from pathlib import Path

from PIL import Image

SRC = Path(__file__).resolve().parents[2] / "Source_Code"
sys.path[:0] = [str(SRC / s) for s in ("core", "ocr_engine", "field_extraction", "validation", "batch_processing")]
import app_config as cfg  # noqa: E402
import run_batch as rb  # noqa: E402
import time_report  # noqa: E402


def tiffs(folder, names):
    folder.mkdir(parents=True, exist_ok=True)
    for n in names:
        Image.new("1", (50, 50), 1).save(folder / n)
    return folder


def reader(path):
    box = [[100, 500], [400, 500], [400, 540], [100, 540]]
    return [{"text": "Sex: m", "box": box, "recognition_score": 0.99}], (2000, 3000)


def read_csv(path):
    with open(path, newline="", encoding="utf-8-sig") as h:
        return list(csv.DictReader(h))


def test_find_batches_in_serial_order(tmp_path):
    root = tmp_path / "X"
    for name in ("10", "2", "1"):
        tiffs(root / name, ["A_1.TIF"])
    (root / "empty").mkdir()
    assert [b.name for b in rb.find_batches(root)] == ["1", "2", "10"]
    assert rb.find_batches(root / "1") == [root / "1"]          # a folder of TIFFs is itself one batch


def test_header_image_is_not_read_and_row_is_blank(tmp_path):
    called = []
    row, record = rb.process_image(lambda p: called.append(p) or reader(p), tmp_path / "00000000.tif", "B1")
    assert called == [] and record["document_type"] == "batch_header"
    assert row["BatchNumber"] == "B1" and row["ImageNumber"] == "00000000"
    assert all(row[c] == "" for c in cfg.COLUMNS[2:])


def test_data_is_upper_case(tmp_path):
    row, _ = rb.process_image(reader, tmp_path / "a_1.tif", "b1")
    assert row["Sex"] == "M"
    assert all(v == v.upper() for k, v in row.items() if k not in ("BatchNumber", "ImageNumber"))


def test_header_row_counted_in_csv(tmp_path):
    batch = tiffs(tmp_path / "B", ["00000000.tif", "S_1.TIF"])
    out = tmp_path / "out"
    out.mkdir()
    summary = rb.run_batch(batch, reader, out, out / "i", out / "log.txt")
    rows = read_csv(summary["csv"])
    assert [r["ImageNumber"] for r in rows] == ["00000000", "S_1"] and summary["problems"] == []
    assert rows[0]["Sex"] == "" and rows[1]["Sex"] == "M"


class FakeEngine:
    read_tiff = staticmethod(reader)


def test_batches_run_one_after_another_and_report(tmp_path, monkeypatch):
    import engine
    monkeypatch.setattr(engine, "OcrEngine", FakeEngine)
    monkeypatch.setattr(cfg, "LOG_DIR", tmp_path / "logs")
    root = tmp_path / "X"
    tiffs(root / "1", ["00000000.tif", "A_1.TIF"])
    tiffs(root / "2", ["B_1.TIF"])
    out = tmp_path / "out"
    dated = rb.phase_folder(out)
    dated.mkdir(parents=True)
    (dated / "2_Phase 1.csv").write_text("existing")                    # batch 2 already has a CSV: skipped, not overwritten
    events, seen = [], []
    code, report = rb.execute_all(rb.find_batches(root), out, progress=lambda *a: seen.append(a[2]),
                                  batch_event=lambda *a: events.append(a))
    assert [e[0] for e in events] == ["start", "end", "start", "end"] and events[0][3] == "1"
    assert seen == ["00000000.tif", "A_1.TIF"] and code == 2
    assert (dated / "2_Phase 1.csv").read_text() == "existing"
    assert [r["status"] for r in report] == ["Done", "Not read (a CSV with this name already exists)"]
    assert (dated / "1_Phase 1.csv").is_file()


def test_time_report_file(tmp_path):
    t0 = datetime(2026, 12, 7, 10, 0, 0)
    summaries = [{"batch": "1", "status": "Done", "images": 4, "started": t0, "ended": t0 + timedelta(seconds=120),
                  "csv": "x.csv", "need_look": 1, "failures": 0},
                 {"batch": "2", "status": "Not read", "images": 3, "started": t0, "ended": t0, "csv": ""}]
    path = time_report.write_report(tmp_path / "r" / "OCR_Time_Report.csv", summaries)
    again = time_report.write_report(tmp_path / "r" / "OCR_Time_Report.csv", summaries)
    assert again != path and path.is_file()                     # never overwritten
    rows = read_csv(path)
    summary = {r["Batch"]: r["Status"] for r in rows[3:]}
    assert summary["Total number of images"] == "4" and summary["Total time taken (h:mm:ss)"] == "0:02:00"
    assert summary["Average time per image (seconds)"] == "30.0"
    rows = rows[:3]
    assert [r["Batch"] for r in rows] == ["1", "2", "TOTAL"]
    assert rows[0]["Minutes"] == "2.0" and rows[0]["SecondsPerImage"] == "30.0"
    assert rows[2]["Images"] == "4" and rows[2]["Seconds"] == "120.0"
    assert path.read_bytes().startswith(b"\xef\xbb\xbf")


def test_stop_and_resume_gate():
    import threading, time as _t
    import run_batch
    run_batch.run_gate.clear()
    done = []
    worker = threading.Thread(target=lambda: (run_batch.run_gate.wait(), done.append(1)))
    worker.start()
    _t.sleep(0.2)
    assert not done                       # stopped: the loop waits
    run_batch.run_gate.set()
    worker.join(2)
    assert done == [1]                    # resumed
