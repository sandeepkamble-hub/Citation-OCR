"""The Phase 1 section: where it starts and ends, and that only lines inside it are used for the fields."""
import sys
from pathlib import Path

SRC = Path(__file__).resolve().parents[2] / "Source_Code"
sys.path[:0] = [str(SRC / s) for s in ("core", "ocr_engine", "field_extraction", "validation", "batch_processing")]
import extractor  # noqa: E402
import run_batch as rb  # noqa: E402
import section  # noqa: E402


def ln(text, y, x=100, h=40):
    return extractor.Line(text, [[x, y], [x + 600, y], [x + 600, y + h], [x, y + h]])


def test_end_is_citation_details_even_with_ocr_slips():
    lines = [ln("NOTICE TO", 100), ln("Date of Violation", 300), ln("CITATI0N DETAILS", 900), ln("Code and Section", 1100)]
    start, end, info = section.find_section(lines, 3000)
    assert info["end"] == "citation_details" and end == 900 and start == 100


def test_end_falls_back_to_next_block_when_no_citation_details():
    lines = [ln("Date of Violation", 300), ln("Code and Section", 1100), ln("Location of Violation at", 1200)]
    start, end, info = section.find_section(lines, 3000)
    assert info["end"] == "next_block" and end == 1100 and start == 300


def test_no_end_runs_to_page_bottom_with_warning():
    start, end, info = section.find_section([ln("Date of Violation", 300)], 3000)
    assert end == 3000 and info["end"] == "page_bottom" and "section:end_not_found" in info["warnings"]


def test_see_back_line_start_is_below_it():
    lines = [ln("See back for detailed instructions", 200), ln("CITATION DETAILS", 900)]
    start, _, info = section.find_section(lines, 3000)
    assert info["start"] == "see_back" and start == 240


def test_lines_outside_section_are_not_used_but_citation_number_is_whole_page():
    box = lambda y: [[100, y], [400, y], [400, y + 40], [100, y + 40]]  # noqa: E731
    cands = [{"text": "Sex: F", "box": box(200), "recognition_score": 0.99},     # inside
             {"text": "CITATION DETAILS", "box": box(1000), "recognition_score": 0.99},
             {"text": "Sex: M", "box": box(1500), "recognition_score": 0.99},    # below the end: ignored
             {"text": "Date of Violation", "box": box(50), "recognition_score": 0.99}]
    row, record = rb.process_image(lambda p: (cands, (2000, 3000)), Path("S_1.tif"), "B")
    assert row["Sex"] == "F" and record["section"]["end"] == "citation_details"
