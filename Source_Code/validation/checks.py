"""Final checks of a finished batch. Returns a list of problems (empty = all good)."""
import csv
from pathlib import Path

import app_config as cfg


def check_batch(csv_path, tiff_names, hashes_before, hashes_after, columns=cfg.COLUMNS):
    problems = []
    with open(csv_path, newline="", encoding="utf-8-sig") as handle:
        rows = list(csv.reader(handle))
    if not rows or tuple(rows[0]) != tuple(columns):
        problems.append(f"header is not the approved {len(columns)} columns")
    data = rows[1:]
    if len(data) != len(tiff_names):
        problems.append(f"row count {len(data)} differs from TIFF count {len(tiff_names)}")
    if any(len(r) != len(columns) for r in data):
        problems.append(f"a row does not have {len(columns)} cells")
    if [r[1] for r in data if len(r) > 1] != [Path(n).stem for n in tiff_names]:
        problems.append("ImageNumber values do not match the TIFF names in order")
    if hashes_before != hashes_after:
        problems.append("a source TIFF changed")
    return problems
