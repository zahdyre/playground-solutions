#!/usr/bin/env python3
"""Extract text, page images and figure crops from a paper PDF / plain source.

Usage:
  python3 pdf_extract.py <input_file> --out <dir> [--dpi 200] [--max-pages 60]

Writes into <dir>:
  <stem>.txt              page-marked text (pages separated by \f), UTF-8
  meta.json               n_pages / text chars / has_text_layer / tools used
  pages/page-001.png ...  full-page renders (pdftoppm, PyMuPDF fallback)
  figures/fig-<p>-<i>.png figure crops: largest embedded raster/vector image
                          bounding boxes per page via PyMuPDF get_image_info
  figures/figures_report.json  {id, page, bbox_pt, w_pt, h_pt, area_frac}
  captions.json           figure/table captions and in-text citations per page

Only a scanned PDF (no text layer) should be routed to OCR afterwards; this
script reports has_text_layer so the caller can decide. Never fabricate: if a
tool is missing, the report records it honestly.
"""
import argparse
import json
import os
import re
import subprocess
import sys
from shutil import which

CAP_RE = re.compile(
    r"^\s*(?:[-*•·]\s*)?(Fig(?:ure)?\.?\s*\d+|Table\.?\s*\d+|图\s*\d+[：:]?|表\s*\d+[：:]?)\s*[.:：\-—]?\s*(.{2,})$",
    re.IGNORECASE)
CITE_RE = re.compile(
    r"(?:Fig(?:ure)?\.?\s*\d+|Table\.?\s*\d+|图\s*\d+|表\s*\d+)(?:\s*[a-z]?\s*(?:and|,|、)\s*(?:Fig(?:ure)?\.?\s*\d+|Table\.?\s*\d+|图\s*\d+|表\s*\d+))*",
    re.IGNORECASE)


def run(cmd, **kw):
    return subprocess.run(cmd, capture_output=True, text=True, **kw)


def page_count_pdftotext(src):
    pdftotext = which("pdftotext")
    if not pdftotext:
        return 0
    r = run([pdftotext, "-enc", "UTF-8", "-layout", "-f", "1", "-l", "1", src, "-"])
    if r.returncode == 0 and r.stdout:
        m = re.search(r"Page\s+1\s+of\s+(\d+)", r.stdout[-800:])
        if m:
            return int(m.group(1))
    return 0


def extract_text(src, out_dir, stem):
    txt_path = os.path.join(out_dir, stem + ".txt")
    ext = os.path.splitext(src)[1].lower()
    if ext != ".pdf":
        with open(src, "rb") as f:
            data = f.read()
        for enc in ("utf-8", "gb18030", "latin-1"):
            try:
                text = data.decode(enc)
                break
            except UnicodeDecodeError:
                continue
        with open(txt_path, "w", encoding="utf-8") as f:
            f.write(text)
        return "copy", text, 1
    pdftotext = which("pdftotext")
    text = ""
    used = None
    if pdftotext:
        r = run([pdftotext, "-enc", "UTF-8", "-layout", src, txt_path])
        if r.returncode == 0 and os.path.exists(txt_path):
            used = "pdftotext"
            with open(txt_path, encoding="utf-8") as f:
                text = f.read()
    if used is None:
        try:
            import fitz
            doc = fitz.open(src)
            parts = []
            for p in doc:
                parts.append(p.get_text())
            text = "\n\f\n".join(parts)
            with open(txt_path, "w", encoding="utf-8") as f:
                f.write(text)
            used = "pymupdf"
        except Exception as e:
            print("ERROR: no text extractor (%s)" % e, file=sys.stderr)
            return None, "", 0
    return used, text, 0


def render_pages(src, out_dir, n_pages, dpi):
    pages_dir = os.path.join(out_dir, "pages")
    os.makedirs(pages_dir, exist_ok=True)
    pdftoppm = which("pdftoppm")
    ok = 0
    if pdftoppm:
        r = run([pdftoppm, "-png", "-r", str(dpi), "-f", "1", "-l", str(min(n_pages, 60)),
                 src, os.path.join(pages_dir, "page")])
        if r.returncode == 0:
            ok = len([f for f in os.listdir(pages_dir) if f.endswith(".png")])
    if ok == 0:
        try:
            import fitz
            doc = fitz.open(src)
            for i, p in enumerate(doc):
                if i >= min(n_pages, 60):
                    break
                pix = p.get_pixmap(dpi=dpi)
                pix.save(os.path.join(pages_dir, "page-%03d.png" % (i + 1)))
                ok += 1
        except Exception:
            pass
    return ok


def crop_figures(src, out_dir, n_pages, dpi):
    """Crop embedded-image bounding boxes from each page via PyMuPDF."""
    fig_dir = os.path.join(out_dir, "figures")
    os.makedirs(fig_dir, exist_ok=True)
    report = []
    try:
        import fitz
    except ImportError:
        print("WARN: PyMuPDF not installed; figure crops skipped", file=sys.stderr)
        return report
    doc = fitz.open(src)
    scale = dpi / 72.0
    idx = 0
    for pno in range(min(len(doc), n_pages)):
        page = doc[pno]
        pr = page.rect
        area_page = pr.width * pr.height
        infos = []
        for info in page.get_image_info(xrefs=True):
            bbox = fitz.Rect(info["bbox"])
            w, h = bbox.width, bbox.height
            if w < 40 or h < 30:          # skip tiny icons/logos
                continue
            if (w * h) > 0.85 * area_page:  # skip near-full-page backgrounds
                continue
            infos.append((bbox, w * h))
        infos.sort(key=lambda t: -t[1])
        kept = []
        for bbox, area in infos:           # de-duplicate overlapping boxes
            if any(b.intersects(bbox) and (b.get_area(bbox) / max(1.0, bbox.get_area())) > 0.5
                   for b in [k[0] for k in kept]):
                continue
            kept.append((bbox, area))
            if len(kept) >= 4:
                break
        for bbox, area in kept:
            clip = fitz.Rect(bbox)
            try:
                pix = page.get_pixmap(matrix=fitz.Matrix(scale, scale), clip=clip)
            except Exception:
                continue
            name = "fig-%d-%d.png" % (pno + 1, idx)
            pix.save(os.path.join(fig_dir, name))
            report.append({
                "id": name, "page": pno + 1,
                "bbox_pt": [round(v, 1) for v in (bbox.x0, bbox.y0, bbox.x1, bbox.y1)],
                "w_pt": round(bbox.width, 1), "h_pt": round(bbox.height, 1),
                "area_frac": round(area / area_page, 4),
            })
            idx += 1
    return report


def scan_captions(text):
    pages = text.split("\f")
    captions = []
    citations = {}
    for pno, page in enumerate(pages, start=1):
        lines = page.splitlines()
        for i, ln in enumerate(lines):
            m = CAP_RE.match(ln)
            if m:
                label, body = m.group(1).strip(), m.group(2).strip()
                # append a short continuation line if present
                if i + 1 < len(lines) and lines[i + 1].strip() and \
                        not CAP_RE.match(lines[i + 1]) and \
                        len(lines[i + 1]) < 120 and not lines[i + 1].strip().startswith(("Fig", "Table", "图", "表")):
                    body = body + " " + lines[i + 1].strip()
                captions.append({"label": label, "caption": body, "page": pno})
        for m in CITE_RE.finditer(page):
            key = m.group(0).strip()
            citations.setdefault(key, []).append(pno)
    return captions, citations


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("input_file")
    ap.add_argument("--out", required=True)
    ap.add_argument("--dpi", type=int, default=200)
    ap.add_argument("--max-pages", type=int, default=60)
    a = ap.parse_args()
    src = a.input_file
    if not os.path.exists(src):
        print(json.dumps({"ok": False, "error": "input_not_found", "input": src},
                         ensure_ascii=False))
        return 0
    os.makedirs(a.out, exist_ok=True)
    stem = os.path.splitext(os.path.basename(src))[0]
    ext = os.path.splitext(src)[1].lower()
    tool, text, mode = extract_text(src, a.out, stem)
    if tool is None:
        # 全部提取工具缺失：如实登记（meta.json 记 no_text_tool），材料缺失走
        # SKILL 降级链（整页渲染/OCR/uncertainty），不中断交付
        meta = {"input": src, "stem": stem, "kind": "pdf" if ext == ".pdf" else "text",
                "text_tool": None, "error": "no text tool available", "text_chars": 0}
        os.makedirs(a.out, exist_ok=True)
        with open(os.path.join(a.out, "meta.json"), "w", encoding="utf-8") as f:
            json.dump(meta, f, ensure_ascii=False, indent=2)
        print(json.dumps({"ok": False, "error": "no_text_tool", "input": src},
                         ensure_ascii=False))
        return 0
    if ext == ".pdf":
        n_pages = page_count_pdftotext(src)
        if n_pages == 0:
            try:
                import fitz
                n_pages = len(fitz.open(src))
            except Exception:
                n_pages = 0
        if n_pages == 0:
            n_pages = len(text.split("\f")) or 12
        has_text = len(re.sub(r"\s", "", text)) > 80
    else:
        n_pages = len(text.split("\f"))
        has_text = True
    meta = {
        "input": src, "stem": stem, "kind": "pdf" if ext == ".pdf" else "text",
        "text_tool": tool, "n_pages": n_pages,
        "text_chars": len(text), "has_text_layer": has_text,
    }
    npages_rendered = 0
    if ext == ".pdf":
        npages_rendered = render_pages(src, a.out, n_pages, a.dpi)
        meta["pages_rendered"] = npages_rendered
    figs = []
    if ext == ".pdf" and has_text:
        figs = crop_figures(src, a.out, n_pages, a.dpi)
        meta["figure_crops"] = len(figs)
    captions, citations = scan_captions(text)
    os.makedirs(os.path.join(a.out, "figures"), exist_ok=True)
    with open(os.path.join(a.out, "meta.json"), "w", encoding="utf-8") as f:
        json.dump(meta, f, ensure_ascii=False, indent=2)
    with open(os.path.join(a.out, "figures", "figures_report.json"), "w", encoding="utf-8") as f:
        json.dump({"figures": figs}, f, ensure_ascii=False, indent=2)
    with open(os.path.join(a.out, "captions.json"), "w", encoding="utf-8") as f:
        json.dump({"captions": captions, "citations": citations}, f, ensure_ascii=False, indent=2)
    print("extracted: %s pages=%d chars=%d text_layer=%s pages_rendered=%d figure_crops=%d captions=%d"
          % (src, n_pages, len(text), has_text, npages_rendered, len(figs), len(captions)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
