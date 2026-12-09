"""Writes the approved batch CSV: header row, 23 columns, UTF-8 with BOM, one row per TIFF."""
import csv

import app_config as cfg


def write_batch_csv(path, rows):
    """Creates the file; refuses to overwrite an existing one."""
    with open(path, "x", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=cfg.COLUMNS)
        writer.writeheader()
        for row in rows:
            writer.writerow({name: row.get(name, "") for name in cfg.COLUMNS})
