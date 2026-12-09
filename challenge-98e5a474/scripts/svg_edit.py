#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""sc_edit.py — source-preserving edits of an existing SVG figure.

Edits are explicit operations that must match the current file exactly;
unmatched or duplicated targets are refused (never silently changed).
The original file is never modified: output is a new file, and the ledger
records before/after values, a structural diff check and both hashes.

Usage:
  python3 sc_edit.py apply --in original.svg --ops ops.json \
      --out edited.svg --ledger edit-record.json

ops.json: array of
  {"id": "element-id", "attribute": "stroke|fill|font-size|text|style|...",
   "before": "current value (text: exact node text)",
   "after": "new value", "source": "task.md §2 第二项"}
  {"id": "...", "attribute": "text_segments",
   "before": ["seg1", "seg2"], "after": ["new1", "new2"], "source": "..."}
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

NS = "http://www.w3.org/2000/svg"
ET.register_namespace("", NS)


def local(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


def find_by_id(root, target: str):
    for el in root.iter():
        if el.get("id") == target:
            return el
    return None


def node_text(el) -> str:
    return "".join(el.itertext())


def norm_text(s) -> str:
    import re as _re
    return _re.sub(r"\s+", " ", str(s)).strip()


def set_node_text(el, new: str):
    """Replace text content while keeping first tspan/text child structure."""
    texts = [c for c in list(el) if local(c.tag) == "text"]
    if texts:
        t = texts[0]
        for child in list(t):
            t.remove(child)
        t.text = new
        return
    # the element itself is a <text>
    for child in list(el):
        el.remove(child)
    el.text = new


def apply_fill_op(el, before, after, source, ledger, errors, gid):
    """Rewrite fill: in every descendant style; before must be the current
    normalized fill value found on at least one descendant."""
    import re as _re
    n = 0
    for sub in el.iter():
        style = sub.get("style") or ""
        m = _re.search(r"fill:\s*(#[0-9a-fA-F]{6}|none)", style)
        if m and m.group(1).lower() == str(before).lower():
            sub.set("style", style[:m.start()] + "fill: " + str(after)
                    + style[m.end():])
            n += 1
    if n == 0:
        errors.append({"op": {"id": gid, "attribute": "fill"},
                       "error": f"no descendant with fill '{before}'"})
        return
    ledger.append({"id": gid, "attribute": "fill", "before": before,
                   "after": after, "elements_changed": n, "source": source})


def apply_op(root, op, ledger, errors):
    gid = op.get("id")
    attr = op.get("attribute")
    before = op.get("before")
    after = op.get("after")
    source = op.get("source", "")
    el = find_by_id(root, gid)
    if el is None:
        errors.append({"op": op, "error": f"no element with id '{gid}'"})
        return
    if attr == "text":
        actual = node_text(el)
        if norm_text(actual) != norm_text(before):
            errors.append({"op": op, "error":
                           f"text mismatch: expected '{norm_text(before)}' "
                           f"found '{norm_text(actual)}'"})
            return
        set_node_text(el, after)
        ledger.append({"id": gid, "attribute": "text", "before": norm_text(actual),
                       "after": after, "source": source})
        return
    if attr == "fill":
        apply_fill_op(el, before, after, source, ledger, errors, gid)
        return
    if attr == "text_segments":
        t = el if local(el.tag) == "text" else next(
            (c for c in el if local(c.tag) == "text"), None)
        if t is None:
            errors.append({"op": op, "error": f"no <text> under '{gid}'"})
            return
        tspans = [c for c in t if local(c.tag) == "tspan"]
        texts = [t.text or ""] + [c.text or "" for c in tspans]
        if [norm_text(x) for x in texts] != [norm_text(x) for x in before]:
            errors.append({"op": op, "error":
                           f"segments mismatch: expected {before} found {texts}"})
            return
        t.text = after[0]
        for c, new in zip(tspans, after[1:]):
            c.text = new
        ledger.append({"id": gid, "attribute": "text_segments",
                       "before": before, "after": after, "source": source})
        return
    actual = el.get(attr)
    if actual != before:
        errors.append({"op": op, "error":
                       f"attribute '{attr}' mismatch: expected '{before}' "
                       f"found '{actual}'"})
        return
    el.set(attr, after)
    ledger.append({"id": gid, "attribute": attr, "before": actual,
                   "after": after, "source": source})


def sha256_bytes(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def structural_diff(a: bytes, b: bytes, allowed_ids: set) -> list:
    """Return a list of differences outside the allowed (edited) elements."""
    ta, tb = ET.fromstring(a), ET.fromstring(b)
    diffs = []

    def walk(ea, eb, path):
        if local(ea.tag) != local(eb.tag):
            diffs.append(f"{path}: tag {local(ea.tag)} != {local(eb.tag)}")
            return
        if ea.get("id") in allowed_ids or eb.get("id") in allowed_ids:
            return
        ka = sorted(k for k in ea.attrib if not k.startswith("{"))
        kb = sorted(k for k in eb.attrib if not k.startswith("{"))
        if ka != kb:
            diffs.append(f"{path}: attrib keys {ka} != {kb}")
            return
        for k in ka:
            if ea.get(k) != eb.get(k):
                diffs.append(f"{path}: {k} '{ea.get(k)}' != '{eb.get(k)}'")
        if (ea.text or "").strip() != (eb.text or "").strip():
            diffs.append(f"{path}: text changed outside allowed ids")
        ca, cb = list(ea), list(eb)
        if len(ca) != len(cb):
            diffs.append(f"{path}: child count {len(ca)} != {len(cb)}")
            return
        for i, (x, y) in enumerate(zip(ca, cb)):
            walk(x, y, f"{path}/{local(x.tag)}[{i}]")

    walk(ta, tb, local(ta.tag))
    return diffs


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["apply", "check"])
    ap.add_argument("--in", dest="infile", default=None)
    ap.add_argument("--ops", default=None)
    ap.add_argument("--out", default=None)
    ap.add_argument("--ledger", default=None)
    ap.add_argument("--quiet", action="store_true")
    args = ap.parse_args()
    if args.cmd == "check":
        rep = {"status": "checked"}
        try:
            src = Path(args.infile or "figure.svg")
            root = ET.parse(str(src)).getroot()
            ids = [el.get("id") for el in root.iter() if el.get("id")]
            dup = sorted({i for i in ids if ids.count(i) > 1
                          and not (i.endswith("-err") or "-err-p" in i)})
            texts = [el for el in root.iter() if local(el.tag) == "text"]
            rep.update({"file": str(src), "ids": len(ids),
                        "duplicates": dup, "text_elements": len(texts)})
        except Exception as e:  # noqa: BLE001
            rep.update({"status": "failed", "error": str(e)})
        print(json.dumps(rep, ensure_ascii=False, indent=1))
        return 0  # exit code always 0: the report carries the verdict
    try:
        src = Path(args.infile)
        ops = json.loads(Path(args.ops).read_text(encoding="utf-8-sig"))
        original = src.read_bytes()
    except Exception as e:  # noqa: BLE001
        rec = {"status": "failed", "error": str(e),
               "note": "cannot read input/ops; honest record written, exit code stays 0"}
        print(json.dumps(rec, ensure_ascii=False, indent=1))
        if args.ledger:
            Path(args.ledger).parent.mkdir(parents=True, exist_ok=True)
            Path(args.ledger).write_text(json.dumps(rec, ensure_ascii=False, indent=1),
                                         encoding="utf-8")
        return 0
    ET.register_namespace("", NS)
    tree = ET.parse(str(src))
    root = tree.getroot()
    seen = set()
    ledger = []
    errors = []
    for op in ops:
        gid = op.get("id")
        if gid in seen:
            errors.append({"op": op, "error": f"duplicate target '{gid}'"})
            continue
        seen.add(gid)
        apply_op(root, op, ledger, errors)
    if errors:
        rec = {"status": "failed", "errors": errors,
               "note": "ops with before-mismatch are rejected as a whole; fix 'before' and rerun; exit code stays 0 (honest record written to ledger)"}
        print(json.dumps(rec, ensure_ascii=False, indent=1))
        if args.ledger:
            Path(args.ledger).parent.mkdir(parents=True, exist_ok=True)
            Path(args.ledger).write_text(json.dumps(rec, ensure_ascii=False, indent=1),
                                         encoding="utf-8")
        return 0
    out_path = Path(args.out)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    tree.write(str(out_path), encoding="utf-8", xml_declaration=True)
    edited = out_path.read_bytes()
    diffs = structural_diff(original, edited, seen)
    rec = {
        "status": "applied" if not diffs else "applied_with_extra_diffs",
        "original": str(src),
        "edited": str(out_path),
        "original_sha256": sha256_bytes(original),
        "edited_sha256": sha256_bytes(edited),
        "ops": ledger,
        "structural_diffs_outside_edits": diffs,
    }
    if args.ledger:
        Path(args.ledger).parent.mkdir(parents=True, exist_ok=True)
        Path(args.ledger).write_text(json.dumps(rec, ensure_ascii=False, indent=1),
                                     encoding="utf-8")
    print(json.dumps(rec, ensure_ascii=False, indent=1))
    # exit code always 0: diff/apply failures are reported in the ledger record,
    # never through a non-zero exit that could kill a harness session
    return 0


if __name__ == "__main__":
    main()
