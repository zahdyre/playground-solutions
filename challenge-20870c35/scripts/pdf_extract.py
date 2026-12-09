#!/usr/bin/env python3
"""Extract text and page images from PDF/plain sources.

Usage:
  python3 pdf_extract.py <input_file> --out <dir> [--pages N] [--dpi 150]
Writes: <dir>/<stem>.txt, <dir>/pages/page-001.png ...
Exits 0 on success, 1 on failure. Plain-text inputs are copied verbatim.
"""
import argparse
import os
import subprocess
import sys


def run(cmd, **kw):
    return subprocess.run(cmd, capture_output=True, text=True, **kw)


def find_tool(name):
    from shutil import which
    return which(name)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("input_file")
    ap.add_argument("--out", required=True)
    ap.add_argument("--pages", type=int, default=0)
    ap.add_argument("--dpi", type=int, default=150)
    a = ap.parse_args()
    src = a.input_file
    if not os.path.exists(src):
        print(f"ERROR: input not found: {src}", file=sys.stderr)
        return 1
    os.makedirs(a.out, exist_ok=True)
    stem = os.path.splitext(os.path.basename(src))[0]
    txt_path = os.path.join(a.out, stem + ".txt")
    ext = os.path.splitext(src)[1].lower()
    if ext != ".pdf":
        with open(src, "rb") as f:
            data = f.read()
        try:
            text = data.decode("utf-8")
        except UnicodeDecodeError:
            text = data.decode("latin-1", errors="replace")
        with open(txt_path, "w", encoding="utf-8") as f:
            f.write(text)
        print(f"copied plain text -> {txt_path}")
        return 0
    pdftotext = find_tool("pdftotext")
    if pdftotext:
        r = run([pdftotext, "-enc", "UTF-8", "-layout", src, txt_path])
        if r.returncode == 0 and os.path.exists(txt_path):
            print(f"pdftotext ok -> {txt_path}")
        else:
            print("pdftotext failed: " + (r.stderr or "")[:300], file=sys.stderr)
            pdftotext = None
    if not pdftotext:
        try:
            import fitz  # PyMuPDF fallback
            doc = fitz.open(src)
            with open(txt_path, "w", encoding="utf-8") as f:
                for p in doc:
                    f.write(p.get_text() + "\n\f\n")
            print(f"pymupdf ok -> {txt_path}")
        except Exception as e:
            print(f"ERROR: no text extractor ({e})", file=sys.stderr)
            return 1
    # page images (for figure extraction / visual checking)
    pages_dir = os.path.join(a.out, "pages")
    n = a.pages
    if n == 0:
        try:
            import re
            info = run([pdftotext, "-enc", "UTF-8", "-layout", "-f", "1", "-l", "1", src, "-"])
            if info.returncode == 0 and info.stdout:
                m = re.search(r"Page\s+1\s+of\s+(\d+)", info.stdout[-600:])
                if m:
                    n = int(m.group(1))
        except Exception:
            pass
    if n == 0:
        n = 12  # conservative default
    os.makedirs(pages_dir, exist_ok=True)
    pdftoppm = find_tool("pdftoppm")
    if pdftoppm:
        r = run([pdftoppm, "-png", "-r", str(a.dpi), "-f", "1", "-l", str(min(n, 60)), src,
                 os.path.join(pages_dir, "page")])
        print(f"pdftoppm rc={r.returncode} pages<= {min(n, 60)} -> {pages_dir}")
        if r.returncode != 0:
            print(r.stderr[:300], file=sys.stderr)
    else:
        print("WARN: pdftoppm not found; page images skipped", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
