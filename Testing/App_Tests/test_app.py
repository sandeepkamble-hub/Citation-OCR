"""Application tests with made-up TIFFs and a fake OCR reader. No real images, no OCR models."""
import csv
import sys
from pathlib import Path

import pytest
from PIL import Image

SRC = Path(__file__).resolve().parents[2] / "Source_Code"
sys.path[:0] = [str(SRC / s) for s in ("core", "ocr_engine", "field_extraction", "validation", "batch_processing")]
import app_config as cfg  # noqa: E402
import run_batch as rb  # noqa: E402
sys.path[:0] = [str(SRC / 'batch_processing'), str(SRC / 'review_application')]


def box(x, y, w=300, h=40):
    return [[x, y], [x + w, y], [x + w, y + h], [x, y + h]]


def make_batch(tmp_path, names):
    batch = tmp_path / "Batch_X"
    batch.mkdir()
    for n in names:
        Image.new("1", (100, 100), 1).save(batch / n)
    return batch


def fake_reader(path):
    if "BAD" in str(path):
        raise RuntimeError("secret text 123")
    cands = [{"text": "Sex: M", "box": box(100, 500), "recognition_score": 0.99}]
    return cands, (2000, 3000)


def run(tmp_path, names, reader=fake_reader, **kw):
    batch = make_batch(tmp_path, names)
    out = tmp_path / "out"
    out.mkdir()
    return batch, out, rb.run_batch(batch, reader, out, out / "internal", out / "log.txt", **kw)


def read_csv(path):
    with open(path, newline="", encoding="utf-8-sig") as h:
        return list(csv.DictReader(h))


def test_23_columns_in_approved_order():
    assert len(cfg.COLUMNS) == 23 and cfg.COLUMNS[:4] == ("BatchNumber", "ImageNumber", "CitationNo", "DateOfViolation")
    assert cfg.COLUMNS[-3:] == ("Commercial", "Traffic", "NonTraffic")


def test_one_row_per_tiff_and_checks_pass(tmp_path):
    batch, out, s = run(tmp_path, ["A_1.TIF", "A_2.TIF", "A_3.TIF"])
    rows = read_csv(s["csv"])
    assert [r["ImageNumber"] for r in rows] == ["A_1", "A_2", "A_3"]
    assert all(r["BatchNumber"] == "Batch_X" for r in rows)
    assert s["problems"] == [] and s["failures"] == 0
    assert s["csv"].name == "Batch_X_Phase 1.csv"


def test_csv_has_bom_and_header(tmp_path):
    _, _, s = run(tmp_path, ["A_1.TIF"])
    raw = s["csv"].read_bytes()
    assert raw.startswith(b"\xef\xbb\xbf")
    assert raw.decode("utf-8-sig").splitlines()[0] == ",".join(cfg.COLUMNS)


def test_failed_image_still_gets_a_row_without_leaking_message(tmp_path):
    _, out, s = run(tmp_path, ["A_1.TIF", "BAD_2.TIF"])
    rows = read_csv(s["csv"])
    assert len(rows) == 2 and s["failures"] == 1
    bad = rows[1]
    assert bad["ImageNumber"] == "BAD_2" and bad["DateOfViolation"] == "999999" and bad["Sex"] == ""
    assert "secret" not in (out / "log.txt").read_text()
    assert "secret" not in (out / "internal" / "BAD_2.json").read_text()


def test_missing_date_is_999999_and_checkboxes_blank(tmp_path):
    _, _, s = run(tmp_path, ["A_1.TIF"])
    r = read_csv(s["csv"])[0]
    assert r["DateOfViolation"] == "999999"
    assert r["Commercial"] == r["Traffic"] == r["NonTraffic"] == ""


def test_sex_extracted(tmp_path):
    _, _, s = run(tmp_path, ["A_1.TIF"])
    assert read_csv(s["csv"])[0]["Sex"] == "M"


def test_tiffs_unchanged_and_internal_record_written(tmp_path):
    batch, out, s = run(tmp_path, ["A_1.TIF"])
    assert (out / "internal" / "A_1.json").is_file()
    assert "unclassified" in (out / "internal" / "A_1.json").read_text()
    assert s["problems"] == []


def test_changed_tiff_is_detected(tmp_path):
    batch = make_batch(tmp_path, ["A_1.TIF"])
    out = tmp_path / "out"
    out.mkdir()

    def tamper(path):
        Path(path).write_bytes(b"changed")
        return fake_reader(path)

    s = rb.run_batch(batch, tamper, out, out / "internal", out / "log.txt")
    assert "a source TIFF changed" in s["problems"]


def test_never_overwrites_existing_csv(tmp_path):
    batch = make_batch(tmp_path, ["A_1.TIF"])
    out = tmp_path / "out"
    out.mkdir()
    (out / "Batch_X_Phase 1.csv").write_text("keep")
    with pytest.raises(FileExistsError):
        rb.run_batch(batch, fake_reader, out, out / "internal", out / "log.txt")
    assert (out / "Batch_X_Phase 1.csv").read_text() == "keep"


def test_limit(tmp_path):
    _, _, s = run(tmp_path, ["A_1.TIF", "A_2.TIF", "A_3.TIF"], limit=2)
    assert len(read_csv(s["csv"])) == 2


def test_plan_only_does_not_run(capsys):
    assert rb.main(["Sample_Batch_001"]) == 0
    assert "PLAN ONLY" in capsys.readouterr().out


# ---- serial (natural) order and PIN number handling -------------------------------------------------------------
import extractor  # noqa: E402


def test_natural_order_of_files(tmp_path):
    names = ["SAMPLE_1_10.TIF", "SAMPLE_1_2.TIF", "SAMPLE_1_1.TIF", "SAMPLE_10_1.TIF", "SAMPLE_2_1.TIF", "SAMPLE_1_3.TIF"]
    batch = make_batch(tmp_path, names)
    assert rb.list_tiffs(batch) == ["SAMPLE_1_1.TIF", "SAMPLE_1_2.TIF", "SAMPLE_1_3.TIF", "SAMPLE_1_10.TIF",
                                    "SAMPLE_2_1.TIF", "SAMPLE_10_1.TIF"]


def test_csv_rows_in_serial_order(tmp_path):
    names = [f"SAMPLE_1_{n}.TIF" for n in (10, 2, 1, 9, 3)]
    _, _, s = run(tmp_path, names)
    assert [r["ImageNumber"] for r in read_csv(s["csv"])] == ["SAMPLE_1_1", "SAMPLE_1_2", "SAMPLE_1_3", "SAMPLE_1_9", "SAMPLE_1_10"]


def cit(lines):
    L = [extractor.Line(t, box(x, y, w, 40), 0.99) for t, x, y, w in lines]
    return extractor.extract(L, (2000, 3000))[0]["CitationNo"].value


def test_pin_label_on_same_line_is_cut_off():
    assert cit([("Citation Number: AB123456 PIN Number:", 1100, 100, 800)]) == "AB123456"


def test_pin_line_with_number_is_ignored():
    assert cit([("Citation #: A123456", 1100, 100, 500), ("PIN: 654321", 1100, 160, 400)]) == "A123456"


def test_pin_value_on_its_own_line_is_ignored():
    got = cit([("Citation Number: AB123456 PIN Number:", 1100, 100, 800), ("987654321", 1950, 100, 40)])
    assert got == "AB123456"


def test_pin_number_alone_is_never_the_citation():
    assert cit([("PIN: 654321", 1100, 100, 400)]) == ""


def test_word_containing_pin_is_not_a_pin_label():
    assert cit([("Citation Number: SPIN1234", 1100, 100, 600)]) == "SPIN1234"


from conftest import fresh  # noqa: E402  (the shared window is the tk_root fixture in conftest.py)


def test_progress_callback_reports_every_image(tmp_path):
    seen = []
    batch = make_batch(tmp_path, ["A_1.TIF", "A_2.TIF"])
    out = tmp_path / "out"
    out.mkdir()
    rb.run_batch(batch, fake_reader, out, out / "internal", out / "log.txt", progress=lambda *a: seen.append(a))
    assert [a[:3] for a in seen] == [(1, 2, "A_1.TIF"), (2, 2, "A_2.TIF")]
    assert seen[0][3] == "ok" and isinstance(seen[0][5], list)


def test_gui_window_builds_and_validates_folders(tmp_path, monkeypatch, tk_root):
    import citation_ocr_app as gui
    root = fresh(tk_root)
    shown = []
    from tkinter import messagebox
    monkeypatch.setattr(messagebox, "showwarning", lambda *a, **k: shown.append(a[0]))
    app = gui.App(root, "")
    assert app.output_var.get().replace("/", chr(92)) == r"C:\Citations_new\OCR Output"      # the shared default folders
    assert app.input_var.get() == ""          # starts empty: no counts until a batch is chosen (owner, 2026-12-10)
    app.input_var.set(str(tmp_path / "does_not_exist"))
    app.start()
    assert shown == ["Input folder"] and not app.running
    empty = tmp_path / "empty"
    empty.mkdir()
    app.input_var.set(str(empty))
    app.start()
    assert len(shown) == 2 and not app.running


def test_csv_goes_into_a_date_folder():
    from datetime import datetime
    assert rb.dated_folder("X:/out", datetime(2026, 12, 7)) == Path("X:/out/2026-12-07")


def test_company_name():
    assert cfg.COMPANY_NAME == "Prodocs Solutions Limited"


def test_minutes_left_estimate():
    import citation_ocr_app as gui
    import time
    assert gui.minutes_left(time.time(), 0, 10) is None
    assert gui.minutes_left(time.time() - 600, 5, 10) == 10   # 5 images in 10 minutes -> 10 minutes for the rest
    assert gui.minutes_left(time.time(), 10, 10) == 0


def test_gui_dashboard_shows_progress_rows(tmp_path, tk_root):
    import citation_ocr_app as gui
    root = fresh(tk_root)
    app = gui.App(root, "")
    app.started = __import__("time").time() - 60
    app.on_progress(1, 3, "A_1.TIF", "ok", "match", [])
    app.on_progress(2, 3, "A_2.TIF", "ok", "extraction_failed", ["citation:extraction_failed"])
    app.on_progress(3, 3, "A_3.TIF", "error:ValueError", "", [])
    rows = [app.table.item(r, "values") for r in app.table.get_children()]
    assert [r[1] for r in rows] == ["Done", "Done – check", "Failed"]
    assert app.tile["done"].cget("text") == "3" and app.tile["warn"].cget("text") == "2"
    assert "Prodocs Solutions Limited" in root.title()


def test_progress_panel_is_centred_and_updates(tmp_path, tk_root):
    import citation_ocr_app as gui
    root = fresh(tk_root)
    app = gui.App(root, "")
    app.show_overlay(4)
    assert app.overlay.winfo_manager() == "place"
    app.started = __import__("time").time() - 30
    app.on_progress(1, 4, "A_1.TIF", "ok", "match", [])
    assert app.overlay_percent.cget("text") == "25 %" and "1 of 4" in app.overlay_count.cget("text")
    assert "Working" not in app.start_button.cget("text")
    app.on_done(1)
    assert app.overlay.winfo_manager() == ""


def test_qc_window_redesign(tmp_path, tk_root):
    import csv as _csv
    import hashlib
    import json
    import qc_app
    import qc_core
    ocr_dir, img_dir, qc_dir = tmp_path / "ocr", tmp_path / "img", tmp_path / "QC_Over"
    for d in (ocr_dir, img_dir):
        d.mkdir()
    rows = [{c: "" for c in cfg.COLUMNS} for _ in range(3)]
    for n, r in enumerate(rows, 1):
        r.update(BatchNumber="B1", ImageNumber=f"S_1_{n}", CitationNo=f"AB1234{n}", Weight="216", Sex="M")
    csv_path = ocr_dir / "B1.csv"
    with open(csv_path, "w", newline="", encoding="utf-8-sig") as h:
        w = _csv.DictWriter(h, fieldnames=cfg.COLUMNS); w.writeheader(); w.writerows(rows)
    for n in (1, 2):                                   # image 3 is missing on purpose
        Image.new("1", (400, 600), 1).save(img_dir / f"S_1_{n}.TIF")
    before = hashlib.sha256(csv_path.read_bytes()).hexdigest()

    root = fresh(tk_root)
    app = qc_app.QcApp(root)
    with pytest.raises(qc_core.QcError):
        app.load(str(tmp_path / "nope.csv"), str(img_dir), str(qc_dir))
    app.load(str(csv_path), str(img_dir), str(qc_dir))
    calls = []
    original_goto = app.goto
    app.goto = lambda i: (calls.append(i), original_goto(i))
    for _ in range(5):
        root.update()                       # real window events must not make the page reload itself
    assert calls == []
    app.tree.selection_set("r1")            # a click in the tree opens that page, once
    for _ in range(5):
        root.update()
    assert calls == [1] and app.pos == 1
    app.goto = original_goto
    app.goto(0)
    assert app.tree.get_children() == ("g:S_1",) and len(app.tree.get_children("g:S_1")) == 3

    app.value_vars["Make"].set("ford")
    assert app.value_vars["Make"].get() == "FORD" and app.rows[0]["Make"] == "FORD"   # data is in capitals
    assert str(img_dir.resolve()) in app.path_label.cget("text")                      # full path shown
    app.value_vars["Make"].set("")
    app.value_vars["Weight"].set("215")                                # a correction: dark blue, original remembered
    entry = app.parts["Weight"]["entry"]
    assert entry.cget("bg") == qc_app.DARK_BLUE and app.parts["Weight"]["was"].cget("text") == "OCR read: 216"
    app.save_and_next()                                                # Ctrl+S: saves and moves to the next page
    assert app.pos == 1
    saved = qc_core.load_ocr_csv(tmp_path / "QC_Over" / "B1_QC_Over.csv")
    assert saved[0]["Weight"] == "215" and saved[1]["Weight"] == "216"
    progress = qc_core.load_progress(tmp_path / "QC_Over" / "B1_QC_Over_progress.csv", ["S_1_1", "S_1_2", "S_1_3"])
    assert progress["S_1_1"]["reviewed"] and not progress["S_1_2"]["reviewed"]
    assert hashlib.sha256(csv_path.read_bytes()).hexdigest() == before        # OCR CSV untouched
    assert app.verified_label.cget("text").startswith("Not checked yet")
    app.goto(0)
    assert app.verified_label.cget("text").startswith("Page checked")
    assert [f for row in qc_app.LAYOUT for f in row] == list(qc_core.EDITABLE)   # Excel order

    app.toggle_tree()                                                  # the image tree can be hidden at any time
    assert app.tree_frame.winfo_manager() == ""
    app.toggle_tree()
    assert app.tree_frame.winfo_manager() == "pack"
    app.toggle_layout()                                                # side by side <-> up and down
    assert str(app.panes.cget("orient")) == "vertical"
    app.toggle_layout()
    assert str(app.panes.cget("orient")) == "horizontal"

    app.goto(2)
    assert app.viewer.src is None                                      # missing image: a message, no crash
    app.save_and_next()                                                # last page: stays, still saved
    assert app.pos == 2 and "last page" in app.status.cget("text")
    # Save button: saves and stays on the page
    app.goto(1)
    app.value_vars["Weight"].set("999")
    app.save()
    assert app.pos == 1 and app.dirty is False
    assert qc_core.load_ocr_csv(tmp_path / "QC_Over" / "B1_QC_Over.csv")[1]["Weight"] == "999"
    # Back to main page: setup screen shown again, review screen gone
    app.back_to_main()
    assert app.rows is None and app.review_frame is None and app.setup_frame.winfo_manager() == "pack"
    # Exit: saves and closes
    app.load(str(csv_path), str(img_dir), str(qc_dir))
    closed = []
    root.destroy = lambda: closed.append(1)
    app.close()
    assert closed == [1]


def test_gui_many_batches_overall_progress(tmp_path, tk_root):
    import citation_ocr_app as gui
    root = fresh(tk_root)
    app = gui.App(root, "")
    app.batch_sizes = {"1": 2, "2": 5, "3": 2}
    app.grand_total, app.started = 9, __import__("time").time() - 60
    app.show_overlay(9)
    app.on_batch("start", 1, 3, "1")
    app.on_progress(1, 2, "A_1.TIF", "ok", "match", [])
    app.on_progress(2, 2, "A_2.TIF", "ok", "match", [])
    app.on_batch("end", 1, 3, "1")
    app.on_batch("start", 2, 3, "2")                  # batch 2 is skipped: its 5 images leave the total
    app.on_batch("end", 2, 3, "2")
    app.on_batch("start", 3, 3, "3")
    app.on_progress(1, 2, "C_1.TIF", "ok", "match", [])
    assert "Batch 3 of 3" in app.overlay_batch.cget("text")
    assert app.overlay_percent.cget("text") == "75 %" and "all batches: 3 of 4" in app.overlay_count.cget("text")
    assert app.table.item(app.table.get_children()[-1], "values")[0] == "3 / C_1.TIF"


def test_qc_many_batches_annotation_and_layout(tmp_path, tk_root, monkeypatch):
    import json
    import qc_app
    import qc_batches
    import test_qc_batches as tb
    ocr, img, qcover, logs = tmp_path / "ocr", tmp_path / "img", tmp_path / "qc", tmp_path / "logs"
    for b in ("B1", "B2"):
        tb.make_csv(ocr / "2026-12-08" / f"{b}.csv", b)
        tb.make_images(img / b)
    tb.make_images(img / "B3")                                           # no CSV: listed but not selectable
    details = logs / "B1_20261208_100000" / "internal"
    details.mkdir(parents=True)
    box = [[50, 60], [250, 60], [250, 100], [50, 100]]
    (details / "S_1.json").write_text(json.dumps({
        "raw_ocr": [{"text": "Sex: M", "box": box}],
        "fields": {"Sex": {"candidates": [{"line_text": "Sex: M", "value": "M", "rule": ""}]}}}))
    monkeypatch.setattr(cfg, "LOG_DIR", logs)
    root = fresh(tk_root)
    app = qc_app.QcApp(root)
    app.ocr_root, app.qc_root = ocr, qcover
    app.images_var.set(str(img))
    app.refresh_batches()
    assert list(app.batch_table.get_children()) == ["B1", "B2", "B3"]
    app.batch_table.selection_set(["B1", "B2", "B3"])
    app.open_review()                                                    # B3 is skipped, B1 then B2 are queued
    assert [e["batch"] for e in app.queue] == ["B1", "B2"] and app.batch == "B1"
    assert "Skipped" in app.status.cget("text") or "B3" in app.status.cget("text")
    assert [str(p) for p in app.panes.panes()] == [str(app.data_frame), str(app.image_frame)]   # fields left, image right
    app.set_focus_field("Sex")                                           # cursor in the field: light blue box on the image
    assert app.viewer.box == [(50, 60, 250, 100)] and app.viewer.canvas.find_withtag("annot")
    app.set_hover_field("Weight")                                        # pointer on a field without a known place: no box
    assert app.viewer.box is None
    app.set_hover_field(None)
    assert app.viewer.box == [(50, 60, 250, 100)]
    app.save_and_next()                                                  # page 1 -> page 2
    app.save_and_next()                                                  # last page of B1 -> B2 opens by itself
    assert app.batch == "B2" and app.pos == 0 and "B1" in app.status.cget("text")
    today = __import__("datetime").datetime.now().strftime("%Y-%m-%d")
    assert (qcover / today / "B1_QC_Over.csv").is_file()                 # saved in today's date folder
    app.back_to_main()
    assert app.batch_table.set("B1", "status") == "Done"


def test_accuracy_window(tmp_path, tk_root, monkeypatch):
    sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "Source_Code" / "accuracy_analysis"))
    import accuracy_app
    import qc_core as qc
    import accuracy_core as ac
    import test_qc_batches as tb
    ocr, qcover, img = tmp_path / "ocr", tmp_path / "qc", tmp_path / "img"
    tb.make_csv(ocr / "2026-12-08" / "B1.csv", "B1", count=3)
    tb.make_csv(ocr / "2026-12-08" / "B2.csv", "B2")                                 # no QC Over file: not ready
    tb.make_images(img / "B1", 3)
    rows = qc.load_ocr_csv(ocr / "2026-12-08" / "B1.csv")
    rows[1]["Weight"] = "218"                                                         # the QC person changed one value
    qc.save_qc(qcover / "2026-12-08" / "B1_QC_Over.csv", qcover / "2026-12-08" / "B1_QC_Over_changes.csv",
               qc.load_ocr_csv(ocr / "2026-12-08" / "B1.csv"), rows)
    monkeypatch.setattr(cfg, "PRODUCTION_CSV_DIR", ocr)
    monkeypatch.setattr(cfg, "QC_OVER_DIR", qcover)
    root = fresh(tk_root)
    app = accuracy_app.AccuracyApp(root)
    app.images_var.set(str(img))
    app.refresh_batches()
    assert list(app.batch_table.get_children()) == ["B1", "B2"]
    app.batch_table.selection_set(["B2"])
    app.analyse()
    assert app.review_frame is None and "Ready" in app.setup_message.cget("text")     # B2 cannot be analysed
    app.select_all()
    app.analyse()
    assert app.review_frame is not None and len(app.pairs) == 3
    assert len(app.shown) == 3 and "(3)" in app.all_radio.cget("text") and "(1)" in app.changed_radio.cget("text")
    app.only_changed.set(True)
    app.fill_images()
    assert len(app.shown) == 1 and app.shown[0]["changed"] == ["Weight"]
    app.image_selected()
    assert app.viewer.src is not None                                                  # the image is shown
    changed_rows = [r for r in app.compare_table.get_children() if "changed" in app.compare_table.item(r, "tags")]
    assert len(changed_rows) == 1
    table = app.compare_table
    assert table.get_children()[0] == changed_rows[0]                                 # the field in red is first
    app.sort_clicked(table, "field")                                                  # sorted by name: red stays on top
    names = [table.set(r, "field") for r in table.get_children()]
    assert names[0] == "Weight" and names[1:] == sorted(names[1:], key=str.upper)
    app.only_changed.set(False)
    app.fill_images()
    app.sort_clicked(app.image_table, "count")
    app.sort_clicked(app.image_table, "count")                                        # second click: most changes first
    counts = [int(app.image_table.set(r, "count")) for r in app.image_table.get_children()]
    assert counts == sorted(counts, reverse=True) and counts[0] == 1
    weight = next(s for s in app.total_stats if s["field"] == "Weight")
    assert weight["field_accuracy"] == 66.67
    saved = ac.write_report(tmp_path / "rep.csv", app.stats_by_batch, app.total_stats)
    assert saved.is_file()
    app.back_to_main()
    assert app.review_frame is None


def test_accuracy_window_final_output_mode(tmp_path, tk_root, monkeypatch):
    sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "Source_Code" / "accuracy_analysis"))
    import accuracy_app
    import accuracy_core as ac
    import test_accuracy_core as tac
    import test_qc_batches as tb
    ocr, final, img = tmp_path / "ocr", tmp_path / "final", tmp_path / "img"
    tb.make_csv(ocr / "2026-12-09" / "20261207_9999SC.csv", "20261207_9999SC", count=3)      # Sex M, Weight 216
    tb.make_images(img / "20261207_9999SC", 3)
    final.mkdir()
    lines = ["00000000.TIF".ljust(283)] + [
        tac.final_line(f"S_{n}.TIF", Sex="M", Weight="216" if n != 2 else "218") for n in (1, 2, 3)]
    (final / "9999SC.txt").write_bytes("\r\n".join(lines).encode("latin-1"))
    monkeypatch.setattr(cfg, "PRODUCTION_CSV_DIR", ocr)
    monkeypatch.setattr(cfg, "QC_OVER_DIR", tmp_path / "qc")
    monkeypatch.setattr(cfg, "FINAL_OUTPUT_DIR", final)
    root = fresh(tk_root)
    app = accuracy_app.AccuracyApp(root)
    app.images_var.set(str(img))
    app.refresh_batches()                                                  # option 2 (QC'd data) is the default
    assert app.mode_var.get() == "qc" and app.batch_table.set("20261207_9999SC", "state") == "No QC Over file yet"
    app.mode_var.set("final")
    app.refresh_batches()                                                  # option 1: the Final output file is found
    assert app.batch_table.set("20261207_9999SC", "state") == "Ready"
    assert app.batch_table.set("20261207_9999SC", "qc") == "9999SC.txt"
    assert str(app.checked_box.cget("state")) == "disabled"
    app.select_all()
    app.analyse()
    assert app.review_frame is not None and app.mode == "final" and len(app.pairs) == 3
    assert len(app.total_stats) == 19                                      # Traffic and NonTraffic are not compared
    assert [p["image"] for p in app.pairs if p["changed"]] == ["S_2"]
    weight = next(s for s in app.total_stats if s["field"] == "Weight")
    assert weight["correct"] == 2 and weight["field_accuracy"] == 66.67
    app.only_changed.set(True)
    app.fill_images()
    app.image_selected()
    assert len(app.compare_table.get_children()) == 19 and app.viewer.src is not None
    app.back_to_main()
    app.mode_var.set("qc")
    app.refresh_batches()
    assert app.batch_table.set("20261207_9999SC", "state") == "No QC Over file yet"


def test_gui_refresh_clears_the_previous_work(tmp_path, tk_root):
    import citation_ocr_app as gui
    batch = make_batch(tmp_path, ["A_1.TIF", "A_2.TIF"])
    root = fresh(tk_root)
    app = gui.App(root, str(batch))
    app.table.insert("", "end", values=("A_1.TIF", "ok", ""))
    app.tile["done"].configure(text="2")
    app.tile["warn"].configure(text="1")
    app.say("old message")
    app.report = [{"batch": "x"}]
    app.report_button.configure(state="normal")
    app.refresh_all()
    assert not app.table.get_children() and app.tile["done"].cget("text") == "–" and app.tile["warn"].cget("text") == "–"
    assert app.tile["total"].cget("text") == "2"                          # the folder is looked at again
    assert "old message" not in app.text.get("1.0", "end") and app.report == []
    assert str(app.report_button.cget("state")) == "disabled"
    app.running = True                                                    # while running, Refresh does nothing
    app.table.insert("", "end", values=("A_2.TIF", "ok", ""))
    app.refresh_all()
    assert len(app.table.get_children()) == 1
    app.running = False


def test_accuracy_window_tick_boxes_combine_the_ticked_batches(tmp_path, tk_root, monkeypatch):
    sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "Source_Code" / "accuracy_analysis"))
    import accuracy_app
    import test_accuracy_core as tac
    import test_qc_batches as tb
    ocr, final, img = tmp_path / "ocr", tmp_path / "final", tmp_path / "img"
    final.mkdir()
    for name, short, count in (("20261207_9001SC", "9001SC", 3), ("20261207_9002SC", "9002SC", 2), ("20261207_9003SC", "9003SC", 4)):
        tb.make_csv(ocr / "2026-12-09" / f"{name}.csv", name, count=count)
        tb.make_images(img / name, count)
        lines = ["00000000.TIF".ljust(283)] + [tac.final_line(f"S_{n}.TIF", Sex="M", Weight="216") for n in range(1, count + 1)]
        (final / f"{short}.txt").write_bytes("\r\n".join(lines).encode("latin-1"))
    monkeypatch.setattr(cfg, "PRODUCTION_CSV_DIR", ocr)
    monkeypatch.setattr(cfg, "QC_OVER_DIR", tmp_path / "qc")
    monkeypatch.setattr(cfg, "FINAL_OUTPUT_DIR", final)
    app = accuracy_app.AccuracyApp(fresh(tk_root))
    app.images_var.set(str(img))
    app.mode_var.set("final")
    app.refresh_batches()
    app.analyse()                                            # nothing ticked
    assert app.review_frame is None
    app._set_tick("20261207_9001SC", True)
    app._set_tick("20261207_9003SC", True)
    assert not app.all_var.get() and app.batch_table.set("20261207_9001SC", "tick") == "☑"
    app.analyse()
    assert len(app.pairs) == 7                               # 3 + 4 images added together, the unticked batch left out
    app.back_to_main()
    app.all_var.set(True)
    app.all_toggled()
    app.analyse()
    assert len(app.pairs) == 9
    # batch-wise view: one column per batch plus the combined one; one row per field, images row and AVERAGE row
    assert app.view_var.get() == "together"
    app.view_var.set("batchwise")
    app._draw_accuracy_table()
    table = app.accuracy_table
    assert len(table["columns"]) == 1 + 3 + 1
    rows = [table.item(r, "values") for r in table.get_children()]
    assert rows[0][1:] == ("3", "2", "4", "9") or [str(v) for v in rows[0][1:]] == ["3", "2", "4", "9"]
    assert rows[-1][0] == "AVERAGE" and len(rows) == 1 + len(app.total_stats) + 1
    app.view_var.set("together")
    app._draw_accuracy_table()
    assert len(app.accuracy_table["columns"]) == 6


def test_qc_and_accuracy_windows_choose_the_phase(tmp_path, tk_root, monkeypatch):
    """Owner 2026-12-17: QC and Accuracy can work on Phase 1 or Phase 3 (own fields, own folders)."""
    import csv as _csv
    import phases
    import qc_app
    import test_phase3 as t3
    sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "Source_Code" / "accuracy_analysis"))
    import accuracy_app
    ocr, qcroot, img = tmp_path / "ocr", tmp_path / "qc", tmp_path / "img"
    t3._phase3_csv(ocr / "2026-12-17" / "Phase 3" / "B3_Phase 3.csv", "B3", [{"ViolationSt": "MAIN"}, {"ViolationSt": "ELM"}])
    (img / "B3").mkdir(parents=True)
    for n in (1, 2):
        Image.new("1", (400, 600), 1).save(img / "B3" / f"S_{n}.TIF")
    # a corrected Phase 3 file, as QC would have saved it
    rows = list(_csv.DictReader(open(ocr / "2026-12-17" / "Phase 3" / "B3_Phase 3.csv", encoding="utf-8-sig")))
    rows[1]["ViolationSt"] = "OAK"
    (qcroot / "2026-12-17" / "Phase 3").mkdir(parents=True)
    with open(qcroot / "2026-12-17" / "Phase 3" / "B3_QC_Over.csv", "w", newline="", encoding="utf-8-sig") as h:
        w = _csv.DictWriter(h, fieldnames=phases.PHASE3_COLUMNS); w.writeheader(); w.writerows(rows)
    monkeypatch.setattr(cfg, "PRODUCTION_CSV_DIR", ocr)
    monkeypatch.setattr(cfg, "QC_OVER_DIR", qcroot)
    monkeypatch.setattr(cfg, "FINAL_OUTPUT_DIR", tmp_path / "final")

    # --- QC window
    qapp = qc_app.QcApp(fresh(tk_root))
    qapp.ocr_root, qapp.qc_root = ocr, qcroot
    qapp.images_var.set(str(img))
    qapp.refresh_batches()
    assert not qapp.entries["B3"]["ready"]                             # Phase 1 is chosen: there is no Phase 1 CSV
    qapp.phase_var.set("Phase 3")
    qapp.refresh_batches()
    assert qapp.entries["B3"]["ready"] and "Phase 3" in qapp.where_label.cget("text")
    qapp.batch_table.selection_set("B3")
    qapp.open_review()
    assert qapp.fields == phases.PHASE3_FIELDS and set(qapp.value_vars) == set(phases.PHASE3_FIELDS)

    # --- Accuracy window
    aapp = accuracy_app.AccuracyApp(fresh(tk_root))
    aapp.images_var.set(str(img))
    aapp.refresh_batches()
    assert "B3" not in aapp.entries
    aapp.mode_var.set("final")
    aapp.phase_var.set("Phase 3")
    aapp.refresh_batches()
    assert aapp.mode_var.get() == "final" and str(aapp.mode_buttons["final"].cget("state")) == "normal"   # Final output works for Phase 3 too
    aapp.mode_var.set("qc")
    aapp.refresh_batches()
    aapp.select_all()
    aapp.analyse()
    assert len(aapp.pairs) == 2 and len(aapp.total_stats) == 20
    assert {s["field"]: s["changed"] for s in aapp.total_stats}["ViolationSt"] == 1
