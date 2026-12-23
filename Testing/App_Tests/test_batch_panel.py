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
    a.select_all_batches()          # the user ticks the batches (nothing is ticked at first)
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


def test_batch_list_under_the_input_folder(window):
    a = window
    assert a.batch_list.size() == 3 and a.ticked == {0, 1, 2}                      # (ticked by the fixture)
    a.input_var.set(a.input_var.get() + "/")                                       # a folder that is picked afresh: nothing ticked
    assert a.ticked == set() and all(a.batch_list.get(i).startswith(app.TICK_OFF) for i in range(3))
    assert a.selected_batches() == [] and a.tile["batches"].cget("text") == "\u2013"
    a.ticked = {1}                                                                  # only B2
    a._show_ticks()
    a.selection_changed()
    assert [b.name for b in a.selected_batches()] == ["B2"]
    assert a.batch_list.get(0).startswith(app.TICK_OFF) and a.batch_list.get(1).startswith(app.TICK_ON)
    assert list(a.batch_rows) == ["B2"]                                            # the progress panel shows the ticked batch only
    assert a.tile["batches"].cget("text") == "1" and a.tile["total"].cget("text") == "2"
    a.output_var.set(a.output_var.get() + "x")                                     # other refreshes keep the choice
    assert [b.name for b in a.selected_batches()] == ["B2"]
    a.select_all_batches()
    assert a.tile["batches"].cget("text") == "3"
    a.clear_batch_selection()
    assert a.selected_batches() == [] and a.tile["batches"].cget("text") == "\u2013"


def test_clicking_a_batch_ticks_it(window):
    a = window
    a.select_all_batches()

    class Click:       # a mouse click on the first line
        y = 3
    a.toggle_batch(Click)
    assert 0 not in a.ticked and [b.name for b in a.selected_batches()] == ["B2", "B3"]
    a.toggle_batch(Click)
    assert 0 in a.ticked


def test_list_and_folder_are_in_one_card(window):
    a = window
    assert a.batch_list.master.master is a.select_all_button.master.master          # the list and its buttons share one card


def test_batches_two_folders_deep_are_listed(tmp_path, tk_root):
    (tmp_path / "Empty").mkdir()
    (tmp_path / "Empty" / "Thumbs.db").write_bytes(b"")
    (tmp_path / "Group" / "B9").mkdir(parents=True)
    (tmp_path / "Group" / "B9" / "00000001.TIF").write_bytes(b"")
    root = fresh(tk_root)
    a = app.App(root)
    a.input_var.set(str(tmp_path))
    assert a.batch_list.size() == 1 and "Group" in a.batch_list.get(0) and "B9" in a.batch_list.get(0)
    assert a.selected_batches() == [] and a.ticked == set()
