"""One image of a Phase 3 run: the OCR lines of the whole page -> the 20 Phase 3 fields -> a CSV row and an internal record.
(Phase 1 is in run_batch._process_phase1.)"""
from pathlib import Path

import app_config as cfg
import extractor
import phase3
import phases

HEADER_STEM = "00000000"   # the batch header image: not read; its row is blank except the batch and image numbers


def default_row(batch, image):
    """A row with the owner's defaults: city CTY (never blank), appear date 999999, the two appear boxes 0."""
    row = {name: "" for name in phases.PHASE3.columns}
    row.update(BatchNumber=batch, ImageNumber=image, ViolationCity=phase3.CITY_DEFAULT, AppearDate=phase3.NO_DATE,
               AppearInCourt="0", RespondToCitationBefore="0")
    return row


def _reread_time(results, lines, gray, recognize, record):
    """The appear time is often printed over an underline ("AT_08:30") and is cut short by the first reading ("AT_:30").
    When it is blank, or its hour lost a digit to the underline ("AT_0:30", "AT B:00"; owner 2026-12-23: 08:30 was keyed),
    the right part of that line is read again on its own, enlarged."""
    import re

    import cv2
    import numpy as np
    caption = phase3._find([l for l in lines if l.top < 0.30 * gray.shape[0]], ("APPEAR IN COURT AT", "IN COURT AT"))
    if caption is None:
        return
    short_hour = bool(re.search(r"AT[\W_]{0,3}[0-9B]?\s*:\s*\d{2}", caption.text.upper())) and not re.search(r"\d{2}\s*:\s*\d{2}", caption.text)
    if results["AppearInCourtAt"].value and not short_hour:
        return
    try:
        width = caption.right - caption.left
        x0, x1 = int(caption.left + 0.55 * width), int(min(gray.shape[1], caption.right + 0.08 * width))
        y0, y1 = int(max(0, caption.top - 4)), int(caption.bottom + 4)
        crop = gray[y0:y1, x0:x1]
        if crop.size == 0:
            return
        crop = cv2.resize(crop, None, fx=2, fy=2, interpolation=cv2.INTER_CUBIC)
        crop = cv2.copyMakeBorder(crop, 10, 10, 10, 10, cv2.BORDER_CONSTANT, value=255)
        text, score = recognize([np.repeat(crop[:, :, None], 3, axis=2)])[0]
        value = phase3.parse_time(text)
        results["AppearInCourtAt"].raw.append(text)
        if short_hour and not re.search(r"\d\s*:\s*\d{2}", text):
            value = ""   # the second reading found no hour digit at all: the first value stays
        if value and score >= extractor.MIN_SCORE:
            results["AppearInCourtAt"].value, results["AppearInCourtAt"].reason = value, ""
        record["time_reread"] = text
    except Exception as error:   # never stops the image
        record["warnings"].append(f"time_reread_error:{type(error).__name__}")


def process_image(read_tiff, path, batch, min_score=extractor.MIN_SCORE):
    """(csv row, internal record)."""
    image = Path(path).stem
    row = default_row(batch, image)
    if image == HEADER_STEM:   # batch header: no OCR, blank row (only the batch and image numbers), as in Phase 1
        row = {name: "" for name in phases.PHASE3.columns}
        row.update(BatchNumber=batch, ImageNumber=image)
        return row, {"image": Path(path).name, "document_type": "batch_header", "status": "ok",
                     "citation_log": "batch header (not read)", "warnings": [], "fields": {}, "raw_ocr": []}
    record = {"image": Path(path).name, "document_type": cfg.DOCUMENT_TYPE_DEFAULT, "status": "ok", "citation_log": "",
              "warnings": [], "fields": {}, "raw_ocr": [], "phase": "Phase 3"}
    try:
        candidates, page, *extra = read_tiff(path, only_needed="phase3")   # the top strip and the bottom block only
        if extra and extra[0].get("split"):
            record["page_split"] = extra[0]
        record["raw_ocr"] = candidates
        record["page_size"] = list(page)
        lines = [extractor.Line(c["text"], c["box"], c["recognition_score"]) for c in candidates
                ]
        import engine
        try:
            gray = engine.gray_of(path)[:, :, 0]
        except Exception:
            gray = None
            record["warnings"].append("page image not available: check boxes and signature use their defaults")
        results = phase3.extract(lines, page, gray)
        recognize = getattr(getattr(read_tiff, "__self__", None), "recognize", None)
        if gray is not None and recognize is not None:
            _reread_time(results, lines, gray, recognize, record)
        for name, result in results.items():
            row[name] = phase3.csv_value(name, result)
            record["fields"][name] = vars(result)
            if result.reason and result.reason not in ("date_not_found",):
                record["warnings"].append(f"{name}:{result.reason}")
    except Exception as error:   # the message may contain data, so only the type is kept
        record["status"] = f"error:{type(error).__name__}"
        row = default_row(batch, image)
    for name in phases.PHASE3.columns[2:]:
        row[name] = row[name].upper()
    # Phase 3 has no citation number: the window's log column shows the field warnings instead
    record["citation_log"] = "; ".join(record["warnings"])
    return row, record
