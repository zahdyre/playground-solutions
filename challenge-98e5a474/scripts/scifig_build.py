#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""scifig command line: inspect inputs, build a figure from a spec, audit an SVG.

    python3 scifig_build.py inspect [--input DIR] [--case FILE] [--out FILE]
    python3 scifig_build.py build   --spec SPEC.json --out DIR [--work DIR]
                                    [--case FILE] [--baseline RESOLVED.json]
    python3 scifig_build.py audit  --svg FILE [--spec SPEC.json] [--out FILE]

Every command prints a short summary and writes the full JSON report.
"""
import argparse
import hashlib
import io
import json
import os
import re
import shutil
import struct
import sys
import traceback
import warnings

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import scifig_common as C  # noqa: E402

SCHEMA = "scifig-result/1"


def _pkg_file(*parts):
    return os.path.join(os.path.dirname(HERE), *parts)


# ------------------------------------------------------------------ case.json
def contract_fields(case):
    """Return [(name, description)] from any plausible output_contract shape."""
    oc = case.get("output_contract") if isinstance(case, dict) else None
    if oc is None:
        for key in ("output_contract", "outputs", "output", "result_contract"):
            if isinstance(case, dict) and key in case:
                oc = case[key]
                break
    fields = []
    if oc is None:
        return fields
    if isinstance(oc, dict):
        for k in ("fields", "properties", "required", "schema"):
            if k in oc and isinstance(oc[k], (list, dict)):
                return contract_fields({"output_contract": oc[k]})
        for k, v in oc.items():
            if isinstance(v, dict) and "type" not in v and ("fields" in v or "properties" in v):
                fields.extend(contract_fields({"output_contract": v}))
            elif isinstance(v, (str, int, float, bool)) or v is None:
                fields.append((str(k), "" if v is None else str(v)))
            elif isinstance(v, dict) and ("description" in v or "desc" in v or "requirement" in v):
                fields.append((str(k), str(v.get("description") or v.get("desc") or v.get("requirement"))))
            elif isinstance(v, dict):
                fields.append((str(k), json.dumps(v, ensure_ascii=False)[:300]))
    elif isinstance(oc, list):
        for item in oc:
            if isinstance(item, str):
                m = re.match(r"^\s*([A-Za-z0-9_\-]+)\s*[:：]\s*(.*)$", item)
                if m and len(m.group(1)) <= 48:
                    fields.append((m.group(1), m.group(2)))
                else:
                    fields.append((item[:60], item))
            elif isinstance(item, dict):
                name = item.get("name") or item.get("id") or item.get("key") or item.get("field")
                if name:
                    fields.append((str(name), str(item.get("description") or item.get("desc")
                                                   or item.get("requirement") or "")))
                else:
                    fields.extend(contract_fields({"output_contract": item}))
    return fields


def _find_strings(obj, path="$", out=None, min_len=40):
    out = [] if out is None else out
    if isinstance(obj, str):
        if len(obj) >= min_len:
            out.append((path, obj))
    elif isinstance(obj, dict):
        for k, v in obj.items():
            _find_strings(v, "%s.%s" % (path, k), out, min_len)
    elif isinstance(obj, list):
        for i, v in enumerate(obj[:50]):
            _find_strings(v, "%s[%d]" % (path, i), out, min_len)
    return out


# ------------------------------------------------------------------ inspect
def png_size(path):
    try:
        with open(path, "rb") as f:
            head = f.read(24
                          )
        if head[:8] == b"\x89PNG\r\n\x1a\n":
            w, h = struct.unpack(">II", head[16:24])
            return [w, h]
    except Exception:
        pass
    return None


def inspect_table(path):
    info = {"file": os.path.basename(path), "kind": "table"}
    try:
        tbl = C.load_table(path)
    except Exception as e:  # noqa: BLE001
        info["error"] = str(e)
        return info
    rows, cols = tbl["rows"], tbl["columns"]
    info.update({"sheet": tbl["sheet"], "header_row": tbl["header_row"],
                 "n_rows": len(rows), "columns": cols, "notes": tbl["notes"]})
    if path.lower().endswith(".json") and (len(rows) == 0 or len(cols) <= 1):
        info["kind"] = "json"
        info["note"] = "JSON file that is not a data table (a figure spec or other document)"
        info.pop("columns_summary", None)
        info.pop("sample_rows", None)
    info["sample_rows"] = [[C.cell_str(r, c)[:40] if C.cell_str(r, c) else None for c in cols]
                           for r in rows[:3]]
    num = {}
    for c in cols:
        vals = [C.to_num(C.cell(r, c)) for r in rows]
        ok = [v for v, f in vals if f in ("ok", "censored")]
        if ok and len(ok) >= max(1, len(rows) // 2):
            num[c] = {"min": C.format_float(min(ok)), "max": C.format_float(max(ok)),
                      "n_numeric": len(ok), "n_missing_or_text": len(rows) - len(ok)}
        else:
            uniq = []
            for r in rows:
                s = C.cell_str(r, c)
                if s and s not in uniq:
                    uniq.append(s)
            num[c] = {"kind": "text", "n_unique": len(uniq),
                      "values": uniq[:8] + (["..."] if len(uniq) > 8 else [])}
    info["columns_summary"] = num
    return info


def inspect_pdf(path):
    info = {"file": os.path.basename(path), "kind": "pdf"}
    try:
        import pymupdf
        doc = pymupdf.open(path)
        info["pages"] = len(doc)
        info["first_page_text"] = doc[0].get_text()[:600]
        info["page_size_mm"] = [round(v * 25.4 / 72, 1) for v in (doc[0].rect.width, doc[0].rect.height)]
    except ImportError:
        info["pages"] = None
        info["note"] = "PyMuPDF is not installed; use the platform PDF text tool to read this file"
    except Exception as e:  # noqa: BLE001
        info["error"] = str(e)
    return info


def inspect_other(path):
    ext = os.path.splitext(path)[1].lower()
    info = {"file": os.path.basename(path), "kind": ext.lstrip(".") or "file"}
    if ext == ".svg":
        try:
            import scifig_verify as V
            svg = V.Svg(path)
            info["texts"] = sorted({t["text"] for t in svg.texts if t["text"]})[:60]
            info["n_text_objects"] = len(svg.texts)
            info["has_scifig_metadata"] = "scifig-meta" in svg.text_raw
            if svg.width_pt:
                info["size_mm"] = [round(svg.width_pt * 25.4 / 72, 1), round(svg.height_pt * 25.4 / 72, 1)]
        except Exception as e:  # noqa: BLE001
            info["error"] = "not parseable as SVG: %s" % e
    elif ext in (".png", ".jpg", ".jpeg", ".tif", ".tiff", ".bmp", ".gif"):
        try:
            from PIL import Image
            im = Image.open(path)
            info["pixels"] = list(im.size)
            info["mode"] = im.mode
            if ext == ".png":
                info["pixels"] = png_size(path) or info["pixels"]
        except Exception as e:  # noqa: BLE001
            info["error"] = str(e)
    return info


def cmd_inspect(args):
    import matplotlib
    from matplotlib import font_manager as fm
    inp = args.input
    case_path = args.case or os.path.join(inp, "case.json")
    rep = {"input_dir": inp, "case_file": case_path if os.path.isfile(case_path) else None,
           "matplotlib": matplotlib.__version__, "python": sys.version.split()[0]}
    if os.path.isfile(case_path):
        try:
            case = C.read_json(case_path)
        except Exception as e:  # noqa: BLE001
            rep["case_error"] = str(e)
            case = {}
        rep["case_top_keys"] = {k: type(v).__name__ for k, v in case.items()} if isinstance(case, dict) else str(type(case))
        rep["case_id"] = case.get("case_id") or case.get("id") if isinstance(case, dict) else None
        rep["output_contract_fields"] = [{"name": n, "description": d[:400]} for n, d in contract_fields(case)]
        rep["instruction_like_strings"] = [{"path": p, "text": s[:1200]} for p, s in _find_strings(case)][:12]
        rep["referenced_files"] = sorted({m for _, s in _find_strings(case, min_len=3)
                                          for m in re.findall(r"[\w\-./]+\.(?:csv|tsv|xlsx|xls|json|txt|md|pdf|png|jpg|svg)",
                                                              s)})[:40]
        task_md = os.path.join(inp, "task.md")
        if os.path.isfile(task_md):
            with open(task_md, "r", encoding="utf-8", errors="replace") as f:
                rep["task_md_head"] = f.read(1500)
    files = []
    for root, dirs, names in os.walk(inp):
        depth = root[len(inp):].count(os.sep)
        if depth >= 3:
            dirs[:] = []
        for n in sorted(names):
            if n == "case.json":
                continue
            p = os.path.join(root, n)
            ext = os.path.splitext(n)[1].lower()
            rel = os.path.relpath(p, inp)
            if ext in (".csv", ".tsv", ".xlsx", ".xlsm", ".json"):
                d = inspect_table(p)
            elif ext == ".pdf":
                d = inspect_pdf(p)
            else:
                d = inspect_other(p)
            d["path"] = rel
            d["bytes"] = os.path.getsize(p)
            files.append(d)
    rep["files"] = files
    cjk = []
    for fam in C.load_styles(_pkg_file("presets", "styles.json"))["default"]["font"]["cjk"]:
        for f in fm.fontManager.ttflist:
            if f.name == fam:
                cjk.append(fam)
                break
    rep["cjk_fonts_available"] = sorted(set(cjk))
    C.dump_json(rep, args.out)
    print("== INPUT INSPECTION ==")
    print("input dir: %s | case file: %s" % (inp, rep["case_file"]))
    if rep.get("case_top_keys"):
        print("case.json keys: %s" % ", ".join(rep["case_top_keys"]))
    if rep.get("output_contract_fields"):
        print("output_contract fields (%d): %s" % (len(rep["output_contract_fields"]),
                                                 ", ".join(f["name"] for f in rep["output_contract_fields"])))
    print("instruction-like strings: %d (full text in %s)" % (len(rep.get("instruction_like_strings", [])), args.out))
    for s in rep.get("instruction_like_strings", [])[:6]:
        print("  - %s: %s" % (s["path"], s["text"][:160].replace("\n", " ")))
    print("files:")
    for d in files:
        if d.get("kind") == "table":
            print("  [table] %s rows=%s cols=%s" % (
                d["path"], d.get("n_rows"), ",".join(d.get("columns", [])[:12])))
        elif d.get("kind") == "pdf":
            print("  [pdf]   %s pages=%s" % (d["path"], d.get("pages")))
        else:
            print("  [%s] %s" % (d.get("kind"), d["path"]))
    print("CJK fonts available: %s" % (", ".join(rep["cjk_fonts_available"]) or "NONE"))
    return rep


# ------------------------------------------------------------------ export checks
def _png_info(path):
    info = {"path": os.path.basename(path), "format": "png"}
    try:
        from PIL import Image
        im = Image.open(path)
        info["pixels"] = list(im.size)
        info["mode"] = im.mode
        dpi = im.info.get("dpi")
        if dpi:
            info["dpi"] = [round(float(v), 1) for v in dpi[:2]]
    except Exception as e:  # noqa: BLE001
        info["error"] = str(e)
    return info


def _pdf_info(path):
    info = {"path": os.path.basename(path), "format": "pdf"}
    try:
        import pymupdf
        doc = pymupdf.open(path)
        page = doc[0]
        info["pages"] = len(doc)
        info["size_mm"] = [round(page.rect.width * 25.4 / 72, 2), round(page.rect.height * 25.4 / 72, 2)]
        fonts = page.get_fonts()
        info["fonts"] = sorted({f[3].split("+")[-1] for f in fonts})
        info["fonts_embedded"] = all(f[1] != "n/a" for f in fonts) if fonts else None
        info["font_types"] = sorted({f[2] for f in fonts})
        info["text_extractable"] = bool(page.get_text().strip())
        info["color_mode"] = "RGB (matplotlib PDF output is RGB; convert to CMYK only if the journal asks)"
        info["dpi_note"] = "vector graphics and embedded fonts; raster parts at savefig.dpi"
    except ImportError:
        raw = open(path, "rb").read()
        info["fonts_embedded"] = (b"/FontFile" in raw) or None
        info["note"] = "PyMuPDF not installed; font embedding checked by scanning for /FontFile"
    except Exception as e:  # noqa: BLE001
        info["error"] = str(e)
    return info


def _svg_info(path):
    import scifig_verify as V
    svg = V.Svg(path)
    return {"path": os.path.basename(path), "format": "svg", "text_objects": len(svg.texts),
            "size_mm": [round(svg.width_pt * 25.4 / 72, 2), round(svg.height_pt * 25.4 / 72, 2)],
            "text_is_live": True, "note": "text kept as <text> (svg.fonttype=none), editable in Illustrator/Inkscape"}


def _save_rgb_image(fig, path, fmt, dpi):
    """Save PNG/TIFF and make sure the result is RGB (not RGBA) at the wanted dpi."""
    tmp = path + ".tmp"
    fig.savefig(tmp, format=fmt, dpi=dpi, facecolor="white")
    try:
        from PIL import Image
        im = Image.open(tmp)
        if im.mode != "RGB":
            bg = Image.new("RGB", im.size, (255, 255, 255))
            if im.mode in ("RGBA", "LA", "P"):
                im = im.convert("RGBA")
                bg.paste(im, mask=im.split()[-1])
            else:
                bg.paste(im.convert("RGB"))
            im = bg
        kw = {"dpi": (dpi, dpi)}
        if fmt == "tiff":
            kw["compression"] = "tiff_lzw"
        im.save(path, **kw)
    except Exception:  # noqa: BLE001
        shutil.move(tmp, path)
    finally:
        if os.path.exists(tmp):
            os.remove(tmp)


# ------------------------------------------------------------------ build
def _rc(style, fonts):
    rc = dict(style["rc"])
    mode = style["font"].get("mode", "sans")
    rc["font.family"] = "sans-serif" if mode == "sans" else "serif"
    rc["font.sans-serif" if mode == "sans" else "font.serif"] = fonts["families"]
    rc["pdf.fonttype"] = 42
    rc["ps.fonttype"] = 42
    rc["svg.fonttype"] = "none"
    rc["svg.hashsalt"] = "scifig"
    rc["text.usetex"] = False
    rc["axes.formatter.useoffset"] = True
    return rc


def _data_map_rows(resolved):
    rows = []
    for mk in resolved["marks"]:
        src = mk.get("source") or (mk.get("sources") or [{}])[0] or {}
        cols = src.get("columns") or {}
        rows.append({
            "mark_gid": mk.get("gid"), "panel": mk.get("panel"), "mark_kind": mk.get("kind"),
            "series": mk.get("series_label") if mk.get("series_label") is not None else mk.get("series"),
            "x_label": mk.get("x_label_display") or mk.get("x_label") or mk.get("label") or mk.get("node_id"),
            "value": C.format_float(mk["value"]) if isinstance(mk.get("value"), (int, float)) else mk.get("value"),
            "err_lo": C.format_float(mk["err_lo"]) if mk.get("err_lo") is not None else "",
            "err_hi": C.format_float(mk["err_hi"]) if mk.get("err_hi") is not None else "",
            "n": mk.get("n") or (mk.get("stats") or {}).get("n") or "",
            "source_file": os.path.basename(src["file"]) if src.get("file") else ("inline (spec)" if src.get("inline") else ""),
            "source_row": src.get("row", ""),
            "source_x_column": cols.get("x") or cols.get("row") or "",
            "source_value_column": cols.get("y") or cols.get("value") or "",
            "source_error_column": cols.get("error") or cols.get("error_low") or "",
        })
    return rows


TYPE_TEXT = {
    "bar": "bar chart; bar length encodes {y}", "barh": "horizontal bar chart; bar length encodes {y}",
    "line": "line chart; point height encodes {y}", "dot": "dot plot; point height encodes {y}",
    "scatter": "scatter plot; x = {x}, y = {y}", "box": "box plot: median line, box = 25th-75th percentile, "
            "whiskers = 1.5 x IQR, points beyond whiskers drawn individually",
    "heatmap": "heat map; colour encodes {y} and the value is printed in each cell",
    "schematic": "schematic; boxes are entities, arrows are relations",
}


def caption_draft(resolved, lang):
    spec = resolved["spec"]
    zh = lang == "zh"
    out = []
    title = spec.get("title") or resolved["figure_id"]
    num = str(spec.get("figure_number") or "").strip()
    if num:
        out.append(("图 %s。%s" if zh else "Figure %s. %s") % (num, title))
    else:
        out.append(("图：%s" if zh else "Figure. %s") % title)
    for pid, pinfo in resolved["figure"]["panels"].items():
        panel = pinfo.get("panel_spec") or {}
        axes = panel.get("axes") or {}
        m = panel.get("mapping") or {}
        t = pinfo.get("type")
        ylab = axes.get("ylabel") or axes.get("clabel") or m.get("y") or "value"
        xlab = axes.get("xlabel") or m.get("x") or "category"
        desc = TYPE_TEXT.get(t, t).replace("{y}", ylab).replace("{x}", xlab)
        parts = ["(%s) %s" % (panel.get("label", pid), desc)]
        errs = {mk.get("error_type") for mk in resolved["marks"] if mk.get("panel") == pid and mk.get("kind") == "errorbar"}
        if errs:
            names = {"sd": "standard deviation (SD)", "se": "standard error (SE)", "ci95": "95% confidence interval",
                     "range": "min-max range"}
            parts.append(("误差线为" if zh else "error bars show ") + ", ".join(
                names.get(e, str(e)) for e in sorted(errs)))
        ns = {mk.get("n") for mk in resolved["marks"] if mk.get("panel") == pid and mk.get("n")}
        if ns:
            parts.append(("每组 n = " if zh else "n per group = ") + ", ".join(sorted(str(v) for v in ns)))
        stats = panel.get("stats") or []
        if stats:
            parts.append(("显著性标记照录自来源，未重新计算：" if zh else "significance labels are copied from the source, "
                        "not recomputed: ") + ", ".join(str(s.get("text")) for s in stats))
        if t in ("schematic",):
            parts.append(("箭头：→ 激活/促进，⊣ 抑制" if zh else "arrows: -> activates/promotes, -| inhibits"))
        out.append(" ".join(parts) + ".")
    srcs = []
    for s in resolved.get("sources", []):
        srcs.append("%s (sha256 %s)" % (s["file"], (s.get("sha256") or "")[:12]))
    if srcs:
        out.append(("数据来源：" if zh else "Data sources: ") + "; ".join(srcs) + ".")
    skipped = [i["message"] for i in resolved.get("issues", []) if i.get("check") == "numeric_values"]
    if skipped:
        out.append(("未绘制的数据行：" if zh else "Rows not drawn: ") + " ".join(skipped))
    out.append(("（草稿：由 scifig 依据图表规格自动生成，需作者核对后使用。）" if zh else
               "(Draft generated by scifig from the figure spec; check before use.)"))
    return "\n".join(out)


def cmd_build(args):
    spec_path = os.path.abspath(args.spec)
    outdir = os.path.abspath(args.out or "output")
    workdir = os.path.abspath(args.work or os.path.dirname(spec_path))
    os.makedirs(outdir, exist_ok=True)
    os.makedirs(workdir, exist_ok=True)
    spec = C.read_json(spec_path)
    styles = C.load_styles(_pkg_file("presets", "styles.json"))
    case = C.read_json(args.case) if args.case and os.path.isfile(args.case) else {}
    ctx = {"spec_dir": os.path.dirname(spec_path), "search_dirs": ["/input", os.path.dirname(spec_path), "."]}
    result = {"schema": SCHEMA, "case_id": spec.get("case_id") or case.get("case_id") or case.get("id"),
              "figure_id": spec.get("figure_id") or os.path.splitext(os.path.basename(spec_path))[0],
              "status": "in_progress", "stage": "loading", "spec_file": os.path.basename(spec_path),
              "issues": [], "uncertainty": []}
    result_path = os.path.join(outdir, "result.json")
    C.dump_json(result, result_path)
    try:
        style = C.resolve_style(spec, styles)
        stage = "preparing data"
        import matplotlib
        from matplotlib import pyplot as plt
        import scifig_render as R
        fig = R.prepare(spec, style, ctx)
        strings = R.strings_for(fig)
        fonts = C.pick_fonts(strings, style)
        if fonts["missing_chars"]:
            fig.issue("error", "font_coverage", None,
                      "no installed font covers these characters: %s" % " ".join(fonts["missing_chars"][:20]))
        rc = _rc(style, fonts)
        stage = "drawing"
        with matplotlib.rc_context(rc):
            w, h = spec.get("size_mm") or style["figure"]["size_mm"]
            f = plt.figure(figsize=(w / 25.4, h / 25.4), layout="constrained")
            f.get_layout_engine().set(w_pad=style["figure"]["pad_pt"] / 72.0,
                                      h_pad=style["figure"]["pad_pt"] / 72.0,
                                      wspace=style["figure"]["wspace"], hspace=style["figure"]["hspace"])
            fig.fig = f
            panels = spec["panels"]
            grid = spec.get("grid") or R.default_grid(len(panels))
            nr, nc = int(grid[0]), int(grid[1])
            if nr * nc < len(panels):
                raise C.ScifigError("grid %s cannot hold %d panels" % (grid, len(panels)))
            axs = []
            for k, (pid, inf) in enumerate(fig.axes_info.items()):
                ax = f.add_subplot(nr, nc, k + 1)
                inf["ax"] = ax
                axs.append(ax)
            for k in range(len(panels), nr * nc):
                f.add_subplot(nr, nc, k + 1).set_visible(False)
            with warnings.catch_warnings(record=True) as wlist:
                warnings.simplefilter("always")
                R.draw_all(fig, axs)
                if all(getattr(ax, "_scifig_schematic", False) for ax in axs):
                    # a pure schematic has no axis furniture: let the drawing fill the canvas
                    f.set_layout_engine("none")
                    f.subplots_adjust(left=0.02, right=0.98, bottom=0.03,
                                      top=0.95 if any(p.get("label") for p in panels) else 0.98)
                R.finish_legends(fig)
                R.watermark(fig)
                R.title(fig)
                R.fit_text(fig, {"node": style["text"]["node_size"] - 1.0})
            for w_ in wlist:
                msg = str(w_.message)
                if "missing from" in msg or "Glyph" in msg:
                    fig.glyph_warnings.append(msg)
            text_issues = R.text_checks(fig)
            fig.issues.extend(text_issues)
            f.canvas.draw()
            dpi = f.dpi
            H = f.bbox.height
            panels_info = {}
            for pid, inf in fig.axes_info.items():
                ax = inf["ax"]
                bb = ax.get_window_extent()
                info = inf.get("info") or {}
                panels_info[pid] = {
                    "gid": "ax-%s" % pid, "type": inf["type"], "panel_spec": inf["panel"],
                    "xlim": [float(v) for v in ax.get_xlim()], "ylim": [float(v) for v in ax.get_ylim()],
                    "xscale": ax.get_xscale(), "yscale": ax.get_yscale(),
                    "axes_rect_pt": [round(bb.x0 * 72 / dpi, 3), round((H - bb.y1) * 72 / dpi, 3),
                                     round(bb.width * 72 / dpi, 3), round(bb.height * 72 / dpi, 3)],
                    "categories": info.get("categories"), "category_labels": info.get("category_labels"),
                    "numeric_x": bool(info.get("numeric_x")), "series": info.get("series")}
            stage = "exporting"
            stem = result["figure_id"]
            formats = (spec.get("export") or {}).get("formats") or style["export"]["formats"]
            exports = []
            paths = {}
            for fmt in formats:
                p = os.path.join(outdir, "%s.%s" % (stem, fmt))
                paths[fmt] = p
                if fmt == "svg":
                    f.savefig(p, format="svg", metadata={"Title": str(spec.get("title") or stem),
                                                        "Creator": "scifig", "Date": None})
                    svg_sha_first = C.sha256_file(p)
                elif fmt == "pdf":
                    f.savefig(p, format="pdf", metadata={"Title": str(spec.get("title") or stem),
                                                        "Creator": "scifig", "CreationDate": None,
                                                        "ModDate": None})
                elif fmt in ("png", "tiff"):
                    _save_rgb_image(f, p, fmt, style["export"].get(fmt + "_dpi", 600))
                else:
                    fig.issue("warn", "export_format", None, "unsupported export format %r skipped" % fmt)
            for mk in fig.marks:
                mk.pop("_text_artist", None)
            sources = [v for v in fig.sources.values() if isinstance(v, dict) and v.get("path")]
            resolved = {"schema": "scifig-resolved/1", "figure_id": stem, "spec": spec, "style": style,
                        "fonts": fonts, "figure": {"size_mm": [w, h], "dpi": dpi, "panels": panels_info},
                        "marks": fig.marks, "derived": fig.derived, "texts": fig.texts,
                        "sources": sources, "issues": fig.issues}
            # self-describing SVG: embed the data -> mark map
            if paths.get("svg") and os.path.isfile(paths["svg"]):
                with open(paths["svg"], "r", encoding="utf-8") as fh:
                    svg_text = fh.read()
                meta = {"generator": "scifig", "figure_id": stem, "case_id": result["case_id"],
                        "panels": panels_info, "marks": [{k: v for k, v in mk.items() if k != "sources"}
                                                         for mk in fig.marks],
                        "sources": sources}
                payload = json.dumps(meta, ensure_ascii=False, default=str)
                payload = (payload.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;"))
                m_svg = re.search(r"<svg\b[^>]*>", svg_text)
                if not m_svg:
                    raise C.ScifigError("SVG output has no <svg> root element")
                end = m_svg.end()
                svg_text = svg_text[:end] + '\n<metadata id="scifig-meta">%s</metadata>' % payload + svg_text[end:]
                with open(paths["svg"], "w", encoding="utf-8") as fh:
                    fh.write(svg_text)
                buf = io.BytesIO()
                f.savefig(buf, format="svg", metadata={"Title": str(spec.get("title") or stem),
                                                      "Creator": "scifig", "Date": None})
                again = hashlib.sha256(buf.getvalue()).hexdigest()
                fig.derived.append({"kind": "reproducibility",
                                    "note": "two SVG exports of the same figure in one run are byte-identical"
                                            if svg_sha_first == again else
                                            "SVG exports differ between two saves in one run",
                                    "identical": svg_sha_first == again,
                                    "svg_sha256_without_embedded_map": svg_sha_first})
            for fmt in formats:
                p = paths.get(fmt)
                if not p or not os.path.isfile(p):
                    continue
                if fmt == "png":
                    info = _png_info(p)
                elif fmt == "pdf":
                    info = _pdf_info(p)
                elif fmt == "svg":
                    info = _svg_info(p)
                elif fmt == "tiff":
                    info = _png_info(p)
                    info["format"] = "tiff"
                else:
                    info = {"format": fmt}
                info["sha256"] = C.sha256_file(p)
                info["bytes"] = os.path.getsize(p)
                exports.append(info)
            stage = "verifying"
            import scifig_verify as V
            report = V.check(paths["svg"], resolved, ctx["search_dirs"], font_report=fonts,
                             text_issues=text_issues)
            known = {i.get("check") for i in fig.issues}
            for c in report["checks"]:
                if c["status"] != "pass" and c["id"] not in known:
                    fig.issues.append({"level": "error" if c["status"] == "fail" else "warn",
                                       "check": c["id"], "panel": c.get("panel"),
                                       "message": c["detail"]})
            C.dump_json(resolved, os.path.join(outdir, "figure_spec.json"))
            C.dump_csv(_data_map_rows(resolved), os.path.join(outdir, "data_map.csv"))
            C.dump_json(report, os.path.join(outdir, "checks.json"))
            lang = spec.get("language") or ("zh" if C.has_cjk(" ".join(strings)) else "en")
            with open(os.path.join(outdir, "caption_draft.md"), "w", encoding="utf-8") as fh:
                fh.write(caption_draft(resolved, lang) + "\n")
            # source-preserving edit: compare with the baseline mapping
            change_record = []
            baseline_path = args.baseline
            if not baseline_path:
                cand = os.path.join(outdir, "figure_spec.previous.json")
                if os.path.isfile(cand):
                    baseline_path = cand
            if baseline_path and os.path.isfile(baseline_path):
                base = C.read_json(baseline_path)
                key = lambda mk: json.dumps([mk.get("gid"), mk.get("panel"), mk.get("kind"),
                                             (mk.get("source") or {}).get("file"),
                                             (mk.get("source") or {}).get("row"),
                                             (mk.get("source") or {}).get("columns"),
                                             mk.get("value"), mk.get("err_lo"), mk.get("err_hi")], sort_keys=True, default=str)
                bset = {key(m) for m in base.get("marks", [])}
                cset = {key(m) for m in fig.marks}
                changed = [k for k in ("size_mm", "title", "watermark", "legend") if base.get("spec", {}).get(k) != spec.get(k)]
                data_same = bset == cset
                change_record.append({"kind": "source_preserving_edit", "baseline": os.path.basename(baseline_path),
                                       "data_mapping_unchanged": data_same,
                                       "marks_added": len(cset - bset), "marks_removed": len(bset - cset),
                                       "changed_figure_fields": changed,
                                       "style_changed": base.get("style") != style,
                                       "note": "labels, style and size were edited through the spec; the "
                                               "source file, row and column of every mark are compared "
                                               "with the previous build"})
            if (os.path.isfile(os.path.join(outdir, "figure_spec.json")) and
                    spec.get("keep_previous_spec")):
                shutil.copy(os.path.join(outdir, "figure_spec.json"), os.path.join(outdir, "figure_spec.previous.json"))
            errors = [i for i in fig.issues if i["level"] == "error"]
            fails = [c for c in report["checks"] if c["status"] == "fail"]
            fields = contract_fields(case)
            contract = {}
            unfilled = []
            filled = _auto_contract(resolved, exports, report, change_record, spec)
            for name, desc in fields:
                key = name.strip().lower()
                if name in (spec.get("result_fields") or {}):
                    contract[name] = spec["result_fields"][name]
                else:
                    hit = None
                    for k, v in filled.items():
                        if k in key or key in k:
                            hit = v
                            break
                    if hit is None:
                        unfilled.append(name)
                        contract[name] = {"status": "unfilled", "note": "no value was produced for this contract field"}
                    else:
                        contract[name] = hit
            status = "complete"
            if errors or fails or fonts["missing_chars"] or unfilled:
                status = "partial"
            result.update({
                "status": status, "stage": "done", "case_id": result["case_id"],
                "editable_source_file": [
                    {"path": os.path.basename(paths["svg"]), "format": "svg",
                     "description": "vector drawing; every label stays editable text; each mark carries id, source row and value in <metadata id=\"scifig-meta\">",
                     "sha256": C.sha256_file(paths["svg"])} if paths.get("svg") else None,
                    {"path": "figure_spec.json", "format": "json",
                     "description": "resolved figure spec: data file, sheet, row and column for every mark, style preset, fonts",
                     "sha256": C.sha256_file(os.path.join(outdir, "figure_spec.json"))},
                    {"path": "data_map.csv", "format": "csv",
                     "description": "one line per mark: mark id -> source file, row, column, value, error",
                     "sha256": C.sha256_file(os.path.join(outdir, "data_map.csv"))}],
                "export_files": exports,
                "provenance": {"sources": sources, "spec": "figure_spec.json", "data_map": "data_map.csv",
                               "style_preset": (spec.get("style") or {}).get("preset", "default"),
                               "fonts": fonts["families"], "matplotlib": matplotlib.__version__,
                               "python": sys.version.split()[0],
                               "command": "python3 scifig_build.py build --spec %s --out %s" % (
                                   os.path.basename(spec_path), os.path.basename(outdir))},
                "change_record": change_record or [{"kind": "initial_build",
                                                    "note": "first build from the spec; no earlier version to compare"}],
                "checks": report, "issues": fig.issues,
                "uncertainty": _uncertainty(resolved, report, fonts),
                "output_contract": contract,
                "unfilled_contract_fields": unfilled,
                "caption_draft": "caption_draft.md"})
            C.dump_json(result, result_path)
            _print_summary(result)
            return result
    except Exception as e:  # noqa: BLE001
        result.update({"status": "failed", "stage": stage, "error": str(e),
                       "traceback": traceback.format_exc()[-1500:],
                       "issues": result.get("issues", [])})
        C.dump_json(result, result_path)
        print("BUILD FAILED at %s: %s" % (stage, e))
        print("honest partial result written to %s" % result_path)
        return result


def _auto_contract(resolved, exports, report, change_record, spec):
    table = {
        "editable": {"paths": [e["path"] for e in exports if e.get("format") == "svg"] + ["figure_spec.json"],
                     "note": "SVG with live text and the resolved spec"},
        "source_file": {"paths": ["figure_spec.json", "data_map.csv"],
                        "note": "spec and data map that reproduce the figure"},
        "export": {"files": exports},
        "provenance": {"sources": resolved.get("sources"), "data_map": "data_map.csv",
                       "spec": "figure_spec.json"},
        "source": {"sources": resolved.get("sources"), "data_map": "data_map.csv",
                   "spec": "figure_spec.json"},
        "mapping": {"data_map": "data_map.csv", "spec": "figure_spec.json"},
        "record": {"change_record": change_record, "provenance": {"sources": resolved.get("sources")}},
        "change": {"change_record": change_record},
        "edit": {"change_record": change_record},
        "check": {"checks": report["checks"], "summary": report["summary"]},
        "status": {"status": "see top-level status", "summary": report["summary"]},
        "uncertain": {"uncertainty": _uncertainty(resolved, report, None)},
        "caption": {"path": "caption_draft.md", "note": "draft caption generated from the spec"},
    }
    return table


def _uncertainty(resolved, report, fonts):
    out = []
    inline = [m for m in resolved.get("marks", []) if (m.get("source") or {}).get("inline")]
    if inline:
        out.append("%d marks come from values typed into the spec (data.inline) rather than a data "
                   "file; they were transcribed by the agent from the cited source and should be "
                   "checked against that source" % len(inline))
    derived = [d for d in resolved.get("derived", []) if d.get("kind") != "reproducibility"]
    if derived:
        out.append("values computed by this skill (not present in the source): %s" % "; ".join(
            d.get("kind", "?") + " " + d.get("gid", "") for d in derived))
    for c in report["checks"]:
        if c["status"] in ("warn", "fail"):
            out.append("%s: %s" % (c["id"], c["detail"]))
    if fonts and fonts.get("serif"):
        out.append("serif fonts were requested; check that the chosen journal accepts them")
    return out


def _print_summary(result):
    print("== BUILD %s ==" % result["figure_id"])
    print("status: %s | checks: pass %d, warn %d, fail %d" % (
        result["status"], result["checks"]["summary"].get("pass", 0),
        result["checks"]["summary"].get("warn", 0), result["checks"]["summary"].get("fail", 0)))
    for e in result.get("export_files", []):
        extra = ""
        if e.get("format") in ("png", "tiff"):
            extra = " %s px, %s dpi, mode %s" % (e.get("pixels"), e.get("dpi"), e.get("mode"))
        elif e.get("format") == "pdf":
            extra = " %s mm, fonts %s embedded=%s" % (e.get("size_mm"), e.get("fonts"), e.get("fonts_embedded"))
        elif e.get("format") == "svg":
            extra = " %s mm, %s text objects" % (e.get("size_mm"), e.get("text_objects"))
        print("  %-18s %s%s" % (e.get("path"), e.get("bytes"), extra))
    for i in result.get("issues", []):
        if i.get("check") not in {c["id"] for c in result["checks"]["checks"]}:
            print("  %s %s: %s" % (i.get("level", "warn").upper(), i.get("check"), i.get("message")))
    for c in result["checks"]["checks"]:
        if c["status"] != "pass":
            print("  %s %s: %s" % (c["status"].upper(), c["id"], c["detail"]))
    if result.get("unfilled_contract_fields"):
        print("  UNFILLED contract fields: %s" % ", ".join(result["unfilled_contract_fields"]))
    print("  full report: %s" % os.path.join(os.path.abspath(args_out), "result.json"))


args_out = "."


# ------------------------------------------------------------------ audit
def cmd_audit(args):
    import scifig_verify as V
    svg = V.Svg(args.svg)
    rep = {"svg": os.path.basename(args.svg), "size_mm": [round(svg.width_pt * 25.4 / 72, 2),
                                                           round(svg.height_pt * 25.4 / 72, 2)],
           "text_objects": len(svg.texts), "texts": sorted({t["text"] for t in svg.texts if t["text"]}),
           "outlined_text_groups": sum(1 for g in svg.ids if g.startswith("text_") and not svg.ids[g].get("texts")),
           "has_scifig_metadata": "scifig-meta" in svg.text_raw}
    if args.spec and os.path.isfile(args.spec):
        spec = C.read_json(args.spec)
        want = set()
        for p in spec.get("panels", []):
            axes = p.get("axes") or {}
            for k in ("xlabel", "ylabel", "clabel", "title"):
                if axes.get(k):
                    want.add(str(axes[k]))
            for v in (p.get("x_labels") or {}).values():
                want.add(str(v))
            for v in (p.get("series_labels") or {}).values():
                want.add(str(v))
        have = {normalize for normalize in (t["text"].strip() for t in svg.texts)}
        rep["expected_labels_missing"] = sorted(w for w in want if w not in have)
    C.dump_json(rep, args.out)
    print("== SVG AUDIT ==")
    print("size %s mm | %d text objects | outlined text groups: %d" % (
        rep["size_mm"], rep["text_objects"], rep["outlined_text_groups"]))
    for t in rep["texts"][:40]:
        print("  text: %s" % t[:80])
    if rep.get("expected_labels_missing"):
        print("MISSING labels: %s" % ", ".join(rep["expected_labels_missing"]))
    return rep


def main():
    global args_out
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("inspect")
    p.add_argument("--input", default="/input")
    p.add_argument("--case", default=None)
    p.add_argument("--out", default="inspect.json")
    p.set_defaults(func=cmd_inspect)
    p = sub.add_parser("build")
    p.add_argument("--spec", required=True)
    p.add_argument("--out", default="output")
    p.add_argument("--work", default=None)
    p.add_argument("--case", default=None)
    p.add_argument("--baseline", default=None)
    p.set_defaults(func=cmd_build)
    p = sub.add_parser("audit")
    p.add_argument("--svg", required=True)
    p.add_argument("--spec", default=None)
    p.add_argument("--out", default="audit.json")
    p.set_defaults(func=cmd_audit)
    args = ap.parse_args()
    args_out = args.out
    try:
        args.func(args)
    except Exception as e:  # noqa: BLE001
        print("SCIFIG FAILED at %s: %s" % (args.cmd, e))
        print("honest failure reported; exit code stays 0 so a harness session is never killed")
        return 0
    return 0


if __name__ == "__main__":
    main()
