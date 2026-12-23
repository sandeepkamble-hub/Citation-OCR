"""Logic of the Accuracy Analysis application (no window code, so it can be tested).

It compares the OCR CSV with the QC Over CSV of the same batch. The QC person's value is taken as the correct one.
Nothing is changed: both CSVs and the images are only read.

Field level     : a field is correct when the OCR value is exactly the QC value (blank = blank counts as correct).
                  Field accuracy = correct images / compared images.  Average = the mean of the 21 field accuracies.
Character level : the number of single-character edits (insert, delete, change) needed to turn the OCR value into the
                  QC value. Character accuracy = 1 - edits / characters, where "characters" is, for every value, the
                  length of the longer of the two values. All blank = 100 %.
"""
import csv
import os
import sys
from pathlib import Path

SRC = Path(__file__).resolve().parents[1]
for _folder in ("core", "review_application"):
    if str(SRC / _folder) not in sys.path:
        sys.path.append(str(SRC / _folder))
import app_config as cfg  # noqa: E402,F401
import phases  # noqa: E402
import qc_batches as qb  # noqa: E402
import qc_core as qc  # noqa: E402

FIELDS = qc.EDITABLE                      # the 21 fields (BatchNumber and ImageNumber are not compared)
HEADER_STEM = "00000000"                  # the batch header image: no data, not part of the accuracy

# ---- the Final output text file (fixed length, no header): positions from CITATION_NEW_OUTPUT_Position_Final_2021.xlsx,
# sheet "Output Layout" (1-based, both ends included). The first record of every file is the batch header image
# 00000000.TIF (a shorter line): it is not a data record.
FINAL_RECORD_LENGTH = 1399
FINAL_LAYOUT = {
    "CitationNo": (19, 48), "DateOfViolation": (59, 64), "Time": (680, 683), "AMPM": (529, 529), "Sex": (485, 486),
    "Hair": (488, 490), "Eyes": (491, 493), "Height": (494, 496), "Weight": (497, 499), "Race": (487, 487),
    "Ethnicity": (941, 942), "YearOfVeh": (500, 501), "Make": (502, 508), "Model": (509, 511),
    "BodyStyle": (512, 513), "Color": (514, 519), "VehicleType": (943, 944), "Class": (935, 936),
    "Commercial": (1354, 1354),     # "Commercial Driver's License (Y/N)"; the file also has a COMM_HAZ flag at 482
}
FINAL_FIELDS = tuple(f for f in FIELDS if f in FINAL_LAYOUT)
NOT_IN_FINAL = tuple(f for f in FIELDS if f not in FINAL_LAYOUT)   # Traffic, NonTraffic: nothing to compare with

# Phase 3 fields in the same Final output record (same position sheet). Fields without a position in the sheet (Court
# Location, the three check boxes, Name / Address of the court) cannot be compared with the Final output.
FINAL_LAYOUT_PHASE3 = {
    "ViolationCity": (466, 471), "ViolationSt": (716, 727), "StreetType": (728, 729), "ViolationCrossSt": (730, 741),
    "CrossStreetType": (742, 743), "AppearDate": (380, 385), "AppearInCourtAt": (937, 940), "OfficerBadge": (650, 679),
    "OfficerLastName": (530, 649), "Area": (714, 715), "Division": (525, 526), "Details": (527, 528),
    "ToBeNotified": (1351, 1351), "Signature": (1352, 1352), "NightCourt": (1353, 1353),   # Signature added 2026-12-23
}
FINAL_LAYOUT_BY_PHASE = {phases.PHASE1.name: FINAL_LAYOUT, phases.PHASE3.name: FINAL_LAYOUT_PHASE3}


def _phase_of(phase):
    return phases.PHASE1 if phase is None else phases.get(phase) if isinstance(phase, str) else phase


def final_fields(phase=None):
    """The fields of the phase that have a position in the Final output record."""
    phase = _phase_of(phase)
    layout = FINAL_LAYOUT_BY_PHASE[phase.name]
    return tuple(f for f in phase.columns[2:] if f in layout)


def not_in_final(phase=None):
    phase = _phase_of(phase)
    return tuple(f for f in phase.columns[2:] if f not in FINAL_LAYOUT_BY_PHASE[phase.name])
REPORT_COLUMNS = ("Phase", "Batch", "Field", "ImagesCompared", "Correct", "Changed", "FieldAccuracyPercent",
                  "FieldAccuracyWhereAValueExistsPercent", "CharacterAccuracyPercent")


# ------------------------------------------------------------------ finding the two files
def find_qc_csvs(qc_root, phase=None):
    """{batch name: (date folder name, csv path)}: the newest date folder that holds <Batch>_QC_Over.csv.
    Phase 1: in <QC Over>\\<date>. Another phase: in <QC Over>\\<date>\\<phase folder>."""
    phase = phases.get(phase) if isinstance(phase, str) or phase is None else phase
    sub = "" if phase is phases.PHASE1 else phase.folder
    found = {}
    try:
        folders = sorted((d for d in Path(qc_root).iterdir() if d.is_dir()), key=lambda d: d.name)
    except OSError:
        return found
    for folder in folders:
        try:
            for path in (folder / sub).glob("*_QC_Over.csv"):
                found[path.stem[:-len("_QC_Over")]] = (folder.name, path)
        except OSError:
            continue
    return found


def final_batch_name(batch):
    """20261207_2506SC -> 2506SC (the Final output file has no date in its name)."""
    return batch.split("_")[-1]


def find_final_files(final_root):
    """{lower-case file stem: path} of the .txt files in the Final output folder."""
    try:
        return {p.stem.lower(): p for p in Path(final_root).iterdir() if p.is_file() and p.suffix.lower() == ".txt"}
    except OSError:
        return {}


def available_pairs(ocr_root, qc_root, images_root, final_root=None, phase=None, local_images=True):
    """One entry per batch that has an OCR CSV and/or a QC Over CSV of the phase. `ready` = both exist.
    Images are looked for in the images folder, and also directly under the Citations_new folder (<Batch> sub-folder).
    The Final output file (one per batch name, all phases in one record) is read with the phase's own positions."""
    phase = phases.get(phase) if isinstance(phase, str) or phase is None else phase
    ocr, qcs = qb.find_ocr_csvs(ocr_root, phase), find_qc_csvs(qc_root, phase)
    folders = dict(qb.find_image_folders(cfg.CITATIONS_ROOT)) if local_images else {}   # C:\Citations_new\<Batch> (local source only)
    folders.update(qb.find_image_folders(images_root))      # the chosen images folder wins
    finals = find_final_files(final_root if final_root is not None else cfg.FINAL_OUTPUT_DIR)
    entries = []
    for batch in sorted(set(ocr) | set(qcs), key=qb.natural_key):
        ocr_date, ocr_path = ocr.get(batch, ("", None))
        qc_date, qc_path = qcs.get(batch, ("", None))
        entries.append({"batch": batch, "ocr": ocr_path, "ocr_date": ocr_date, "qc": qc_path, "qc_date": qc_date,
                        "images": folders.get(batch), "ready": bool(ocr_path and qc_path),
                        "final": finals.get(final_batch_name(batch).lower()),
                        "ready_final": bool(ocr_path and finals.get(final_batch_name(batch).lower())),
                        "phase": phase.name})
    return entries


# ------------------------------------------------------------------ character level
def edit_distance(a, b):
    """The smallest number of single-character inserts, deletes and changes that turn a into b."""
    if a == b:
        return 0
    if not a or not b:
        return len(a) or len(b)
    previous = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        current = [i]
        for j, cb in enumerate(b, 1):
            current.append(min(previous[j] + 1, current[j - 1] + 1, previous[j - 1] + (ca != cb)))
        previous = current
    return previous[-1]


# ------------------------------------------------------------------ the Final output file
def read_final(path, batch, phase=None):
    """(rows, skipped): the data records of a Final output file as rows with the phase's columns (Phase 1: 23).
    `skipped` counts the lines that are the batch header record or not a full-length record. Fields the file does not
    hold stay blank."""
    phase = _phase_of(phase)
    layout = FINAL_LAYOUT_BY_PHASE[phase.name]
    try:
        text = Path(path).read_bytes().decode("latin-1")     # one byte = one character, so the positions hold
    except OSError:
        raise qc.QcError("The Final output file could not be read.") from None
    rows, skipped = [], 0
    for line in text.splitlines():
        image = Path(line[:12].strip()).stem
        if not line.strip():
            continue
        if image.lower() == HEADER_STEM or len(line) < FINAL_RECORD_LENGTH:
            skipped += 1
            continue
        row = {name: "" for name in (cfg.COLUMNS if phase is phases.PHASE1 else phase.columns)}
        row.update(BatchNumber=batch, ImageNumber=image)
        for field, (start, end) in layout.items():
            row[field] = line[start - 1:end].strip()
        rows.append(row)
    if not rows:
        raise qc.QcError("The Final output file has no data records of the expected length.")
    return rows, skipped


def final_compare_value(field, value, phase=None):
    """A value as it is compared with the Final output: upper case, cut to the Final output field width, and the
    'no value' forms made equal (date 999999 = blank; height / weight 000 = blank; Phase 3: Area / Division 99 = blank)."""
    phase = _phase_of(phase)
    text = (value or "").strip().upper()
    if field in ("DateOfViolation", "AppearDate") and text == cfg.NO_DATE:
        text = ""
    if field in ("Height", "Weight") and text == "000":
        text = ""
    if phase is phases.PHASE3 and field in ("Area", "Division") and text == "99":
        text = ""
    start, end = FINAL_LAYOUT_BY_PHASE[phase.name][field]
    return text[: end - start + 1].strip()


# ------------------------------------------------------------------ comparing
def _clean(value):
    return (value or "").strip()


def qc_compare_value(_field, value):
    return _clean(value)


def compare_batch(batch, ocr_rows, qc_rows, reviewed=None, fields=FIELDS, normalizer=qc_compare_value):
    """Compares one batch. `reviewed` (a set of image numbers) limits it to the images the QC person marked checked.

    Returns {"batch", "pairs": [{"batch", "image", "ocr": row, "qc": row, "changed": [fields]}],
             "skipped": {"header", "not_in_both", "not_checked"}}.
    """
    ocr_by = {r["ImageNumber"]: r for r in ocr_rows}
    qc_by = {r["ImageNumber"]: r for r in qc_rows}
    skipped = {"header": 0, "not_in_both": 0, "not_checked": 0}
    pairs = []
    for image in list(ocr_by) + [i for i in qc_by if i not in ocr_by]:
        if image.lower() == HEADER_STEM:
            skipped["header"] += 1
        elif image not in ocr_by or image not in qc_by:
            skipped["not_in_both"] += 1
        elif reviewed is not None and image not in reviewed:
            skipped["not_checked"] += 1
        else:
            o, q = ocr_by[image], qc_by[image]
            o_cmp = {f: normalizer(f, o[f]) for f in fields}
            q_cmp = {f: normalizer(f, q[f]) for f in fields}
            changed = [f for f in fields if o_cmp[f] != q_cmp[f]]
            pairs.append({"batch": batch, "image": image, "ocr": o, "qc": q, "changed": changed, "fields": fields,
                          "o_cmp": o_cmp, "q_cmp": q_cmp})
    return {"batch": batch, "pairs": pairs, "skipped": skipped}


def reviewed_images(path):
    """The set of image numbers marked checked in a QC progress file, or None when there is no such file."""
    if not Path(path).is_file():
        return None
    try:
        with open(path, newline="", encoding="utf-8-sig") as handle:
            return {r["ImageNumber"] for r in csv.DictReader(handle) if r.get("Reviewed") == "Y"}
    except (OSError, KeyError):
        return None


def load_pair(entry, only_checked=False, mode="qc"):
    """Reads the files of a batch entry (from available_pairs) and compares them. mode "qc": OCR CSV against the QC Over
    CSV. mode "final": OCR CSV against the Final output text file."""
    ocr_rows = qc.load_ocr_csv(entry["ocr"])
    if mode == "final":
        phase = _phase_of(entry.get("phase"))
        final_rows, header_lines = read_final(entry["final"], entry["batch"], phase)
        result = compare_batch(entry["batch"], ocr_rows, final_rows, fields=final_fields(phase),
                               normalizer=lambda field, value: final_compare_value(field, value, phase))
        result["skipped"]["header_records"] = header_lines
        return result
    qc_rows = qc.load_ocr_csv(entry["qc"])
    reviewed = None
    if only_checked:
        reviewed = reviewed_images(qc.qc_paths(Path(entry["qc"]).parent, entry["batch"])[2])
        if reviewed is None:
            raise qc.QcError(f"Batch {entry['batch']}: there is no QC progress file, so 'only checked images' "
                             "cannot be used.")
    return compare_batch(entry["batch"], ocr_rows, qc_rows, reviewed, fields=tuple(ocr_rows[0])[2:])   # the phase's own fields


# ------------------------------------------------------------------ accuracy
def _percent(part, whole):
    return round(100.0 * part / whole, 2) if whole else 100.0


def field_stats(pairs):
    """One dict per field: compared, correct, changed, with_value, edits, chars and the three accuracies (percent)."""
    stats = []
    fields = pairs[0]["fields"] if pairs else FIELDS
    for field in fields:
        compared = correct = with_value = with_value_correct = edits = chars = 0
        for pair in pairs:
            o, q = pair["o_cmp"][field], pair["q_cmp"][field]
            compared += 1
            same = o == q
            correct += same
            if o or q:
                with_value += 1
                with_value_correct += same
            edits += edit_distance(o, q)
            chars += max(len(o), len(q))
        stats.append({"field": field, "compared": compared, "correct": correct, "changed": compared - correct,
                      "with_value": with_value, "with_value_correct": with_value_correct, "edits": edits,
                      "chars": chars, "field_accuracy": _percent(correct, compared),
                      "value_accuracy": _percent(with_value_correct, with_value),
                      "char_accuracy": _percent(chars - edits, chars)})
    return stats


def summary(stats, pairs):
    """The headline numbers: averages over the 21 fields, plus pooled character accuracy and changed-image count."""
    if not stats:
        return {}
    chars, edits = sum(s["chars"] for s in stats), sum(s["edits"] for s in stats)
    return {"images": len(pairs), "changed_images": sum(1 for p in pairs if p["changed"]),
            "average_field_accuracy": round(sum(s["field_accuracy"] for s in stats) / len(stats), 2),
            "average_value_accuracy": round(sum(s["value_accuracy"] for s in stats) / len(stats), 2),
            "average_char_accuracy": round(sum(s["char_accuracy"] for s in stats) / len(stats), 2),
            "pooled_char_accuracy": _percent(chars - edits, chars),
            "changed_values": sum(s["changed"] for s in stats)}


def day_summary(pairs, day_of, start=None, end=None):
    """Accuracy day by day and for the whole date range (owner 2026-12-22).
    `day_of` = {batch: 'YYYY-MM-DD'} (the date of the batch's OCR CSV); start / end are optional dates (both included).
    Returns {'days': [{'day', 'images', 'stats', 'average'}] oldest first, 'range': {'images', 'stats', 'average'} or None}."""
    from datetime import datetime

    def in_range(text):
        if start is None and end is None:
            return True
        try:
            day = datetime.strptime(text, "%Y-%m-%d").date()
        except ValueError:
            return False
        return (start is None or day >= start) and (end is None or day <= end)

    groups = {}
    for pair in pairs:
        day = day_of.get(pair["batch"], "")
        if in_range(day):
            groups.setdefault(day, []).append(pair)

    def block(day, group):
        stats = field_stats(group)
        head = summary(stats, group)
        return {"day": day, "images": len(group), "batches": len({p["batch"] for p in group}), "stats": stats,
                "average": head["average_field_accuracy"], "char_average": head["average_char_accuracy"],
                "changed_images": head["changed_images"]}

    days = [block(day, groups[day]) for day in sorted(groups)]
    chosen = [p for day in sorted(groups) for p in groups[day]]
    return {"days": days, "range": block("", chosen) if chosen else None}


def select_pairs(pairs, only_changed):
    return [p for p in pairs if p["changed"]] if only_changed else list(pairs)


# ------------------------------------------------------------------ report file
def write_changes_report(path, pairs, other_name="Final output", phase=""):
    """A CSV of only the images that have a change: one line for every changed field of every such image, with the batch
    number, the image name, the field, the OCR value and the Final output (or QC) value. Never overwrites a file."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    final, n = path, 1
    while final.exists():
        n += 1
        final = path.with_name(f"{path.stem}_{n}{path.suffix}")
    temp = final.with_name(final.name + ".tmp")
    other_column = "FinalOutputValue" if other_name == "Final output" else "QCValue"
    with open(temp, "w", newline="", encoding="utf-8-sig") as handle:
        writer = csv.writer(handle)
        writer.writerow(["BatchNumber", "ImageName", "Field", "OCRValue", other_column, "Phase"])
        for pair in pairs:
            for field in pair["changed"]:
                writer.writerow([pair["batch"], pair["image"], field, pair["ocr"].get(field, ""), pair["qc"].get(field, ""), phase])
    os.replace(temp, final)
    return final


def write_report(path, stats_by_batch, total_stats, phase=""):
    """A CSV with the accuracy of every field for every batch, then for all of them together. Never overwrites."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    final, n = path, 1
    while final.exists():
        n += 1
        final = path.with_name(f"{path.stem}_{n}{path.suffix}")
    temp = final.with_name(final.name + ".tmp")

    def line(batch, s):
        return {"Phase": phase, "Batch": batch, "Field": s["field"], "ImagesCompared": s["compared"], "Correct": s["correct"],
                "Changed": s["changed"], "FieldAccuracyPercent": s["field_accuracy"],
                "FieldAccuracyWhereAValueExistsPercent": s["value_accuracy"],
                "CharacterAccuracyPercent": s["char_accuracy"]}

    def average(batch, stats):
        head = summary(stats, [])
        return {"Phase": phase, "Batch": batch, "Field": "AVERAGE OF ALL FIELDS",
                "FieldAccuracyPercent": head.get("average_field_accuracy", ""),
                "FieldAccuracyWhereAValueExistsPercent": head.get("average_value_accuracy", ""),
                "CharacterAccuracyPercent": head.get("average_char_accuracy", "")}

    with open(temp, "w", newline="", encoding="utf-8-sig") as handle:
        writer = csv.DictWriter(handle, fieldnames=REPORT_COLUMNS)
        writer.writeheader()
        for batch, stats in stats_by_batch.items():
            writer.writerows(line(batch, s) for s in stats)
            writer.writerow(average(batch, stats))
        if len(stats_by_batch) > 1:
            writer.writerows(line("ALL BATCHES", s) for s in total_stats)
            writer.writerow(average("ALL BATCHES", total_stats))
    os.replace(temp, final)
    return final
