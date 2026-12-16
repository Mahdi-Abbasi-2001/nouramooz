"""Read a PNU answer-key table (row number | letter الف/ب/ج/د) from a page image.

Whole-page OCR turns these tables into noise, so the rows are found from their ruled lines and each
answer cell is read on its own. Anything doubtful is returned as None, never guessed.
"""
import re

import numpy as np
from PIL import Image, ImageOps

DARK = 140  # ink of the letters; watermarks are lighter
RULE = 200  # table rules are drawn lighter than text in some years
LETTERS = {"الف": 0, "ا": 0, "ب": 1, "ج": 2, "د": 3}
# the header printed above each table, e.g. "1211661 - 03-04-2"
HEADER = re.compile(r"(\d{6,8})\D+(\d\d)\s*-\s*(\d\d)\s*-\s*(\d)")


def _dark(img: Image.Image, level: int = DARK) -> np.ndarray:
    return np.asarray(img.convert("L")) < level


def row_lines(img: Image.Image) -> tuple[list[int], int, int]:
    """y of each long horizontal rule, plus the left and right edge of the table."""
    d = _dark(img, RULE)
    h, w = d.shape
    ys = np.where(d.sum(axis=1) > 0.45 * w)[0]
    lines: list[int] = []
    for y in ys:
        if not lines or y - lines[-1] > 3:
            lines.append(int(y))
        else:
            lines[-1] = int(y)
    if not lines:
        return [], 0, 0
    xs = np.where(d[lines].mean(axis=0) > 0.6)[0]  # ignore watermark pixels beside the table
    return lines, int(xs[0]), int(xs[-1])


def narrow_table(img: Image.Image) -> Image.Image | None:
    """Some booklets print the key as a small three-column table on an otherwise blank page.
    Returns that table cut out, or None when the page is anything else."""
    d = _dark(img, RULE)
    ys, xs = np.where(d)
    if len(xs) == 0 or xs.max() - xs.min() > 0.5 * img.width:
        return None
    table = img.crop((xs.min(), ys.min(), xs.max() + 1, ys.max() + 1))
    return table if len(row_lines(table)[0]) >= 3 else None


def _narrow_cells(table: Image.Image, level: int = DARK) -> list[Image.Image]:
    """The answer column is the middle one, between the table's own upright rules. The tall heading
    is skipped, and a row whose rule is too faint to see is split from its neighbour."""
    lines, x0, x1 = row_lines(table)
    gaps = np.diff(lines)
    typical = float(np.median(gaps))
    ruled = np.where(_dark(table, RULE).mean(axis=0) > 0.6)[0]
    edges = [int(x) for i, x in enumerate(ruled) if i == 0 or x - ruled[i - 1] > 8]
    width = x1 - x0
    # the two rules around the middle column (the outer border is sometimes too faint to count)
    inner = edges[1:3] if len(edges) >= 4 else edges[:2]
    left, right = inner if len(inner) == 2 else (x0 + 0.36 * width, x0 + 0.68 * width)
    usual = [round(g / typical) >= 1 and abs(g - round(g / typical) * typical) <= 0.2 * typical
             for g in gaps]
    # the data starts at the first of two usual rows in a row; above it is the heading
    start = next((i for i in range(len(usual)) if usual[i] and all(usual[i : i + 2])), len(usual))
    cells = []
    for i in range(start, len(usual)):
        if not usual[i]:
            continue
        row = np.asarray(table.crop((x0, lines[i] + 3, x1, lines[i + 1] - 2)).convert("RGB"))
        r, _, b = np.median(row, axis=(0, 1))
        # the heading is printed on a tinted background; a plain white strip is not a row at all
        if r - b > 8 or row.min() > 200:
            continue
        rows = round(gaps[i] / typical)
        if i == 0 and rows > 1:  # a two-line heading
            continue
        step = gaps[i] / rows
        cells += [_letter(table, (int(left) + 3, int(lines[i] + j * step) + 4, int(right) - 1,
                                  int(lines[i] + (j + 1) * step) - 3), level, widest=0.75)
                  for j in range(rows)]
    return cells


def is_key_page(img: Image.Image) -> bool:
    """A page of evenly ruled rows whose answer column holds mostly readable letters."""
    table = narrow_table(img)
    lines, _, _ = row_lines(table or img)
    if len(lines) < 8:
        return False
    gaps = np.diff(lines)
    typical = np.median(gaps)
    if float((np.abs(gaps - typical) <= 0.25 * typical).mean()) <= 0.7:
        return False
    answers = read_key(img)
    return sum(a is not None for a in answers) > 0.6 * len(answers)


def _letter(img: Image.Image, box: tuple[int, int, int, int], level: int,
            widest: float = 0.4) -> Image.Image:
    """The ink inside an answer cell, or a blank image when it isn't one clean letter."""
    d = _dark(img.crop(box), level)
    d[d.mean(axis=1) > 0.6] = False  # leftovers of the table rules
    ys, xs = np.where(d)
    # empty, too wide to be one letter, or cut off by the edge of the crop
    if (len(xs) < 5 or xs.max() - xs.min() > widest * d.shape[1]
            or xs.min() == 0 or xs.max() == d.shape[1] - 1):
        return Image.new("L", (10, 10), 255)
    ink = Image.fromarray(np.where(d, 0, 255).astype(np.uint8)).crop(
        (xs.min(), ys.min(), xs.max() + 1, ys.max() + 1))
    return ImageOps.expand(ink, border=20, fill=255)


def answer_cells(img: Image.Image, level: int = DARK) -> list[Image.Image]:
    lines, x0, x1 = row_lines(img)
    typical = float(np.median(np.diff(lines)))
    width = x1 - x0
    # the last row often has no rule under it
    if lines[-1] + typical * 0.8 < img.height:
        lines = [*lines, min(int(lines[-1] + typical), img.height - 1)]
    cells = []
    spans = []
    for top, bottom in zip(lines, lines[1:], strict=False):
        rows = round((bottom - top) / typical)
        if rows == 1 and abs((bottom - top) - typical) <= 0.25 * typical:
            spans.append((top, bottom))
        elif rows in (2, 3) and abs((bottom - top) - rows * typical) <= 0.15 * typical:
            step = (bottom - top) / rows  # a rule is missing between these rows
            spans += [(int(top + i * step), int(top + (i + 1) * step)) for i in range(rows)]
        # anything else is the header
    for top, bottom in spans:
        # the whole letter column with room to spare: where letters sit varies between years
        box = (int(x0 + 0.14 * width), top + 4, int(x0 + 0.60 * width), bottom - 3)
        cell = _letter(img, box, level)
        if _ink_size(cell) is None and bottom == lines[-1]:
            continue  # below the last rule there is only the page footer
        cells.append(cell)
    return cells


def _ink_size(cell: Image.Image) -> tuple[int, int] | None:
    d = _dark(cell)[20:-20, 20:-20]
    return (d.shape[1], d.shape[0]) if d.size and d.any() else None


def _classify_narrow(sizes: list[tuple[int, int] | None]) -> list[int | None]:
    """The small tables use another font: الف is wide, ب square, ج as tall as الف but narrower,
    د small."""
    tall = max((h for _, h in (s for s in sizes if s)), default=0)

    def classify(size: tuple[int, int] | None) -> int | None:
        if not size:
            return None
        w, h = size
        if w / h > 1.4:
            return 0
        if h > 0.85 * tall:
            return 1 if w / h >= 0.92 else 2
        return 3 if 0.6 * tall <= h < 0.8 * tall else None

    return [classify(s) for s in sizes]


def _read_at(img: Image.Image, level: int) -> list[int | None]:
    """Shapes are compared with the other letters of the same table:
    الف is very wide, ب wide and low, ج as tall as الف, د clearly shorter. In between -> None."""
    table = narrow_table(img)
    cells = _narrow_cells(table, level) if table else answer_cells(img, level)
    sizes = [_ink_size(c) for c in cells]
    if table:
        return _classify_narrow(sizes)
    alef_heights = [h for w, h in (s for s in sizes if s) if w / h > 1.7]
    if not alef_heights:
        return [None] * len(sizes)
    tall = float(np.median(alef_heights))

    def classify(size: tuple[int, int] | None) -> int | None:
        if not size:
            return None
        w, h = size
        if not 0.5 * tall <= h <= 1.25 * tall:
            return None  # a speck, or something merged with the letter
        if w / h > 1.7:
            return 0
        if w / h > 1.15:
            return 1
        if h > 0.88 * tall:
            return 2
        return 3 if h < 0.8 * tall else None

    return [classify(s) for s in sizes]


# cells the watermark crosses are read again with more of the grey filtered out
INK_LEVELS = (DARK, 115, 95)


def read_key(img: Image.Image) -> list[int | None]:
    """Option index 0..3 per row, None where no level gives a clean letter."""
    result = _read_at(img, INK_LEVELS[0])
    for level in INK_LEVELS[1:]:
        if all(a is not None for a in result):
            break
        again = _read_at(img, level)
        if len(again) == len(result):
            result = [a if a is not None else b for a, b in zip(result, again, strict=True)]
    return result


def read_header(img: Image.Image) -> tuple[str, str] | None:
    """(course code, term) from the line above the table. Latin digits, so English OCR reads it."""
    import pytesseract

    top = img.crop((0, 0, img.width, int(img.height * 0.06)))
    m = HEADER.search(pytesseract.image_to_string(top, lang="eng", config="--psm 6"))
    if not m:
        return None
    code, start, _end, semester = m.groups()
    century = "13" if int(start) > 50 else "14"
    return code, f"{century}{start}{semester}"


def read_term(cover: Image.Image) -> str:
    """Term printed large on a booklet cover, e.g. "03-04-2" -> "14032"; "" if unreadable."""
    import pytesseract

    top = cover.crop((0, 0, cover.width, int(cover.height * 0.3))).convert("L")
    m = re.search(r"(\d\d)\s*-\s*(\d\d)\s*-\s*(\d)", pytesseract.image_to_string(top, lang="eng", config="--psm 6"))
    if not m:
        return ""
    start, _end, semester = m.groups()
    return f"{'13' if int(start) > 50 else '14'}{start}{semester}"
