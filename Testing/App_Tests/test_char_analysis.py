"""Character analysis tests (module kept for the separate analysis application)."""
import sys
from pathlib import Path

SRC = Path(__file__).resolve().parents[2] / "Source_Code"
sys.path[:0] = [str(SRC / s) for s in ("core", "validation")]
import app_config as cfg  # noqa: E402
import char_analysis as qc  # noqa: E402


def test_lookalike_flags():
    o = {"lookalike"}
    assert qc.analyse_value("Weight", "2l6", o) == ["'l' may be the digit 1"]
    assert qc.analyse_value("Weight", "216", o) == []
    assert qc.analyse_value("Sex", "5", o) == ["'5' may be the letter S"]
    assert qc.analyse_value("CitationNo", "AB1O23", o) == []   # mixed field: not flagged


def test_format_checks():
    f = {"format"}
    assert qc.analyse_value("DateOfViolation", "071326", f) == []
    assert qc.analyse_value("DateOfViolation", "999999", f) == ["date not found (999999)"]
    assert qc.analyse_value("DateOfViolation", "023026", f) == ["not a real calendar date"]
    assert qc.analyse_value("Time", "1330", f) == ["not a valid 12-hour time"]
    assert qc.analyse_value("Time", "0230", f) == []
    assert qc.analyse_value("Sex", "X", f) == ["should be M or F"]
    assert qc.analyse_value("YearOfVeh", "2008", f) == ["should be 2 digits"]
    assert qc.analyse_value("CitationNo", "", f) == ["no citation number"]
    assert qc.analyse_value("Make", "", f) == []


def test_symbol_flags():
    s = {"symbols"}
    assert qc.analyse_value("Make", "FORD*", s) == ["unexpected symbol '*'"]
    assert qc.analyse_value("Model", "F-150", s) == []
    assert qc.analyse_value("Weight", "21.6", s) == ["unexpected symbol '.'"]


def test_flagged_indexes_and_counts():
    rows = [dict.fromkeys(cfg.COLUMNS, ""), dict.fromkeys(cfg.COLUMNS, "")]
    rows[0].update(CitationNo="AB12345", DateOfViolation="071326")
    rows[1].update(CitationNo="AB12345", DateOfViolation="999999")
    assert qc.flagged_indexes(rows, {"format"}) == [1]
    assert qc.flagged_indexes(rows, set()) == []
    assert qc.counts("AB-12 ") == {"letters": 2, "digits": 2, "spaces": 1, "symbols": 1}


def test_batch_summary_shape():
    rows = [dict.fromkeys(cfg.COLUMNS, "") for _ in range(8)]
    for i, r in enumerate(rows):
        r["Weight"] = "216"
    rows[0]["Weight"] = "2X6"
    s = {x["Field"]: x for x in qc.batch_summary(rows)}
    assert s["Weight"]["Filled"] == 8 and s["Weight"]["Letters"] == 1 and s["Weight"]["CharactersSeenOnce"] == "X"
    assert s["Sex"]["Blank"] == 8
