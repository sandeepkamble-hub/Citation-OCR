"""Citation Learning: learns layouts from a folder of batch images, saves the file and report, flags new layouts,
and never changes an image."""
import hashlib
import sys
from pathlib import Path

import pytest

SRC = Path(__file__).resolve().parents[2] / "Source_Code"
sys.path[:0] = [str(SRC / "layout_learning"), str(SRC / "core"), str(SRC / "image_processing")]
import layout_learner as ll  # noqa: E402
import learning_app as la  # noqa: E402
from test_layout_learner import form  # noqa: E402


def make_images(root):
    batch = root / "B1"
    batch.mkdir(parents=True)
    form(batch / "00000000.tif")                       # the batch header image is skipped
    form(batch / "00000001.tif")
    form(batch / "00000002.tif", shift=12)
    form(batch / "00000003.tif", rules=(250, 420, 610, 1000, 1250, 1500))
    return batch


def test_collect_paths_skips_the_header_image(tmp_path):
    make_images(tmp_path)
    assert [p.name for p in ll.collect_paths(tmp_path)] == ["00000001.tif", "00000002.tif", "00000003.tif"]
    assert len(ll.collect_paths(tmp_path, limit=2)) == 2


def test_learning_saves_file_and_report_and_leaves_images_alone(tmp_path):
    batch = make_images(tmp_path / "images")
    before = {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in batch.iterdir()}
    result, saved, report, status = la.run_learning(tmp_path / "images", tmp_path / "out")
    assert sorted(item["images"] for item in result["layouts"]) == [1, 2]
    assert saved.is_file() and report.is_file() and "layout" in report.read_text(encoding="utf-8")
    assert set(status.values()) == {"new"}              # nothing was learned before
    assert before == {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in batch.iterdir()}


def test_second_run_marks_the_layouts_known_and_keeps_a_backup(tmp_path):
    make_images(tmp_path / "images")
    la.run_learning(tmp_path / "images", tmp_path / "out")
    _, _, _, status = la.run_learning(tmp_path / "images", tmp_path / "out")
    assert set(status.values()) == {"known"}
    assert len(list((tmp_path / "out").glob("*.bak.json"))) == 1


def test_a_new_form_is_flagged_new(tmp_path):
    make_images(tmp_path / "images")
    la.run_learning(tmp_path / "images", tmp_path / "out")
    other = tmp_path / "images2" / "B2"
    other.mkdir(parents=True)
    form(other / "00000001.tif", rules=(200, 380, 800, 1150, 1400, 1650))
    _, _, _, status = la.run_learning(tmp_path / "images2", tmp_path / "out")
    assert set(status.values()) == {"new"}


def test_stop_saves_nothing_and_an_empty_folder_is_a_message(tmp_path):
    make_images(tmp_path / "images")
    result, saved, report, status = la.run_learning(tmp_path / "images", tmp_path / "out", should_stop=lambda: True)
    assert result is None and not (tmp_path / "out").exists()
    (tmp_path / "empty").mkdir()
    with pytest.raises(ValueError):
        la.run_learning(tmp_path / "empty", tmp_path / "out")


def test_window_shows_the_result_table(tmp_path):
    tk = pytest.importorskip("tkinter")
    make_images(tmp_path / "images")
    outcome = la.run_learning(tmp_path / "images", tmp_path / "out")
    try:
        root = tk.Tk()
    except tk.TclError:
        pytest.skip("no display")
    root.withdraw()
    app = la.LearningApp(root)
    app._show(*outcome)
    assert len(app.table.get_children()) == 2 and "Done: 3 images" in app.state_var.get()
    root.destroy()
