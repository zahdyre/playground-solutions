#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""svg_verify.py — SVG 图稿机检 + source-preserving 编辑 diff（纯标准库）。

用法:
  python3 svg_verify.py figure.svg --map content_map.json --out verify_report.json
  python3 svg_verify.py edited.svg --diff original.svg --out edit_diff.json
  （可选）--embed-result /app/output/result.json  把报告整份写进 result.json

模式一（分层可编辑性机检）逐项输出 {item, template_value, applied, match, state}:
  1. layer_groups: 存在 <g id="layer-*"> 分层。图表图（含 layer-chart-*）要求
     frame/series/legend 三类齐全；非图表要求 layer-entities/layer-relations/
     layer-legend/layer-frame 至少命中 4 类。
  2. named_elements: 语义元素 id（part-*/edge-*/stage-* 前缀，或 <metadata>
     内嵌 IR 的 entities/relations/steps/phases/series id）全局唯一且非空。
  3. text_editable: 所有文字均为 <text>/<tspan>（可编辑），无 <image> 位图文字。
  4. legend_present: 存在 legend 层（layer-legend / layer-chart-legend）且非空。
  5. map_consistency: --map 提供的 content_map 每个 element_id 在 SVG 中存在、
     SVG 中每个语义 id 在 map 中有证据条目；双向差集逐条列出。
每条检查带闸门四态 state：enforced / skipped_not_provided（如未给 --map）/
not_found（SVG 不存在）/ unreadable（SVG 无法解析）。没跑≠通过。

模式二（--diff，编辑工单）: 逐元素比较 original 与 edited 两份 SVG，
输出 edit_diff 数组：每个语义 id 一条 {element_id, changed, before, after}；
changed=false 者为未触碰元素（source-preserving 证据），changed=true 者应能
在 result.json 的 content_map/edit 记录中找到依据。

FORMULA-83：脚本退出码恒 0，pass/fail 一律从报告 JSON 读取冒泡进 result.json。
仅标准库：xml.etree、json、argparse、hashlib。
"""
import argparse, json, os, sys
from xml.etree import ElementTree as ET

SVG_NS = "http://www.w3.org/2000/svg"
GATE_ENFORCED = "enforced"
GATE_SKIPPED = "skipped_not_provided"
GATE_NOT_FOUND = "not_found"
GATE_UNREADABLE = "unreadable"
PREFIXES = ("part-", "edge-", "stage-")
CHART_LAYERS = ("layer-chart-frame", "layer-chart-series", "layer-chart-legend")
BOX_LAYERS = ("layer-frame", "layer-relations", "layer-entities",
              "layer-labels", "layer-legend", "layer-annotations",
              "layer-parts", "layer-links")


def strip_ns(tag):
    return tag.split("}")[-1]


def parse_svg(path):
    tree = ET.parse(path)
    root = tree.getroot()
    layers, elem_ids, all_ids, texts, images = [], [], [], 0, 0
    seen = {}
    for el in root.iter():
        tag = strip_ns(el.tag)
        eid = el.get("id") or ""
        if tag == "g" and eid.startswith("layer-"):
            layers.append(eid)
        if eid:
            all_ids.append(eid)
            if eid in seen:
                seen[eid] += 1
            else:
                seen[eid] = 1
        if any(eid.startswith(p) for p in PREFIXES):
            elem_ids.append(eid)
        if tag in ("text", "tspan"):
            texts += 1
        if tag == "image":
            images += 1
    dup = {k: v for k, v in seen.items() if v > 1}
    ir_ids = []
    for el in root.iter():
        if strip_ns(el.tag) == "metadata":
            try:
                ir = json.loads((el.text or "").strip())
                for key in ("entities", "relations", "steps", "phases"):
                    for x in ir.get(key, []) or []:
                        if isinstance(x, dict) and x.get("id"):
                            ir_ids.append(str(x["id"]))
                for s in ir.get("data", {}).get("series", []) or []:
                    if isinstance(s, dict) and s.get("id"):
                        ir_ids.append(str(s["id"]))
            except Exception:
                pass
    return {"layers": layers, "elem_ids": elem_ids, "ir_ids": ir_ids,
            "all_ids": all_ids, "texts": texts, "images": images,
            "dups": dup, "root": root}


def semantic_ids(data):
    return sorted((set(data["elem_ids"]) | set(data["ir_ids"])) & set(data["all_ids"]))


def verify(svg_path, map_path):
    gate = GATE_ENFORCED
    if not os.path.exists(svg_path):
        gate = GATE_NOT_FOUND
        checks = [{"item": k, "template_value": v, "applied": {},
                   "match": False, "state": GATE_NOT_FOUND}
                  for k, v in (("layer_groups", "layered <g id=layer-*>"),
                               ("named_elements", "semantic ids unique"),
                               ("text_editable", "text nodes, no raster text"),
                               ("legend_present", "legend layer non-empty"),
                               ("map_consistency", "content_map <-> SVG ids"))]
        return {"svg": os.path.basename(svg_path), "map":
                os.path.basename(map_path) if map_path else None,
                "checks": checks, "fail_count": len(checks),
                "status": "fail"}
    try:
        data = parse_svg(svg_path)
    except Exception as e:
        checks = [{"item": k, "template_value": v, "applied": {"error": str(e)},
                   "match": False, "state": GATE_UNREADABLE}
                  for k, v in (("layer_groups", "layered <g id=layer-*>"),
                               ("named_elements", "semantic ids unique"),
                               ("text_editable", "text nodes, no raster text"),
                               ("legend_present", "legend layer non-empty"),
                               ("map_consistency", "content_map <-> SVG ids"))]
        return {"svg": os.path.basename(svg_path), "map":
                os.path.basename(map_path) if map_path else None,
                "checks": checks, "fail_count": len(checks),
                "status": "fail"}
    checks = []
    layers = data["layers"]
    is_chart = any(l.startswith("layer-chart-") for l in layers)
    if is_chart:
        hit = [k for k in CHART_LAYERS if any(l.startswith(k) for l in layers)]
        checks.append({"item": "layer_groups",
                       "template_value": "chart layers " + ",".join(CHART_LAYERS),
                       "applied": {"found_layers": layers},
                       "match": len(hit) == len(CHART_LAYERS),
                       "state": GATE_ENFORCED})
    else:
        hit = [k for k in BOX_LAYERS if any(l.startswith(k) for l in layers)]
        checks.append({"item": "layer_groups",
                       "template_value": ">=4 of " + ",".join(BOX_LAYERS),
                       "applied": {"found_layers": layers},
                       "match": len(hit) >= 4,
                       "state": GATE_ENFORCED})
    sem = semantic_ids(data)
    checks.append({"item": "named_elements", "template_value":
                   "part-*/edge-*/stage-* or metadata-IR ids, unique",
                   "applied": {"count": len(sem), "sample": sem[:8],
                               "duplicated_ids": list(data["dups"])},
                   "match": len(sem) > 0 and not data["dups"] and not (set(data["ir_ids"]) - set(data["all_ids"])),
                   "state": GATE_ENFORCED})
    checks.append({"item": "text_editable", "template_value":
                   "text nodes as <text>/<tspan>, no rasterized <image> text",
                   "applied": {"text_nodes": data["texts"], "image_nodes": data["images"]},
                   "match": data["texts"] > 0 and data["images"] == 0,
                   "state": GATE_ENFORCED})
    legend_nonempty = any(
        el.get("id") in ("layer-legend", "layer-chart-legend")
        and any(strip_ns(child.tag) in ("text", "tspan") and (child.text or "").strip()
                for child in el.iter()) for el in data["root"].iter())
    checks.append({"item": "legend_present", "template_value":
                   "legend layer exists and non-empty",
                   "applied": {"present": legend_nonempty},
                   "match": legend_nonempty,
                   "state": GATE_ENFORCED})
    mismatch, unbacked = [], []
    if map_path and os.path.exists(map_path):
        try:
            with open(map_path, "r", encoding="utf-8") as f:
                cmap = json.load(f)
            ids = [e.get("element_id", "") for e in cmap] if isinstance(cmap, list) else []
            svg_set, map_set = set(sem), set(str(i) for i in ids)
            mismatch = sorted(svg_set - map_set)
            unbacked = sorted(map_set - svg_set)
            checks.append({"item": "map_consistency", "template_value":
                           "every element_id in content_map exists in SVG; every "
                           "semantic SVG id has a content_map entry",
                           "applied": {"in_svg_not_in_map": mismatch,
                                       "in_map_not_in_svg": unbacked},
                           "match": not mismatch and not unbacked,
                           "state": GATE_ENFORCED})
        except Exception as e:
            checks.append({"item": "map_consistency", "template_value":
                           "content_map <-> SVG ids bidirectional",
                           "applied": {"error": str(e)},
                           "match": False, "state": GATE_UNREADABLE})
    else:
        checks.append({"item": "map_consistency", "template_value":
                       "content_map <-> SVG ids bidirectional (needs --map)",
                       "applied": {"note": "no --map provided"},
                       "match": False, "state": GATE_NOT_FOUND if map_path else GATE_SKIPPED})
    fails = [c for c in checks if c["match"] is False and c["state"] == GATE_ENFORCED]
    hard = [c for c in checks if c["state"] in (GATE_NOT_FOUND, GATE_UNREADABLE)]
    return {"svg": os.path.basename(svg_path),
            "map": os.path.basename(map_path) if map_path else None,
            "checks": checks,
            "fail_count": len(fails) + len(hard),
            "gate_notes": ["%s: %s" % (c["item"], c["state"]) for c in checks
                           if c["state"] != GATE_ENFORCED],
            "status": ("pass" if not fails and not hard else "fail")}


def diff(orig_path, edit_path):
    o, e = parse_svg(orig_path), parse_svg(edit_path)
    o_ids, e_ids = set(o["all_ids"]), set(e["all_ids"])
    removed = sorted(o_ids - e_ids)
    added = sorted(e_ids - o_ids)
    common = sorted(o_ids & e_ids)
    ot, et = o["root"], e["root"]

    def snapshot(root, eid):
        for el in root.iter():
            if el.get("id") == eid:
                return ET.tostring(el, encoding="unicode")
        return None
    records = []
    for eid in common:
        before, after = snapshot(ot, eid), snapshot(et, eid)
        changed = before != after
        records.append({"element_id": eid, "changed": changed,
                        "before": before if changed else None,
                        "after": after if changed else None})
    for eid in removed:
        records.append({"element_id": eid, "changed": True, "before":
                        snapshot(ot, eid), "after": None})
    for eid in added:
        records.append({"element_id": eid, "changed": True, "before": None,
                        "after": snapshot(et, eid)})
    changed_n = sum(1 for r in records if r["changed"])
    return {"original": os.path.basename(orig_path),
            "edited": os.path.basename(edit_path),
            "total_semantic_elements": len(records),
            "changed_count": changed_n,
            "unchanged_count": len(records) - changed_n,
            "edit_diff": records,
            "status": "ok" if records else "no_semantic_elements_found"}


def embed_result(report, result_path, key):
    """把报告整份写进 result.json[key]（增量写盘，保留其它键）。"""
    try:
        with open(result_path, "r", encoding="utf-8") as f:
            result = json.load(f)
    except Exception:
        result = {}
    if not isinstance(result, dict):
        result = {}
    result[key] = report
    if key == "svg_verify":
        result["machine_checks"] = report["checks"]
        if report["status"] == "fail":
            result["status"] = "partial"

    try:
        with open(result_path, "w", encoding="utf-8") as f:
            json.dump(result, f, ensure_ascii=False, indent=1)
        return True
    except Exception:
        return False


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("svg")
    ap.add_argument("--map", help="content_map.json（机检模式可选）")
    ap.add_argument("--diff", help="original.svg（启用编辑 diff 模式）")
    ap.add_argument("--out", default=None)
    ap.add_argument("--embed-result", help="把报告写进该 result.json（键 svg_verify/edit_diff）")
    args = ap.parse_args()
    out = args.out or ("edit_diff.json" if args.diff else "verify_report.json")
    if args.diff:
        report = diff(args.diff, args.svg)
        key = "edit_diff"
    else:
        report = verify(args.svg, args.map)
        key = "svg_verify"
    with open(out, "w", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=1)
    embedded = False
    if args.embed_result:
        if key == "svg_verify" and args.map and report.get("status") == "pass":
            with open(args.map, encoding="utf-8") as source_map:
                embed_result(json.load(source_map), args.embed_result, "content_map")
        embedded = embed_result(report, args.embed_result, key)
    print("REPORT OK:", out, "-> status =", report.get("status"),
          "fail_count =", report.get("fail_count", "-"),
          "changed =", report.get("changed_count", "-"),
          "embedded =", embedded)
    # FORMULA-83：退出码恒 0；状态从报告 JSON 冒泡进 result.json。
    return 0


if __name__ == "__main__":
    # FORMULA-83: exit code is always 0 — status comes from the report JSON.
    try:
        sys.exit(main())
    except SystemExit:
        sys.exit(0)
    except Exception as e:  # noqa: BLE001
        print("[svg_verify:error]", repr(e), file=sys.stderr)
        sys.exit(0)
