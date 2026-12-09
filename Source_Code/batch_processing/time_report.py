"""The OCR time report: one row per batch with the time the OCR took. Saved as a CSV (UTF-8 with BOM, opens in Excel)."""
import csv
import os
from pathlib import Path

COLUMNS = ("Batch", "Status", "Images", "Started", "Finished", "Minutes", "Seconds", "SecondsPerImage",
           "NeedLook", "Failed", "CSV")


def report_rows(summaries):
    rows = []
    for s in summaries:
        seconds = round((s["ended"] - s["started"]).total_seconds(), 1) if s.get("csv") else 0
        images = int(s.get("images", 0))
        rows.append({"Batch": s["batch"], "Status": s.get("status", ""), "Images": images,
                     "Started": f"{s['started']:%Y-%m-%d %H:%M:%S}", "Finished": f"{s['ended']:%Y-%m-%d %H:%M:%S}",
                     "Minutes": round(seconds / 60, 1), "Seconds": seconds,
                     "SecondsPerImage": round(seconds / images, 1) if images and seconds else "",
                     "NeedLook": s.get("need_look", 0), "Failed": s.get("failures", 0), "CSV": str(s.get("csv", ""))})
    if rows:   # a total line
        done = [r for r in rows if r["Seconds"]]
        total_seconds = round(sum(r["Seconds"] for r in done), 1)
        total_images = sum(r["Images"] for r in done)
        rows.append({"Batch": "TOTAL", "Status": f"{len(done)} of {len(rows)} batches read", "Images": total_images,
                     "Started": rows[0]["Started"], "Finished": rows[-1]["Finished"],
                     "Minutes": round(total_seconds / 60, 1), "Seconds": total_seconds,
                     "SecondsPerImage": round(total_seconds / total_images, 1) if total_images else "",
                     "NeedLook": sum(r["NeedLook"] for r in rows), "Failed": sum(r["Failed"] for r in rows), "CSV": ""})
    return rows


def _clock(seconds):
    seconds = int(round(seconds))
    return f"{seconds // 3600}:{seconds % 3600 // 60:02d}:{seconds % 60:02d}"


def summary_lines(summaries):
    """The calculated summary: images read, total time and average time per image (batches actually read)."""
    done = [r for r in report_rows(summaries) if r["Batch"] != "TOTAL" and r["Seconds"]]
    images = sum(r["Images"] for r in done)
    seconds = round(sum(r["Seconds"] for r in done), 1)
    average = round(seconds / images, 1) if images else 0
    return [("Batches read", len(done)), ("Total number of images", images),
            ("Total time taken (h:mm:ss)", _clock(seconds)), ("Total time taken (minutes)", round(seconds / 60, 1)),
            ("Average time per image (seconds)", average)]


def write_report(path, summaries):
    """Write the report (never into an existing file: a number is added). Returns the path written."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    final, n = path, 1
    while final.exists():
        n += 1
        final = path.with_name(f"{path.stem}_{n}{path.suffix}")
    temp = final.with_suffix(".tmp")
    with open(temp, "w", newline="", encoding="utf-8-sig") as handle:
        writer = csv.DictWriter(handle, fieldnames=COLUMNS)
        writer.writeheader()
        writer.writerows(report_rows(summaries))
        extra = csv.writer(handle)
        extra.writerow([])
        extra.writerow(["SUMMARY"])
        for label, value in summary_lines(summaries):
            extra.writerow([label, value])
    os.replace(temp, final)
    return final
