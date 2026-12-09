#!/usr/bin/env python3
"""Render a PPTX deck to PDF and PNG previews for inspection.

Usage:
  python3 render_preview.py <deck.pptx> --out-dir <dir> [--pages N] [--dpi 120]

Converter chain: soffice (LibreOffice) -> libreoffice -> unoconv ->
office-renderer (platform container tool, CLI or $OFFICE_RENDERER_CMD) ->
Windows PowerPoint COM. The first available converter wins.
Writes: <dir>/deck.pdf, <dir>/preview/page-001.png ...,
        <dir>/render_report.json (converter, files, warnings - always honest).
Exit 0 even if no converter exists; the report records the failure so the
caller can state it in result.json limits. Never fabricate a preview.
"""
import argparse
import json
import os
import subprocess
import sys
from shutil import which


def run(cmd, timeout=900, **kw):
    try:
        return subprocess.run(cmd, capture_output=True, text=True, timeout=timeout, **kw)
    except subprocess.TimeoutExpired:
        return None


def has_pdf(path):
    try:
        with open(path, "rb") as f:
            return f.read(5) == b"%PDF-"
    except Exception:
        return False


def has_png(path):
    try:
        with open(path, "rb") as f:
            return f.read(8) == b"\x89PNG\r\n\x1a\n"
    except Exception:
        return False


def try_soffice(pptx, out_dir, exe_name):
    exe = which(exe_name)
    if not exe:
        return None
    os.makedirs(out_dir, exist_ok=True)
    r = run([exe, "--headless", "--norestore", "--convert-to", "pdf",
             "--outdir", out_dir, pptx], timeout=900)
    pdf = os.path.join(out_dir, os.path.splitext(os.path.basename(pptx))[0] + ".pdf")
    if r is not None and r.returncode == 0 and has_pdf(pdf):
        return exe
    return None


def try_unoconv(pptx, out_dir):
    exe = which("unoconv")
    if not exe:
        return None
    os.makedirs(out_dir, exist_ok=True)
    r = run([exe, "-f", "pdf", "-o", out_dir, pptx], timeout=900)
    pdf = os.path.join(out_dir, os.path.splitext(os.path.basename(pptx))[0] + ".pdf")
    if r is not None and r.returncode == 0 and has_pdf(pdf):
        return "unoconv"
    return None


def try_office_renderer(pptx, out_dir):
    """Platform office-renderer tool (environment/resources.yaml lists it).
    Interface is defensive: $OFFICE_RENDERER_CMD wins, else the bare
    `office-renderer` executable; then scan out_dir for any new PDF."""
    os.makedirs(out_dir, exist_ok=True)
    before = set(os.listdir(out_dir))
    cmd = os.environ.get("OFFICE_RENDERER_CMD")
    if cmd:
        cmds = [[cmd, pptx, "--out", out_dir]]
    else:
        exe = which("office-renderer")
        if not exe:
            return None
        cmds = [[exe, pptx, "--out", out_dir], [exe, pptx]]
    for c in cmds:
        r = run(c, timeout=900)
        if r is None:
            continue
        for f in sorted(set(os.listdir(out_dir)) - before):
            p = os.path.join(out_dir, f)
            if has_pdf(p):
                return "office-renderer"
    pdf = os.path.join(out_dir, os.path.splitext(os.path.basename(pptx))[0] + ".pdf")
    if has_pdf(pdf):
        return "office-renderer"
    return None


def try_powerpoint(pptx, out_dir):
    if sys.platform != "win32":
        return None
    pdf = os.path.join(out_dir, os.path.splitext(os.path.basename(pptx))[0] + ".pdf")
    ps = ('$pp=New-Object -ComObject PowerPoint.Application;'
          '$d=$pp.Presentations.Open("%s",$true,$false,$false);'
          '$d.SaveAs("%s",32);$d.Close();$pp.Quit()')
    os.makedirs(out_dir, exist_ok=True)
    ps = ps.replace("%s", pptx, 1).replace("%s", pdf, 1)
    r = run(["powershell", "-NoProfile", "-Command", ps], timeout=900)
    if r is not None and r.returncode == 0 and has_pdf(pdf):
        return "powerpoint-com"
    return None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("pptx")
    ap.add_argument("--out-dir", required=True)
    ap.add_argument("--pages", type=int, default=8)
    ap.add_argument("--dpi", type=int, default=120)
    a = ap.parse_args()
    os.makedirs(a.out_dir, exist_ok=True)
    pdf = os.path.join(a.out_dir, os.path.splitext(os.path.basename(a.pptx))[0] + ".pdf")
    report = {"pptx": a.pptx, "pdf": pdf, "converter": None, "pdf_ok": False,
              "previews": [], "warnings": []}

    converter = None
    for name in ("soffice", "libreoffice"):
        converter = try_soffice(a.pptx, a.out_dir, name)
        if converter:
            break
    if converter is None:
        converter = try_unoconv(a.pptx, a.out_dir)
    if converter is None:
        converter = try_office_renderer(a.pptx, a.out_dir)
    if converter is None:
        converter = try_powerpoint(a.pptx, a.out_dir)
    if converter is None:
        report["warnings"].append(
            "no pptx->pdf converter found (soffice/libreoffice/unoconv/"
            "office-renderer/powerpoint); deck delivered without PDF/PNG "
            "preview — state this in result.json limits")
    else:
        report["converter"] = converter
        report["pdf_ok"] = has_pdf(pdf)

    prev_dir = os.path.join(a.out_dir, "preview")
    if report["pdf_ok"]:
        os.makedirs(prev_dir, exist_ok=True)
        pdftoppm = which("pdftoppm")
        if pdftoppm:
            run([pdftoppm, "-png", "-r", str(a.dpi), "-f", "1", "-l", str(a.pages),
                 pdf, os.path.join(prev_dir, "page")])
            for f in sorted(os.listdir(prev_dir)):
                p = os.path.join(prev_dir, f)
                if has_png(p):
                    report["previews"].append(p)
        if not report["previews"]:
            report["warnings"].append("pdftoppm missing/failed; no PNG previews")
    else:
        report["warnings"].append("PDF export failed; no previews generated")

    with open(os.path.join(a.out_dir, "render_report.json"), "w", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=2)
    print(json.dumps(report, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except SystemExit:
        raise
    except Exception as e:
        # FORMULA-83 element 6: never a non-zero exit; bubble into JSON.
        print(json.dumps({"ok": False, "error": "%s: %s" % (type(e).__name__, e)},
                         ensure_ascii=False))
        sys.exit(0)
