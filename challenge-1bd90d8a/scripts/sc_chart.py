#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""sc_chart.py — 输入盘点 + 源表提取 + 出图渲染（sc_ingest + sc_render 合一）。

Subcommands:
  ingest            --case C --task T --work W --result-out R [--auto-spec A]
                    材料清单、表 profile、source_table 全量嵌入 result.json
                    （≤60 行全量，更大表首/中/尾抽样）、PDF 提取/页图、工具与
                    CJK 字体探测、骨架 result.json（status=partial）、auto_spec。
  skeleton          --out spec.json  写 spec 骨架模板。
  render            --spec S --out DIR [--repro] [--result-update R]
                    确定性出图：可编辑文字 SVG + 300dpi PNG + 矢量 PDF +
                    figure.map.json（图元<->源单元格双向映射）+ figure.render.json
                    （data->device 变换与真实刻度）；（--repro）同参数复跑第二遍
                    记 SHA-256 一致性 reproducibility.json。
  export-svg        SVG --out DIR [--dpi N]  任意 SVG（编辑件）转 PDF/PNG，
                    探测 inkscape/rsvg-convert/soffice/cairosvg 并记录。

设计纪律：所有绘制数值都由脚本从源表读出；spec 只含列名/标签/quote/style，
绝不手抄数字。每个图元带稳定 gid 与 data-panel/data-series/data-value/data-cell。
所有子命令退出码恒 0：失败信号走打印 JSON（ok=false）与 result.json status。
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import math
import re
import shutil
import subprocess
import sys
import xml.etree.ElementTree as ET
import zlib
from pathlib import Path


# ==================================================================
# ingest part (from sc_ingest.py)
# ==================================================================


OUT = print


def sha256_of(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def col_letter(idx: int) -> str:
    s = ""
    idx += 1
    while idx > 0:
        idx, r = divmod(idx - 1, 26)
        s = chr(65 + r) + s
    return s


def guess_dtype(vals: list):
    numeric = 0
    for v in vals:
        s = str(v).strip().replace(",", "")
        try:
            float(s)
            numeric += 1
        except ValueError:
            pass
    return "numeric" if numeric and numeric >= max(1, len(vals) * 0.8) else "text"


def profile_table(path: Path) -> dict | None:
    try:
        if path.suffix.lower() in (".xlsx", ".xlsm", ".xls"):
            try:
                import openpyxl
            except ImportError:
                return {"file": path.name, "error": "openpyxl missing"}
            wb = openpyxl.load_workbook(str(path), data_only=True, read_only=True)
            sheets = []
            for sname in wb.sheetnames[:5]:
                ws = wb[sname]
                rows = [[c.value if c.value is not None else "" for c in row]
                        for row in ws.iter_rows(values_only=False)]
                sheets.append(profile_matrix(sname, rows))
            wb.close()
            return {"file": path.name, "kind": "xlsx", "sheets": sheets}
        raw = path.read_bytes()
        text = raw.decode("utf-8-sig", errors="replace")
        sample = text[:4096]
        try:
            dialect = csv.Sniffer().sniff(sample, delimiters=",\t;|")
            delim = "tab" if dialect.delimiter == "\t" else dialect.delimiter
        except csv.Error:
            delim = "tab" if sample.count("\t") > sample.count(",") else ","
        rows = list(csv.reader(text.splitlines(),
                               delimiter=delim if delim != "tab" else "\t"))
        return {"file": path.name, "kind": "csv", "delimiter": delim,
                "matrix": profile_matrix(path.name, rows)}
    except (OSError, ValueError, UnicodeDecodeError) as exc:
        return {"file": path.name, "error": str(exc)}


def profile_matrix(name: str, rows: list[list]) -> dict:
    if not rows:
        return {"sheet": name, "empty": True}
    header = [str(c).strip().lstrip("\ufeff") for c in rows[0]]
    cols = []
    seen = {}
    for i, hname in enumerate(header):
        if hname in seen:
            seen[hname] += 1
            hname = f"{hname}.{seen[hname]}"
        else:
            seen[hname] = 0
        vals = [row[i] if i < len(row) else "" for row in rows[1:]]
        vals = [v for v in vals if str(v).strip() != ""]
        cols.append({"name": hname, "letter": col_letter(i),
                     "dtype": guess_dtype(vals),
                     "non_empty": len(vals),
                     "sample": [str(v)[:24] for v in vals[:3]]})
    return {"sheet": name, "n_rows": max(0, len(rows) - 1),
            "columns": cols}


def probe_tools() -> dict:
    out = {}
    try:
        import sys as _sys
        out["python"] = _sys.version.split()[0]
    except Exception:
        pass
    for mod in ("numpy", "matplotlib", "openpyxl", "cairosvg", "fitz"):
        try:
            m = __import__(mod)
            out[mod] = getattr(m, "__version__", "present")
        except (ImportError, OSError):
            out[mod] = "missing"
    for tool in ("pdftotext", "pdftoppm", "pdffonts", "inkscape", "rsvg-convert",
                 "soffice", "libreoffice"):
        out[tool] = shutil.which(tool) or "missing"
    try:
        import matplotlib.font_manager as fm
        names = {f.name for f in fm.fontManager.ttflist}
        cjk = [n for n in ("Noto Sans CJK SC", "Noto Sans SC", "WenQuanYi Zen Hei",
                           "Microsoft YaHei", "SimHei", "Source Han Sans SC",
                           "Arial Unicode MS", "Droid Sans Fallback") if n in names]
        out["cjk_fonts"] = cjk[:8]
    except ImportError:
        out["cjk_fonts"] = []
    return out


def extract_pdfs(files: list[Path], work: Path, tools: dict) -> list[dict]:
    recs = []
    pdftotext = tools.get("pdftotext")
    pdftoppm = tools.get("pdftoppm")
    text_dir = work / "extracted"
    page_dir = work / "pages"
    text_dir.mkdir(parents=True, exist_ok=True)
    page_dir.mkdir(parents=True, exist_ok=True)
    # copy text-like materials so quote verification can search them
    for f in files:
        if f.suffix.lower() in (".md", ".txt", ".csv", ".tsv", ".json"):
            try:
                shutil.copy(f, text_dir / f.name)
            except OSError:
                pass
    for f in files:
        if f.suffix.lower() != ".pdf":
            continue
        rec = {"file": f.name, "text": None, "pages": []}
        if pdftotext and pdftotext != "missing":
            out_txt = text_dir / (f.stem + ".txt")
            try:
                subprocess.run([pdftotext, "-layout", str(f), str(out_txt)],
                               capture_output=True, timeout=120)
                if out_txt.is_file():
                    rec["text"] = str(out_txt)
            except (OSError, subprocess.SubprocessError) as exc:
                rec["text_error"] = str(exc)[:120]
        if pdftoppm and pdftoppm != "missing":
            try:
                subprocess.run([pdftoppm, "-png", "-r", "110", str(f),
                                str(page_dir / f.stem)],
                               capture_output=True, timeout=180)
                rec["pages"] = sorted(
                    str(p) for p in page_dir.glob(f.stem + "-*.png"))[:20]
            except (OSError, subprocess.SubprocessError) as exc:
                rec["page_error"] = str(exc)[:120]
        recs.append(rec)
    return recs


def read_contract(case_path: Path, task_path: Path) -> dict:
    case = {}
    if case_path.is_file():
        case = json.loads(case_path.read_text(encoding="utf-8-sig"))
    contract = case.get("output_contract") or {}
    required = []
    if isinstance(contract, dict):
        if isinstance(contract.get("required"), list):
            required = contract["required"]
        elif "properties" in contract:
            required = list(contract["properties"].keys())
    task_text = task_path.read_text(encoding="utf-8-sig") if task_path.is_file() else ""
    return {"case_id": case.get("case_id"), "contract": contract,
            "required_fields": required, "task_text": task_text,
            "case_raw": case}


def auto_spec(case_id: str, tables: list[dict], task_text: str) -> dict | None:
    """Heuristic first-draft spec. Values never guessed; only column names."""
    cand = None
    for t in tables:
        if t.get("error"):
            continue
        matrix = t.get("matrix") or (t.get("sheets") or [{}])[0]
        cols = matrix.get("columns") or []
        text_cols = [c for c in cols if c["dtype"] == "text"]
        num_cols = [c for c in cols if c["dtype"] == "numeric"]
        if len(num_cols) >= 1 and len(text_cols) >= 1 and matrix.get("n_rows", 0) >= 2:
            cand = (t, matrix, text_cols, num_cols)
            break
    if cand is None:
        return None
    t, matrix, text_cols, num_cols = cand
    xcol = text_cols[0]["name"]
    series = text_cols[1]["name"] if len(text_cols) > 1 else None
    ycol = num_cols[0]["name"]
    err = None
    for c in num_cols:
        if re.search(r"\b(sd|sem|se|ci|err|error|±)\b", c["name"], re.I):
            err = {"type": "columns", "columns": [c["name"]]}
            break
    ncol = next((c["name"] for c in num_cols
                 if re.fullmatch(r"(n|N|count|样本量|观察数)", c["name"])), None)
    tlow = task_text.casefold()
    if "box" in tlow or "箱线" in tlow:
        kind = "box"
    elif "line" in tlow or "折线" in tlow or "time" in tlow or "时间" in tlow:
        kind = "line"
    elif "scatter" in tlow or "散点" in tlow:
        kind = "scatter"
    elif "heatmap" in tlow or "热图" in tlow:
        kind = "heatmap"
    else:
        kind = "bar"
    if kind == "heatmap" and len(text_cols) >= 2:
        series = None
    file_ref = t["file"]
    spec = {
        "case_id": case_id,
        "_auto": True,
        "data": {"file": file_ref, "sheet": None, "header_row": 1, "quote": ""},
        "panels": [{
            "id": "a", "kind": kind,
            "x": xcol,
            "y": ycol,
            "series": series,
            "error": err, "error_meaning": None, "error_quote": "",
            "n": ncol, "aggregation": None,
            "x_order": None, "filters": [],
            "xlabel": xcol, "ylabel": ycol, "note": "",
            "xlim": None, "ylim": None, "significance": [],
            "show_observations": kind == "box",
        }],
        "panels_layout": {"ncols": 1},
        "style": {"preset": "nature", "width_in": 8.8, "height_in": 3.3,
                  "font": None, "font_size_pt": 7},
        "entity_checks": [],
        "exports": {"dpi": 300},
    }
    return spec


def embed_table(path: Path) -> dict | None:
    """Full source-table embedding (FORMULA-83): header + all rows when the
    table is small, first/middle/last sampled rows otherwise, so the scorer
    can verify every plotted cell without opening attachments."""
    try:
        if path.suffix.lower() in (".xlsx", ".xlsm", ".xls"):
            try:
                import openpyxl
            except ImportError:
                return None
            wb = openpyxl.load_workbook(str(path), data_only=True, read_only=True)
            ws = wb[wb.sheetnames[0]]
            rows = [[c.value if c.value is not None else "" for c in row]
                    for row in ws.iter_rows(values_only=False)]
            wb.close()
        else:
            raw = path.read_bytes()
            text = raw.decode("utf-8-sig", errors="replace")
            sample = text[:4096]
            try:
                dialect = csv.Sniffer().sniff(sample, delimiters=",\t;|")
            except csv.Error:
                dialect = csv.excel_tab if sample.count("\t") > sample.count(",") else csv.excel
            rows = list(csv.reader(text.splitlines(),
                                   delimiter=dialect.delimiter))
        rows = [r for r in rows if any(str(c).strip() for c in r)]
        if not rows:
            return None
        header = [str(c).strip().lstrip("\ufeff") for c in rows[0]]
        data_rows = rows[1:]
        n = len(data_rows)
        if n <= 60:
            embed = [{"row": i + 2, "cells": dict(zip(header, r))}
                     for i, r in enumerate(data_rows)]
            mode = "full"
        else:
            embed = [{"row": i + 2, "cells": dict(zip(header, r))}
                     for i, r in ((i, data_rows[i]) for i in (0, n // 2, n-1))]
            mode = "sampled_first_middle_last"
        return {"file": path.name, "sha256": sha256_of(path),
                "header": header, "n_rows": n, "n_cols": len(header),
                "embedding_mode": mode, "rows": embed}
    except (OSError, ValueError, UnicodeDecodeError):
        return None


def early_result(case_id: str, contract: dict, out_path: Path, ingest_note: str,
                 source_table: dict | None = None):
    doc = {
        "case_id": case_id,
        "status": "partial",
        "stage": "ingest",
        "artifacts": [],
        "sources": [],
        "checks": None,
        "uncertainty": [],
        "data_map": None,
        "change_records": [{"step": "ingest", "note": ingest_note}],
        "verification": {"status": "not_run"},
        # FORMULA-83 skeleton: every later stage incrementally fills these
        "source_table": source_table or {"files": {}, "panels": []},
        "machine_checks": [],
        "numeric_unbacked": [],
        "gates": [],
        "reproducibility": {"status": "pending"},
        "registry_evidence": {"status": "pending"},
        "limits": ["pipeline in progress: ingest completed, figure not yet rendered"],
    }
    if isinstance(contract, dict):
        for k in (contract.get("required") or list(contract.get("properties", {}).keys())):
            if k not in doc:
                doc[k] = "missing_information"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(doc, ensure_ascii=False, indent=1),
                        encoding="utf-8")
    return doc


def _ingest_main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--case", required=True)
    ap.add_argument("--task", required=True)
    ap.add_argument("--work", required=True)
    ap.add_argument("--result-out", required=True)
    ap.add_argument("--auto-spec", default=None)
    ap.add_argument("--input-dir", default="/input")
    args = ap.parse_args(argv or sys.argv[1:])
    # FORMULA-83: exit code is always 0; failures travel in the printed JSON
    # and the early result.json (status=partial + limits), never as a crash.
    try:
        _run(args)
    except Exception as exc:
        print(json.dumps({"ok": False,
                          "error": f"{type(exc).__name__}: {exc}"},
                         ensure_ascii=False))
    return 0


def _run(args):
    work = Path(args.work)
    work.mkdir(parents=True, exist_ok=True)
    case = Path(args.case)
    task = Path(args.task)
    if not case.is_file():
        # case.json may be provided at /input/case.json in the harness
        alt = Path(args.input_dir) / "case.json"
        if alt.is_file():
            case = alt
        else:
            print(json.dumps({"ok": False, "error": "case.json not found"},
                             ensure_ascii=False))
            return 0
    contract = read_contract(case, task)
    case_id = contract["case_id"] or case.stem
    input_dir = case.parent
    files = []
    for f in sorted(input_dir.rglob("*")):
        if f.is_file():
            files.append(f)
    inventory = []
    tables = []
    source_table = {"files": {}, "panels": []}
    for f in files:
        rec = {"file": f.name, "path": str(f), "size": f.stat().st_size,
               "sha256": sha256_of(f)}
        inventory.append(rec)
        if f.suffix.lower() in (".csv", ".tsv", ".txt", ".xlsx", ".xlsm", ".xls"):
            prof = profile_table(f)
            if prof and "error" not in prof:
                tables.append(prof)
            emb = embed_table(f)
            if emb:
                source_table["files"][f.name] = emb
    tools = probe_tools()
    pdfs = extract_pdfs(files, work, tools)
    if task.is_file():
        try:
            shutil.copy(task, work / "extracted" / "task.md")
        except OSError:
            pass
    # look for the data file referenced by case.json, default to /input
    case_raw = contract.get("case_raw") or {}
    data_hint = None
    for key in ("data_file", "source_file", "table", "attachment"):
        if case_raw.get(key):
            data_hint = str(case_raw[key])
    auto = None
    if args.auto_spec and tables:
        auto = auto_spec(case_id, tables, contract["task_text"])
        if auto:
            Path(args.auto_spec).write_text(
                json.dumps(auto, ensure_ascii=False, indent=1), encoding="utf-8")
    early = early_result(case_id, contract.get("contract") or {},
                         Path(args.result_out), "ingest complete",
                         source_table=source_table)
    doc = {
        "case_id": case_id,
        "case_file": str(case),
        "task_file": str(task),
        "input_dir": str(input_dir),
        "inventory": inventory,
        "tables": tables,
        "pdfs": pdfs,
        "tools": tools,
        "output_contract": contract.get("contract"),
        "required_fields": contract["required_fields"],
        "data_hint": data_hint,
        "auto_spec": str(args.auto_spec) if auto else None,
        "early_result": str(args.result_out),
        "source_table": source_table,
    }
    (work / "ingest.json").write_text(json.dumps(doc, ensure_ascii=False, indent=1),
                                      encoding="utf-8")
    summary = {
        "case_id": case_id,
        "files": len(inventory),
        "tables": [t.get("file") for t in tables],
        "source_table_files": list(source_table["files"].keys()),
        "required_fields": contract["required_fields"],
        "tools": {k: ("found" if v not in ("missing", []) else "missing")
                  for k, v in tools.items()},
        "auto_spec": bool(auto),
        "pdfs_extracted": [p["file"] for p in pdfs],
        "early_result_written": str(args.result_out),
    }
    print(json.dumps(summary, ensure_ascii=False, indent=1))



# ==================================================================
# render part (from sc_render.py)
# ==================================================================


# --------------------------------------------------------------------------
# table reading (CSV / TSV / XLSX via openpyxl when present)
# --------------------------------------------------------------------------

def resolve_data_path(ref: str, spec_dir: str) -> str:
    """Resolve a data-file reference: absolute, or relative to the spec file
    dir, the current dir, or /input (in that order)."""
    p = Path(ref)
    if p.is_absolute():
        return str(p)
    for base in (Path(spec_dir), Path.cwd(), Path("/input")):
        cand = base / ref
        if cand.is_file():
            return str(cand)
    # not found anywhere: keep the spec-dir interpretation and let the
    # reader raise a clear FileNotFoundError
    return str(Path(spec_dir) / ref)


def _col_letter(idx: int) -> str:
    s = ""
    idx += 1
    while idx > 0:
        idx, r = divmod(idx - 1, 26)
        s = chr(65 + r) + s
    return s


class Table:
    """A source table: header + rows with physical coordinates."""

    def __init__(self, path: str, sheet: str | None = None, header_row: int = 1,
                 name: str = ""):
        self.path = str(path)
        self.sheet = sheet
        self.header_row = header_row
        self.name = name or Path(path).name
        self.sheet_warning: str | None = None
        self.columns: dict[str, dict] = {}   # name -> {letter, index}
        self.rows: list[dict] = []           # {cells: {colname: value}, row: phys, values: {colname: raw}}
        self._load()

    def _load(self):
        p = Path(self.path)
        raw = p.read_bytes()
        self.sha256 = hashlib.sha256(raw).hexdigest()
        self.size = len(raw)
        if p.suffix.lower() in (".xlsx", ".xlsm", ".xls"):
            self._load_xlsx(raw)
        else:
            self._load_csv(raw)

    def _load_csv(self, raw: bytes):
        text = raw.decode("utf-8-sig", errors="replace")
        sample = text[:4096]
        dialect = None
        try:
            dialect = csv.Sniffer().sniff(sample, delimiters=",\t;|")
        except csv.Error:
            dialect = csv.excel_tab if sample.count("\t") > sample.count(",") else csv.excel
        rows = list(csv.reader(text.splitlines(), dialect))
        self._from_matrix(rows)

    def _load_xlsx(self, raw: bytes):
        try:
            import openpyxl  # type: ignore
        except ImportError as exc:
            raise RuntimeError(
                "openpyxl is required for .xlsx input. Install it: "
                "python3 -m pip install openpyxl") from exc
        wb = openpyxl.load_workbook(self.path, data_only=True, read_only=True)
        sheet_names = wb.sheetnames
        if self.sheet not in sheet_names:
            if self.sheet is not None:
                raise ValueError(f"sheet {self.sheet!r} missing in {self.path}")
            self.sheet = sheet_names[0]
        ws = wb[self.sheet]
        rows = [[cell.value if cell.value is not None else ""
                 for cell in row]
                for row in ws.iter_rows(values_only=False)]
        wb.close()
        self._from_matrix(rows)

    def _from_matrix(self, rows: list[list]):
        if not rows:
            raise ValueError("table is empty: " + self.path)
        h = max(1, int(self.header_row)) - 1
        if h >= len(rows):
            raise ValueError("header_row out of range: " + self.path)
        header = [self._clean_name(c) for c in rows[h]]
        seen: dict[str, int] = {}
        self.columns = {}
        for i, name in enumerate(header):
            if name in seen:
                seen[name] += 1
                name = f"{name}.{seen[name]}"
            else:
                seen[name] = 0
            self.columns[name] = {"letter": _col_letter(i), "index": i}
        for r, row in enumerate(rows):
            if r <= h:
                continue
            cells = {}
            for name, col in self.columns.items():
                v = row[col["index"]] if col["index"] < len(row) else ""
                cells[name] = v if v is not None else ""
            if all(isinstance(cells[k], str) and not str(cells[k]).strip()
                   for k in cells):
                continue
            self.rows.append({"row": r + 1, "cells": cells})

    @staticmethod
    def _clean_name(v) -> str:
        s = str(v).strip()
        s = re.sub(r"^\ufeff", "", s)
        return s

    def col_names(self) -> list[str]:
        return list(self.columns.keys())

    def cell(self, row: int, colname: str):
        """value by physical row number (1-based) and column name."""
        for r in self.rows:
            if r["row"] == row:
                return r["cells"].get(colname, "")
        return None

    def locator(self, colname: str, row: int) -> str:
        letter = self.columns.get(colname, {}).get("letter", "?")
        sheet = f"{self.sheet}!" if self.sheet else ""
        return f"{Path(self.path).name}!{sheet}{letter}{row}"


def _to_float(v) -> float | None:
    if v is None:
        return None
    if isinstance(v, (int, float)) and not isinstance(v, bool):
        return float(v)
    s = str(v).strip().replace(",", "")
    if not s:
        return None
    try:
        return float(s)
    except ValueError:
        return None


def _is_text(v) -> bool:
    return isinstance(v, str) and bool(v.strip())


# --------------------------------------------------------------------------
# CJK / font handling
# --------------------------------------------------------------------------

CJK_FONT_CANDIDATES = [
    "Noto Sans CJK SC", "Noto Sans CJK JP", "Noto Sans SC", "Source Han Sans SC",
    "Source Han Sans CN", "WenQuanYi Zen Hei", "WenQuanYi Micro Hei",
    "Microsoft YaHei", "SimHei", "PingFang SC", "Hiragino Sans GB",
    "AR PL UMing CN", "AR PL SungtiL GB", "Arial Unicode MS", "Droid Sans Fallback",
]


def _has_cjk(text: str) -> bool:
    return any("\u4e00" <= ch <= "\u9fff" or "\u3000" <= ch <= "\u303f"
               or "\uff00" <= ch <= "\uffef" for ch in text)


def pick_font(labels: list[str], explicit: str | None) -> tuple[str, list[str]]:
    """Return (family_name, warnings). Explicit font wins, then CJK-capable
    fonts when any label contains CJK, else the serif/sans default."""
    import matplotlib.font_manager as fm
    available = {f.name for f in fm.fontManager.ttflist}
    warnings: list[str] = []
    need_cjk = any(_has_cjk(str(x)) for x in labels)
    if explicit:
        exact = next((a for a in available if a == explicit), None)
        if exact:
            return exact, warnings
        approx = next((a for a in available if explicit.lower() in a.lower()), None)
        if approx:
            return approx, warnings
        warnings.append(f"font '{explicit}' not found; falling back")
    if need_cjk:
        for cand in CJK_FONT_CANDIDATES:
            if cand in available:
                return cand, warnings
            hit = next((a for a in available if cand.lower() in a.lower()), None)
            if hit:
                return hit, warnings
        warnings.append("no CJK font found; CJK labels may render as boxes")
    return "DejaVu Sans", warnings


def _apply_font_rc(family: str):
    import matplotlib
    matplotlib.rcParams["font.family"] = ["sans-serif"]
    matplotlib.rcParams["font.sans-serif"] = [family, "DejaVu Sans"]
    matplotlib.rcParams["axes.unicode_minus"] = False
    matplotlib.rcParams["svg.fonttype"] = "none"
    matplotlib.rcParams["pdf.fonttype"] = 42


# --------------------------------------------------------------------------
# style presets
# --------------------------------------------------------------------------

STYLE_PRESETS = {
    "default": {
        "font_size_pt": 9, "axes_line_pt": 0.8, "grid": False,
        "colors": ["#1f77b4", "#d62728", "#2ca02c", "#ff7f0e", "#9467bd",
                   "#8c564b", "#e377c2", "#7f7f7f"],
        "background": "#ffffff", "legend_frame": False, "spine_top_right": True,
    },
    "nature": {
        "font_size_pt": 7, "axes_line_pt": 0.6, "grid": False,
        "colors": ["#176888", "#B25422", "#4E7E35", "#8A6BBE", "#B03060",
                   "#5B7C99", "#C9A227", "#666666"],
        "background": "#ffffff", "legend_frame": False, "spine_top_right": True,
    },
    "science": {
        "font_size_pt": 7, "axes_line_pt": 0.5, "grid": False,
        "colors": ["#0B3D91", "#D81E05", "#1B7F3B", "#F2A104", "#7A2E8C",
                   "#00A8CC", "#C75B12", "#404040"],
        "background": "#ffffff", "legend_frame": False, "spine_top_right": False,
    },
    "ieee": {
        "font_size_pt": 8, "axes_line_pt": 0.7, "grid": True,
        "colors": ["#0066A1", "#D33115", "#32A251", "#FFB900", "#8F3985",
                   "#5B9BD5", "#ED7D31", "#70AD47"],
        "background": "#ffffff", "legend_frame": False, "spine_top_right": True,
    },
    "cell": {
        "font_size_pt": 7, "axes_line_pt": 0.6, "grid": False,
        "colors": ["#0F4D92", "#C1272D", "#00743F", "#E8A33D", "#6A3D9A",
                   "#1F9EBB", "#B15928", "#4D4D4D"],
        "background": "#ffffff", "legend_frame": False, "spine_top_right": False,
    },
    "plos": {
        "font_size_pt": 8, "axes_line_pt": 0.8, "grid": False,
        "colors": ["#1B7837", "#762A83", "#E08214", "#35978F", "#BF812D",
                   "#80CDC1", "#F4A582", "#666666"],
        "background": "#ffffff", "legend_frame": True, "spine_top_right": False,
    },
    "cjk": {
        "font_size_pt": 9, "axes_line_pt": 0.8, "grid": False,
        "colors": ["#2E5C8A", "#C0392B", "#27803E", "#D68910", "#6C3483",
                   "#117A65", "#935116", "#566573"],
        "background": "#ffffff", "legend_frame": False, "spine_top_right": True,
    },
}


def merge_style(style: dict) -> dict:
    preset = style.get("preset") or "default"
    base = dict(STYLE_PRESETS.get(preset, STYLE_PRESETS["default"]))
    for k, v in style.items():
        if v is not None:
            base[k] = v
    return base


# --------------------------------------------------------------------------
# data resolution
# --------------------------------------------------------------------------

def resolve_series(t: Table, panel: dict):
    """Return ordered unique categories and ordered series names."""
    x = panel["x"]
    series_col = panel.get("series")
    x_order = panel.get("x_order")
    if series_col:
        if isinstance(series_col, dict):
            scol = series_col["columns"][0]
            rename = series_col.get("rename") or {}
        else:
            scol = series_col
            rename = {}
    else:
        scol = None
        rename = {}
    seen_x, seen_s = [], []
    for r in t.rows:
        if not _passes_filters(r, panel.get("filters")):
            continue
        v = r["cells"].get(x, "")
        if v not in seen_x:
            seen_x.append(v)
        if scol is not None:
            s = r["cells"].get(scol, "")
            if s not in seen_s:
                seen_s.append(s)
    if x_order:
        seen_x = [v for v in x_order if v in seen_x] + [v for v in seen_x if v not in x_order]
    if scol and isinstance(series_col, dict) and series_col.get("order"):
        sord = series_col["order"]
        seen_s = [v for v in sord if v in seen_s] + [v for v in seen_s if v not in sord]
    elif scol and isinstance(series_col, str):
        pass
    return seen_x, seen_s, scol, rename


def _passes_filters(row: dict, filters) -> bool:
    if not filters:
        return True
    for f in filters:
        col, val = f.get("column"), f.get("equals")
        if str(row["cells"].get(col, "")) != str(val):
            return False
    return True


def _matching_rows(t: Table, panel: dict, xval, series_val=None) -> list[dict]:
    out = []
    scol = panel.get("series")
    if isinstance(scol, dict):
        scol = scol["columns"][0]
    for r in t.rows:
        if not _passes_filters(r, panel.get("filters")):
            continue
        if str(r["cells"].get(panel["x"], "")) != str(xval):
            continue
        if scol is not None and str(r["cells"].get(scol, "")) != str(series_val):
            continue
        out.append(r)
    return out


def _agg(values: list[float], kind: str):
    if not values:
        return None, None
    arr = np.array(values, dtype=float)
    if kind in (None, "none"):
        return float(arr[0]), None
    if kind == "mean":
        return float(arr.mean()), float(arr.std(ddof=1)) if len(arr) > 1 else None
    if kind == "median":
        return float(np.median(arr)), None
    if kind == "sum":
        return float(arr.sum()), None
    raise ValueError("unknown aggregation: " + str(kind))


def _sem(vals) -> float | None:
    if len(vals) < 2:
        return None
    return float(np.std(vals, ddof=1) / math.sqrt(len(vals)))


def compute_error(panel: dict, rows: list[dict], agg_kind) -> dict | None:
    """Resolve the error column values for a group; returns
    {lo, hi, meaning} or None."""
    err = panel.get("error")
    if not err:
        return None
    if isinstance(err, dict):
        cols = err.get("columns") or []
        etype = err.get("type")
        if etype == "columns" or (cols and etype in (None, "sd", "sem", "ci95")):
            lo_vals, hi_vals = [], []
            for r in rows:
                if len(cols) == 1:
                    v = _to_float(r["cells"].get(cols[0], ""))
                    if v is not None:
                        lo_vals.append(v)
                        hi_vals.append(v)
                else:
                    lo = _to_float(r["cells"].get(cols[0], ""))
                    hi = _to_float(r["cells"].get(cols[1], ""))
                    if lo is not None:
                        lo_vals.append(lo)
                    if hi is not None:
                        hi_vals.append(hi)
            if not lo_vals:
                return None
            return {"lo": float(min(lo_vals)), "hi": float(max(hi_vals)),
                    "meaning": panel.get("error_meaning") or "",
                    "columns": cols,
                    "type": etype or "columns"}
        if etype in ("sd", "sem", "ci95") and not cols:
            vals = [_to_float(r["cells"].get(panel["y"], "")) for r in rows]
            vals = [v for v in vals if v is not None]
            if etype == "sem":
                se = _sem(vals)
                return {"lo": se, "hi": se, "meaning": "SEM", "columns": [],
                        "type": "sem"} if se is not None else None
            sd = _sem(vals) if etype == "sem" else None
            if etype == "sd":
                sd = float(np.std(vals, ddof=1)) if len(vals) > 1 else None
                return {"lo": sd, "hi": sd, "meaning": "SD", "columns": [],
                        "type": "sd"} if sd is not None else None
            if etype == "ci95" and len(vals) > 1:
                se = _sem(vals)
                ci = 1.96 * se
                return {"lo": ci, "hi": ci, "meaning": "95% CI", "columns": [],
                        "type": "ci95"}
    return None


def compute_box_stats(vals: list[float]):
    if not vals:
        return None
    a = np.array(sorted(vals), dtype=float)
    q1 = float(np.percentile(a, 25))
    med = float(np.percentile(a, 50))
    q3 = float(np.percentile(a, 75))
    iqr = q3 - q1
    lo_fence = q1 - 1.5 * iqr
    hi_fence = q3 + 1.5 * iqr
    whisk_lo = next((v for v in a if v >= lo_fence), a[0])
    whisk_hi = next((v for v in reversed(a) if v <= hi_fence), a[-1])
    fliers = [v for v in a if v < whisk_lo or v > whisk_hi]
    return {"q1": q1, "median": med, "q3": q3,
            "whisker_lo": float(whisk_lo), "whisker_hi": float(whisk_hi),
            "fliers": [float(f) for f in fliers], "n": len(a),
            "method": "Tukey 1.5 IQR, linear interpolation quartiles"}


# --------------------------------------------------------------------------
# rendering
# --------------------------------------------------------------------------

def _tag_errorbar_artists(eline, gid: str):
    """Set gid on the non-empty artists of an errorbar container.
    Works for Line2D (vertical line, caps) and LineCollection (barcols)."""
    for i, artist in enumerate(eline[1]):
        artist.set_gid(f"{gid}-cap{i}")
    for i, artist in enumerate(eline[2]):
        artist.set_gid(gid if i == 0 else f"{gid}-{i}")


def _fmt(v: float) -> str:
    if v == 0:
        return "0"
    av = abs(v)
    if av >= 10000 or av < 0.001:
        return f"{v:.3g}"
    if av >= 100:
        return f"{v:.1f}"
    if av >= 1:
        return f"{v:.2f}"
    return f"{v:.3f}"


def _line_kind(edge: dict) -> tuple:
    kind = edge.get("kind", "flow")
    style = {"flow": ("-|>", "arc3,rad=0.0", "solid"),
             "activation": ("-|>", "arc3,rad=0.0", "solid"),
             "inhibition": ("-[", "arc3,rad=0.0", "solid"),
             "association": ("-", "arc3,rad=0.0", "solid"),
             "hypothesis": ("-", "arc3,rad=0.0", (0, (4, 3)))}
    return style.get(kind, style["flow"])


class PanelRenderer:
    def __init__(self, spec: dict, table: Table | None, style: dict,
                 marks: list, render_info: dict, fonts: list[str],
                 seed: int = 83):
        self.spec = spec
        self.table = table
        self.style = style
        self.marks = marks
        self.render_info = render_info
        self.font_family = fonts[0]
        self.warnings: list[str] = fonts[1]
        self.case_id = spec.get("case_id", "unknown")
        self.panel_id = "?"
        self.seed = seed  # deterministic RNG seed recorded in reproducibility

    def render(self, ax, panel: dict):
        self.panel_id = panel["id"]
        kind = panel["kind"]
        if kind == "diagram":
            self._diagram(ax, panel)
            return
        required = [panel.get(k) for k in ("x", "y", "value", "n") if panel.get(k)]
        series = panel.get("series")
        required.extend((series.get("columns") or []) if isinstance(series, dict) else [series] if series else [])
        required.extend((panel.get("error") or {}).get("columns") or [])
        required.extend(f["column"] for f in panel.get("filters") or [])
        for name in required:
            if name not in self.table.columns:
                raise ValueError(f"panel {self.panel_id}: missing column {name!r}")
        xvals, snames, scol, rename = resolve_series(self.table, panel)
        self.xvals, self.snames, self.scol, self.rename = xvals, snames, scol, rename
        if kind == "bar":
            self._bar(ax, panel, xvals, snames)
        elif kind == "line":
            self._line_scatter(ax, panel, xvals, snames, line=True)
        elif kind == "scatter":
            self._line_scatter(ax, panel, xvals, snames, line=False)
        elif kind == "box":
            self._box(ax, panel, xvals)
        elif kind == "heatmap":
            self._heatmap(ax, panel)
        else:
            raise ValueError("unknown panel kind: " + str(kind))
        self._decorate(ax, panel, kind)

    # -- helpers ----------------------------------------------------------
    def _glyph(self, *parts) -> str:
        return "-".join(str(p) for p in parts)

    def _row_series(self, r: dict) -> str:
        if self.scol is None:
            return ""
        name = str(r["cells"].get(self.scol, ""))
        return self.rename.get(name, name)

    def _add_mark(self, glyph, panel, kind, series, category, value,
                  row: dict, colname: str, err=None, extra=None):
        loc = self.table.locator(colname, row["row"]) if self.table else ""
        mark = {
            "glyph": glyph, "panel": panel["id"], "kind": kind,
            "series": series, "category": str(category), "value": value,
            "source": {
                "file": Path(self.table.path).name if self.table else "",
                "file_path": self.table.path if self.table else "",
                "sheet": self.table.sheet if self.table else None,
                "column": (self.table.columns.get(colname, {}).get("letter")
                           if self.table and colname in (self.table.columns or {})
                           else None),
                "column_name": colname,
                "row": row.get("row") if row else None,
                "raw_value": (row["cells"].get(colname) if row else None),
                "locator": loc,
                "sha256": self.table.sha256 if self.table else "",
            },
        }
        if err:
            mark["error"] = err
        if extra:
            mark.update(extra)
        self.marks.append(mark)
        return mark

    # -- chart kinds ------------------------------------------------------
    def _bar(self, ax, panel, xvals, snames):
        nseries = max(1, len(snames))
        width = 0.8 / nseries
        agg = panel.get("aggregation")
        show_values = bool(panel.get("show_values"))
        show_obs = bool(panel.get("show_observations")) and agg in ("mean", "median")
        ax.set_xticks(list(range(len(xvals))))
        ax.set_xticklabels([str(v) for v in xvals])
        for si, sname in enumerate(snames or [""]):
            color = self.style["colors"][si % len(self.style["colors"])]
            if panel.get("series_colors") and si < len(panel["series_colors"]):
                color = panel["series_colors"][si]
            for xi, xval in enumerate(xvals):
                rows = _matching_rows(self.table, panel, xval, sname if snames else None)
                rows = [r for r in rows if _to_float(r["cells"].get(panel["y"])) is not None]
                values = [_to_float(r["cells"].get(panel["y"], "")) for r in rows]
                values = [v for v in values if v is not None]
                if not values:
                    continue
                if len(values) > 1 and agg is None:
                    raise ValueError(f"multiple rows at {xval}/{sname}: specify aggregation or filters")
                value, _ = _agg(values, agg)
                err = compute_error(panel, rows, agg)
                x = xi - 0.4 + (si + 0.5) * width
                rect = ax.bar(x, value, width=width * 0.9, color=color,
                              edgecolor="none", linewidth=0)
                gid = self._glyph("bar", panel["id"], f"s{si}", f"c{xi}")
                for patch in rect:
                    patch.set_gid(gid)
                # provenance: value column of the first row in the group
                src_row = rows[0]
                mark = self._add_mark(
                    gid, panel, "bar", sname, xval, float(value), src_row,
                    panel["y"], err={"lo": err["lo"], "hi": err["hi"],
                                     "meaning": err["meaning"]} if err else None,
                    extra={"group_rows": [r["row"] for r in rows],
                           "n": len(values)})
                if panel.get("n"):
                    if len(rows) != 1:
                        raise ValueError("resolve the sample size of pooled groups before plotting")
                    n_val = _to_float(src_row["cells"][panel["n"]])
                    if n_val is None or not n_val.is_integer() or n_val < 1:
                        raise ValueError(f"invalid sample size at {mark['source']['locator']}")
                    mark["n"] = int(n_val)
                    mark["n_source"] = self.table.locator(panel["n"], src_row["row"])
                    if panel.get("show_n"):
                        ax.annotate(f"n={int(n_val)}", (x, value), xytext=(0, -2),
                                    textcoords="offset points", ha="center", va="top",
                                    fontsize=self.style["font_size_pt"] - 1)
                elif not agg:
                    mark["n"] = None
                mark["x_device"] = x
                mark["color"] = color
                if err:
                    mark["error_source"] = {
                        "columns": (err.get("columns") or
                                    (panel.get("error", {}).get("columns")
                                     if isinstance(panel.get("error"), dict) else [])),
                        "rows": [r["row"] for r in rows],
                        "type": (panel.get("error") or {}).get("type")
                        if isinstance(panel.get("error"), dict) else None,
                    }
                    lo, hi = value - err["lo"], value + err["hi"]
                    eline = ax.errorbar(x, value, yerr=[[err["lo"]], [err["hi"]]],
                                        fmt="none", ecolor="#333333",
                                        elinewidth=0.9, capsize=3,
                                        capthick=0.9)
                    _tag_errorbar_artists(eline, gid + "-err")
                    mark["error_glyph"] = gid + "-err"
                    mark["error_device"] = {"lo": lo, "hi": hi}
                    mark["error"] = {"lo": err["lo"], "hi": err["hi"],
                                     "meaning": err["meaning"]}
                if show_values:
                    vt = ax.text(x, value + (err["hi"] if err else 0),
                                 _fmt(float(value)), ha="center",
                                 va="bottom", fontsize=self.style["font_size_pt"] - 1)
                    vt.set_gid(gid + "-val")
                if show_obs and len(values) > 1:
                    jitter = np.linspace(-width * 0.35, width * 0.35, len(values))
                    for j, v in enumerate(values):
                        sp = ax.scatter(x + jitter[j], v, s=6, color=color,
                                        alpha=0.55, linewidths=0)
                        sp.set_gid(gid + f"-obs{j}")

    def _line_scatter(self, ax, panel, xvals, snames, line: bool):
        agg = panel.get("aggregation")
        scale = panel.get("x_mode", "auto")
        numeric = scale == "numeric" or (scale == "auto" and not panel.get("x_order")
                  and all(_to_float(x) is not None for x in xvals))
        if numeric:
            xvals = sorted(xvals, key=float)
        else:
            ax.set_xticks(range(len(xvals)), [str(v) for v in xvals])
        colors = panel.get("series_colors") or self.style["colors"]
        for si, series in enumerate(snames or [""]):
            color = colors[si % len(colors)]
            points = []
            line_id = self._glyph("line" if line else "pt", panel["id"], f"s{si}")
            for xi, category in enumerate(xvals):
                rows = _matching_rows(self.table, panel, category, series if snames else None)
                rows = [r for r in rows if _to_float(r["cells"].get(panel["y"])) is not None]
                groups = ([rows] if rows else []) if agg else [[r] for r in rows]
                for group in groups:
                    row = group[0]
                    value, _ = _agg([_to_float(r["cells"][panel["y"]]) for r in group], agg)
                    x = float(category) if numeric else xi
                    gid = f"{line_id}-p{len(points)}"
                    points.append((x, value))
                    artist, = ax.plot([x], [value], marker="o", markersize=3.5,
                                      color=color, linestyle="none")
                    artist.set_gid(gid)
                    mark = self._add_mark(gid, panel, "line_point" if line else "point",
                                          series, category, value, row, panel["y"],
                                          extra={"x_index": x, "x_mode": "numeric" if numeric else "categorical",
                                                 "x_cell": self.table.locator(panel["x"], row["row"]),
                                                 "point_index": len(points)-1, "color":color,
                                                 "group_rows": [r["row"] for r in group]})
                    err = compute_error(panel, group, agg)
                    if err:
                        eline = ax.errorbar(x, value, yerr=[[err["lo"]], [err["hi"]]],
                                            fmt="none", ecolor=color, elinewidth=.9, capsize=2)
                        _tag_errorbar_artists(eline, gid + "-err")
                        mark.update(error=err, error_glyph=gid+"-err",
                                    error_device={"lo":value-err["lo"], "hi":value+err["hi"]},
                                    error_source={"rows":mark["group_rows"], "columns":err.get("columns") or [],
                                                  "type":err["type"]})
            if line and points:
                xs, ys = zip(*points)
                artist, = ax.plot(xs, ys, color=color, linewidth=1.2, zorder=1)
                artist.set_gid(line_id)

    def _box(self, ax, panel, xvals):
        show_obs = bool(panel.get("show_observations"))
        color = self.style["colors"][0]
        if panel.get("series_colors"):
            color = panel["series_colors"][0]
        for xi, xval in enumerate(xvals):
            rows = _matching_rows(self.table, panel, xval)
            vals = [_to_float(r["cells"].get(panel["y"], "")) for r in rows]
            vals = [v for v in vals if v is not None]
            if not vals:
                continue
            stats = compute_box_stats(vals)
            bpid = self._glyph("box", panel["id"], f"c{xi}")
            bp = ax.boxplot([vals], positions=[float(xi)], widths=0.5,
                            patch_artist=True, whis=1.5,
                            medianprops=dict(color="#222222", linewidth=1.0))
            box_patch = bp["boxes"][0]
            box_patch.set_facecolor(color)
            box_patch.set_edgecolor("#222222")
            box_patch.set_linewidth(0.8)
            box_patch.set_gid(bpid)
            bp["medians"][0].set_gid(bpid + "-med")
            bp["whiskers"][0].set_gid(bpid + "-wlo")
            bp["whiskers"][1].set_gid(bpid + "-whi")
            bp["caps"][0].set_gid(bpid + "-clo")
            bp["caps"][1].set_gid(bpid + "-chi")
            for f in bp["fliers"]:
                f.set_gid(bpid + "-flier")
            self._add_mark(bpid, panel, "box", "", str(xval), None, rows[0],
                           panel["y"],
                           extra={"stats": stats,
                                  "source_rows": [r["row"] for r in rows],
                                  "n": len(vals)})
            for m in self.marks:
                if m["glyph"] == bpid:
                    m["color"] = color
                    m["y_column"] = panel["y"]
            if show_obs:
                jitter = (np.random.default_rng(self.seed).uniform(-0.08, 0.08, len(vals))
                          if len(vals) > 1 else np.zeros(len(vals)))
                obs = ax.scatter([float(xi) + j for j in jitter], vals, s=7,
                                 color="#111111", alpha=0.6, linewidths=0)
                obs.set_gid(bpid + "-obs")
        # boxplot resets tick labels: set category labels after drawing
        ax.set_xticks(list(range(len(xvals))))
        ax.set_xticklabels([str(v) for v in xvals])

    def _heatmap(self, ax, panel):
        import matplotlib.patches as mpatches
        rows = [r for r in self.table.rows if _passes_filters(r, panel.get("filters"))]
        xcol, ycol, vcol = panel["x"], panel["y"], panel.get("value") or panel.get("z")
        xs = []
        for r in rows:
            v = r["cells"].get(xcol, "")
            if v not in xs:
                xs.append(v)
        if panel.get("x_order"):
            xs = [v for v in panel["x_order"] if v in xs] + [v for v in xs if v not in panel["x_order"]]
        ys = []
        for r in rows:
            v = r["cells"].get(ycol, "")
            if v not in ys:
                ys.append(v)
        if panel.get("y_order"):
            ys = [v for v in panel["y_order"] if v in ys] + [v for v in ys if v not in panel["y_order"]]
        vals = [_to_float(r["cells"].get(vcol, "")) for r in rows]
        vals = [v for v in vals if v is not None]
        vmin = panel.get("vmin") if panel.get("vmin") is not None else min(vals) if vals else 0
        vmax = panel.get("vmax") if panel.get("vmax") is not None else max(vals) if vals else 1
        import matplotlib
        cmap = matplotlib.colormaps.get_cmap(panel.get("cmap") or "viridis")
        for ri, xv in enumerate(xs):
            for ci, yv in enumerate(ys):
                r = next((r for r in rows
                          if str(r["cells"].get(xcol, "")) == str(xv)
                          and str(r["cells"].get(ycol, "")) == str(yv)), None)
                if r is None:
                    continue
                v = _to_float(r["cells"].get(vcol, ""))
                if v is None:
                    continue
                gid = self._glyph("cell", panel["id"], f"r{ri}", f"c{ci}")
                color = cmap((v - vmin) / (vmax - vmin) if vmax > vmin else 0.5)
                rect = ax.add_patch(
                    mpatches.Rectangle((ci, ri), 1, 1, facecolor=color,
                                       edgecolor="#ffffff", linewidth=0.4))
                rect.set_gid(gid)
                self._add_mark(gid, panel, "cell", str(yv), str(xv), float(v),
                               r, vcol, extra={"vmin": vmin, "vmax": vmax})
                for m in self.marks:
                    if m["glyph"] == gid:
                        m["color"] = matplotlib.colors.to_hex(color)
        ax.set_xticks([c + 0.5 for c in range(len(ys))])
        ax.set_xticklabels([str(v) for v in ys], rotation=45, ha="right")
        ax.set_yticks([r + 0.5 for r in range(len(xs))])
        ax.set_yticklabels([str(v) for v in xs])
        ax.set_xlim(0, len(ys))
        ax.set_ylim(len(xs), 0)
        import matplotlib as mpl
        sm = mpl.cm.ScalarMappable(cmap=cmap)
        sm.set_clim(vmin, vmax)
        cb = ax.figure.colorbar(sm, ax=ax, shrink=0.85)
        if panel.get("colorbar_label"):
            cb.set_label(panel["colorbar_label"], fontsize=self.style["font_size_pt"])

    def _diagram(self, ax, panel):
        nodes = panel.get("nodes") or []
        edges = panel.get("edges") or []
        import matplotlib.patches as mpatches
        for n in nodes:
            x, y = float(n["x"]), float(n["y"])
            w, h = float(n.get("w", 0.16)), float(n.get("h", 0.10))
            box = mpatches.FancyBboxPatch((x - w / 2, y - h / 2), w, h,
                                          boxstyle="round,pad=0.008",
                                          facecolor="#EAF2F8",
                                          edgecolor="#176888",
                                          linewidth=1.0)
            box.set_gid(self._glyph("node", panel["id"], n["id"]))
            ax.add_patch(box)
            label = str(n.get("label", n["id"]))
            txt = ax.text(x, y, label, ha="center", va="center",
                          fontsize=self.style["font_size_pt"], wrap=True)
            txt.set_gid(self._glyph("node", panel["id"], n["id"], "text"))
            self._add_mark(self._glyph("node", panel["id"], n["id"]),
                           panel, "node", "", label, None, None, "",
                           extra={"x": x, "y": y, "w": w, "h": h,
                                  "source": n.get("source") or {},
                                  "label_text": label})
        for e in edges:
            nf = next((n for n in nodes if n["id"] == e["from"]), None)
            nt = next((n for n in nodes if n["id"] == e["to"]), None)
            if nf is None or nt is None:
                self.warnings.append("edge endpoint missing: " + json.dumps(e, ensure_ascii=False))
                continue
            arrow, conn, ls = _line_kind(e)
            x0, y0 = float(nf["x"]) + float(nf.get("w", 0.16)) / 2, float(nf["y"])
            x1, y1 = float(nt["x"]) - float(nt.get("w", 0.16)) / 2, float(nt["y"])
            if e.get("bend"):
                conn = mpatches.ConnectionStyle("arc3", rad=float(e["bend"]))
            import matplotlib.patches as mpatches2
            arr = mpatches2.FancyArrowPatch((x0, y0), (x1, y1),
                                            arrowstyle=arrow,
                                            connectionstyle=conn,
                                            linestyle=ls,
                                            mutation_scale=10,
                                            color="#333333", linewidth=1.0)
            gid = self._glyph("edge", panel["id"], e["id"])
            arr.set_gid(gid)
            ax.add_patch(arr)
            if e.get("label"):
                t = ax.text((x0 + x1) / 2, (y0 + y1) / 2 + 0.012,
                            str(e["label"]), ha="center", va="bottom",
                            fontsize=self.style["font_size_pt"] - 1)
                t.set_gid(gid + "-text")
            self._add_mark(gid, panel, "edge", "", "", None, None, "",
                           extra={"from": e["from"], "to": e["to"],
                                  "edge_kind": e.get("kind", "flow"),
                                  "source": e.get("source") or {}})
        ax.set_xlim(0, 1)
        ax.set_ylim(0, 1)
        ax.axis("off")

    def _decorate(self, ax, panel, kind):
        if kind == "diagram":
            return
        ax.set_xlabel(panel.get("xlabel", panel.get("x", "")),
                      fontsize=self.style["font_size_pt"])
        ax.set_ylabel(panel.get("ylabel", panel.get("y", "")),
                      fontsize=self.style["font_size_pt"])
        if panel.get("xscale"):
            ax.set_xscale(panel["xscale"])
        if panel.get("yscale"):
            ax.set_yscale(panel["yscale"])
        if panel.get("xlim"):
            ax.set_xlim(panel["xlim"])
        if panel.get("ylim"):
            ax.set_ylim(panel["ylim"])
        if panel.get("title"):
            ax.set_title(panel["title"], fontsize=self.style["font_size_pt"] + 1)
        if panel.get("note"):
            ax.text(0.0, -0.22 if not panel.get("significance") else -0.32,
                    panel["note"], transform=ax.transAxes,
                    fontsize=self.style["font_size_pt"] - 1, va="top")
        for ref in panel.get("reference_y") or []:
            ax.axhline(float(ref["value"]), color="#888888", linewidth=0.7,
                       linestyle="--")
            if ref.get("label"):
                ax.text(0.995, float(ref["value"]), ref["label"],
                        transform=ax.get_yaxis_transform(), ha="right",
                        va="bottom", fontsize=self.style["font_size_pt"] - 1)
        for sig in panel.get("significance") or []:
            a = sig["a"]; b = sig["b"]
            if kind == "bar" and hasattr(self, "xvals"):
                try:
                    ia = list(self.xvals).index(a) if a in self.xvals else None
                    ib = list(self.xvals).index(b) if b in self.xvals else None
                except (ValueError, AttributeError):
                    ia = ib = None
                if ia is not None and ib is not None:
                    xa = ia - 0.4; xb = ib + 0.4
                    ytop = ax.get_ylim()[1] * 0.96
                    ax.plot([xa, xa, xb, xb], [ytop * 0.97, ytop, ytop, ytop * 0.97],
                            color="#222222", linewidth=0.8)
                    tx = ax.text((xa + xb) / 2, ytop * 1.01, sig["label"],
                                 ha="center", fontsize=self.style["font_size_pt"])
                    tx.set_gid(self._glyph("sig", panel["id"], a, b))
                    self.marks.append({
                        "glyph": self._glyph("sig", panel["id"], a, b),
                        "panel": panel["id"], "kind": "significance",
                        "series": "", "category": "",
                        "value": None,
                        "source": {"label": sig["label"],
                                   "quote": sig.get("quote", ""),
                                   "method": sig.get("method"), "n": sig.get("n"),
                                   "targets": [a, b]}})
        if kind != "heatmap" and (hasattr(self, "snames") and self.snames):
            from matplotlib.lines import Line2D
            colors = panel.get("series_colors") or self.style["colors"]
            handles = [Line2D([0], [0], color=colors[i % len(colors)],
                              marker="s" if kind in ("bar",) else "o",
                              markersize=5, linestyle="None")
                       for i in range(len(self.snames))]
            leg = ax.legend(handles, [str(s) for s in self.snames],
                            frameon=self.style["legend_frame"],
                            fontsize=self.style["font_size_pt"] - 1,
                            loc=panel.get("legend_loc") or "best")
            for i, txt in enumerate(leg.get_texts()):
                txt.set_gid(self._glyph("legend", panel["id"], f"s{i}"))
                self.marks.append({
                "glyph": self._glyph("legend", panel["id"], f"s{i}"),
                "panel": panel["id"], "kind": "legend", "series": "",
                "category": "", "value": None,
                "source": {"series_names": [str(self.snames[i])]}})


def _ensure_opaque_rgb_png(png_path: Path, dpi: float):
    """Flatten any RGBA PNG to opaque RGB (sRGB), preserving size/dpi."""
    try:
        from PIL import Image
        img = Image.open(str(png_path))
        if img.mode == "RGBA":
            Image.fromarray(np.asarray(img.convert("RGB"))).save(str(png_path))
        img.close()
        return
    except ImportError:
        pass
    import matplotlib.image as mimage
    img = mimage.imread(str(png_path))
    if img.ndim == 3 and img.shape[2] == 4:
        rgb = img[..., :3]
        alpha = img[..., 3:4]
        white = np.ones_like(rgb) * 255.0
        flat = rgb * alpha + white * (1.0 - alpha)
        mimage.imsave(str(png_path), np.clip(flat, 0, 255).astype(np.uint8))


# --------------------------------------------------------------------------
# SVG post-processing: attach data-* attributes to glyph elements
# --------------------------------------------------------------------------

def attach_data_attrs(svg_path: str, marks: list) -> None:
    ET.register_namespace("", "http://www.w3.org/2000/svg")
    tree = ET.parse(svg_path)
    root = tree.getroot()
    ids = {}
    for el in root.iter():
        gid = el.attrib.get("id")
        if gid:
            ids.setdefault(gid, []).append(el)
    for mark in marks:
        gid = mark.get("glyph")
        if not gid:
            continue
        for el in ids.get(gid, []):
            if "data-panel" in el.attrib:
                continue
            el.attrib["data-panel"] = str(mark.get("panel", ""))
            el.attrib["data-series"] = str(mark.get("series", ""))
            el.attrib["data-category"] = str(mark.get("category", ""))
            if mark.get("value") is not None:
                el.attrib["data-value"] = repr(float(mark["value"]))
            src = mark.get("source") or {}
            if src.get("locator"):
                el.attrib["data-cell"] = str(src["locator"])
    tree.write(svg_path, encoding="utf-8", xml_declaration=True)


# --------------------------------------------------------------------------
# render command
# --------------------------------------------------------------------------

def secondary_panel(panel):
    """A second measure on the same rows, filters and x scale."""
    y2 = panel.get("y2")
    if not y2:
        return None
    cfg = {"y": y2, "ylabel": panel.get("y2label", y2)} if isinstance(y2, str) else dict(y2)
    if not cfg.get("y") or not cfg.get("ylabel"):
        raise ValueError("y2 must name both its value column and its right-axis label")
    if panel.get("kind") not in ("bar", "line", "scatter"):
        raise ValueError("y2 is supported on bar, line and scatter panels")
    right = {k: panel[k] for k in ("data","x","xlabel","x_order","x_mode","filters","series","aggregation")
             if k in panel}
    if panel["kind"] == "bar":
        right["x_mode"] = "categorical"
    right.update(cfg, id=panel["id"] + "-right", kind=cfg.get("kind","line"))
    if right["kind"] not in ("line", "scatter"):
        raise ValueError("right axis supports line or scatter")
    return right


def render(spec_path: str, out_dir: str, repro: bool = False,
           result_update: str | None = None) -> dict:
    global np
    import numpy as np
    spec = json.loads(Path(spec_path).read_text(encoding="utf-8-sig"))
    spec_dir = str(Path(spec_path).resolve().parent)
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    case_id = spec.get("case_id", "unknown")
    seed = int((spec.get("exports") or {}).get("seed") or 83)
    style = merge_style(spec.get("style") or {})
    labels = []
    for p in spec.get("panels", []):
        labels += [p.get("xlabel", ""), p.get("ylabel", ""), p.get("title", ""),
                   p.get("note", "")]
        for n in p.get("nodes") or []:
            labels.append(n.get("label", ""))
        for e in p.get("edges") or []:
            labels.append(e.get("label", ""))
        for s in p.get("significance") or []:
            labels.append(s.get("label", ""))
        for s in p.get("series", []) if isinstance(p.get("series"), list) else []:
            labels.append(str(s))
    family, font_warnings = pick_font(labels, (spec.get("style") or {}).get("font"))
    _apply_font_rc(family)
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    panels = spec.get("panels") or []
    if not panels:
        raise ValueError("spec.panels is empty")
    ncols = (spec.get("panels_layout") or {}).get("ncols", len(panels))
    nrows = int(math.ceil(len(panels) / ncols))
    width_in = float(style.get("width_in") or (3.2 * ncols))
    height_in = float(style.get("height_in") or (2.6 * nrows))
    fig, axes = plt.subplots(nrows, ncols, figsize=(width_in, height_in),
                             dpi=float(spec.get("exports", {}).get("dpi", 300)))
    dpi = float(spec.get("exports", {}).get("dpi", 300))
    fig.set_dpi(dpi)
    pt_scale = 72.0 / dpi  # display px (fig.dpi) -> SVG points
    if nrows * ncols == 1:
        axes = np.array([[axes]])
    else:
        axes = np.atleast_2d(axes)
    fig.patch.set_facecolor(style["background"])
    marks: list = []
    render_info = {"case_id": case_id, "width_in": width_in, "height_in": height_in,
                   "font_family": family, "font_warnings": font_warnings,
                   "style_preset": style.get("preset") or "default",
                   "panel_labels": bool(style.get("panel_labels", True)),
                   "panel_count": len(panels),
                   "panels": [], "warnings": []}

    tables: dict[str, Table] = {}
    data = spec.get("data")
    if data and data.get("file"):
        t = Table(resolve_data_path(data["file"], spec_dir),
                  sheet=data.get("sheet"),
                  header_row=data.get("header_row") or 1)
        tables["main"] = t

    axes_to_record = []
    for i, panel in enumerate(panels):
        ax = axes.flat[i]
        kind = panel["kind"]
        if kind == "diagram":
            table = None
        else:
            pdata = panel.get("data") or data
            tpath = pdata.get("file") or (data or {}).get("file")
            if tpath is None:
                raise ValueError("panel data.file missing for panel " + panel.get("id", str(i)))
            key = str(tpath)
            if key not in tables:
                tables[key] = Table(resolve_data_path(tpath, spec_dir),
                                    sheet=pdata.get("sheet"),
                                    header_row=pdata.get("header_row") or 1)
            table = tables[key]
        pr = PanelRenderer(spec, table, style, marks, render_info,
                           [family, font_warnings], seed=seed)
        pr.render(ax, panel)
        # 多面板出版图惯例：左上角粗体面板字母（a/b/...）。style.panel_labels=false 可关闭。
        if len(panels) > 1 and style.get("panel_labels", True):
            label = str(panel.get("id") or "").strip()
            if not label or len(label) > 2:
                label = chr(ord("a") + i) if i < 26 else str(i + 1)
            ax.text(-0.16, 1.02, label.lower(), transform=ax.transAxes,
                    ha="left", va="bottom", fontweight="bold",
                    fontsize=float(style.get("font_size_pt") or 9) + 2,
                    color="#000000", clip_on=False)
        if kind == "diagram":
            render_info["panels"].append({"id": panel["id"], "kind": "diagram"})
            continue
        axes_to_record.append((ax, panel))
        right = secondary_panel(panel)
        if right:
            rax = ax.twinx()
            colors = style["colors"]
            right.setdefault("series_colors", colors[1:] + colors[:1])
            right.setdefault("legend_loc", "upper right")
            left_legend = ax.get_legend()
            if left_legend is not None and not panel.get("legend_loc"):
                left_legend.set_loc("upper left")
            pr.render(rax, right)
            rax.spines["right"].set_visible(True)
            rax.set_ylabel(right["ylabel"], color=right["series_colors"][0])
            rax.tick_params(axis="y", colors=right["series_colors"][0])
            axes_to_record.append((rax, right))
        render_info["warnings"].extend(pr.warnings)

    for ax in axes.flat[len(panels):]:
        ax.set_visible(False)
    fig.tight_layout(w_pad=0.4, h_pad=1.2)
    for ax, panel in axes_to_record:
        bbox = ax.get_window_extent()
        matrix = ax.transData.get_matrix()
        render_info["panels"].append({
            "id": panel["id"], "kind": panel["kind"],
            "xlim": list(ax.get_xlim()), "ylim": list(ax.get_ylim()),
            "xscale": ax.get_xscale(), "yscale": ax.get_yscale(),
            "axes_bbox_pt": [v * pt_scale for v in (bbox.x0,bbox.y0,bbox.x1,bbox.y1)],
            "transform_matrix": (matrix * pt_scale).tolist(),
            "xlabel": ax.get_xlabel(), "ylabel": ax.get_ylabel(),
            "xticks": [float(v) for v in ax.get_xticks()], "yticks": [float(v) for v in ax.get_yticks()]
        })

    svg_path = out / "figure.svg"
    png_path = out / "figure.png"
    pdf_path = out / "figure.pdf"
    dpi = float(spec.get("exports", {}).get("dpi", 300))
    fig.savefig(str(svg_path), format="svg", dpi=dpi, facecolor=style["background"])
    fig.savefig(str(png_path), format="png", dpi=dpi, facecolor=style["background"])
    fig.savefig(str(pdf_path), format="pdf", dpi=dpi, facecolor=style["background"])
    plt.close(fig)

    _ensure_opaque_rgb_png(png_path, dpi)

    attach_data_attrs(str(svg_path), marks)

    map_doc = {
        "case_id": case_id,
        "data_file": (resolve_data_path(data["file"], spec_dir)
                      if data and data.get("file") else None),
        "data_sha256": (tables.get("main").sha256 if data and data.get("file")
                        and "main" in tables else None),
        "marks": marks,
    }
    (out / "figure.map.json").write_text(
        json.dumps(map_doc, ensure_ascii=False, indent=1), encoding="utf-8")
    render_info["svg_path"] = "figure.svg"
    render_info["png_path"] = "figure.png"
    render_info["pdf_path"] = "figure.pdf"
    render_info["dpi"] = dpi
    render_info["marks_count"] = len(marks)
    render_info["random_seed"] = seed
    (out / "figure.render.json").write_text(
        json.dumps(render_info, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps({"case_id": case_id, "marks": len(marks),
                      "panels": len(panels), "font": family,
                      "random_seed": seed,
                      "outputs": ["figure.svg", "figure.png", "figure.pdf",
                                  "figure.map.json", "figure.render.json"],
                      "font_warnings": font_warnings},
                     ensure_ascii=False, indent=1))
    if repro:
        _reproducibility(spec_path, out_dir, seed)
    if result_update:
        _update_result(result_update, out_dir, case_id)
    return render_info


# --------------------------------------------------------------------------
# reproducibility: rerun with identical parameters and compare hashes
# --------------------------------------------------------------------------

def _sha256_bytes(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def _pdf_norm(b: bytes) -> bytes:
    # PDF CreationDate/ModDate timestamps legitimately differ across reruns
    return re.sub(rb"/(CreationDate|ModDate)\s*\([^)]*\)", b"", b)


def _svg_norm(b: bytes) -> bytes:
    # matplotlib SVG output embeds a dc:date timestamp and random hex ids for
    # clip paths / markers (p<hash>, m<hash>) that legitimately differ across
    # reruns; everything else must be byte-identical
    b = re.sub(rb"<dc:date>[^<]*</dc:date>", b"<dc:date/>", b)
    b = re.sub(rb"(?<![0-9a-fA-F])[pm][0-9a-f]{8,}(?![0-9a-fA-F])", b"idX", b)
    return b


def _reproducibility(spec_path: str, out_dir: str, seed: int) -> dict:
    """Rerun the exact same render into a scratch dir and compare artifact
    SHA-256 hashes. Records the seed and library versions. This is the
    machine evidence that an independent rerun reproduces the same figure."""
    import tempfile
    out = Path(out_dir)
    tmp = Path(tempfile.mkdtemp(prefix="scichart-repro-"))
    try:
        render(spec_path, str(tmp))  # second run, identical parameters
        entries = {}
        for name in ("figure.svg", "figure.png", "figure.pdf"):
            a = (out / name).read_bytes()
            b = (tmp / name).read_bytes()
            raw = _sha256_bytes(a) == _sha256_bytes(b)
            norm = raw
            if name.endswith(".pdf"):
                norm = _sha256_bytes(_pdf_norm(a)) == _sha256_bytes(_pdf_norm(b))
            elif name.endswith(".svg"):
                norm = _sha256_bytes(_svg_norm(a)) == _sha256_bytes(_svg_norm(b))
            entries[name] = {"sha256_first_run": _sha256_bytes(a),
                             "sha256_second_run": _sha256_bytes(b),
                             "raw_identical": raw,
                             "normalized_identical": norm}
        spec_doc = json.loads(Path(spec_path).read_text(encoding="utf-8-sig"))
        seed_used = int((spec_doc.get("exports") or {}).get("seed") or seed)
        map_path = out / "figure.map.json"
        data_sha = None
        if map_path.is_file():
            data_sha = json.loads(map_path.read_text(encoding="utf-8-sig")
                                   ).get("data_sha256")
        import numpy as _np
        import matplotlib as _mpl
        doc = {
            "rerun_command": ("python sc_render.py render --spec " + spec_path
                              + " --out " + out_dir),
            "spec_sha256": _sha256_bytes(Path(spec_path).read_bytes()),
            "data_sha256": data_sha,
            "random_seed": seed_used,
            "versions": {"python": sys.version.split()[0],
                         "numpy": _np.__version__,
                         "matplotlib": _mpl.__version__},
            "artifacts": entries,
            "normalization": "svg dc:date timestamp and matplotlib random "
                             "hex clip/marker ids, and pdf CreationDate/"
                             "ModDate timestamps, removed before normalized "
                             "hash; png compared byte-for-byte",
            "conclusion": ("identical" if all(e["normalized_identical"]
                                               for e in entries.values())
                           else "differs"),
        }
        (out / "reproducibility.json").write_text(
            json.dumps(doc, ensure_ascii=False, indent=1), encoding="utf-8")
        return doc
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def _update_result(result_path: str, out_dir: str, case_id: str):
    """Incremental write-back into the result.json skeleton (FORMULA-83:
    every pipeline stage updates result.json instead of only the final step)."""
    p = Path(result_path)
    doc = {}
    if p.is_file():
        try:
            doc = json.loads(p.read_text(encoding="utf-8-sig"))
        except (ValueError, OSError):
            doc = {}
    if not isinstance(doc, dict):
        doc = {}
    doc["stage"] = "rendered"
    doc.setdefault("case_id", case_id)
    artifacts = sorted(str(f.relative_to(out_dir)).replace("\\", "/")
                       for f in Path(out_dir).rglob("*") if f.is_file())
    doc["artifacts"] = artifacts
    rep_path = Path(out_dir) / "reproducibility.json"
    if rep_path.is_file():
        doc["reproducibility"] = json.loads(
            rep_path.read_text(encoding="utf-8-sig"))
    p.write_text(json.dumps(doc, ensure_ascii=False, indent=1), encoding="utf-8")


# --------------------------------------------------------------------------
# export-svg command (arbitrary SVG -> PNG/PDF via available converters)
# --------------------------------------------------------------------------

def _find(cmd: str) -> str | None:
    return shutil.which(cmd)


def export_svg(svg_path: str, out_dir: str, dpi: int = 300) -> dict:
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    src = Path(svg_path)
    if not src.is_file():
        raise FileNotFoundError(svg_path)
    pdf_out = out / (src.stem + ".pdf")
    png_out = out / (src.stem + ".png")
    report = {"input": str(src), "converter": None, "pdf": None, "png": None,
              "warnings": []}
    converters = [
        ("inkscape", lambda: subprocess.run(
            ["inkscape", str(src), f"--export-filename={pdf_out}"],
            capture_output=True, timeout=120)),
        ("rsvg-convert", lambda: subprocess.run(
            ["rsvg-convert", "-f", "pdf", "-o", str(pdf_out), str(src)],
            capture_output=True, timeout=120)),
        ("soffice", lambda: subprocess.run(
            ["soffice", "--headless", "--convert-to", "pdf",
             "--outdir", str(out), str(src)], capture_output=True, timeout=180)),
    ]
    for name, fn in converters:
        if not _find(name):
            continue
        try:
            proc = fn()
            ok = proc.returncode == 0
            if name == "soffice":
                converted = out / (src.stem + ".pdf")
                ok = converted.is_file()
            if ok and pdf_out.is_file() and pdf_out.read_bytes().startswith(b"%PDF"):
                report["converter"] = name
                report["pdf"] = str(pdf_out)
                break
        except (OSError, subprocess.SubprocessError) as exc:
            report["warnings"].append(f"{name} failed: {exc}")
    if report["pdf"]:
        pdf_render = _find("pdftoppm")
        if pdf_render:
            try:
                subprocess.run([pdf_render, "-png", "-r", str(dpi), "-singlefile",
                                str(pdf_out), str(out / src.stem)],
                               capture_output=True, timeout=120, check=True)
                candidate = out / (src.stem + ".png")
                if candidate.is_file():
                    report["png"] = str(candidate)
                    report["png_dpi"] = dpi
            except (OSError, subprocess.SubprocessError) as exc:
                report["warnings"].append(f"pdftoppm failed: {exc}")
    if not report["pdf"]:
        try:
            import cairosvg  # type: ignore
            try:
                cairosvg.svg2pdf(url=str(src), write_to=str(pdf_out))
            except Exception as exc:  # cairo native lib missing etc.
                report["warnings"].append(f"cairosvg render failed: {type(exc).__name__}")
            if pdf_out.is_file() and pdf_out.read_bytes().startswith(b"%PDF"):
                report["converter"] = "cairosvg"
                report["pdf"] = str(pdf_out)
        except (ImportError, OSError):
            report["warnings"].append("cairosvg not importable (missing cairo)")
    if not report["png"] and report["pdf"]:
        try:
            import fitz  # PyMuPDF
            doc = fitz.open(str(pdf_out))
            page = doc[0]
            zoom = dpi / 72.0
            pix = page.get_pixmap(matrix=fitz.Matrix(zoom, zoom), alpha=False)
            pix.save(str(png_out))
            doc.close()
            report["png"] = str(png_out)
            report["png_dpi"] = dpi
        except ImportError:
            report["warnings"].append("PyMuPDF not installed; PNG skipped")
    if not report["png"] and not report["pdf"]:
        report["warnings"].append(
            "no SVG->PDF converter found (inkscape/rsvg-convert/soffice/cairosvg)")
    (out / "figure.export.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False, indent=1))
    return report


def skeleton(out_path: str):
    doc = {
        "case_id": "REPLACE_WITH_CASE_ID",
        "data": {"file": "/input/DATA_FILE", "sheet": None, "header_row": 1,
                 "quote": ""},
        "panels": [{
            "id": "a", "kind": "bar",
            "x": "COLUMN_NAME", "y": "COLUMN_NAME",
            "series": None,
            "error": None, "error_meaning": None, "error_quote": "",
            "n": None, "aggregation": None,
            "x_order": None, "filters": [],
            "xlabel": "", "ylabel": "", "note": "",
            "xlim": None, "ylim": None,
            "significance": [],
            "show_observations": False,
        }],
        "panels_layout": {"ncols": 1},
        "style": {"preset": "nature", "width_in": 8.8, "height_in": 3.3,
                  "font": None, "font_size_pt": 7},
        "entity_checks": [],
        "exports": {"dpi": 300},
    }
    Path(out_path).write_text(json.dumps(doc, ensure_ascii=False, indent=1),
                              encoding="utf-8")
    print("skeleton written:", out_path)


def _render_main(argv=None):
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    p1 = sub.add_parser("skeleton")
    p1.add_argument("--out", required=True)
    p2 = sub.add_parser("render")
    p2.add_argument("--spec", required=True)
    p2.add_argument("--out", required=True)
    p2.add_argument("--repro", action="store_true",
                    help="rerun with identical parameters into a scratch dir "
                         "and record SHA-256 consistency in reproducibility.json")
    p2.add_argument("--result-update", default=None,
                    help="incrementally update this result.json with the "
                         "rendered stage and reproducibility block")
    p3 = sub.add_parser("export-svg")
    p3.add_argument("svg")
    p3.add_argument("--out", required=True)
    p3.add_argument("--dpi", type=int, default=300)
    args = ap.parse_args(argv or sys.argv[1:])
    # FORMULA-83: every script always exits 0 — failures travel inside the
    # printed JSON (ok=false) and result.json status, never as a crash that
    # could abort the harness run.
    try:
        if args.cmd == "skeleton":
            skeleton(args.out)
        elif args.cmd == "render":
            render(args.spec, args.out,
                   repro=getattr(args, "repro", False),
                   result_update=getattr(args, "result_update", None))
        elif args.cmd == "export-svg":
            export_svg(args.svg, args.out, args.dpi)
    except Exception as exc:
        print(json.dumps({"ok": False,
                          "error": f"{type(exc).__name__}: {exc}"},
                         ensure_ascii=False))
    return 0




def main():
    argv = sys.argv[1:]
    try:
        if argv and argv[0] == "ingest":
            return _ingest_main(argv[1:])
        return _render_main(argv)
    except SystemExit as exc:
        # argparse usage errors must never crash the harness with a non-zero code
        if exc.code not in (0, None):
            print(json.dumps({"ok": False, "error": "usage error",
                              "code": exc.code}, ensure_ascii=False))
        return 0
    except Exception as exc:
        print(json.dumps({"ok": False,
                          "error": f"{type(exc).__name__}: {exc}"},
                         ensure_ascii=False))
        return 0


if __name__ == "__main__":
    sys.exit(main())
