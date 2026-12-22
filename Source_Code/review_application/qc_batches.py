"""Finding what can be checked: batches with an OCR CSV, their images, earlier QC work, and the OCR details (boxes).

Shared folder layout (C:\\Citations_new):
    Images\\<Batch>\\*.TIF               the batch images
    OCR Output\\<date>\\Phase 1\\<Batch>_Phase 1.csv      the OCR CSV (the newest date folder is used)
    QC Over\\<date>\\<Batch>_QC_Over.csv the corrected CSV (today's date folder; earlier work is continued)
    Logs\\<Batch>_<time>\\internal       the OCR details, used to mark where a value was read on the image
"""
import json
import re
from datetime import datetime
from pathlib import Path

import app_config as cfg
import phases
import qc_core as qc

DATE_FOLDER = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def natural_key(name):
    return [int(p) if p.isdigit() else p.lower() for p in re.split(r"(\d+)", name)]


def _plain_batch(stem, suffix=None):
    """20261207_2506SC_Phase 1 -> 20261207_2506SC (the OCR CSV name carries the phase, the batch name does not)."""
    suffix = suffix or cfg.CSV_PHASE_SUFFIX
    return stem[:-len(suffix)] if stem.lower().endswith(suffix.lower()) else stem


def find_ocr_csvs(ocr_root, phase=None):
    """{batch name: (date folder name, csv path)}: the newest date folder that holds the batch's CSV of the phase.
    Phase 1 (the default) also finds older CSVs directly in a date folder; another phase only <date>\\<phase folder>."""
    phase = phases.get(phase) if isinstance(phase, str) or phase is None else phase
    found = {}
    root = Path(ocr_root)
    try:
        folders = sorted((d for d in root.iterdir() if d.is_dir()), key=lambda d: d.name)   # oldest first
        loose = [p for p in root.glob("*.csv") if not p.stem.endswith("_QC_Over") and "Time_Report" not in p.stem]
    except OSError:
        return found
    for csv_path in loose:   # the central folder keeps the CSVs directly in "OCR Output" (no date or phase folder)
        has_phase = "_phase " in csv_path.stem.lower()
        if csv_path.stem.lower().endswith(phase.suffix.lower()) or (phase is phases.PHASE1 and not has_phase):
            try:
                day = datetime.fromtimestamp(csv_path.stat().st_mtime).strftime("%Y-%m-%d")
            except OSError:
                day = ""
            found[_plain_batch(csv_path.stem, phase.suffix)] = (day, csv_path)
    for folder in folders:
        try:
            # Phase 1 CSVs are in <date>\Phase 1 (owner 2026-12-16); older ones are directly in the date folder
            own = [*folder.glob("*.csv"), *(folder / phase.folder).glob("*.csv")] if phase is phases.PHASE1 \
                else list((folder / phase.folder).glob("*.csv"))
            for csv_path in own:
                if not csv_path.stem.endswith(("_QC_Over", "_Time_Report")) and "OCR_Time_Report" not in csv_path.stem:
                    found[_plain_batch(csv_path.stem, phase.suffix)] = (folder.name, csv_path)   # a newer folder replaces an older one
        except OSError:
            continue
    return found


def find_image_folders(images_root):
    """{batch name: folder}: the sub-folders of the images folder that hold TIFFs (or the folder itself)."""
    root = Path(images_root)
    found = {}
    try:
        if any(p.suffix.lower() in qc.IMAGE_SUFFIXES for p in root.iterdir() if p.is_file()):
            found[root.name] = root
        for folder in root.iterdir():
            if folder.is_dir() and any(p.suffix.lower() in qc.IMAGE_SUFFIXES for p in folder.iterdir() if p.is_file()):
                found[folder.name] = folder
    except OSError:
        pass
    return found


def qc_dir_for(qc_root, batch, today=None, phase=None):
    """Where this batch's QC files go: the date folder of earlier QC work on it, else today's date folder.
    Phase 1: <QC Over>\\<date>. Another phase: <QC Over>\\<date>\\<phase folder> (its own files, so a batch can be
    checked in each phase without one overwriting the other)."""
    phase = phases.get(phase) if isinstance(phase, str) or phase is None else phase
    sub = "" if phase is phases.PHASE1 else phase.folder
    root = Path(qc_root)
    try:
        for folder in sorted((d for d in root.iterdir() if d.is_dir() and DATE_FOLDER.match(d.name)),
                             key=lambda d: d.name, reverse=True):
            if qc.qc_paths(folder / sub, batch)[0].is_file():
                return folder / sub
    except OSError:
        pass
    return root / (today or datetime.now()).strftime("%Y-%m-%d") / sub


def qc_status(qc_root, batch, phase=None):
    """'Not started', 'In progress (n of N checked)' or 'Done'."""
    folder = qc_dir_for(qc_root, batch, phase=phase)
    progress = qc.qc_paths(folder, batch)[2]
    if not qc.qc_paths(folder, batch)[0].is_file():
        return "Not started"
    try:
        import csv
        with open(progress, newline="", encoding="utf-8-sig") as handle:
            rows = list(csv.DictReader(handle))
    except OSError:
        return "In progress"
    done = sum(r.get("Reviewed") == "Y" for r in rows)
    return "Done" if rows and done >= len(rows) else f"In progress ({done} of {len(rows)} checked)"


def available_batches(ocr_root, images_root, qc_root, phase=None):
    """One entry per batch that has an OCR CSV (of the phase) or an image folder, in serial order. `ready` = both exist."""
    csvs, folders = find_ocr_csvs(ocr_root, phase), find_image_folders(images_root)
    entries = []
    for batch in sorted(set(csvs) | set(folders), key=natural_key):
        csv_date, csv_path = csvs.get(batch, ("", None))
        images = folders.get(batch)
        entries.append({"batch": batch, "csv": csv_path, "date": csv_date, "images": images,
                        "ready": bool(csv_path and images),
                        "status": qc_status(qc_root, batch, phase) if csv_path else ""})
    return entries


# ---- OCR details: where on the image a value was read
def find_details_dir(log_dir, batch):
    """The newest OCR details folder (Logs/<batch>_<time>/internal) of a batch, or None."""
    try:
        runs = sorted((d for d in Path(log_dir).iterdir() if d.is_dir() and d.name.startswith(batch + "_")
                       and (d / "internal").is_dir()), key=lambda d: d.name)
    except OSError:
        return None
    return runs[-1] / "internal" if runs else None


def load_details(details_dir, image_number):
    if not details_dir:
        return None
    try:
        with open(Path(details_dir) / f"{image_number}.json", encoding="utf-8") as handle:
            return json.load(handle)
    except (OSError, ValueError):
        return None


def _rectangle(box):
    xs, ys = [p[0] for p in box], [p[1] for p in box]
    return (min(xs), min(ys), max(xs), max(ys))


def field_rectangles(details, field, value):
    """[(left, top, right, bottom)] in image pixels of the OCR line(s) the OCR value was taken from."""
    if not details or not value:
        return []
    result = details.get("fields", {}).get(field)
    if not result:
        return []
    lines = details.get("raw_ocr", [])
    found = []
    for candidate in result.get("candidates", []):
        if candidate.get("rule") or str(candidate.get("value", "")).upper() != value.upper():
            continue
        box = candidate.get("box")
        if not box:   # older records only kept the line text
            box = next((line["box"] for line in lines if line.get("text") == candidate.get("line_text")), None)
        if box:
            rect = _rectangle(box)
            if rect not in found:
                found.append(rect)
    return found
