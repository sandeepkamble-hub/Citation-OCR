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
    app = accuracy_app.AccuracyApp(root, source="local")
    app.mode_var.set("qc")                                                            # the default is option 1 (Final output)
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
    app = accuracy_app.AccuracyApp(root, source="local")
    app.images_var.set(str(img))
    app.refresh_batches()                                                  # option 1 (Final output) is the default (owner 2026-12-22)
    assert app.mode_var.get() == "final" and app.batch_table.set("20261207_9999SC", "state") == "Ready"
    app.mode_var.set("qc")
    app.refresh_batches()
    assert app.batch_table.set("20261207_9999SC", "state") == "No QC Over file yet"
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
    app.select_all_batches()                                              # nothing is ticked until the user ticks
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
    app = accuracy_app.AccuracyApp(fresh(tk_root), source="local")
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
    assert len(table.columns) == 1 + 1 + 1 + 3                           # Field, ALL TOGETHER, Error %, three batches
    rows = table.rows
    assert rows[-1][0] == "Total Images"                                # the images row is the last row
    assert [str(v) for v in rows[-1][1:]] == ["9", "", "3", "2", "4"]  # Accuracy % (All Batches) comes right after the Field column
    assert rows[-2][0] == "AVERAGE" and len(rows) == len(app.total_stats) + 2
    assert not app.chart_box.grid_info()                           # no chart in the batch-wise view
    # only the single figures below the 90% benchmark are red, never a whole row
    number = lambda text: float(text.replace(" %", ""))
    for values, red in zip(rows[:-2], table.red[:-2]):
        accuracy_cols = {1} | {3, 4, 5}
        assert {c for c in accuracy_cols if number(values[c]) < 90} == {c for c in red if c in accuracy_cols}
        assert abs(number(values[1]) + number(values[2]) - 100) < 0.011   # Error % = 100 - accuracy
    app.view_var.set("together")
    app._draw_accuracy_table()
    app.root.update()
    assert app.chart_box.grid_info()                               # the chart comes back
    assert app.accuracy_table.columns == ["field", "compared", "changed", "field_acc", "err", "char_acc"]   # Error % added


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
    aapp = accuracy_app.AccuracyApp(fresh(tk_root), source="local")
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


def test_accuracy_window_central_source(tmp_path, tk_root, monkeypatch):
    """The setup page can read the central folder (owner 2026-12-22): OCR CSVs directly in OCR Output, no date folders."""
    import accuracy_app
    central = tmp_path / "central"
    for name in ("OCR Output", "Final Output", "Images"):
        (central / name).mkdir(parents=True)
    (central / "OCR Output" / "20261218_3211SC_Phase 1.csv").write_text("x", encoding="utf-8")
    (central / "Final Output" / "3211SC.txt").write_text("x", encoding="latin-1")
    monkeypatch.setattr(cfg, "CENTRAL_ROOT", central)
    monkeypatch.setattr(cfg, "PRODUCTION_CSV_DIR", tmp_path / "local_ocr")
    monkeypatch.setattr(cfg, "QC_OVER_DIR", tmp_path / "local_qc")
    monkeypatch.setattr(cfg, "FINAL_OUTPUT_DIR", tmp_path / "local_final")
    monkeypatch.setattr(cfg, "IMAGES_DIR", tmp_path / "local_images")
    app = accuracy_app.AccuracyApp(tk_root, source="local")
    try:
        assert list(app.batch_table.get_children()) == []          # local source: nothing there
        app.source_var.set("central")
        app.mode_var.set("final")
        app.source_changed()
        assert list(app.batch_table.get_children()) == ["20261218_3211SC"]
        assert app.images_var.get() == str(central / "Images")
        assert app.batch_table.item("20261218_3211SC", "values")[-1].startswith("Ready")
        app.source_var.set("local")
        app.source_changed()
        assert list(app.batch_table.get_children()) == []
    finally:
        app.setup_frame.destroy()


def test_quality_window_defaults_and_date_filter(tmp_path, tk_root, monkeypatch):
    """Owner 2026-12-22: central folder and option 1 (Final output) are the defaults; From / To filter the batch list by CSV date."""
    sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "Source_Code" / "accuracy_analysis"))
    import accuracy_app
    import test_qc_batches as tb
    central = tmp_path / "central"
    for name in ("OCR Output", "Final Output", "Images"):
        (central / name).mkdir(parents=True)
    monkeypatch.setattr(cfg, "CENTRAL_ROOT", central)
    app = accuracy_app.AccuracyApp(fresh(tk_root))
    assert app.source_var.get() == "central" and app.mode_var.get() == "final"
    assert app.images_var.get() == str(central / "Images")
    assert "not be reachable" in app.setup_message.cget("text")           # nothing there yet
    # local source with three batches whose CSVs are in three date folders
    ocr = tmp_path / "ocr"
    for day, name in (("2026-12-18", "B1"), ("2026-12-20", "B2"), ("2026-12-22", "B3")):
        tb.make_csv(ocr / day / f"{name}.csv", name, count=2)
    monkeypatch.setattr(cfg, "PRODUCTION_CSV_DIR", ocr)
    monkeypatch.setattr(cfg, "QC_OVER_DIR", tmp_path / "qc")
    monkeypatch.setattr(cfg, "FINAL_OUTPUT_DIR", tmp_path / "final")
    monkeypatch.setattr(cfg, "IMAGES_DIR", tmp_path / "img")
    app.source_var.set("local")
    app.source_changed()
    assert list(app.batch_table.get_children()) == ["B1", "B2", "B3"]
    assert app.setup_tiles[0][0].cget("text") == "3"
    app.from_var.set("19-12-2026")
    app.to_var.set("21-12-2026")
    app.render_batches()
    assert list(app.batch_table.get_children()) == ["B2"] and app.setup_tiles[0][0].cget("text") == "1"
    app.from_var.set("21-12-2026")
    app.to_var.set("19-12-2026")                                           # From is later than To: a clear message, no filtering
    app.render_batches()
    assert "later than" in app.setup_message.cget("text") and len(app.batch_table.get_children()) == 3
    app.from_var.set("23-12-2026")
    app.to_var.set("")
    app.render_batches()
    assert not app.batch_table.get_children() and "date range" in app.setup_message.cget("text")
    app.from_var.set("")
    app.render_batches()
    assert len(app.batch_table.get_children()) == 3


def test_quality_window_speed_and_volume_sections(tmp_path, tk_root, monkeypatch):
    sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "Source_Code" / "accuracy_analysis"))
    import accuracy_app
    import test_speed_volume_core as tsv
    central = tmp_path / "central"
    (central / "OCR Output").mkdir(parents=True)
    (central / "Volume").mkdir()
    (central / "OCR Output" / "OCR_Time_Report_1.csv").write_text(tsv.REPORT, encoding="utf-8")
    tsv._xlsx(central / "Volume" / "Citatons Status.xlsx", [
        ["Sr No", "Date", "Total Record", "Handwritten Record", "Printed Record", "OCR Record count", "% OCR Record "],
        [1, "18-12-2026", 100, 40, 60, 30, 50.0], [2, "19-12-2026", 200, 100, 100, 50, 50.0]])
    monkeypatch.setattr(cfg, "CENTRAL_ROOT", central)
    app = accuracy_app.AccuracyApp(fresh(tk_root))
    assert app.section == "quality"
    app.show_section("speed")
    assert app.section == "speed" and app.speed_frame is not None
    names = [app.speed_table.set(r, "batch") for r in app.speed_table.get_children()]
    assert sorted(names[:2]) == ["B1", "B2"] and names[2:] == ["TOTAL", "AVERAGE / batch"]      # the two batches, TOTAL and AVERAGE
    average = app.speed_table.item(app.speed_table.get_children()[-1], "values")
    assert str(average[3]) == "7.5" and str(average[4]) == "6.0"                                 # average minutes per batch, sec / image
    assert len(app.speed_day_table.get_children()) == 2                                          # one day and the AVERAGE line
    assert "6.0 seconds" in app.speed_insights.cget("text") and "5,000 images" in app.speed_insights.cget("text")
    assert app.speed_tiles[1][0].cget("text") == "150" and app.speed_tiles[3][0].cget("text") == "6.0 s"
    app.speed_from.set("20-12-2026")
    app.show_speed()
    assert not app.speed_table.get_children() and "No batch" in app.speed_insights.cget("text")   # nothing started on or after 20 December
    app.speed_from.set("")
    app.speed_view.set("day")
    app.show_speed()
    assert len(app.speed_table.get_children()) == 3 and app.speed_table.set(app.speed_table.get_children()[0], "images") == "150"   # one day, TOTAL, AVERAGE
    app.sort_plain(app.speed_table, "images")                              # sorting does not fail
    app.show_section("volume")
    assert app.volume_tiles[0][0].cget("text") == "300" and app.volume_tiles[4][0].cget("text") == "50.0%"
    assert "Within 2 days, 300 records" in app.volume_avg_text.cget("text")
    avg_rows = {app.volume_avg_table.set(r, "measure"): (app.volume_avg_table.set(r, "sum"), app.volume_avg_table.set(r, "avg"))
                for r in app.volume_avg_table.get_children()}
    assert avg_rows["No. of days"] == ("2", "") and avg_rows["Total records"] == ("300", "150") and avg_rows["OCR records"] == ("80", "40")
    kids = app.volume_table.get_children()
    assert len(kids) == 3 and app.volume_table.set(kids[-1], "day") == "TOTAL"     # two days and the TOTAL line
    app.volume_to.set("18-12-2026")
    app.show_volume()
    assert app.volume_tiles[0][0].cget("text") == "100"
    app.volume_to.set("")
    app.volume_view.set("month")
    app.show_volume()
    assert app.volume_table.set(app.volume_table.get_children()[0], "day") == "12-2026"
    app.sort_plain(app.volume_table, "total")
    app.show_section("quality")
    assert app.section == "quality"
    # a missing folder gives a message, not a crash
    monkeypatch.setattr(cfg, "CENTRAL_ROOT", tmp_path / "gone")
    app.source_changed()
    app.show_section("speed")
    assert "OCR_Time_Report" in app.speed_message.cget("text")
    app.show_section("volume")
    assert "No .xls" in app.volume_message.cget("text")
    assert not app.volume_avg_table.get_children()


def test_quality_window_side_menu_hidden_on_discrepancy_tab_and_calendar(tmp_path, tk_root, monkeypatch):
    sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "Source_Code" / "accuracy_analysis"))
    import accuracy_app
    import test_accuracy_core as tac
    import test_qc_batches as tb
    ocr, final, img = tmp_path / "ocr", tmp_path / "final", tmp_path / "img"
    final.mkdir()
    tb.make_csv(ocr / "2026-12-09" / "20261207_9001SC.csv", "20261207_9001SC", count=2)
    tb.make_images(img / "20261207_9001SC", 2)
    lines = ["00000000.TIF".ljust(283)] + [tac.final_line(f"S_{n}.TIF", Sex="M", Weight="216") for n in (1, 2)]
    (final / "9001SC.txt").write_bytes("\r\n".join(lines).encode("latin-1"))
    monkeypatch.setattr(cfg, "PRODUCTION_CSV_DIR", ocr)
    monkeypatch.setattr(cfg, "QC_OVER_DIR", tmp_path / "qc")
    monkeypatch.setattr(cfg, "FINAL_OUTPUT_DIR", final)
    app = accuracy_app.AccuracyApp(fresh(tk_root), source="local")
    app.root.deiconify()
    app.images_var.set(str(img))
    app.refresh_batches()
    # the calendar opens inside the window, fills the box with the clicked day and closes
    app.from_var.set("19-12-2026")
    app.pick_date(app.from_var, app.setup_tiles[0][0], app.render_batches)
    app.root.update()
    pop = app.calendar_popup
    assert pop.winfo_exists() and pop.winfo_ismapped()
    day = next(b for b in pop.winfo_children()[0].winfo_children()[1].winfo_children() if b.cget("text") == "22")
    day.invoke()
    assert app.from_var.get() == "22-12-2026" and not pop.winfo_exists()
    app.from_var.set("")
    app.render_batches()
    app.select_all()
    app.analyse()
    app.root.update()
    assert app.side.winfo_ismapped()                                   # Quality Measure tab: side menu shown
    app.notebook.select(1)
    app.root.update()
    assert app.side.winfo_ismapped()                                   # Summary tab: side menu shown
    app.notebook.select(2)
    app.root.update()
    assert not app.side.winfo_ismapped()                               # Discrepancy Details tab: only the details and the picture
    app.notebook.select(0)
    app.root.update()
    assert app.side.winfo_ismapped()
    app.notebook.select(2)
    app.root.update()
    app.details_back.invoke()                                          # Back on the Discrepancy Details page: Summary and side menu
    app.root.update()
    assert app.notebook.index(app.notebook.select()) == 0 and app.side.winfo_ismapped()
    app.notebook.select(2)
    app.root.update()
    app.back_to_main()
    app.root.update()
    assert app.side.winfo_ismapped()
    app.root.withdraw()


def test_quality_summary_tab_gives_day_wise_accuracy(tmp_path, tk_root, monkeypatch):
    sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "Source_Code" / "accuracy_analysis"))
    import accuracy_app
    import test_accuracy_core as tac
    import test_qc_batches as tb
    ocr, final, img = tmp_path / "ocr", tmp_path / "final", tmp_path / "img"
    final.mkdir()
    for day, name, short, weight in (("2026-12-18", "20261207_9001SC", "9001SC", "216"), ("2026-12-20", "20261207_9002SC", "9002SC", "218")):
        tb.make_csv(ocr / day / f"{name}.csv", name, count=2)            # Weight 216 in the OCR file
        tb.make_images(img / name, 2)
        lines = ["00000000.TIF".ljust(283)] + [tac.final_line(f"S_{n}.TIF", Sex="M", Weight=weight) for n in (1, 2)]
        (final / f"{short}.txt").write_bytes("\r\n".join(lines).encode("latin-1"))
    monkeypatch.setattr(cfg, "PRODUCTION_CSV_DIR", ocr)
    monkeypatch.setattr(cfg, "QC_OVER_DIR", tmp_path / "qc")
    monkeypatch.setattr(cfg, "FINAL_OUTPUT_DIR", final)
    app = accuracy_app.AccuracyApp(fresh(tk_root), source="local")
    app.images_var.set(str(img))
    app.refresh_batches()
    app.select_all()
    app.analyse()
    table = app.summary_table
    rows = [[table.set(r, c) for c in ("day", "batches", "images", "avg", "below")] for r in table.get_children()]
    assert len(rows) == 3                                                   # two days and the DATE RANGE line, no field-wise rows
    assert rows[0][:3] == ["18-12-2026", "1", "2"] and rows[1][:3] == ["20-12-2026", "1", "2"]
    assert rows[2][0].startswith("DATE RANGE") and rows[2][1:3] == ["2", "4"]
    day1, day2, whole = (float(r[3].replace(" %", "")) for r in rows)
    assert day1 > day2 and min(day1, day2) <= whole <= max(day1, day2)     # the range is between its days
    assert app.summary_tiles[0][0].cget("text") == "2" and app.summary_tiles[3][1].cget("text") == "Best day: 18-12-2026"
    app.sum_from.set("19-12-2026")                                         # a date range: only the second day
    app.draw_summary()
    assert len(app.summary_table.get_children()) == 2 and app.summary_tiles[0][0].cget("text") == "1"
    assert "19-12-2026" in app.summary_table.set(app.summary_table.get_children()[-1], "day")
    app.sum_from.set("01-01-2027")
    app.draw_summary()
    assert app.summary_table is None and "inside the chosen range" in app.summary_message.cget("text")
    app.back_to_main()


def test_cell_table_colours_only_the_single_cells(tk_root):
    sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "Source_Code" / "accuracy_analysis"))
    import accuracy_app
    import tkinter as tk
    from tkinter import ttk
    root = fresh(tk_root)
    table = accuracy_app.CellTable(tk, ttk, root, [("f", "Field", 100, "w"), ("a", "A", 80, "e"), ("b", "B", 80, "e")])
    table.add(("Class", "85.00 %", "97.00 %"), red={1})
    table.add(("AVERAGE", "91.00 %", "92.00 %"), tag="average")
    table.render()
    table.frame.pack(fill="both", expand=True)
    root.update()
    cells = {(int(l.grid_info()["row"]), int(l.grid_info()["column"])): l for l in table.inner.winfo_children()}
    assert cells[(1, 1)].cget("fg") == accuracy_app.RED                        # the figure below the benchmark is red
    assert cells[(1, 0)].cget("fg") != accuracy_app.RED and cells[(1, 2)].cget("fg") != accuracy_app.RED   # the rest of the row is not
    assert cells[(2, 1)].cget("bg") != "#ffffff"                                # the AVERAGE line is highlighted


def test_quality_window_opens_straight_on_the_summary_of_this_month(tmp_path, tk_root, monkeypatch):
    from datetime import date
    sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "Source_Code" / "accuracy_analysis"))
    import accuracy_app
    import test_accuracy_core as tac
    import test_qc_batches as tb
    ocr, final, img = tmp_path / "ocr", tmp_path / "final", tmp_path / "img"
    final.mkdir()
    today = date.today()
    for name, short, count, folder in (("20261207_9001SC", "9001SC", 3, today.isoformat()),
                                       ("20261207_9002SC", "9002SC", 2, today.replace(day=1).isoformat()),
                                       ("20260101_9003SC", "9003SC", 4, "2020-01-01")):        # an old batch: left out
        tb.make_csv(ocr / folder / f"{name}.csv", name, count=count)
        lines = ["00000000.TIF".ljust(283)] + [tac.final_line(f"S_{n}.TIF", Sex="M", Weight="216") for n in range(1, count + 1)]
        (final / f"{short}.txt").write_bytes("\r\n".join(lines).encode("latin-1"))
    monkeypatch.setattr(cfg, "PRODUCTION_CSV_DIR", ocr)
    monkeypatch.setattr(cfg, "QC_OVER_DIR", tmp_path / "qc")
    monkeypatch.setattr(cfg, "FINAL_OUTPUT_DIR", final)
    app = accuracy_app.AccuracyApp(fresh(tk_root), source="local")
    app.images_var.set(str(img))
    app.auto_analyse("local")
    assert app.review_frame is not None and len(app.pairs) == 5                  # this month's two batches, no click needed
    assert app.sum_from.get() == today.replace(day=1).strftime("%d-%m-%Y") and app.sum_to.get() == today.strftime("%d-%m-%Y")
    assert app.notebook.index(app.notebook.select()) == 0                        # the Summary tab is the one shown
    assert "char" not in app.summary_table["columns"]                            # no overall character accuracy column
    app.back_to_main()                                                           # the button beside the download: setup page again
    assert app.review_frame is None
    app.select_all()
    app.analyse()                                                                # a manual analysis starts with an empty date range
    assert app.review_frame is not None and app.sum_from.get() == "" and app.sum_to.get() == ""
