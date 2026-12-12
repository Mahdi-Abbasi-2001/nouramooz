"""Compare OCR engines on hand-transcribed pages.

Layout:  <dir>/page01.png  +  <dir>/page01.txt (the correct transcription), ...
Run:     python -m scripts.ocr_benchmark data/ocr_gold --engines tesseract vision_llm
Reports character error rate (CER, lower is better) and seconds per page.
"""
import argparse
import time
from pathlib import Path

from app.ocr import get_engine


def levenshtein(a: str, b: str) -> int:
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        cur = [i]
        for j, cb in enumerate(b, 1):
            cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (ca != cb)))
        prev = cur
    return prev[-1]


def normalize(s: str) -> str:
    return " ".join(s.split())


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("folder")
    ap.add_argument("--engines", nargs="+", default=["tesseract", "vision_llm"])
    args = ap.parse_args()
    pages = sorted(Path(args.folder).glob("*.png")) + sorted(Path(args.folder).glob("*.jpg"))
    pages = [p for p in pages if p.with_suffix(".txt").exists()]
    if not pages:
        raise SystemExit("No page images with matching .txt ground truth found")
    print(f"{len(pages)} pages")
    for name in args.engines:
        try:
            engine = get_engine(name)
        except Exception as e:
            print(f"{name}: unavailable ({e})")
            continue
        errors = chars = 0
        t0 = time.time()
        for p in pages:
            truth = normalize(p.with_suffix(".txt").read_text(encoding="utf-8"))
            got = normalize(engine.read(p.read_bytes()))
            errors += levenshtein(truth, got)
            chars += len(truth)
        cer = errors / max(chars, 1)
        print(f"{name:12s} CER {cer:.3f}  {(time.time() - t0) / len(pages):.1f}s/page")


if __name__ == "__main__":
    main()
