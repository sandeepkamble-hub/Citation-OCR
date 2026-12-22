"""Quality Analysis exe: the Speed analysis (OCR_Time_Report CSVs) and the Volume analysis (daily status Excel)."""
import sys
from datetime import date
from pathlib import Path

import pytest

SRC = Path(__file__).resolve().parents[2] / "Source_Code"
sys.path[:0] = [str(SRC / "core"), str(SRC / "review_application"), str(SRC / "accuracy_analysis")]
import speed_core as sp  # noqa: E402
import volume_core as vc  # noqa: E402

REPORT = """﻿Batch,Status,Images,Started,Finished,Minutes,Seconds,SecondsPerImage,NeedLook,Failed,CSV
B1,Done,100,2026-12-19 10:00:00,2026-12-19 10:10:00,10.0,600.0,6.0,2,0,x.csv
B2,Done,50,2026-12-19 10:10:00,2026-12-19 10:15:00,5.0,300.0,6.0,0,1,y.csv
TOTAL,2 of 2 batches read,150,2026-12-19 10:00:00,2026-12-19 10:15:00,15.0,900.0,6.0,2,1,

SUMMARY
Batches read,2
"""


def test_parse_date_accepts_three_forms_and_rejects_others():
    assert sp.parse_date("19-12-2026") == date(2026, 12, 19) == sp.parse_date("19/12/2026") == sp.parse_date("2026-12-19")
    assert sp.parse_date("  ") is None
    with pytest.raises(ValueError):
        sp.parse_date("32-13-2026")


def test_time_report_rows_totals_and_newest_run_wins(tmp_path):
    (tmp_path / "OCR_Time_Report_1.csv").write_text(REPORT, encoding="utf-8")
    # a later run of B1 (faster) in another report, in a sub-folder; other csv files are ignored
    sub = tmp_path / "2026-12-22"
    sub.mkdir()
    (sub / "OCR_Time_Report_2.csv").write_text(REPORT.replace("2026-12-19", "2026-12-22").replace(",600.0,6.0,", ",300.0,3.0,")
                                                .replace("B2,Done", "B3,Done"), encoding="utf-8")
    (tmp_path / "B1_Phase 1.csv").write_text("a,b\n1,2\n", encoding="utf-8")
    rows, problems = sp.load_reports(tmp_path)
    names = [r["batch"] for r in rows]
    assert problems == [] and sorted(names[:2]) == ["B1", "B3"] and names[2] == "B2"   # TOTAL / SUMMARY are not batches; newest first
    b1 = next(r for r in rows if r["batch"] == "B1")
    assert b1["started"].day == 22 and b1["per_image"] == 3.0                        # the newer run of B1 replaced the older
    kept = sp.filter_rows(rows, date(2026, 12, 19), date(2026, 12, 19))
    assert [r["batch"] for r in kept] == ["B2"]
    total = sp.summary(rows)
    assert total["batches"] == 3 and total["images"] == 200 and total["failed"] == 2
    days = sp.per_day(rows)
    assert [d["day"].day for d in days] == [22, 19] and days[1]["images"] == 50
    saved = sp.write_report(tmp_path / "speed.csv", rows)
    text = saved.read_text(encoding="utf-8-sig")
    assert text.splitlines()[0].startswith("Batch,Started") and "TOTAL" in text
    assert sp.write_report(tmp_path / "day.csv", rows, by_day=True).read_text(encoding="utf-8-sig").startswith("Date,Batches")


def test_unreadable_folder_gives_nothing(tmp_path):
    assert sp.load_reports(tmp_path / "missing") == ([], [])


def _xlsx(path, rows):
    from openpyxl import Workbook
    book = Workbook()
    sheet = book.active
    for r in rows:
        sheet.append(r)
    book.save(path)


def test_volume_reads_xlsx_by_heading_and_works_out_totals(tmp_path):
    head = ["Sr No", "Date", "Total Record", "Handwritten Record", "Printed Record", "OCR Record count", "% OCR Record "]
    _xlsx(tmp_path / "Citatons Status.xlsx", [
        head, [1, "18-12-2026", 100, 40, 60, 30, 50.0], [2, "21-01-2027", 200, 100, 100, 50, 50.0], ["", "", "", "", "", "", ""]])
    (tmp_path / "other.xlsx").write_bytes(b"not used")           # a file with 'status' in its name is preferred
    found = vc.find_file(tmp_path)
    assert found.name == "Citatons Status.xlsx"
    rows = vc.read_file(found)
    assert [(r["day"], r["total"], r["printed"], r["handwritten"], r["ocr"], r["percent"]) for r in rows] == [
        (date(2026, 12, 18), 100, 60, 40, 30, 50.0), (date(2027, 1, 21), 200, 100, 100, 50, 50.0)]
    t = vc.totals(rows)
    assert (t["total"], t["printed"], t["ocr"], t["percent"]) == (300, 160, 80, 50.0)
    assert [r["day"] for r in vc.filter_rows(rows, date(2027, 1, 1), None)] == [date(2027, 1, 21)]
    months = vc.by_month(rows)
    assert [(m["day"], m["total"]) for m in months] == [(date(2026, 12, 1), 100), (date(2027, 1, 1), 200)]
    assert vc.write_report(tmp_path / "v.csv", rows, monthly=True).read_text(encoding="utf-8-sig").startswith("Month,")


def test_volume_reads_the_old_xls_format(tmp_path):
    xlwt = pytest.importorskip("xlwt")            # only to make a test file; the program itself only reads .xls (xlrd)
    book = xlwt.Workbook()
    sheet = book.add_sheet("Sheet2")
    for c, v in enumerate(["Sr No", "Date", "Total Record", "Printed Record", "Handwritten Record", "OCR Record count"]):
        sheet.write(0, c, v)
    for c, v in enumerate([1, "18-12-2026", 10, 6, 4, 3]):
        sheet.write(1, c, v)
    book.save(str(tmp_path / "s.xls"))
    assert vc.read_file(tmp_path / "s.xls")[0]["printed"] == 6


def test_volume_without_the_headings_is_a_clear_error(tmp_path):
    _xlsx(tmp_path / "a.xlsx", [["x", "y"], [1, 2]])
    with pytest.raises(vc.VolumeError):
        vc.read_file(tmp_path / "a.xlsx")
    assert vc.find_file(tmp_path / "missing") is None


def test_speed_averages_day_averages_and_insights(tmp_path):
    (tmp_path / "OCR_Time_Report_1.csv").write_text(REPORT, encoding="utf-8")
    sub = tmp_path / "d2"
    sub.mkdir()
    (sub / "OCR_Time_Report_2.csv").write_text(REPORT.replace("2026-12-19", "2026-12-22").replace(",600.0,6.0,", ",300.0,3.0,")
                                                .replace("B1,Done", "B7,Done").replace("B2,Done", "B8,Done"), encoding="utf-8")
    rows, _ = sp.load_reports(tmp_path)
    assert len(rows) == 4
    avg = sp.averages(rows)
    assert avg["images"] == 75 and abs(avg["minutes"] - 6.25) <= 0.05      # 25 minutes / 4 batches
    days = sp.per_day(rows)
    d_avg = sp.day_averages(days)
    assert d_avg["images"] == 150 and d_avg["minutes"] == 12.5 and d_avg["batches"] == 2.0
    text = " ".join(sp.insights(rows))
    assert "Fastest batch: B7" in text and "(6.0 s per image)" in text and "faster" in text and "5,000 images" in text
    assert sp.insights([]) == []


def test_volume_average_analysis_sentences():
    rows = [{"day": date(2026, 12, d), "total": t, "printed": p, "handwritten": t - p, "ocr": o, "percent": vc.percent(o, p)}
            for d, t, p, o in ((18, 1000, 600, 300), (19, 200, 100, 50), (20, 300, 200, 100))]
    out = vc.average_analysis(rows)
    assert out["periods"] == 3 and out["sums"]["total"] == 1500 and out["averages"] == {
        "total": 500, "printed": 300, "handwritten": 200, "ocr": 150}
    text = " ".join(out["lines"])
    assert "Within 3 days, 1,500 records" in text and "Average per day: 500 records, 300 printed, 200 handwritten and 150 OCR" in text
    assert "Busiest day: 18-12-2026" in text and "Quietest day: 19-12-2026" in text
    month = vc.average_analysis(rows, monthly=True)
    assert month["periods"] == 1 and "Within 1 month, 1,500" in month["lines"][0]
    assert vc.average_analysis([])["lines"] == []


# ------------------------------------------------------------------ dashboard publisher (management page)
def test_dashboard_publisher_writes_page_data_and_notices_changes(tmp_path):
    import json

    import dashboard_publisher as dp

    root, out = tmp_path / "Quality Check", tmp_path / "Dashboard"
    (root / "OCR Output").mkdir(parents=True)
    (root / "Final Output").mkdir()
    (root / "Volume").mkdir()
    report = root / "OCR Output" / "OCR_Time_Report_20261201.csv"
    report.write_text("Batch,Status,Images,Started,Finished,Minutes,Seconds,SecondsPerImage,NeedLook,Failed,CSV\n"
                      "B1,Done,10,2026-12-01 10:00:00,2026-12-01 10:01:00,1.0,60,6.0,2,0,x.csv\n", encoding="utf-8")
    before = dp.signature(root)
    data = dp.publish(root, out)
    assert {p.name for p in out.iterdir()} >= {dp.DATA_NAME, dp.APP_NAME, dp.PAGE_NAME}
    text = (out / dp.DATA_NAME).read_text(encoding="utf-8")
    assert text.startswith("window.CQA_DATA = ") and not (out / (dp.DATA_NAME + ".tmp")).exists()
    loaded = json.loads(text[len("window.CQA_DATA = "):].rstrip().rstrip(";"))
    assert loaded["speed"]["rows"][0]["batch"] == "B1" and loaded["speed"]["rows"][0]["need_look"] == 2
    assert loaded["quality"]["batches"] == [] and loaded["volume"]["rows"] == []        # nothing else in the folder: no crash
    assert (out / dp.APP_NAME).read_text(encoding="utf-8").startswith(f'window.CQA_APP_VERSION="{data["app_version"]}"')
    assert dp.signature(root) == before                                                  # nothing changed: same signature
    report.write_text(report.read_text(encoding="utf-8") + "B2,Done,5,2026-12-02 10:00:00,2026-12-02 10:01:00,1.0,60,12.0,0,0,y.csv\n",
                      encoding="utf-8")
    assert dp.signature(root) != before                                                  # a changed file is noticed
    assert len(dp.speed_data(root)["rows"]) == 2
