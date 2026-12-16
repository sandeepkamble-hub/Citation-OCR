"""Writes the batch CSV of a phase (Phase 1: the approved 23 columns): header row, UTF-8 with BOM, one row per TIFF."""
import csv

import app_config as cfg


def write_batch_csv(path, rows, columns=cfg.COLUMNS):
    """Creates the file; refuses to overwrite an existing one."""
    with open(path, "x", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=columns)
        writer.writeheader()
        for row in rows:
            writer.writerow({name: row.get(name, "") for name in columns})
