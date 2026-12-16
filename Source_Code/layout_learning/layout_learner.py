"""Layout and position learning from images only. No OCR is run and no image is changed.

For every TIFF it measures the printed structure of the form: long horizontal rules, long vertical rules and the small
square check boxes (empty or filled in). Images with the same structure form one layout. For each layout it keeps the
median position of every rule and box (in inches, so 300 and 500 DPI scans compare) and how far the positions move from
scan to scan. The result goes to learned_layouts.json, which the OCR application can read on its next build.

Positions are measured on the left part of the page only (the form); the right part of two-part pages holds pictures.
"""
import json
import statistics
import sys
from datetime import datetime
from pathlib import Path

import cv2
import numpy as np
from PIL import Image

SRC = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(SRC / "image_processing")]
import page_split  # noqa: E402

REDUCE = 4                    # the page is looked at at 1/4 size
MIN_H_RULE, MIN_V_RULE = 1.5, 0.6          # inches: shorter lines are not form rules
MATCH_TOLERANCE = 0.08        # inches: two rules at this distance (after alignment) are the same rule
MIN_MATCH = 0.75              # share of the rules two images must share to be one layout
MAX_SHIFT = 0.35              # inches: the largest scan shift tried when aligning two pages
BOX_SIZE = (0.07, 0.16)       # inches: a check box is a square of this size
SCHEMA = 1


def load_reduced(path):
    """(grey image at 1/4 size, dpi). The file is opened read-only."""
    with open(path, "rb") as handle, Image.open(handle) as image:
        dpi = float((image.info.get("dpi") or (300, 300))[0]) or 300.0
        gray = image.convert("L").reduce(REDUCE)
        return np.array(gray, dtype=np.uint8), dpi


def _components(binary, kernel):
    opened = cv2.morphologyEx(binary, cv2.MORPH_OPEN, kernel)
    count, _, stats, _ = cv2.connectedComponentsWithStats(opened, connectivity=8)
    return [tuple(int(v) for v in stats[i, :4]) for i in range(1, count)]   # x, y, w, h


def measure(path):
    """The structure of one image: {"dpi", "size_in", "h": [(y, x0, x1)], "v": [(x, y0, y1)], "boxes": [(x, y, filled)]}
    with all numbers in inches from the top left corner of the page. None if the image cannot be read."""
    try:
        gray, dpi = load_reduced(path)
    except Exception:
        return None
    per_inch = dpi / REDUCE
    limit, _info = page_split.find_left_part(gray)
    width = limit if limit else gray.shape[1]
    form = gray[:, :width]
    binary = (form < 200).astype(np.uint8)
    h_len, v_len = int(MIN_H_RULE * per_inch), int(MIN_V_RULE * per_inch)
    horizontal = [(y + h / 2, x, x + w) for x, y, w, h in _components(binary, cv2.getStructuringElement(cv2.MORPH_RECT, (h_len, 1)))
                  if h <= 0.12 * per_inch]
    vertical = [(x + w / 2, y, y + h) for x, y, w, h in _components(binary, cv2.getStructuringElement(cv2.MORPH_RECT, (1, v_len)))
                if w <= 0.12 * per_inch]
    scale = 1 / per_inch
    return {
        "dpi": dpi, "size_in": [round(gray.shape[1] * REDUCE / dpi, 2), round(gray.shape[0] * REDUCE / dpi, 2)],
        "left_part_in": round(width * REDUCE / dpi, 2) if limit else None,
        "h": sorted((round(y * scale, 3), round(a * scale, 3), round(b * scale, 3)) for y, a, b in horizontal),
        "v": sorted((round(x * scale, 3), round(a * scale, 3), round(b * scale, 3)) for x, a, b in vertical),
        "boxes": [],
    }


def measure_boxes(path, limit_in):
    """Check boxes at 1/2 size: square outlines 0.07-0.16 inch wide. filled = no white inside."""
    with open(path, "rb") as handle, Image.open(handle) as image:
        dpi = float((image.info.get("dpi") or (300, 300))[0]) or 300.0
        gray = np.array(image.convert("L").reduce(2), dtype=np.uint8)
    per_inch = dpi / 2
    if limit_in:
        gray = gray[:, : int(limit_in * per_inch)]
    binary = (gray < 160).astype(np.uint8)
    contours, hierarchy = cv2.findContours(binary, cv2.RETR_CCOMP, cv2.CHAIN_APPROX_SIMPLE)
    boxes = []
    low, high = BOX_SIZE[0] * per_inch, BOX_SIZE[1] * per_inch
    for index, contour in enumerate(contours):
        if hierarchy[0][index][3] != -1:
            continue                                   # an inner contour: a hole, not an outline
        x, y, w, h = cv2.boundingRect(contour)
        if not (low <= w <= high and low <= h <= high) or not 0.75 <= w / h <= 1.33:
            continue
        has_hole = hierarchy[0][index][2] != -1
        if cv2.contourArea(contour) < 0.5 * w * h:
            continue
        boxes.append((round((x + w / 2) / per_inch, 3), round((y + h / 2) / per_inch, 3), not has_hole))
    return boxes


def _align(reference, rules):
    """The shift (inches) that makes `rules` fit `reference` best, and the share of reference rules matched."""
    if not reference or not rules:
        return 0.0, 0.0
    best = (0.0, -1.0)
    candidates = {round(r - q, 2) for r in reference[:8] for q in rules[:12] if abs(r - q) <= MAX_SHIFT}
    for shift in candidates | {0.0}:
        shifted = [q + shift for q in rules]
        hit = sum(any(abs(r - q) <= MATCH_TOLERANCE for q in shifted) for r in reference)
        score = hit / len(reference)
        if score > best[1]:
            best = (shift, score)
    return best


def _signature(structure):
    return [y for y, _, _ in structure["h"]]


def _similar(layout, structure):
    """(shift_y, share) if the page has the layout's structure, else None."""
    if abs(layout["dpi"] - structure["dpi"]) > 1 or abs(layout["size_in"][0] - structure["size_in"][0]) > 0.6:
        return None
    shift, share = _align(layout["rep_h"], _signature(structure))
    mine = _signature(structure)
    back = sum(any(abs(r + 0 - (q + shift)) <= MATCH_TOLERANCE for r in layout["rep_h"]) for q in mine) / max(1, len(mine))
    return (shift, min(share, back)) if min(share, back) >= MIN_MATCH else None


def learn(image_paths, progress=None, should_stop=None):
    """Group the images into layouts. Returns the result dictionary that is written to learned_layouts.json.
    should_stop() is asked before every image; when it returns True the images read so far are summarised."""
    layouts, unreadable, rows = [], [], []
    for number, path in enumerate(image_paths, 1):
        if should_stop and should_stop():
            break
        structure = measure(path)
        if structure is None or len(structure["h"]) < 4:
            unreadable.append(Path(path).name)
            continue
        structure["boxes"] = measure_boxes(path, structure["left_part_in"])
        chosen = None
        for layout in layouts:
            found = _similar(layout, structure)
            if found and (chosen is None or found[1] > chosen[2]):
                chosen = (layout, found[0], found[1])
        if chosen is None:
            layout = {"id": f"L{len(layouts) + 1}", "dpi": structure["dpi"], "size_in": structure["size_in"],
                      "rep_h": _signature(structure), "members": []}
            layouts.append(layout)
            chosen = (layout, 0.0, 1.0)
        layout, shift, _ = chosen
        layout["members"].append({"name": Path(path).parent.name + "/" + Path(path).name, "shift": shift, "s": structure})
        if progress:
            progress(number, len(image_paths))
    return _summarise(layouts, unreadable, min(len(image_paths), len(unreadable) + sum(len(l['members']) for l in layouts)))


def _cluster_values(values, tolerance):
    """[(median, [values])] for sorted values closer than `tolerance` to the previous one."""
    groups = []
    for value in sorted(values):
        if groups and value - groups[-1][-1] <= tolerance:
            groups[-1].append(value)
        else:
            groups.append([value])
    return [(statistics.median(g), g) for g in groups]


def _summarise(layouts, unreadable, total):
    result = {"schema": SCHEMA, "created": datetime.now().isoformat(timespec="seconds"), "images": total,
              "unreadable": unreadable, "layouts": []}
    for layout in layouts:
        members = layout["members"]
        count = len(members)
        h_rules = _cluster_values([y + m["shift"] for m in members for y, _, _ in m["s"]["h"]], MATCH_TOLERANCE)
        v_rules = _cluster_values([x for m in members for x, _, _ in m["s"]["v"]], MATCH_TOLERANCE)
        keep = lambda groups: [  # noqa: E731
            {"at_in": round(median, 3), "seen": len(group), "share": round(len(group) / count, 2),
             "spread_in": round(statistics.pstdev(group), 3)} for median, group in groups if len(group) >= 0.4 * count]
        boxes = {}
        for m in members:
            for x, y, filled in m["s"]["boxes"]:
                boxes.setdefault((round(x * 20), round((y + m["shift"]) * 20)), []).append((x, y + m["shift"], filled))
        box_list = [{"x_in": round(statistics.median(p[0] for p in g), 3), "y_in": round(statistics.median(p[1] for p in g), 3),
                     "share": round(len(g) / count, 2), "filled_share": round(sum(p[2] for p in g) / len(g), 2)}
                    for g in boxes.values() if len(g) >= 0.4 * count]
        batches = {}
        for m in members:
            batches[m["name"].split("/")[0]] = batches.get(m["name"].split("/")[0], 0) + 1
        shifts = [m["shift"] for m in members]
        result["layouts"].append({
            "id": layout["id"], "images": count, "batches": batches, "dpi": layout["dpi"],
            "page_size_in": layout["size_in"],
            "left_part_in": statistics.median(m["s"]["left_part_in"] for m in members if m["s"]["left_part_in"])
            if any(m["s"]["left_part_in"] for m in members) else None,
            "scan_shift_in": {"min": round(min(shifts), 2), "max": round(max(shifts), 2)},
            "horizontal_rules": keep(h_rules), "vertical_rules": keep(v_rules),
            "boxes": sorted(box_list, key=lambda b: (b["y_in"], b["x_in"])),
        })
    result["layouts"].sort(key=lambda item: -item["images"])
    return result


def save(result, folder):
    """Write learned_layouts.json (the previous file is kept as a dated backup) and a short report."""
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    target = folder / "learned_layouts.json"
    if target.exists():
        target.replace(folder / f"learned_layouts_{datetime.now():%Y%m%d_%H%M%S}.bak.json")
    target.write_text(json.dumps(result, indent=1), encoding="utf-8")
    return target


def collect_paths(root, limit=0):
    """The TIFFs to learn from: the batch folders under `root` (or `root` itself when it holds TIFFs). The batch header
    image 00000000 carries no form and is skipped. limit = the first N images of each batch (0 = all)."""
    root = Path(root)
    paths = []
    for batch in sorted(p for p in root.iterdir() if p.is_dir()) or [root]:
        files = sorted(p for p in batch.iterdir() if p.suffix.lower() in (".tif", ".tiff") and p.stem != "00000000")
        paths += files[:limit] if limit else files
    return paths


def load_previous(folder):
    """The learned_layouts.json of an earlier run in `folder`, or None."""
    try:
        return json.loads((Path(folder) / "learned_layouts.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def compare(previous, result):
    """{layout id of the new result: "new" | "known"} - a layout is "known" when an earlier layout has the same DPI and
    page width and shares at least 75% of its horizontal rules (the review list of the weekly learning)."""
    status = {}
    for item in result["layouts"]:
        mine = [r["at_in"] for r in item["horizontal_rules"]]
        status[item["id"]] = "new"
        for old in (previous or {}).get("layouts", []):
            if abs(old["dpi"] - item["dpi"]) > 1 or abs(old["page_size_in"][0] - item["page_size_in"][0]) > 0.6:
                continue
            theirs = [r["at_in"] for r in old["horizontal_rules"]]
            if not mine or not theirs:
                continue
            shift, share = _align(theirs, mine)
            if share >= MIN_MATCH:
                status[item["id"]] = "known"
                break
    return status


def report(result):
    lines = [f"Layout learning: {result['images']} images, {len(result['layouts'])} layouts, "
             f"{len(result['unreadable'])} not usable"]
    for item in result["layouts"]:
        lines.append(f"  {item['id']}: {item['images']} images {item['batches']}  {item['dpi']:.0f} DPI  "
                     f"{len(item['horizontal_rules'])} horizontal / {len(item['vertical_rules'])} vertical rules, "
                     f"{len(item['boxes'])} check boxes, scan shift {item['scan_shift_in']['min']}..{item['scan_shift_in']['max']} in")
    return "\n".join(lines)


def main(argv):
    import argparse
    parser = argparse.ArgumentParser(description="Learn form layouts and field-box positions from images (no OCR).")
    parser.add_argument("images", help="a folder with batch folders (or TIFFs) to learn from")
    parser.add_argument("--out", default="C:/Citations_new/Learning/Learned", help="where learned_layouts.json is written")
    parser.add_argument("--limit", type=int, default=0, help="use only the first N images of each batch (trial)")
    args = parser.parse_args(argv)
    paths = collect_paths(args.images, args.limit)
    result = learn(paths, lambda i, n: print(f"\r{i}/{n}", end="", flush=True) if i % 10 == 0 else None)
    print()
    print(report(result))
    print("written:", save(result, args.out))


if __name__ == "__main__":
    main(sys.argv[1:])
