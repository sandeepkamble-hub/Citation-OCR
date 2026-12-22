"""Speed analysis: reads the OCR_Time_Report CSV files the OCR program writes (read only) and works out the speed.

One report row per batch: Batch, Status, Images, Started, Finished, Minutes, Seconds, SecondsPerImage, NeedLook, Failed, CSV.
A report also has a TOTAL line and a SUMMARY block; they are ignored here (the totals are worked out again from the batches).
If the same batch is in more than one report, the newest run is used.
"""
import csv
from datetime import date, datetime
from pathlib import Path

REPORT_NAME = "OCR_Time_Report"
DATE_FORMATS = ("%d-%m-%Y", "%d/%m/%Y", "%Y-%m-%d")


def parse_date(text):
    """'19-12-2026' (also 19/12/2026 and 2026-12-19) -> date. Blank -> None. Anything else raises ValueError."""
    text = (text or "").strip()
    if not text:
        return None
    for form in DATE_FORMATS:
        try:
            return datetime.strptime(text, form).date()
        except ValueError:
            continue
    raise ValueError(f"'{text}' is not a date. Use dd-mm-yyyy, for example 19-12-2026.")


def in_range(day, start, end):
    """True when the date `day` is inside the optional [start, end] range (both ends included)."""
    if start is None and end is None:
        return True
    if day is None:
        return False
    return (start is None or day >= start) and (end is None or day <= end)


def find_reports(folder):
    """All OCR_Time_Report*.csv files in the folder and the folders below it (the OCR Output folder)."""
    try:
        return sorted(p for p in Path(folder).rglob("*.csv") if REPORT_NAME in p.stem)
    except OSError:
        return []


def _number(text, cast=float):
    try:
        return cast(float(str(text).strip()))
    except (TypeError, ValueError):
        return cast(0)


def _time(text):
    try:
        return datetime.strptime(str(text).strip(), "%Y-%m-%d %H:%M:%S")
    except ValueError:
        return None


def read_report(path):
    """The batch rows of one report file."""
    rows = []
    with open(path, newline="", encoding="utf-8-sig") as handle:
        for record in csv.DictReader(handle):
            batch = (record.get("Batch") or "").strip()
            started = _time(record.get("Started"))
            if not batch or batch.upper() in ("TOTAL", "SUMMARY") or started is None:
                continue          # the TOTAL line and the SUMMARY block
            seconds = _number(record.get("Seconds"))
            images = _number(record.get("Images"), int)
            rows.append({"batch": batch, "status": (record.get("Status") or "").strip(), "images": images,
                         "started": started, "finished": _time(record.get("Finished")),
                         "minutes": _number(record.get("Minutes")), "seconds": seconds,
                         "per_image": _number(record.get("SecondsPerImage")) or (round(seconds / images, 1) if images else 0.0),
                         "need_look": _number(record.get("NeedLook"), int), "failed": _number(record.get("Failed"), int),
                         "report": Path(path).name})
    return rows


def load_reports(folder):
    """(rows, problems): every batch once (newest run), newest batch first, and the report files that could not be read."""
    newest, problems = {}, []
    for path in find_reports(folder):
        try:
            rows = read_report(path)
        except (OSError, csv.Error, UnicodeDecodeError) as error:
            problems.append(f"{path.name}: {error}")
            continue
        for row in rows:
            old = newest.get(row["batch"])
            if old is None or row["started"] >= old["started"]:
                newest[row["batch"]] = row
    return sorted(newest.values(), key=lambda r: r["started"], reverse=True), problems


def filter_rows(rows, start=None, end=None):
    return [r for r in rows if in_range(r["started"].date(), start, end)]


def summary(rows):
    images = sum(r["images"] for r in rows)
    seconds = sum(r["seconds"] for r in rows)
    return {"batches": len(rows), "images": images, "total_minutes": round(seconds / 60, 1),
            "per_image": round(seconds / images, 1) if images else 0.0,
            "need_look": sum(r["need_look"] for r in rows), "failed": sum(r["failed"] for r in rows)}


def per_day(rows):
    """One row per day (the date the batch was started), newest day first."""
    days = {}
    for r in rows:
        d = days.setdefault(r["started"].date(), {"day": r["started"].date(), "batches": 0, "images": 0, "seconds": 0.0,
                                                   "need_look": 0, "failed": 0})
        d["batches"] += 1
        d["images"] += r["images"]
        d["seconds"] += r["seconds"]
        d["need_look"] += r["need_look"]
        d["failed"] += r["failed"]
    result = []
    for d in sorted(days.values(), key=lambda x: x["day"], reverse=True):
        d["minutes"] = round(d["seconds"] / 60, 1)
        d["per_image"] = round(d["seconds"] / d["images"], 1) if d["images"] else 0.0
        result.append(d)
    return result


def averages(rows):
    """Average per batch and the overall seconds per image."""
    s = summary(rows)
    n = s["batches"]
    return {"images": round(s["images"] / n) if n else 0, "minutes": round(s["total_minutes"] / n, 1) if n else 0.0,
            "per_image": s["per_image"]}


def day_averages(days):
    """Average per day (days = the result of per_day) and the overall seconds per image."""
    n = len(days)
    images = sum(d["images"] for d in days)
    seconds = sum(d["seconds"] for d in days)
    return {"batches": round(sum(d["batches"] for d in days) / n, 1) if n else 0.0, "images": round(images / n) if n else 0,
            "minutes": round(seconds / 60 / n, 1) if n else 0.0, "per_image": round(seconds / images, 1) if images else 0.0}


def insights(rows, daily_images=5000):
    """Plain sentences about the speed of the chosen batches."""
    if not rows:
        return []
    s = summary(rows)
    fast, slow = min(rows, key=lambda r: r["per_image"]), max(rows, key=lambda r: r["per_image"])
    lines = [f"On average one image takes {s['per_image']} seconds ({3600 / s['per_image']:.0f} images per hour)."
             if s["per_image"] else "The average time per image could not be worked out."]
    if len(rows) > 1:
        lines.append(f"Fastest batch: {fast['batch']} ({fast['per_image']} s per image). "
                     f"Slowest batch: {slow['batch']} ({slow['per_image']} s per image).")
    days = per_day(rows)
    if len(days) > 1 and days[-1]["per_image"] and days[0]["per_image"]:
        first, last = days[-1], days[0]           # per_day is newest first
        change = 100.0 * (last["per_image"] - first["per_image"]) / first["per_image"]
        lines.append(f"From {first['day']:%d-%m-%Y} ({first['per_image']} s per image) to {last['day']:%d-%m-%Y} "
                     f"({last['per_image']} s per image) the speed became {abs(change):.0f}% "
                     + ("faster." if change < 0 else "slower." if change > 0 else "the same."))
    if s["per_image"]:
        lines.append(f"At this speed {daily_images:,} images need about {daily_images * s['per_image'] / 3600:.1f} hours "
                     f"on one PC, and one PC reads about {8 * 3600 / s['per_image']:,.0f} images in 8 hours.")
    if s["images"]:
        lines.append(f"{s['need_look']:,} of {s['images']:,} images ({100.0 * s['need_look'] / s['images']:.1f}%) were marked "
                     "'need a look' (a value could not be read well)."
                     + (f" The most are in {max(rows, key=lambda r: r['need_look'])['batch']}." if s["need_look"] else ""))
    if s["failed"]:
        lines.append(f"{s['failed']:,} image(s) failed to be read.")
    return lines


def write_report(path, rows, by_day=False):
    """Save what is shown as a CSV (UTF-8 with BOM)."""
    with open(path, "w", newline="", encoding="utf-8-sig") as handle:
        writer = csv.writer(handle)
        if by_day:
            writer.writerow(["Date", "Batches", "Images", "Minutes", "SecondsPerImage", "NeedLook", "Failed"])
            for d in per_day(rows):
                writer.writerow([d["day"].strftime("%d-%m-%Y"), d["batches"], d["images"], d["minutes"], d["per_image"],
                                 d["need_look"], d["failed"]])
        else:
            writer.writerow(["Batch", "Started", "Images", "Minutes", "SecondsPerImage", "NeedLook", "Failed"])
            for r in rows:
                writer.writerow([r["batch"], r["started"].strftime("%Y-%m-%d %H:%M:%S"), r["images"], r["minutes"],
                                 r["per_image"], r["need_look"], r["failed"]])
        total = summary(rows)
        writer.writerow([])
        writer.writerow(["TOTAL", "", total["images"], total["total_minutes"], total["per_image"], total["need_look"],
                         total["failed"]])
    return Path(path)


def today():
    return date.today()
