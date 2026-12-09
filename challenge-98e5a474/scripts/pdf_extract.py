#!/usr/bin/env python3
"""
PDF text / page-image extraction helper for sci-diagram.

Tries pdftotext first (text layer). Falls back to pdftoppm for raster pages
so an OCR pass can be applied by the agent when the PDF is a pure scan.

Usage:
  python3 pdf_extract.py --pdf FILE --out-dir DIR [--pages] [--dpi 200]
Outputs:
  <name>.txt          extracted text (may be empty)
  pages/page-N.png    rasterized pages (with --pages)
  <name>.extract.json machine-readable summary
"""
import argparse
import json
import shutil
import subprocess
import sys
from pathlib import Path


def run(cmd, timeout=180):
    try:
        r = subprocess.run(cmd, capture_output=True, timeout=timeout)
        return r.returncode, r.stdout, r.stderr
    except FileNotFoundError:
        return 127, b"", b"tool not found"
    except Exception as e:
        return -1, b"", str(e).encode()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--pdf", required=True)
    ap.add_argument("--out-dir", required=True)
    ap.add_argument("--pages", action="store_true")
    ap.add_argument("--dpi", type=int, default=200)
    args = ap.parse_args()

    pdf = Path(args.pdf)
    out = Path(args.out_dir)
    out.mkdir(parents=True, exist_ok=True)
    stem = pdf.stem
    summary = {"pdf": str(pdf), "text_bytes": 0, "pages": 0, "tools": {}}

    text_path = out / (stem + ".txt")
    if shutil.which("pdftotext"):
        rc, so, se = run(["pdftotext", "-layout", str(pdf), str(text_path)])
        summary["tools"]["pdftotext"] = {"rc": rc, "stderr": se.decode(errors="ignore")[:200]}
        if text_path.exists():
            summary["text_bytes"] = text_path.stat().st_size
    else:
        summary["tools"]["pdftotext"] = "missing"

    if args.pages:
        pages_dir = out / "pages"
        pages_dir.mkdir(exist_ok=True)
        if shutil.which("pdftoppm"):
            rc, so, se = run(["pdftoppm", "-r", str(args.dpi), "-png",
                              str(pdf), str(pages_dir / "page")])
            summary["tools"]["pdftoppm"] = {"rc": rc,
                                            "stderr": se.decode(errors="ignore")[:200]}
            summary["pages"] = len(list(pages_dir.glob("*.png")))
        else:
            summary["tools"]["pdftoppm"] = "missing"

    (out / (stem + ".extract.json")).write_text(
        json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    try:
        main()
    except Exception as e:  # noqa: BLE001
        print(json.dumps({"status": "failed", "error": str(e),
                          "note": "honest failure reported; exit code stays 0"},
                         ensure_ascii=False, indent=2))
        sys.exit(0)
