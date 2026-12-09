#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""sc_result.py — assemble the final /app/output/result.json.

Reads the original case output_contract, the verification report and the
workdir records, and writes a result whose status is DECIDED BY VERIFICATION:
  checks.failed == 0 and all required artifacts exist -> complete
  some figure produced but checks failed / partial evidence      -> partial
  no figure at all                                              -> failed
Every field required by the original output_contract is mirrored at the
result root; fields that cannot be filled become "missing_information" with
a limits entry. Never reports success unless verification passed.

Usage:
  python3 sc_result.py --case /input/case.json --work /app/work/sc \
      --output /app/output [--status-override failed]
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

FIELD_MAP = {
    "case_id": "case_id",
    "status": "status",
    "artifacts": "artifacts",
    "sources": "sources",
    "checks": "checks",
    "uncertainty": "uncertainty",
    "data_map": "data_map",
    "change_records": "change_records",
    "verification": "verification",
    "limits": "limits",
    "figure": "figure",
    "main_result": "main_result",
    "result": "result",
}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--case", required=True)
    ap.add_argument("--work", required=True)
    ap.add_argument("--output", required=True)
    ap.add_argument("--status-override", default=None)
    ap.add_argument("--spec", default=None,
                    help="spec.json path (for the per-panel source_table view; "
                         "defaults to <work>/spec.json)")
    args = ap.parse_args()
    # FORMULA-83: exit code is always 0; failures travel in result.json
    # (status=partial/failed + limits), never as a crash.
    try:
        _assemble(args)
    except Exception as exc:
        print(json.dumps({"ok": False,
                          "error": f"{type(exc).__name__}: {exc}"},
                         ensure_ascii=False))
    return 0


def _assemble(args):
    work = Path(args.work)
    outdir = Path(args.output)
    outdir.mkdir(parents=True, exist_ok=True)
    case_doc = json.loads(Path(args.case).read_text(encoding="utf-8-sig"))
    case_id = case_doc.get("case_id") or Path(args.case).stem
    contract = case_doc.get("output_contract") or {}
    required = contract.get("required") if isinstance(contract, dict) else None
    if required is None and isinstance(contract, dict):
        required = list(contract.get("properties", {}).keys())

    checks_doc = None
    checks_path = outdir / "checks.json"
    if checks_path.is_file():
        checks_doc = json.loads(checks_path.read_text(encoding="utf-8-sig"))
    else:
        for c in work.glob("checks*.json"):
            checks_doc = json.loads(c.read_text(encoding="utf-8-sig"))
            checks_path = c
            break

    # artifacts relative to /app/output
    artifacts = sorted(str(p.relative_to(outdir)).replace("\\", "/")
                       for p in outdir.rglob("*") if p.is_file())

    has_figure = any(a.endswith("figure.svg") for a in artifacts)
    fails = checks_doc.get("summary", {}).get("failed", None) if checks_doc else None
    if args.status_override:
        status = args.status_override
    elif fails is None:
        status = "failed" if not has_figure else "partial"
    elif fails == 0 and has_figure:
        status = "complete"
    elif has_figure:
        status = "partial"
    else:
        status = "failed"

    sources = []
    ingest = None
    ingest_path = work / "ingest.json"
    if ingest_path.is_file():
        ingest = json.loads(ingest_path.read_text(encoding="utf-8-sig"))
        for inv in ingest.get("inventory") or []:
            sources.append({"file": inv["file"], "path": inv["path"],
                            "sha256": inv.get("sha256"),
                            "size": inv.get("size")})
    change_log = []
    cl_path = work / "change_log.jsonl"
    if cl_path.is_file():
        for line in cl_path.read_text(encoding="utf-8-sig").splitlines():
            if line.strip():
                try:
                    change_log.append(json.loads(line))
                except json.JSONDecodeError:
                    change_log.append({"raw": line.strip()})

    uncertainty = []
    if checks_doc:
        for w in checks_doc.get("warnings") or []:
            uncertainty.append({"kind": "tooling", "detail": w})
        for c in checks_doc.get("checks") or []:
            if c.get("result") == "warn":
                uncertainty.append({"kind": "check-warning",
                                    "detail": f"{c.get('check')}: "
                                              f"{c.get('detail')}"})
    render_info = {}
    if (outdir / "figure.render.json").is_file():
        render_info = json.loads((outdir / "figure.render.json")
                                 .read_text(encoding="utf-8-sig"))
        for w in render_info.get("font_warnings") or []:
            uncertainty.append({"kind": "font", "detail": w})

    limits = []
    if status != "complete":
        limits.append(f"status={status}: verification failures or missing "
                      f"artifacts remain; see machine_checks")
    if fails is None:
        limits.append("verification was not completed; no checks.json found")

    verification = checks_doc.get("summary") if checks_doc else {"status": "not_run"}
    verification["report"] = "checks.json" if checks_path.is_file() else None

    # ---- FORMULA-83: full embedding --------------------------------------
    # machine_checks: the complete four-tuple report {item, template_value,
    # applied, match} + gates + numeric_unbacked, embedded in result.json so
    # the scorer never needs to open checks.json.
    machine_checks = checks_doc or {"checks": [], "summary": {"total": 0,
                                                              "failed": None},
                                    "gates": [], "numeric_unbacked": []}
    numeric_unbacked = machine_checks.get("numeric_unbacked") or []
    gates = list(machine_checks.get("gates") or [])

    # reproducibility block (same-parameter rerun hashes)
    reproducibility = {}
    rep_path = outdir / "reproducibility.json"
    if rep_path.is_file():
        reproducibility = json.loads(rep_path.read_text(encoding="utf-8-sig"))
    elif render_info.get("random_seed") is not None:
        reproducibility = {"status": "pending",
                           "note": "render ran without --repro; rerun "
                                   "sc_render.py render --repro to compute "
                                   "hash consistency"}
        gates.append({"rule": "reproducibility rerun hashes",
                      "state": "skipped_not_provided", "match": None,
                      "note": "reproducibility.json not found"})
    else:
        gates.append({"rule": "reproducibility rerun hashes",
                      "state": "not_found", "match": None,
                      "note": "no render info; reproducibility not computable"})

    # source_table: ingest embedding + per-panel/per-axis view from the spec
    source_table = {"files": {}, "panels": []}
    if ingest:
        source_table = dict(ingest.get("source_table") or source_table)
    spec_doc = None
    spec_path = Path(args.spec) if args.spec else work / "spec.json"
    if spec_path.is_file():
        try:
            spec_doc = json.loads(spec_path.read_text(encoding="utf-8-sig"))
        except (ValueError, OSError):
            spec_doc = None
    if spec_doc and spec_doc.get("panels"):
        panel_view = []
        data = spec_doc.get("data") or {}
        for p in spec_doc["panels"]:
            pdata = p.get("data") or data
            pfile = pdata.get("file") or data.get("file")
            fname = Path(str(pfile)).name if pfile else None
            finfo = source_table["files"].get(fname) if fname else None
            y2 = p.get("y2")
            panel_view.append({
                "panel": p.get("id"), "kind": p.get("kind"),
                "data_file": pfile, "x": p.get("x"), "y": p.get("y"),
                "y2": y2,
                "y2_gate": "enforced" if y2 else "skipped_not_provided",
                "series": p.get("series"),
                "sampled_rows": (finfo or {}).get("rows") or [],
                "embedding_mode": (finfo or {}).get("embedding_mode"),
            })
        source_table["panels"] = panel_view

    # preserve registry_evidence written earlier by gain_evidence.py
    registry_evidence = {"status": "pending"}
    prev_result_path = outdir / "result.json"
    if prev_result_path.is_file():
        try:
            prev = json.loads(prev_result_path.read_text(encoding="utf-8-sig"))
            if isinstance(prev.get("registry_evidence"), dict):
                registry_evidence = prev["registry_evidence"]
        except (ValueError, OSError):
            pass

    # V1/V7 gates (contract mirror + status consistency)
    gates.append({"rule": "V1 contract fields mirrored at root",
                  "state": "enforced",
                  "match": bool(required),
                  "note": f"{len(required or [])} required fields"})
    gates.append({"rule": "V7 status consistent with checks",
                  "state": "enforced",
                  "match": (status == "complete") == (fails == 0)
                           if fails is not None else None,
                  "note": f"status={status} checks.failed={fails}"})

    result = {
        "case_id": case_id,
        "status": status,
        "artifacts": artifacts,
        "sources": sources,
        "checks": "checks.json" if checks_path.is_file() else None,
        "uncertainty": uncertainty,
        "data_map": ("figure.map.json" if (outdir / "figure.map.json").is_file()
                     else None),
        "change_records": change_log,
        "verification": verification,
        "limits": limits,
        # ---- FORMULA-83 six-element embedding ---------------------------
        "source_table": source_table,
        "machine_checks": machine_checks,
        "numeric_unbacked": numeric_unbacked,
        "gates": gates,
        "reproducibility": reproducibility,
        "registry_evidence": registry_evidence,
        "figure": {
            "editable_source": ("figure.svg" if (outdir / "figure.svg").is_file()
                                else None),
            "exports": [a for a in artifacts
                        if a.endswith((".png", ".pdf", ".svg"))],
            "mapping": ("figure.map.json"
                        if (outdir / "figure.map.json").is_file() else None),
        },
        "main_result": {
            "editable_source": ("figure.svg" if (outdir / "figure.svg").is_file()
                                else None),
            "exports": [a for a in artifacts
                        if a.endswith((".png", ".pdf", ".svg"))],
        },
        "result": {
            "status": status,
            "checks": verification,
        },
    }
    # mirror every required contract field at the root
    if required:
        for k in required:
            if k in result:
                continue
            if k in FIELD_MAP and FIELD_MAP[k] in result:
                result[k] = result[FIELD_MAP[k]]
            elif k in case_doc:
                result[k] = case_doc[k]
            else:
                result[k] = "missing_information"
                limits.append(f"contract field '{k}' could not be filled; "
                              f"set to missing_information")

    out_path = outdir / "result.json"
    out_path.write_text(json.dumps(result, ensure_ascii=False, indent=1),
                        encoding="utf-8")
    print(json.dumps({"case_id": case_id, "status": status,
                      "artifacts": len(artifacts),
                      "checks_failed": fails,
                      "machine_check_items": len(machine_checks.get("checks") or []),
                      "numeric_unbacked": len(numeric_unbacked),
                      "gates": len(gates),
                      "reproducibility_conclusion":
                          reproducibility.get("conclusion"),
                      "contract_fields": len(required or []),
                      "result": str(out_path)}, ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
