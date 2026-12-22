"""Dashboard publisher: reads the Quality Check folder (read only) and writes the data file of the management dashboard page.

What it does, in plain words:
  * It looks at the Quality Check folder (OCR Output, Final Output, Volume) and works out the accuracy, speed and volume
    figures with the same code as the Quality Analysis program.
  * It writes `dashboard_data.js` (the figures) and keeps `dashboard_app.js` (the page's logic), `Citation_Quality_Dashboard.html`
    (the page management opens) and the logo in the output folder.
  * In watch mode it looks at the folder every minute and writes the data again only when a file has changed.
The page management opens never has to be sent again: it loads the logic and the figures from the output folder each time and
checks every 30 seconds. Citation images are not used and no personal data is written (only counts and percentages).
"""
import argparse
import hashlib
import json
import os
import shutil
import sys
import time
from datetime import datetime
from pathlib import Path

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
import accuracy_core as ac  # noqa: E402  (also puts the core and review_application folders on the path)
import app_config as cfg  # noqa: E402
import qc_core as qc  # noqa: E402
import speed_core as sp  # noqa: E402
import volume_core as vc  # noqa: E402

DATA_NAME, APP_NAME, PAGE_NAME, LOGO_NAME = "dashboard_data.js", "dashboard_app.js", "Citation_Quality_Dashboard.html", "prodocs_logo.jpg"
TARGET = 90


def asset(name):
    base = Path(getattr(sys, "_MEIPASS", HERE))
    return base / "assets" / name


def _stamp(path):
    try:
        info = os.stat(path)
        return [path.name, info.st_size, int(info.st_mtime)]
    except OSError:
        return [path.name, -1, -1]


def source_files(root):
    """The files the figures come from: OCR CSVs and time reports, Final output text files, the Volume Excel file."""
    root = Path(root)
    found = []
    try:
        found += [p for p in (root / "OCR Output").rglob("*.csv")]
        found += [p for p in (root / "Final Output").iterdir() if p.suffix.lower() == ".txt"]
        found += [p for p in (root / "Volume").iterdir() if p.suffix.lower() in (".xls", ".xlsx")]
    except OSError:
        pass
    return sorted(found)


def signature(root):
    """A short text that changes when any source file is added, removed or changed."""
    text = json.dumps([_stamp(p) for p in source_files(root)])
    return hashlib.md5(text.encode("utf-8")).hexdigest()


def quality_data(root, cache=None):
    """Per batch: the CSV day, the image count and, per field, [compared, correct, chars, edits] (Phase 1 against the Final output)."""
    cache = {} if cache is None else cache
    root = Path(root)
    entries = ac.available_pairs(root / "OCR Output", root / "QC Over", root / "__no_images__", root / "Final Output",
                                 phase=None, local_images=False)
    batches, problems, fields = [], [], None
    for entry in entries:
        if not entry["ready_final"]:
            continue
        key = (_stamp(entry["ocr"]), _stamp(entry["final"]))
        if cache.get(entry["batch"], (None,))[0] != key:
            try:
                result = ac.load_pair(entry, False, "final")
            except (qc.QcError, OSError, ValueError, KeyError) as error:
                problems.append(f"{entry['batch']}: {error}")
                continue
            pairs = result["pairs"]
            if not pairs:
                continue
            stats = ac.field_stats(pairs)
            cache[entry["batch"]] = (key, {"batch": entry["batch"], "day": entry["ocr_date"], "images": len(pairs),
                                           "changed_images": sum(1 for p in pairs if p["changed"]),
                                           "fields": [s["field"] for s in stats],
                                           "stats": [[s["compared"], s["correct"], s["chars"], s["edits"]] for s in stats]})
        batches.append(cache[entry["batch"]][1])
    for batch in batches:
        fields = fields or batch["fields"]
    good = [b for b in batches if b["fields"] == fields]
    for b in batches:
        if b["fields"] != fields:
            problems.append(f"{b['batch']}: its fields differ from the other batches and it is left out")
    return {"fields": fields or [], "batches": [{k: v for k, v in b.items() if k != "fields"} for b in good], "problems": problems}


def speed_data(root):
    rows, problems = sp.load_reports(Path(root) / "OCR Output")
    return {"rows": [{"batch": r["batch"], "started": r["started"].strftime("%Y-%m-%d %H:%M:%S"), "images": r["images"],
                      "minutes": r["minutes"], "seconds": r["seconds"], "per_image": r["per_image"],
                      "need_look": r["need_look"], "failed": r["failed"]} for r in rows],
            "problems": problems}


def volume_data(root):
    path = vc.find_file(Path(root) / "Volume")
    if path is None:
        return {"rows": [], "problem": "No Excel file was found in the Volume folder."}
    try:
        rows = vc.read_file(path)
    except (vc.VolumeError, OSError, ValueError) as error:
        return {"rows": [], "problem": str(error)}
    return {"rows": [{"day": r["day"].strftime("%Y-%m-%d"), "total": r["total"], "printed": r["printed"],
                      "handwritten": r["handwritten"], "ocr": r["ocr"]} for r in rows], "problem": ""}


def publish_assets(out):
    """Copy the page, its logic (with a version line on top) and the logo; returns the version of the logic."""
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    logic = asset(f"dashboard/{APP_NAME}").read_text(encoding="utf-8")
    version = hashlib.md5(logic.encode("utf-8")).hexdigest()[:12]
    _write_atomic(out / APP_NAME, f'window.CQA_APP_VERSION="{version}";\n{logic}')
    shutil.copyfile(asset(f"dashboard/{PAGE_NAME}"), out / PAGE_NAME)
    try:
        shutil.copyfile(asset(LOGO_NAME), out / LOGO_NAME)
    except OSError:
        pass
    return version


def _write_atomic(path, text):
    temp = path.with_name(path.name + ".tmp")
    temp.write_text(text, encoding="utf-8")
    os.replace(temp, path)


def publish(root, out, cache=None):
    """Write the page files and the data file. Returns the data that was written."""
    root, out = Path(root), Path(out)
    version = publish_assets(out)
    data = {"generated": datetime.now().strftime("%Y-%m-%d %H:%M:%S"), "app_version": version, "source": str(root),
            "target": TARGET, "signature": signature(root), "quality": quality_data(root, cache),
            "speed": speed_data(root), "volume": volume_data(root)}
    _write_atomic(out / DATA_NAME, "window.CQA_DATA = " + json.dumps(data, separators=(",", ":")) + ";\n")
    return data


def watch(root, out, interval=60, log=print, stop=lambda: False):
    """Write the data now, then again whenever a source file changes (checked every `interval` seconds)."""
    cache, last = {}, None
    while not stop():
        try:
            now = signature(root)
            if now != last:
                data = publish(root, out, cache)
                last = now
                log(f"{datetime.now():%H:%M:%S}  published: {len(data['quality']['batches'])} batches, "
                    f"{len(data['speed']['rows'])} speed rows, {len(data['volume']['rows'])} volume days")
        except Exception as error:   # a network hiccup must not stop the watcher
            log(f"{datetime.now():%H:%M:%S}  problem (will try again): {error}")
        for _ in range(int(interval)):
            if stop():
                break
            time.sleep(1)


def main(argv=None):
    parser = argparse.ArgumentParser(description="Publishes the management dashboard data of the Quality Check folder.")
    parser.add_argument("--root", default=str(cfg.CENTRAL_ROOT), help="the Quality Check folder (read only)")
    parser.add_argument("--out", default="", help="where the page and the data are written (default: <root>\\Dashboard)")
    parser.add_argument("--interval", type=int, default=60, help="seconds between two looks at the folder")
    parser.add_argument("--once", action="store_true", help="publish once and stop")
    args = parser.parse_args(argv)
    out = args.out or str(Path(args.root) / "Dashboard")
    print(f"Reading (read only): {args.root}\nWriting the page and data to: {out}")
    if args.once:
        data = publish(args.root, out)
        print(f"Published {data['generated']}: {len(data['quality']['batches'])} batches.")
        return 0
    print(f"Watching the folder every {args.interval} seconds. Keep this window open. Close it to stop.")
    try:
        watch(args.root, out, args.interval)
    except KeyboardInterrupt:
        pass
    return 0


if __name__ == "__main__":
    sys.exit(main())
