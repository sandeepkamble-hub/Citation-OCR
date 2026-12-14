"""Reads only the text lines the field rules can use (speed change, 2026-12-09).

The OCR spends 75-90% of its time recognising text lines, and about 40% of the lines on a form page are instruction
or legal text the rules never look at. The rules use: (1) the lines of the Phase 1 section (from its start to its end
anchor), (2) the citation number at the top right and under the barcode at the bottom right.

So the lines are read from the top of the page downwards, a few at a time. As soon as the end of the section is known,
reading stops, except for the short lines in the two citation-number areas. If the end of the section is never found,
every line is read (exactly as before). Pure logic with the reading function passed in, so it can be tested.
"""
import extractor
import section

CHUNK = 12                  # lines read per step
NEXT_BLOCK_WINDOW = 0.12    # share of the page height to read past a "next block" end anchor, in case the real end follows
MAX_NUMBER_WIDTH = 0.30     # a citation number written along the page is narrower than this share of the page width ...
MAX_NUMBER_HEIGHT = 0.05    # ... and lower than this share of the page height (measured: up to 0.20 wide)
MAX_SIDEWAYS_HEIGHT = 0.30  # a number written sideways (CHP form, right edge) is at most this tall ...
MAX_SIDEWAYS_WIDTH = 0.05   # ... and this narrow (measured: 0.067 tall, 0.02 wide)


def _in_number_area(box, width, height):
    """True for a short line in the right part of the top or bottom area (where the citation number can be)."""
    left, top, right, bottom = box
    x, y = (left + right) / 2 / width, (top + bottom) / 2 / height
    if x < extractor.RIGHT_REGION:
        return False
    if not (y <= extractor.TOP_REGION or y >= extractor.BOTTOM_REGION):
        return False
    w, h = (right - left) / width, (bottom - top) / height
    return (w <= MAX_NUMBER_WIDTH and h <= MAX_NUMBER_HEIGHT) or (w <= MAX_SIDEWAYS_WIDTH and h <= MAX_SIDEWAYS_HEIGHT)


def read_needed(boxes, page_size, read, chunk=CHUNK):
    """{index: (text, score)} for the lines that were read.

    boxes: [(left, top, right, bottom)] in page coordinates. read(indices) -> [(text, score)] in the same order.
    """
    width, height = page_size
    order = sorted(range(len(boxes)), key=lambda i: (boxes[i][1], boxes[i][0]))
    done, lines = {}, []
    position = 0
    end_y = None
    while position < len(order):
        batch = order[position:position + chunk]
        position += len(batch)
        for index, (text, score) in zip(batch, read(batch)):
            left, top, right, bottom = boxes[index]
            done[index] = (text, score)
            lines.append(extractor.Line(text, [[left, top], [right, top], [right, bottom], [left, bottom]], score))
        _start, section_end, info = section.find_section(lines, height)
        frontier = boxes[batch[-1]][1]
        if info["end"] == "citation_details" or (info["end"] == "next_block" and frontier > section_end + NEXT_BLOCK_WINDOW * height):
            end_y = section_end
            break
    if end_y is not None and position < len(order):
        rest = [i for i in order[position:] if _in_number_area(boxes[i], width, height)]
        for start in range(0, len(rest), chunk):
            part = rest[start:start + chunk]
            for index, item in zip(part, read(part)):
                done[index] = item
    return done
