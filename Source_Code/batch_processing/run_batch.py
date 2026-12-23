"""Processes one batch folder of TIFFs into one CSV. Plan only unless --execute is given.

Every TIFF is read on its own and always gets exactly one CSV row. A TIFF that fails keeps its ID columns,
DateOfViolation 999999 and blank other cells. Raw OCR and extraction details go to local internal files
(personal data: keep on this PC). The screen and log show counts and image names only.
"""
import argparse
import json
import re
import sys
import time
from datetime import datetime
from pathlib import Path

sys.dont_write_bytecode = True
SRC = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(SRC / sub) for sub in ("core", "ocr_engine", "image_processing", "field_extraction", "validation",
                                         "batch_processing")]
import app_config as cfg  # noqa: E402
import csv_writer  # noqa: E402
import extractor  # noqa: E402
import section  # noqa: E402
import checks  # noqa: E402
import code_lists  # noqa: E402
import normalization as norm  # noqa: E402
import phases  # noqa: E402


# Stop / resume (owner 2026-12-18): the window clears this event to pause; the image being read is finished first,
# then the loop waits here until it is set again. Nothing is lost or re-read.
import threading  # noqa: E402
run_gate = threading.Event()
run_gate.set()


def natural_key(name):
    """Serial order: SAMPLE_1_2 before SAMPLE_1_10 (numbers compare as numbers)."""
    return [int(part) if part.isdigit() else part.lower() for part in re.split(r"(\d+)", name)]


def list_tiffs(batch_dir):
    names = [p.name for p in Path(batch_dir).iterdir() if p.is_file() and p.suffix.lower() in (".tif", ".tiff")]
    return sorted(names, key=natural_key)


HEADER_STEM = "00000000"   # every batch has a header image 00000000.tif: it is not read, its row is blank


def find_batches(root):
    """The batch folders to read, in serial order. A folder holding TIFFs is itself a batch; otherwise every
    sub-folder that holds TIFFs is one batch (folder 1, then 2, then 3 ...)."""
    root = Path(root)
    batches = [root] if list_tiffs(root) else []
    subfolders = sorted((p for p in root.iterdir() if p.is_dir()), key=lambda p: natural_key(p.name))
    return batches + [p for p in subfolders if list_tiffs(p)]


def find_batches_deep(root, depth=3):
    """Like find_batches, but also looks inside sub-folders of sub-folders (up to `depth` levels), for a folder such as
    Images\\test_Phase 3\\20261221_2720SC. A folder that holds TIFFs is a batch and is not searched further."""
    root = Path(root)
    if list_tiffs(root):
        return [root]
    found = []
    if depth > 0:
        for sub in sorted((p for p in root.iterdir() if p.is_dir()), key=lambda p: natural_key(p.name)):
            found += find_batches_deep(sub, depth - 1)
    return found


def blank_row(batch, image, phase="Phase 1"):
    ph = phases.get(phase)
    row = {name: "" for name in ph.columns}
    row.update(BatchNumber=batch, ImageNumber=image)
    if ph.no_date_field:
        row[ph.no_date_field] = cfg.NO_DATE
    return row


def commercial_result(path, lines):
    """Commercial from the Y / N check boxes: Y when only Y is checked, else N; blank when the boxes are not found (owner rule, 2026-12-10)."""
    import checkbox
    import engine
    try:
        value, detail = checkbox.read_commercial(engine.gray_of(path)[:, :, 0], lines)
    except Exception as error:   # a failed box reading never stops the image: Commercial stays blank
        return extractor.Result("", f"checkbox_error:{type(error).__name__}")
    return extractor.Result(value, "" if detail else "checkbox_layout_not_found", [], bool(detail), [dict(detail)])


def ampm_result(path, lines, current):
    """AM / PM from the two check boxes: A when only AM is ticked, P when only PM is (2026-12-14). A clear box reading wins
    over the text (a stray "P" is often read from other text); when the boxes give nothing the text result is kept."""
    import checkbox
    import engine
    try:
        value, detail = checkbox.read_ampm(engine.gray_of(path)[:, :, 0], lines)
    except Exception:   # never stops the image
        return current
    return extractor.Result(value, "", [], True, [dict(detail)]) if value else current


def reread_blank_boxes(read_tiff, path, results, lines, page, min_score, record):
    """Blank fields whose caption was found: read their box again without specks (cell_reread). Only with the real
    engine (a reader that can recognize a cut-out image); a failure here never stops the image."""
    recognize = getattr(getattr(read_tiff, "__self__", None), "recognize", None)
    if recognize is None:
        return
    import cell_reread
    import engine
    try:
        done = cell_reread.fill_blanks(results, lines, page, engine.gray_of(path)[:, :, 0], recognize, min_score)
    except Exception as error:   # the message may contain data, so only the type is kept
        record["warnings"].append(f"cell_reread_error:{type(error).__name__}")
        return
    if done:
        record["cell_reread"] = done   # field: text read the second time; internal only


def process_image(read_tiff, path, batch, min_score=extractor.MIN_SCORE, hand=None, phase="Phase 1"):
    """(csv row, internal record). read_tiff(path) -> (candidate dicts, (width, height)[, info]).
    phase chooses the fields that are read: "Phase 1" (default) or "Phase 3"."""
    if phase == "Phase 3":
        import phase3_step
        return phase3_step.process_image(read_tiff, path, batch, min_score)
    return _process_phase1(read_tiff, path, batch, min_score, hand)


def _process_phase1(read_tiff, path, batch, min_score, hand):
    image = Path(path).stem
    row = blank_row(batch, image)
    if image == HEADER_STEM:   # batch header: no OCR, blank row (only the batch and image numbers)
        row.update(DateOfViolation="")
        return row, {"image": Path(path).name, "document_type": "batch_header", "status": "ok",
                     "citation_log": "batch header (not read)", "warnings": [], "fields": {}, "raw_ocr": []}
    record = {"image": Path(path).name, "document_type": cfg.DOCUMENT_TYPE_DEFAULT, "status": "ok",
              "citation_log": "", "warnings": [], "fields": {}, "raw_ocr": []}
    try:
        candidates, page, *extra = read_tiff(path)          # a reader may add a third value: facts about the page
        if extra and extra[0].get("split"):
            record["page_split"] = extra[0]                  # a two-part page: only the left part was read
        record["raw_ocr"] = candidates
        record["page_size"] = list(page)
        lines = [extractor.Line(c["text"], c["box"], c["recognition_score"]) for c in candidates]
        inside, info = section.section_lines(lines, page[1])
        record["section"] = info
        record["warnings"] += info["warnings"]
        results, _ = extractor.extract(inside, page, min_score)            # the 20 fields: only inside the section
        citation, code = extractor.extract(lines, page, min_score)         # the citation number: the whole page
        results["CitationNo"] = citation["CitationNo"]
        results["Commercial"] = commercial_result(path, lines)   # the Y / N check boxes (CHP 215 and Montebello layouts)
        results["AMPM"] = ampm_result(path, lines, results["AMPM"])   # the AM / PM check boxes, when the text gave nothing
        if hand is not None:   # handwritten forms: read the filled-in boxes with the local handwriting model
            import handwriting_step
            handwriting_step.apply(path, results, info, hand, record)
        changes = code_lists.apply(results)   # Hair, Eyes, Make, Model, BodyStyle, Color: valid codes of the master list
        if changes:
            record["code_conversion"] = changes   # [written value, code]; internal only
        reread_blank_boxes(read_tiff, path, results, inside, page, min_score, record)
        moved = code_lists.cross_fill(results)   # a Make / Model / Body Style value written in the wrong box
        if moved:
            record.setdefault("code_conversion", {}).update(moved)
        violation = results["DateOfViolation"]
        fixed = norm.not_future_year(violation.value) if violation.value else ""
        if fixed != violation.value:   # the date of violation only (owner 2026-12-21)
            record.setdefault("code_conversion", {})["DateOfViolation"] = [violation.value, fixed]
            violation.value = fixed
        record["citation_log"] = code
        if code in ("mismatch_used_top", "extraction_failed"):
            record["warnings"].append(f"citation:{code}")
        for name, result in results.items():
            row[name] = extractor.csv_value(name, result)
            record["fields"][name] = vars(result)
            if result.note:
                record["warnings"].append(f"{name}:{result.note}")
    except Exception as error:  # the message may contain data, so only the type is kept
        record["status"] = f"error:{type(error).__name__}"
        row = blank_row(batch, image)
    for name in cfg.COLUMNS[2:]:   # all data in upper case (batch and image numbers keep the folder / file names)
        row[name] = row[name].upper()
    return row, record


_worker_engine = None


def _worker_init():
    """Runs once in each worker process: its own OCR engine, one CPU thread."""
    global _worker_engine
    import engine
    _worker_engine = engine.OcrEngine(threads=1)


def _worker_process(job):
    path, batch, min_score, phase = job
    return process_image(_worker_engine.read_tiff, path, batch, min_score, phase=phase)


def run_batch(batch_dir, read_tiff, csv_dir, internal_dir, log_path, min_score=extractor.MIN_SCORE, limit=0,
              progress=None, hand=None, workers=1, phase="Phase 1"):
    batch_dir = Path(batch_dir)
    batch = batch_dir.name
    names = list_tiffs(batch_dir)[: limit or None]
    hashes_before = {n: _hash(batch_dir / n) for n in names}
    internal_dir = Path(internal_dir)
    internal_dir.mkdir(parents=True, exist_ok=True)
    rows, failures, need_look, start = [], 0, 0, time.perf_counter()
    log = open(log_path, "x", encoding="utf-8")
    try:
        pool = None
        if workers > 1 and hand is None:   # several images at the same time, each worker with its own engine
            from concurrent.futures import ProcessPoolExecutor
            pool = ProcessPoolExecutor(max_workers=workers, initializer=_worker_init)
            results = pool.map(_worker_process, [(batch_dir / name, batch, min_score, phase) for name in names])
        for n, name in enumerate(names, 1):
            run_gate.wait()   # paused by the Stop button until Resume
            t0 = time.perf_counter()
            if pool is not None:
                row, record = next(results)   # in file order, whichever worker finished it
            else:
                if n < len(names):
                    _prefetch(batch_dir / names[n])   # load the next image while this one is read
                row, record = process_image(read_tiff, batch_dir / name, batch, min_score, hand, phase)
            rows.append(row)
            failures += record["status"] != "ok"
            need_look += record["status"] != "ok" or bool(record["warnings"])
            with open(internal_dir / f"{Path(name).stem}.json", "x", encoding="utf-8") as handle:
                json.dump(record, handle, ensure_ascii=False, indent=1)
            line = f"{datetime.now():%H:%M:%S} {name} {record['status']} {time.perf_counter() - t0:.1f}s " \
                   f"citation={record['citation_log'] or '-'} warnings={len(record['warnings'])}"
            log.write(line + "\n")
            log.flush()
            print(f"[{n}/{len(names)}] {line}")
            if progress:
                progress(n, len(names), name, record["status"], record["citation_log"], list(record["warnings"]))
    finally:
        log.close()
        if pool is not None:
            pool.shutdown(wait=True, cancel_futures=True)
    csv_path = Path(csv_dir) / csv_file_name(batch, phase)
    csv_writer.write_batch_csv(csv_path, rows, phases.get(phase).columns)
    hashes_after = {n: _hash(batch_dir / n) for n in names}
    problems = checks.check_batch(csv_path, names, hashes_before, hashes_after, phases.get(phase).columns)
    return {"csv": csv_path, "images": len(names), "failures": failures, "need_look": need_look, "problems": problems,
            "seconds": round(time.perf_counter() - start, 1)}


def _prefetch(path):
    """Start loading the next image in the background (never an error: the normal read will report any problem)."""
    try:
        import engine
        engine.prefetch(path)
    except Exception:
        pass


def _hash(path):
    import engine
    return engine.sha256_of(path)


def phase_folder(root, when=None, phase="Phase 1"):
    """<root>/<YYYY-MM-DD>/<phase>: the folder the CSV files (and the time report) of one phase are saved in."""
    return dated_folder(root, when) / phases.get(phase).folder


def csv_file_name(batch, phase="Phase 1"):
    """<BatchName>_Phase 1.csv (the BatchNumber column still holds the plain batch folder name)."""
    return f"{batch}{phases.get(phase).suffix}.csv"


def dated_folder(root, when=None):
    """<root>/<YYYY-MM-DD>: the folder a day's CSV files are saved in."""
    return Path(root) / (when or datetime.now()).strftime(cfg.DATE_FOLDER_FORMAT)


def make_reader(enabled):
    """The local handwriting reader when the handwriting step is switched on (None = off, or not installed)."""
    if not enabled:
        return None
    import handwriting
    reader = handwriting.HandwritingReader()
    if not reader.available():
        print(f"STOPPED: the handwriting model was not found in {reader.model_dir}.")
        return None
    return reader


def execute_batch(batch_dir, production, limit=0, csv_dir=None, progress=None, engine_obj=None, hand=None, workers=1,
                  phase="Phase 1"):
    """Run OCR on one batch folder and write its CSV. Returns (exit code, summary or None); 0 = all checks passed.
    The summary has the batch name, image count, start / end time and seconds, for the time report."""
    import engine
    batch_dir = Path(batch_dir)
    batch = batch_dir.name
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    if production or csv_dir:
        csv_dir, base = phase_folder(csv_dir or cfg.PRODUCTION_CSV_DIR, phase=phase), cfg.LOG_DIR / f"{batch}_{stamp}"
        if (csv_dir / csv_file_name(batch, phase)).exists():  # stop before the long OCR run, not after
            print(f"STOPPED: {csv_file_name(batch, phase)} already exists in {csv_dir}. It is never overwritten; move or rename it first.")
            return 2, None
    else:
        csv_dir = base = cfg.TEST_OUTPUT_DIR / f"run_{stamp}"
    if not list_tiffs(batch_dir):
        print("STOPPED: no TIFF files found in that folder.")
        return 2, None
    if engine_obj is None and workers <= 1:
        try:
            engine_obj = engine.OcrEngine()
        except engine.EngineError as error:
            print(f"STOPPED: {error}")
            return 2, None
    base.mkdir(parents=True, exist_ok=True)
    csv_dir.mkdir(parents=True, exist_ok=True)
    started = datetime.now()
    summary = run_batch(batch_dir, engine_obj.read_tiff if engine_obj else None, csv_dir, base / "internal",
                        base / "log.txt", limit=limit, progress=progress, hand=hand, workers=workers, phase=phase)
    summary.update(batch=batch, started=started, ended=datetime.now())
    print(f"Done: {summary['images']} images, {summary['failures']} failed, {summary['seconds']}s. "
          f"CSV: {summary['csv']}")
    print("Checks: " + ("all passed" if not summary["problems"] else "; ".join(summary["problems"])))
    return (1 if summary["problems"] else 0), summary


def execute(batch_dir, production, limit=0, csv_dir=None, progress=None, handwriting=False, workers=1, phase="Phase 1"):
    """One batch folder, exit code only (kept for the command line and the older tests)."""
    hand = make_reader(handwriting)
    if handwriting and hand is None:
        return 2
    return execute_batch(batch_dir, production, limit, csv_dir, progress, hand=hand, workers=workers, phase=phase)[0]


def execute_all(batches, csv_dir, progress=None, batch_event=None, handwriting=False, workers=None, phase="Phase 1"):
    """Read several batch folders ONE BY ONE (the first is finished before the second starts). The OCR models are
    loaded once. A batch whose CSV already exists is skipped (never overwritten) and the others go on.
    Returns (worst exit code, report rows). batch_event(kind, number, count, batch_name) is called with kind
    'start' or 'end'."""
    import engine
    workers = cfg.default_workers() if workers is None else workers
    hand = make_reader(handwriting)
    if hand is not None:
        workers = 1   # the handwriting step runs in this process only
    engine_obj = None
    if workers <= 1:
        try:
            engine_obj = engine.OcrEngine()
        except engine.EngineError as error:
            print(f"STOPPED: {error}")
            return 2, []
    if handwriting and hand is None:
        return 2, []
    worst, report = 0, []
    for number, batch_dir in enumerate(batches, 1):
        batch_dir = Path(batch_dir)
        if batch_event:
            batch_event("start", number, len(batches), batch_dir.name)
        print(f"Batch {number} of {len(batches)}: {batch_dir.name}")
        code, summary = execute_batch(batch_dir, True, csv_dir=csv_dir, progress=progress, engine_obj=engine_obj, hand=hand,
                                      workers=workers, phase=phase)
        if summary:
            summary["status"] = "Done" if code == 0 else "Done with problems"
        else:
            now = datetime.now()
            summary = {"batch": batch_dir.name, "images": len(list_tiffs(batch_dir)), "started": now, "ended": now,
                       "seconds": 0, "failures": 0, "need_look": 0, "csv": "",
                       "status": "Not read (a CSV with this name already exists)" if code == 2 else "Not read"}
        report.append(summary)
        worst = max(worst, code)
        if batch_event:
            batch_event("end", number, len(batches), batch_dir.name)
    return worst, report


def main(argv=None):
    parser = argparse.ArgumentParser(description="Citation OCR batch application (offline, CPU).", allow_abbrev=False)
    parser.add_argument("batch", help="batch folder (a full path, or a name under Input/Incoming_Batches)")
    parser.add_argument("--execute", action="store_true", help="really run OCR (otherwise plan only)")
    parser.add_argument("--production", action="store_true",
                        help="write the CSV to Output/Batch_CSV (default: a new test folder)")
    parser.add_argument("--handwriting", action="store_true",
                        help="handwritten forms: also read the filled-in boxes with the local handwriting model")
    parser.add_argument("--phase", default="Phase 1", choices=("Phase 1", "Phase 3"), help="the fields to read (default Phase 1)")
    parser.add_argument("--limit", type=int, default=0, help="process only the first N images (trial runs)")
    parser.add_argument("--workers", type=int, default=1, help="images read at the same time (default 1)")
    args = parser.parse_args(argv)
    batch_dir = Path(args.batch)
    if not batch_dir.is_dir():
        batch_dir = cfg.INCOMING_DIR / args.batch
    if not batch_dir.is_dir():
        print(f"STOPPED: batch folder not found: {args.batch}")
        return 2
    target = "Output/Batch_CSV (PRODUCTION)" if args.production else "a new folder under Testing/App_Test_Output"
    if not args.execute:
        print(f"PLAN ONLY. Batch {batch_dir.name}: {len(list_tiffs(batch_dir))} TIFFs. CSV would go to {target}. "
              "Add --execute to run.")
        return 0
    if args.limit:
        print("--limit is for trial runs: the CSV will have fewer rows than the batch.")
    return execute(batch_dir, args.production, args.limit, handwriting=args.handwriting, workers=args.workers, phase=args.phase)


if __name__ == "__main__":
    import multiprocessing
    multiprocessing.freeze_support()
    sys.exit(main())
