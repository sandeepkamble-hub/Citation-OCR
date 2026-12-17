"""Logic of the QC application (no window code, so it can be tested).

The OCR CSV and the TIFF images are only read. The reviewer's corrected copy is a separate file,
<QC Over folder>\\<BatchName>_QC_Over.csv, with the same 23 approved columns. Every changed value is also listed in
<BatchName>_QC_Over_changes.csv (image, field, OCR value, QC value).
"""
import csv
import os
import re
from datetime import datetime
from pathlib import Path

import app_config as cfg
import phases

EDITABLE = tuple(cfg.COLUMNS[2:])          # the 21 Phase 1 fields a reviewer may correct


def fields_of(phase):
    """The fields a reviewer may correct in a phase (a Phase object or its name): the CSV columns after the two ids."""
    return tuple((phases.get(phase) if isinstance(phase, str) else phase).columns[2:])
IMAGE_SUFFIXES = (".tif", ".tiff")


class QcError(Exception):
    """A message that can be shown to the reviewer."""


# ------------------------------------------------------------------ files
def load_ocr_csv(path):
    """The rows of an OCR CSV (list of dicts). Refuses a file that is not in the approved column format of a phase
    (Phase 1: 23 columns, Phase 3: 22 columns); the rows keep the columns of the file."""
    try:
        with open(path, newline="", encoding="utf-8-sig") as handle:
            reader = csv.DictReader(handle)
            header = tuple(reader.fieldnames or ())
            if not any(header == tuple(p.columns) for p in phases.BY_NAME.values()):
                raise QcError("This CSV does not have the approved columns of a phase (Phase 1: 23, Phase 3: 22), "
                              "so it cannot be reviewed here.")
            rows = [{name: row.get(name) or "" for name in header} for row in reader]
    except OSError as error:
        raise QcError(f"The CSV file could not be read ({type(error).__name__}).") from None
    if not rows:
        raise QcError("The CSV has no data rows.")
    return rows


def batch_name(rows, path):
    return rows[0]["BatchNumber"] or Path(path).stem


def image_index(folder):
    """{lower-case file stem: path} for the TIFF images directly inside a folder."""
    found = {}
    try:
        for entry in os.scandir(folder):
            if entry.is_file() and Path(entry.name).suffix.lower() in IMAGE_SUFFIXES:
                found[Path(entry.name).stem.lower()] = Path(entry.path)
    except OSError:
        raise QcError("The images folder could not be read.") from None
    return found


def find_image(index, image_number):
    return index.get(image_number.lower())


def qc_paths(qc_dir, batch):
    """(corrected CSV, change list, progress file) for a batch."""
    folder = Path(qc_dir)
    return (folder / f"{batch}_QC_Over.csv", folder / f"{batch}_QC_Over_changes.csv",
            folder / f"{batch}_QC_Over_progress.csv")


def start_rows(ocr_rows, qc_csv):
    """The working rows: a copy of the OCR rows, or a saved QC file for the same images (to continue earlier work)."""
    rows = [dict(r) for r in ocr_rows]
    if Path(qc_csv).is_file():
        try:
            saved = load_ocr_csv(qc_csv)
        except QcError:
            return rows, False
        if [r["ImageNumber"] for r in saved] == [r["ImageNumber"] for r in rows]:
            return saved, True
    return rows, False


def _write_atomic(path, header, rows):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_name(path.name + ".tmp")
    with open(temp, "w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=header)
        writer.writeheader()
        writer.writerows(rows)
    os.replace(temp, path)  # the old file is replaced only when the new one is complete


def diff_rows(ocr_rows, qc_rows):
    fields = tuple(ocr_rows[0])[2:] if ocr_rows else EDITABLE      # the fields of the file's own phase
    return [(o["ImageNumber"], name, o[name], q[name])
            for o, q in zip(ocr_rows, qc_rows) for name in fields if o[name] != q[name]]


def save_qc(qc_csv, changes_csv, ocr_rows, qc_rows):
    """Writes the QC CSV (all rows) and the change list. Returns the number of changed values."""
    _write_atomic(qc_csv, tuple(ocr_rows[0]) if ocr_rows else cfg.COLUMNS, qc_rows)
    changes = diff_rows(ocr_rows, qc_rows)
    _write_atomic(changes_csv, ("ImageNumber", "Field", "OCRValue", "QCValue"),
                  [dict(zip(("ImageNumber", "Field", "OCRValue", "QCValue"), c)) for c in changes])
    return len(changes)


# ------------------------------------------------------------------ progress (reviewed records, exceptions)
PROGRESS_COLUMNS = ("ImageNumber", "Reviewed", "ReviewedAt")


def load_progress(path, image_numbers):
    """{image number: {"reviewed": bool, "at": text}} (empty entries for new images)."""
    state = {n: {"reviewed": False, "at": ""} for n in image_numbers}
    if Path(path).is_file():
        try:
            with open(path, newline="", encoding="utf-8-sig") as handle:
                for row in csv.DictReader(handle):
                    if row.get("ImageNumber") in state:
                        state[row["ImageNumber"]] = {"reviewed": row.get("Reviewed") == "Y",
                                                     "at": row.get("ReviewedAt", "")}
        except OSError:
            pass
    return state


def save_progress(path, state):
    _write_atomic(path, PROGRESS_COLUMNS, [
        {"ImageNumber": n, "Reviewed": "Y" if v["reviewed"] else "", "ReviewedAt": v["at"]}
        for n, v in state.items()])


def tree_groups(image_numbers):
    """[(group name, [positions])] for the image tree: SAMPLE_1_3 belongs to group SAMPLE_1, and so on."""
    groups = {}
    for position, name in enumerate(image_numbers):
        match = re.fullmatch(r"(.+)_(\d+)", name)
        groups.setdefault(match.group(1) if match else "Images", []).append(position)
    return list(groups.items())
