"""Batch-wise progress in the window: one row per batch, Waiting -> Reading -> Done / Skipped."""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "Source_Code" / "batch_processing"))
tk = pytest.importorskip("tkinter")
import citation_ocr_app as app  # noqa: E402
from conftest import fresh  # noqa: E402


@pytest.fixture
def window(tmp_path, tk_root):
    for name, count in (("B1", 3), ("B2", 2), ("B3", 1)):
        (tmp_path / name).mkdir()
        for i in range(count):
            (tmp_path / name / f"{i:08d}.TIF").write_bytes(b"")
    root = fresh(tk_root)
    a = app.App(root)
    a.input_var.set(str(tmp_path))
    yield a


def status(a, name):
    return a.batch_rows[name]["cells"]["status"].cget("text")


def test_rows_appear_when_folder_chosen(window):
    a = window
    assert list(a.batch_rows) == ["B1", "B2", "B3"] and all(status(a, n) == "Waiting" for n in a.batch_rows)
    assert a.tile["batches"].cget("text") == "3" and a.tile["total"].cget("text") == "6"


def test_rows_follow_the_run(window):
    a = window
    a.running, a.grand_total, a.batch_count = True, 6, 3
    a.batch_sizes = {"B1": 3, "B2": 2, "B3": 1}
    a.on_batch("start", 1, 3, "B1")
    a.on_progress(1, 3, "00000000.TIF", "ok", "match", [])
    a.on_progress(2, 3, "00000001.TIF", "ok", "match", ["top and bottom differ"])
    assert status(a, "B1") == "Reading 2 of 3" and a.batch_rows["B1"]["cells"]["warn"].cget("text") == "1"
    a.on_progress(3, 3, "00000002.TIF", "ok", "match", [])
    a.on_batch("end", 1, 3, "B1")
    assert status(a, "B1") == "Done – check" and float(a.batch_rows["B1"]["cells"]["bar"].cget("value")) == 3
    a.on_batch("start", 2, 3, "B2")
    a.on_batch("end", 2, 3, "B2")          # nothing read: its CSV already existed
    assert status(a, "B2") == "Skipped (CSV exists)" and status(a, "B3") == "Waiting"
