"""Volume analysis: reads the daily citation status Excel file (read only), e.g. `Volume\\Citatons Status.xls`.

Columns (found by their heading, in any order): Sr No, Date, Total Record, Printed Record, Handwritten Record,
OCR Record count, % OCR Record. The old .xls format needs the `xlrd` package (it is packed inside the exe); .xlsx is read
with `openpyxl`. "% OCR Record" is the OCR records as a percentage of the printed records; the totals are worked out again.
"""
import csv
from datetime import date, datetime, timedelta
from pathlib import Path

import speed_core as sp

HEADINGS = {"date": "date", "total record": "total", "printed record": "printed", "handwritten record": "handwritten",
            "ocr record count": "ocr", "ocr record": "ocr"}


class VolumeError(Exception):
    pass


def find_file(folder):
    """The Excel file of the folder: one whose name has 'status' (newest first), else the newest .xls / .xlsx."""
    try:
        files = [p for p in Path(folder).iterdir() if p.is_file() and p.suffix.lower() in (".xls", ".xlsx")
                 and not p.name.startswith("~$")]
    except OSError:
        return None
    files.sort(key=lambda p: ("status" not in p.name.lower(), -p.stat().st_mtime))
    return files[0] if files else None


def _to_date(value, datemode=0):
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    if isinstance(value, (int, float)) and value > 20000:      # an Excel serial date
        return (datetime(1899, 12, 30) + timedelta(days=float(value))).date() if datemode == 0 else \
            (datetime(1904, 1, 1) + timedelta(days=float(value))).date()
    try:
        return sp.parse_date(str(value))
    except ValueError:
        return None


def _grid(path):
    """Every sheet as a list of rows of plain values: [(sheet name, rows, datemode)]."""
    path = Path(path)
    if path.suffix.lower() == ".xls":
        try:
            import xlrd
        except ImportError as error:
            raise VolumeError("The old .xls format needs the 'xlrd' package. Save the file as .xlsx or install xlrd.") from error
        try:
            book = xlrd.open_workbook(str(path))
        except Exception as error:                      # xlrd raises its own error types
            raise VolumeError(f"{path.name} could not be read: {error}") from error
        return [(s.name, [[s.cell_value(r, c) for c in range(s.ncols)] for r in range(s.nrows)], book.datemode)
                for s in book.sheets()]
    try:
        from openpyxl import load_workbook

        book = load_workbook(str(path), read_only=True, data_only=True)
        sheets = [(s.title, [list(r) for r in s.iter_rows(values_only=True)], 0) for s in book.worksheets]
        book.close()
        return sheets
    except Exception as error:
        raise VolumeError(f"{path.name} could not be read: {error}") from error


def _count(value):
    try:
        return int(round(float(value)))
    except (TypeError, ValueError):
        return 0


def read_file(path):
    """The daily rows: [{'day', 'total', 'printed', 'handwritten', 'ocr', 'percent'}], oldest day first."""
    for name, rows, datemode in _grid(path):
        for index, row in enumerate(rows):
            names = {HEADINGS[str(v).strip().lower()]: i for i, v in enumerate(row)
                     if str(v).strip().lower() in HEADINGS}
            if "date" in names and "total" in names:
                break
        else:
            continue
        days = {}
        for row in rows[index + 1:]:
            day = _to_date(row[names["date"]] if names["date"] < len(row) else "", datemode)
            if day is None:
                continue
            get = lambda key: _count(row[names[key]]) if key in names and names[key] < len(row) else 0
            record = days.setdefault(day, {"day": day, "total": 0, "printed": 0, "handwritten": 0, "ocr": 0})
            for key in ("total", "printed", "handwritten", "ocr"):
                record[key] += get(key)
        result = sorted(days.values(), key=lambda r: r["day"])
        for r in result:
            r["percent"] = percent(r["ocr"], r["printed"])
        return result
    raise VolumeError(f"No sheet of {Path(path).name} has the headings 'Date' and 'Total Record'.")


def percent(ocr, printed):
    return round(100.0 * ocr / printed, 2) if printed else 0.0


def filter_rows(rows, start=None, end=None):
    return [r for r in rows if sp.in_range(r["day"], start, end)]


def totals(rows):
    t = {key: sum(r[key] for r in rows) for key in ("total", "printed", "handwritten", "ocr")}
    t["percent"] = percent(t["ocr"], t["printed"])
    return t


def by_month(rows):
    """One row per month (oldest first); `day` is the first day of the month."""
    months = {}
    for r in rows:
        key = r["day"].replace(day=1)
        m = months.setdefault(key, {"day": key, "total": 0, "printed": 0, "handwritten": 0, "ocr": 0})
        for k in ("total", "printed", "handwritten", "ocr"):
            m[k] += r[k]
    result = sorted(months.values(), key=lambda r: r["day"])
    for r in result:
        r["percent"] = percent(r["ocr"], r["printed"])
    return result


def average_analysis(rows, monthly=False):
    """The average per day (or month): {'periods', 'sums', 'averages', 'lines'}; `rows` are daily rows (or monthly ones)."""
    shown = by_month(rows) if monthly else rows
    n = len(shown)
    unit, plural = ("month", "months") if monthly else ("day", "days")
    t = totals(shown)
    keys = ("total", "printed", "handwritten", "ocr")
    avg = {k: round(t[k] / n) if n else 0 for k in keys}
    lines = []
    if n:
        lines.append(f"Within {n} {plural if n != 1 else unit}, {t['total']:,} records were received "
                     f"({t['printed']:,} printed and {t['handwritten']:,} handwritten).")
        lines.append(f"Average per {unit}: {avg['total']:,} records, {avg['printed']:,} printed, "
                     f"{avg['handwritten']:,} handwritten and {avg['ocr']:,} OCR.")
        lines.append(f"OCR read {t['ocr']:,} records, which is {t['percent']}% of the printed records.")
        if t["total"]:
            lines.append(f"Printed is {100.0 * t['printed'] / t['total']:.1f}% and handwritten is "
                         f"{100.0 * t['handwritten'] / t['total']:.1f}% of all records.")
        if n > 1:
            most, least = max(shown, key=lambda r: r["total"]), min(shown, key=lambda r: r["total"])
            form = "%m-%Y" if monthly else "%d-%m-%Y"
            lines.append(f"Busiest {unit}: {most['day']:{form}} ({most['total']:,} records). "
                         f"Quietest {unit}: {least['day']:{form}} ({least['total']:,} records).")
    return {"periods": n, "unit": unit, "sums": t, "averages": avg, "lines": lines}


def write_report(path, rows, monthly=False):
    with open(path, "w", newline="", encoding="utf-8-sig") as handle:
        writer = csv.writer(handle)
        writer.writerow(["Month" if monthly else "Date", "Total Record", "Printed Record", "Handwritten Record",
                         "OCR Record count", "% OCR Record"])
        for r in (by_month(rows) if monthly else rows):
            writer.writerow([r["day"].strftime("%m-%Y" if monthly else "%d-%m-%Y"), r["total"], r["printed"],
                             r["handwritten"], r["ocr"], r["percent"]])
        t = totals(rows)
        writer.writerow(["TOTAL", t["total"], t["printed"], t["handwritten"], t["ocr"], t["percent"]])
    return Path(path)
