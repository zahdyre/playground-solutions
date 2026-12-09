#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""sc_ingest.py — inventory inputs, profile source tables, probe tools,
extract PDF text/pages, write an early partial result.json, and (optionally)
generate an auto spec for a first render.

Usage:
  python3 sc_ingest.py --case /input/case.json --task /input/task.md \
      --work /app/work/sc --result-out /app/output/result.json \
      [--auto-spec /app/work/sc/auto_spec.json]
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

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
        except ImportError:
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
                     for i, r in enumerate((data_rows[0],
                                            data_rows[n // 2],
                                            data_rows[-1]))]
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
    out_path.write_text(json.dumps(doc, ensure_ascii=False, indent=1),
                        encoding="utf-8")
    return doc


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--case", required=True)
    ap.add_argument("--task", required=True)
    ap.add_argument("--work", required=True)
    ap.add_argument("--result-out", required=True)
    ap.add_argument("--auto-spec", default=None)
    ap.add_argument("--input-dir", default="/input")
    args = ap.parse_args()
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
    for f in sorted(input_dir.iterdir()):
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


if __name__ == "__main__":
    sys.exit(main())
