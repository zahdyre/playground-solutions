#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""svg_audit.py — SVG 图稿七项机检对账工具（纯标准库，退出码恒 0）。

用法:
  python3 svg_audit.py work/diagram.svg --canvas 210x280 \
      --zones question,methods,results,conclusion \
      [--baseline original.svg] [--font-floor 4.0,2.8,2.5] [--margin 6] \
      [--points points.json] --out svg_audit.json

七项检查，每项产出 {item, template_value, applied, match} 三元组 + gate 四态:
  enforced=已执行(跑出结论) / skipped_not_provided=未提供参数未执行 / 
  not_found=检查对象不存在 / unreadable=对象存在但不可解析。
"没跑" 一律登记为 skipped_not_provided，绝不等于通过。
检查项:
  parse      SVG 可解析（不可解析 → unreadable）
  canvas     画布 ≤ 要求尺寸（--canvas WxH，单位 mm；宽高逐项核对）
  font_floor 文字字号下限（三级: 标题/分区要点/标注，逐元素列违规）
  text_edit  文字全部为 <text>/<tspan>，无 <image>/<foreignObject> 栅格化
  layers     语义图层组 id 齐全（layer-frame/entities/labels 或 chart 组）
  panel_zones data-zone 四分区（Q/M/R/C）存在 + 每个面板要点落在对应分区
  overflow   文字右缘扫描: x+估算宽 ≤ 画布宽-边距
  edit_diff  编辑工单 source-preserving diff（--baseline；removed 必须为空）
summary.fail 照实记录；退出码恒 0——结论只写 JSON，不以退出码表达成败，
任何 match:false 由 SKILL 流程修图重跑或登记 exceptions，不中断交付。
"""
import argparse
import json
import re
import sys
import xml.etree.ElementTree as ET

NS = re.compile(r"\{[^}]+\}")
MM2PX = 3.7795275590551185   # px per mm at 96 dpi（CSS）
DEFAULT_FLOORS = "3.2,2.8,2.5"  # mm: 标题 / 分区要点 / 标注（下限 2.5mm≈7pt）


def strip_ns(tag):
    return NS.sub("", tag)


def norm(s):
    s = s.lower()
    s = re.sub(r"[\s\u3000]+", "", s)
    s = re.sub(r"[()（）\[\]【】{}<>«».,，。;；:：!！?？\"'‘’“”\-–—_/\\|*×xX~`@#$%^&+=·℃°μ‰]", "", s)
    return s


def parse_size_mm(v):
    """'180.00mm' | '680.31' | '12pt' | '18px' -> mm(float)；无法解析 None"""
    if v is None:
        return None
    m = re.match(r"([\d.]+)\s*(mm|pt|px)?", str(v).strip())
    if not m:
        return None
    n = float(m.group(1))
    unit = (m.group(2) or "px").lower()
    if unit == "mm":
        return n
    if unit == "pt":
        return n * 0.352778
    return n / MM2PX


def font_mm(el, parents):
    """沿祖先链找 font-size，返回 mm；未设置返回 None"""
    node = el
    while node is not None:
        for key in ("font-size",):
            v = node.attrib.get(key)
            if v is None:
                m = re.search(r"font-size\s*:\s*([^;]+)", node.attrib.get("style", ""))
                v = m.group(1).strip() if m else None
            if v is not None:
                return parse_size_mm(v)
        node = parents.get(node)
    return None


def text_width_est_mm(s, size_mm):
    w = 0.0
    for c in s:
        w += 1.0 if ord(c) > 0x2E80 else 0.55
    return w * size_mm


def load_svg(path):
    tree = ET.parse(path)
    return tree.getroot()


def build_parent_map(root):
    return {c: p for p in root.iter() for c in p}


def iter_all(root):
    for el in root.iter():
        yield strip_ns(el.tag), el


def metadata_ir(root):
    """从 SVG <metadata> 里取内嵌 IR JSON（解析失败返回 None）"""
    for tag, el in iter_all(root):
        if tag == "metadata":
            txt = (el.text or "").strip()
            if txt:
                try:
                    return json.loads(txt)
                except Exception:
                    return None
    return None


def ir_zone_points(ir):
    """IR phases -> {role: [point...]}"""
    out = {}
    if isinstance(ir, dict):
        for ph in ir.get("phases") or []:
            role = ph.get("role")
            pts = ph.get("points") or []
            if role and pts:
                out.setdefault(role, []).extend(pts)
    return out


def zone_texts(root, parents):
    """{data-zone: normalized concatenated text of that subtree}"""
    out = {}
    for tag, el in iter_all(root):
        dz = el.attrib.get("data-zone")
        if dz:
            txt = re.sub(r"\s+", "", "".join(el.itertext()))
            out[dz] = (out.get(dz, "") + txt)
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("svg")
    ap.add_argument("--canvas", default=None, help="画布上限 mm 如 210x280")
    ap.add_argument("--baseline", default=None, help="编辑前原 SVG（source-preserving diff）")
    ap.add_argument("--zones", default=None, help="逗号分隔 data-zone 分区名（graphical_abstract 用 question,methods,results,conclusion）")
    ap.add_argument("--points", default=None, help="{role:[要点...]} JSON；缺省时从 SVG metadata 内嵌 IR 提取")
    ap.add_argument("--font-floor", default=DEFAULT_FLOORS, help="标题/要点/标注三级字号下限 mm")
    ap.add_argument("--margin", type=float, default=6.0)
    ap.add_argument("--out", default="svg_audit.json")
    a = ap.parse_args()

    report = {"checks": {}, "summary": {"fail": 0, "gates": {}}}
    root = None
    try:
        root = load_svg(a.svg)
    except FileNotFoundError:
        report["checks"]["parse"] = {"item": "svg_parse", "template_value": "parseable XML",
                                     "applied": "file not found: %s" % a.svg, "match": False,
                                     "gate": "not_found"}
        report["summary"]["fail"] += 1
        report["summary"]["gates"]["parse"] = "not_found"
    except Exception as e:
        report["checks"]["parse"] = {"item": "svg_parse", "template_value": "parseable XML",
                                     "applied": str(e), "match": False, "gate": "unreadable"}
        report["summary"]["fail"] += 1
        report["summary"]["gates"]["parse"] = "unreadable"

    if root is not None:
        report["checks"]["parse"] = {"item": "svg_parse", "template_value": "parseable XML",
                                     "applied": "ok", "match": True, "gate": "enforced"}
        report["summary"]["gates"]["parse"] = "enforced"
        parents = build_parent_map(root)
        vb = root.attrib.get("viewBox", "")
        vbw = float(vb.split()[2]) / MM2PX if len(vb.split()) == 4 else None
        w_mm = parse_size_mm(root.attrib.get("width")) or vbw
        h_mm = parse_size_mm(root.attrib.get("height")) or (
            float(vb.split()[3]) / MM2PX if len(vb.split()) == 4 else None)

        # ---- 1. canvas（--canvas WxH mm 为上限，宽高逐项核对）
        if a.canvas:
            m = re.match(r"([\d.]+)[xX]([\d.]+)", a.canvas)
            req_w, req_h = (float(m.group(1)), float(m.group(2))) if m else (None, None)
            ok = (w_mm is not None and h_mm is not None
                  and w_mm <= req_w + 0.01 and h_mm <= req_h + 0.01)
            report["checks"]["canvas"] = {
                "item": "canvas_size", "template_value": a.canvas + "mm (upper limit)",
                "applied": "%.1fx%.1f mm" % (w_mm, h_mm) if w_mm is not None else "unreadable",
                "match": ok, "gate": "enforced"}
            if not ok:
                report["summary"]["fail"] += 1
            report["summary"]["gates"]["canvas"] = "enforced"
        else:
            report["checks"]["canvas"] = {"item": "canvas_size", "template_value": None,
                                          "applied": None, "match": None,
                                          "gate": "skipped_not_provided",
                                          "gate_note": "未提供 --canvas，下游不得宣称画布已核对"}
            report["summary"]["gates"]["canvas"] = "skipped_not_provided"

        # ---- 2. font_floor（三级：标题/分区要点/标注）
        floors = [float(x) for x in a.font_floor.split(",")]
        floor_min = min(floors)
        def tier_of(el):
            node = el
            while node is not None:
                pid = node.attrib.get("id", "")
                if node.attrib.get("data-zone"):
                    return 1
                if pid.startswith("layer-chart-"):
                    return 2
                if pid in ("layer-frame", "layer-title"):
                    return 0
                node = parents.get(node)
            return 2
        violations, total = [], 0
        for tag, el in iter_all(root):
            if tag not in ("text", "tspan"):
                continue
            txt = "".join(el.itertext()).strip()
            if not txt:
                continue
            total += 1
            size = font_mm(el, parents)
            tier = tier_of(el)
            if size is None:
                violations.append({"id": el.attrib.get("id", "?"), "text": txt[:30],
                                   "font_mm": None, "tier": tier, "floor": floors[tier]})
            elif size < floors[tier] - 0.001 or size < floor_min - 0.001:
                violations.append({"id": el.attrib.get("id", "?"), "text": txt[:30],
                                   "font_mm": round(size, 2), "tier": tier,
                                   "floor": max(floors[tier], floor_min)})
        ok = total > 0 and not violations
        report["checks"]["font_floor"] = {
            "item": "font_size_floor", "template_value": a.font_floor + " mm (title/points/labels)",
            "applied": {"text_nodes": total, "violations": violations},
            "match": ok, "gate": "enforced"}
        if not ok:
            report["summary"]["fail"] += 1
        report["summary"]["gates"]["font_floor"] = "enforced"

        # ---- 3. text_edit（无 <image>/<foreignObject>，文字全为 text/tspan）
        imgs = [el.attrib.get("id", "?") for t, el in iter_all(root)
                if t in ("image", "foreignObject")]
        texts = sum(1 for t, _ in iter_all(root) if t in ("text", "tspan"))
        ok = not imgs and texts > 0
        report["checks"]["text_edit"] = {
            "item": "text_editable_no_raster",
            "template_value": "no <image>/<foreignObject>, text nodes > 0",
            "applied": {"raster_tags": imgs, "text_nodes": texts},
            "match": ok, "gate": "enforced"}
        if not ok:
            report["summary"]["fail"] += 1
        report["summary"]["gates"]["text_edit"] = "enforced"

        # ---- 4. layers（语义图层组）
        ids = {el.attrib.get("id") for _, el in iter_all(root)}
        layer_ids = [i for i in ids if i and (i.startswith("layer-") or i.startswith("zone-"))]
        is_chart = any(i.startswith("layer-chart-") for i in layer_ids)
        req_layers = (["layer-chart-frame", "layer-chart-series"] if is_chart
                      else ["layer-frame", "layer-entities", "layer-labels"])
        missing = [x for x in req_layers if x not in ids]
        if not layer_ids:
            report["checks"]["layers"] = {"item": "semantic_layers", "template_value": req_layers,
                                          "applied": [], "match": False, "gate": "not_found"}
            report["summary"]["fail"] += 1
            report["summary"]["gates"]["layers"] = "not_found"
        else:
            report["checks"]["layers"] = {"item": "semantic_layers", "template_value": req_layers,
                                          "applied": sorted(layer_ids), "match": not missing,
                                          "missing": missing, "gate": "enforced"}
            if missing:
                report["summary"]["fail"] += 1
            report["summary"]["gates"]["layers"] = "enforced"

        # ---- 5. panel_zones（data-zone 四分区 + 面板要点落区机检）
        if a.zones:
            req_zones = [z.strip() for z in a.zones.split(",") if z.strip()]
            ztexts = zone_texts(root, parents)
            ir = metadata_ir(root)
            pts_by_role = ir_zone_points(ir) if ir else {}
            if a.points:
                try:
                    pj = json.load(open(a.points, encoding="utf-8"))
                    for k, v in pj.items():
                        pts_by_role.setdefault(k, []).extend(v)
                except Exception:
                    pass
            if not ztexts:
                report["checks"]["panel_zones"] = {
                    "item": "visual_flow_zones", "template_value": req_zones,
                    "applied": "no data-zone groups found", "match": False,
                    "gate": "not_found",
                    "gate_note": "SVG 无 data-zone 标注，分区落点无法机检"}
                report["summary"]["fail"] += 1
                report["summary"]["gates"]["panel_zones"] = "not_found"
            else:
                rows = []
                fail = 0
                for z in req_zones:
                    zc = ztexts.get(z, "")
                    pts = [p for p in pts_by_role.get(z, []) if p]
                    mism = [p for p in pts if norm(p) and norm(p) not in norm(zc)]
                    if not zc:
                        fail += 1
                    fail += len(mism)
                    rows.append({"zone": z, "group_present": bool(zc),
                                 "points_total": len(pts), "points_in_zone": len(pts) - len(mism),
                                 "point_mismatches": mism})
                report["checks"]["panel_zones"] = {
                    "item": "visual_flow_zones", "template_value": req_zones,
                    "applied": rows, "match": fail == 0, "gate": "enforced",
                    "gate_note": "每个面板要点必须落在 data-zone 对应分区内（SVG metadata IR 或 --points 提供要点）"}
                report["summary"]["fail"] += fail
                report["summary"]["gates"]["panel_zones"] = "enforced"
        else:
            report["checks"]["panel_zones"] = {
                "item": "visual_flow_zones", "template_value": None, "applied": None,
                "match": None, "gate": "skipped_not_provided",
                "gate_note": "未提供 --zones（非 Q/M/R/C 面板图），下游不得宣称分区落点已核对"}
            report["summary"]["gates"]["panel_zones"] = "skipped_not_provided"

        # ---- 6. overflow（文字右缘扫描；text-anchor=middle/end 按锚点折算）
        suspects = []
        for tag, el in iter_all(root):
            if tag not in ("text", "tspan"):
                continue
            txt = "".join(el.itertext()).strip()
            if not txt or el.attrib.get("x") is None:
                continue
            try:
                x_px = float(el.attrib.get("x"))
            except ValueError:
                continue
            size = font_mm(el, parents) or 3.0
            est_w = text_width_est_mm(txt, size)
            anchor = el.attrib.get("text-anchor", "start")
            left_mm = x_px / MM2PX
            if anchor == "middle":
                left_mm -= est_w / 2.0
            elif anchor == "end":
                left_mm -= est_w
            if w_mm and left_mm + est_w > w_mm - a.margin:
                suspects.append({"id": el.attrib.get("id", "?"),
                                 "left_mm": round(left_mm, 1),
                                 "est_right_mm": round(left_mm + est_w, 1),
                                 "limit_mm": round(w_mm - a.margin, 1), "text": txt[:30]})
        ok = not suspects
        report["checks"]["overflow"] = {
            "item": "text_overflow_scan",
            "template_value": "est_right <= canvas_w - margin",
            "applied": {"suspects": suspects, "margin_mm": a.margin},
            "match": ok, "gate": "enforced"}
        if not ok:
            report["summary"]["fail"] += 1
        report["summary"]["gates"]["overflow"] = "enforced"

        # ---- 7. edit_diff（source-preserving；--baseline 才执行）
        if a.baseline:
            try:
                base = load_svg(a.baseline)

                def snapshot(r):
                    snap = {}
                    for t, el in iter_all(r):
                        eid = el.attrib.get("id")
                        if not eid:
                            continue
                        snap[eid] = {"tag": t, "text": "".join(el.itertext()).strip(),
                                     "fill": el.attrib.get("fill", ""),
                                     "font_size": el.attrib.get("font-size", "")}
                    return snap

                s_old, s_new = snapshot(base), snapshot(root)
                preserved, modified, removed = [], [], []
                for eid, old in s_old.items():
                    if eid not in s_new:
                        removed.append(eid)
                    else:
                        new = s_new[eid]
                        if old == new:
                            preserved.append(eid)
                        else:
                            diff = {k: [old[k], new[k]] for k in old if old[k] != new[k]}
                            modified.append({"id": eid, "diff": diff})
                added = [eid for eid in s_new if eid not in s_old]
                ok = len(removed) == 0
                report["checks"]["edit_diff"] = {
                    "item": "source_preserving_diff", "template_value": "removed == 0 (保留其余全部元素)",
                    "applied": {"preserved": len(preserved), "modified": modified,
                                "removed": removed, "added": added},
                    "match": ok, "gate": "enforced"}
                if not ok:
                    report["summary"]["fail"] += 1
                report["summary"]["gates"]["edit_diff"] = "enforced"
            except Exception as e:
                report["checks"]["edit_diff"] = {"item": "source_preserving_diff",
                                                 "template_value": "diff",
                                                 "applied": str(e), "match": False,
                                                 "gate": "unreadable"}
                report["summary"]["fail"] += 1
                report["summary"]["gates"]["edit_diff"] = "unreadable"
        else:
            report["checks"]["edit_diff"] = {
                "item": "source_preserving_diff", "template_value": None, "applied": None,
                "match": None, "gate": "skipped_not_provided",
                "gate_note": "非编辑工单（未提供 --baseline）"}
            report["summary"]["gates"]["edit_diff"] = "skipped_not_provided"

    with open(a.out, "w", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=1)
    print("AUDIT fail=%d gates=%s -> %s" % (report["summary"]["fail"],
                                            json.dumps(report["summary"]["gates"],
                                                       ensure_ascii=False), a.out))
    # FORMULA-83: fail 照实写进 JSON；退出码恒 0，不得以非零码中断平台会话。
    return 0


if __name__ == "__main__":
    sys.exit(main())
