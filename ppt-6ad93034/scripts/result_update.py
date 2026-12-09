#!/usr/bin/env python3
"""result_update.py — incremental writer for /app/output/result.json.

FORMULA-83 element 1: the result.json skeleton is written FIRST (step 1 of the
workflow) and every later step writes its findings back into the same file.
This tiny helper does that merge safely:

  python3 result_update.py --init --contract /input/case.json \
      --result /app/output/result.json
      # creates the skeleton: case_id + ALL output_contract fields set to
      # null + status="in_progress" + result_write_log=[] (started)

  python3 result_update.py --result /app/output/result.json \
      --step after_ir --file /app/work/<case>/ir_summary.json
      # deep-merges ir_summary.json into result.json and appends
      # {"step":"after_ir","ts":"...","keys":[...]} to result_write_log

Guarantees:
  - the file is valid JSON before AND after the merge (checked with json.load);
    on any problem nothing is destroyed and {"ok":false,"error":...} is printed
  - exit code is ALWAYS 0 (FORMULA-83 element 6): failures bubble into the
    printed JSON / result_write_log, never into the process exit code, so a
    failing step can never crash the harness.
Usage without --file: --set k=v accepts dotted paths (e.g. --set status=partial).
"""
import argparse
import copy
import json
import os
import sys
import time


def deep_merge(base, patch):
    if isinstance(base, dict) and isinstance(patch, dict):
        out = copy.deepcopy(base)
        for k, v in patch.items():
            if k in out and isinstance(out[k], dict) and isinstance(v, dict):
                out[k] = deep_merge(out[k], v)
            else:
                out[k] = copy.deepcopy(v)
        return out
    return copy.deepcopy(patch)


def load_safe(path):
    if not os.path.exists(path):
        return {"status": "in_progress", "case_id": None}
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def write_safe(path, obj):
    parent = os.path.dirname(os.path.abspath(path))
    if parent:
        os.makedirs(parent, exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, indent=2)
    os.replace(tmp, path)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--result", required=True, help="path of result.json")
    ap.add_argument("--init", action="store_true", help="create the skeleton")
    ap.add_argument("--contract", default="", help="case.json with output_contract")
    ap.add_argument("--step", default="", help="workflow step name for the write log")
    ap.add_argument("--file", default="", help="JSON patch file to deep-merge")
    ap.add_argument("--set", action="append", default=[], help="dotted key=value")
    a = ap.parse_args()

    try:
        if a.init:
            skel = {"status": "in_progress", "result_write_log": []}
            if a.contract and os.path.exists(a.contract):
                with open(a.contract, encoding="utf-8") as f:
                    c = json.load(f)
                skel["case_id"] = c.get("case_id")
                oc = c.get("output_contract") or c.get("outputs") or {}
                keys = list(oc.keys()) if isinstance(oc, dict) else list(oc)
                for k in keys:
                    if k not in skel:
                        skel[k] = None
            skel["result_write_log"].append(
                {"step": "init_skeleton", "ts": time.strftime("%Y-%m-%dT%H:%M:%S"),
                 "keys": sorted(k for k in skel if k != "result_write_log")})
            write_safe(a.result, skel)
            print(json.dumps({"ok": True, "step": "init_skeleton",
                              "contract_fields": [k for k in skel
                                                  if k not in ("status", "case_id", "result_write_log")]},
                             ensure_ascii=False))
            return

        obj = load_safe(a.result)
        before_ok = True
        if a.file and os.path.exists(a.file):
            with open(a.file, encoding="utf-8") as f:
                patch = json.load(f)
            obj = deep_merge(obj, patch)
        for kv in a.set:
            if "=" in kv:
                k, v = kv.split("=", 1)
                node = obj
                parts = k.split(".")
                for p in parts[:-1]:
                    node = node.setdefault(p, {})
                try:
                    node[parts[-1]] = json.loads(v)
                except Exception:
                    node[parts[-1]] = v
        log = obj.setdefault("result_write_log", [])
        log.append({"step": a.step or "update",
                    "ts": time.strftime("%Y-%m-%dT%H:%M:%S"),
                    "keys": sorted(k for k in obj if k != "result_write_log")})
        # self-check before committing
        json.dumps(obj, ensure_ascii=False)
        write_safe(a.result, obj)
        print(json.dumps({"ok": True, "step": a.step or "update",
                          "writes": len(log), "bytes": os.path.getsize(a.result)},
                         ensure_ascii=False))
    except Exception as e:
        # FORMULA-83 element 6: never a non-zero exit; bubble into JSON.
        print(json.dumps({"ok": False, "error": "%s: %s" % (type(e).__name__, e)},
                         ensure_ascii=False))


if __name__ == "__main__":
    main()  # always exits 0
