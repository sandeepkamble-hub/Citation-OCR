"""OCR type choice in the window: Phasewise OCR (default, Phase 1) or All Phases OCR; only Phase 1 is built so far."""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "Source_Code" / "batch_processing"))
tk = pytest.importorskip("tkinter")
import citation_ocr_app as app  # noqa: E402
from conftest import fresh  # noqa: E402


@pytest.fixture
def window(monkeypatch, tk_root):
    from tkinter import messagebox

    shown = []
    monkeypatch.setattr(messagebox, "showinfo", lambda *a, **k: shown.append(a))
    monkeypatch.setattr(messagebox, "showwarning", lambda *a, **k: shown.append(a))
    root = fresh(tk_root)
    yield app.App(root), shown


def test_default_is_phasewise_phase_1(window):
    a, _ = window
    assert a.mode_var.get() == app.MODE_PHASEWISE and a.chosen_ocr() == "Phase 1"


def test_phases_not_built_do_not_start(window):
    a, shown = window
    a.phase_var.set("Phase 2")
    a.start()
    assert not a.running and "Phase 2 OCR is not built yet" in shown[-1][1]
    a.mode_var.set(app.MODE_ALL)
    a.mode_changed()
    assert a.chosen_ocr() == "All phases" and not a.phase_box_shown()
    a.start()
    assert not a.running and "All phases OCR is not built yet" in shown[-1][1]


def test_phase_list_shown_again_for_phasewise_and_no_counts_before_a_batch(window):
    a, _ = window
    a.mode_var.set(app.MODE_ALL)
    a.mode_changed()
    a.mode_var.set(app.MODE_PHASEWISE)
    a.mode_changed()
    assert a.phase_box_shown()
    assert a.input_var.get() == "" and a.tile["batches"].cget("text") == "–" and a.tile["total"].cget("text") == "–"
