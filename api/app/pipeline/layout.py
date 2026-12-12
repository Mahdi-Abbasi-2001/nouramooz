"""Find the questions on a PNU exam page from its layout, without relying on OCR.

A question's first line starts at the right margin; option lines and wrapped lines are indented. So
the lines that reach furthest right are the question starts, and everything down to the next start
belongs to that question.
"""
import numpy as np
from PIL import Image

Line = tuple[int, int, int, int]  # top, bottom, left, right


def _has_rule(part: np.ndarray, length: int) -> bool:
    """Is there an unbroken horizontal stroke this long? Text never has one."""
    cumulative = np.cumsum(part, axis=1, dtype=np.int32)
    return bool((cumulative[:, length:] - cumulative[:, :-length] == length).any())


def text_lines(img: Image.Image) -> list[Line]:
    """Lines of text between the header box and the footer, without the frame around the page."""
    a = np.asarray(img.convert("L"))
    h, w = a.shape
    dark = a < 120  # the watermark is lighter than this
    rules = np.where(dark.sum(axis=1) > 0.7 * w)[0]
    top = max((int(y) for y in rules if y < 0.35 * h), default=None)
    if top is None:  # not an exam page (cover, key table, something else)
        return []
    bottom = min((int(y) for y in rules if y > 0.85 * h), default=int(0.93 * h))
    body = dark[top + 8 : bottom - 8].copy()
    body[:, body.mean(axis=0) > 0.5] = False  # frame borders
    body[:, : int(0.04 * w)] = False
    body[:, int(0.965 * w) :] = False
    rows = body.sum(axis=1) > 3
    lines, y = [], 0
    while y < len(rows):
        if not rows[y]:
            y += 1
            continue
        start = y
        while y < len(rows) and rows[y]:
            y += 1
        if y - start > 0.007 * w:  # ignore specks and stray rules
            xs = np.where(body[start:y].any(axis=0))[0]
            # the frame's lower edge or footer: a long stroke, or anything that low on the page
            if _has_rule(body[start:y], w // 4) or start + top + 8 > 0.925 * h:
                continue
            lines.append((start + top + 8, y + top + 8, int(xs[0]), int(xs[-1])))
    return lines


def question_boxes(pages: list[Image.Image]) -> list[tuple[int, tuple[int, int, int, int]]]:
    """(page index, crop box) of every question of one exam, in reading order."""
    per_page = [text_lines(p) for p in pages]
    rights = [line[3] for lines in per_page for line in lines]
    if not rights:
        return []
    edge = float(np.percentile(rights, 98))
    boxes = []
    for i, (page, lines) in enumerate(zip(pages, per_page, strict=True)):
        margin = [n for n, line in enumerate(lines) if line[3] > edge - 0.02 * page.width]
        # options always separate two questions, so a margin line right under another one is the
        # wrapped end of a long question
        starts = [n for n in margin if n - 1 not in margin]
        ends = [*starts[1:], len(lines)] if starts else []
        for a, b in zip(starts, ends, strict=True):
            top, bottom = lines[a][0], lines[b - 1][1]
            left, right = int(0.035 * page.width), int(0.967 * page.width)
            boxes.append((i, (left, max(top - 8, 0), right, min(bottom + 8, page.height))))
    return boxes


def is_cover_page(img: Image.Image) -> bool:
    """Booklet dividers carry a coloured logo; exam pages are black and white."""
    hsv = np.asarray(img.convert("RGB").resize((200, 280)).convert("HSV"))
    return float(((hsv[..., 1] > 100) & (hsv[..., 2] > 80)).mean()) > 0.02
