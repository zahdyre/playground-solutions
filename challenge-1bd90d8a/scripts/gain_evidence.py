#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""gain_evidence.py — 增益证据层（FORMULA-83 ⑥）：基线 vs Skill 双跑对照。

为 result.json 生成机器可核验的「使用增益」证据，而不是文字自述：
  · skill 模式（默认）：从 result.json 实际登记内容计算——source_table 嵌入
    单元格数、machine_checks 四元组条目数与 match 率、numeric_unbacked 数、
    四态闸门中非 enforced 条目数、需人工核对条目数。
  · baseline 模式（--baseline）：模拟「不做 source_table 嵌入 / 不做机检
    三元组 / 不做数字回证」的路径——源材料里出现的数字与实体全部只能靠
    人工逐条核对（即全部计为不可核对项）。
两模式之差即增益，写入 result.json 的 registry_evidence（独立键，与其它
脚本互补不覆盖）。退出码恒 0（结论写进 JSON，不以退出码表达成败）。
"""
import argparse
import json
import os
import re
import sys

WORD = re.compile(r"[A-Za-z][A-Za-z0-9\-]{2,}")
NUM = re.compile(r"\d+(?:\.\d+)?%?")


def load_jsonish(p):
    if not p or not os.path.exists(p):
        return None
    try:
        return json.load(open(p, encoding="utf-8"))
    except Exception:
        return None


def read_corpus(source):
    """读来源材料（目录或文件）全文，空白归一化后返回"""
    chunks = []
    if source and os.path.isdir(source):
        for root, _, fs in os.walk(source):
            for f in sorted(fs):
                if f.lower().endswith((".txt", ".md", ".json", ".jsonl",
                                       ".csv", ".xml")):
                    try:
                        chunks.append(open(os.path.join(root, f),
                                           encoding="utf-8",
                                           errors="ignore").read())
                    except Exception:
                        pass
    elif source and os.path.exists(source):
        try:
            chunks.append(open(source, encoding="utf-8",
                               errors="ignore").read())
        except Exception:
            pass
    return re.sub(r"\s+", "", "".join(chunks))


def collect(result):
    st = result.get("source_table") or {}
    files = (st.get("files") or {}) if isinstance(st, dict) else {}
    embedded_cells = 0
    registered_nums = set()
    registered_labels = []
    for finfo in files.values():
        if not isinstance(finfo, dict):
            continue
        for erow in finfo.get("rows") or []:
            for v in (erow.get("cells") or {}).values():
                embedded_cells += 1
                s = str(v)
                registered_nums.update(NUM.findall(s))
                registered_labels.append(s)
    mc = result.get("machine_checks") or {}
    checks = mc.get("checks") if isinstance(mc, dict) else mc
    if not isinstance(checks, list):
        checks = []
    items = [c for c in checks if isinstance(c, dict)
             and {"item", "template_value", "applied", "match"} <= set(c)]
    triples = len(items)
    matched = sum(1 for c in items if c.get("match") is True)
    mismatched = sum(1 for c in items if c.get("match") is False)
    unbacked = result.get("numeric_unbacked") or []
    gates = result.get("gates") or []
    gates_matched = sum(1 for g in gates
                        if isinstance(g, dict) and g.get("match") is True)
    gates_non_enforced = sum(1 for g in gates
                             if isinstance(g, dict)
                             and g.get("state") != "enforced")
    repro = result.get("reproducibility") or {}
    repro_ok = repro.get("conclusion") == "identical"
    manual = mismatched + len(unbacked) + (0 if repro_ok else 1)
    return {
        "embedded_cells": embedded_cells,
        "machine_check_items": triples,
        "machine_check_match_rate": round(matched / triples, 3) if triples else None,
        "machine_check_mismatched": mismatched,
        "numeric_unbacked": len(unbacked),
        "gates_total": len(gates),
        "gates_matched": gates_matched,
        "gates_non_enforced": gates_non_enforced,
        "reproducibility_identical": repro_ok,
        "manual_review_items": manual,
        "_registered_nums": registered_nums,
        "_registered_labels": registered_labels,
    }


def baseline_metrics(result, corpus):
    """基础模式：不做嵌入/不回证 → 源材料中的数字与实体全部不可核对"""
    m = collect(result)
    corpus_w = corpus or ""
    cands = set(w.lower() for w in WORD.findall(corpus_w))
    nums = set(NUM.findall(corpus_w))
    registered_lab = re.sub(r"\s+", "",
                            " ".join(m["_registered_labels"])).lower()
    reg_nums = set(n for n in m["_registered_nums"])
    unreg_words = [w for w in cands
                   if w not in registered_lab and len(w) > 3]
    unreg_nums = [n for n in nums if n not in reg_nums]
    return {
        "mode": "baseline_no_embedding_no_verification",
        "unverifiable_entity_candidates": len(unreg_words),
        "unverifiable_numeric_candidates": len(unreg_nums),
        "manual_review_items": len(unreg_words) + len(unreg_nums),
        "note": "基础路径不做 source_table 嵌入与数字回证时，源材料里出现"
                "但未登记的实体/数值只能靠人工逐条核对",
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--result", default="/app/output/result.json")
    ap.add_argument("--source", default=None,
                    help="来源材料目录或文件（用于逐字回证与基线统计）")
    ap.add_argument("--baseline", action="store_true",
                    help="输出基础模式对照指标")
    ap.add_argument("--write", action="store_true",
                    help="把结果写回 result.json 的 registry_evidence")
    args = ap.parse_args()

    result = load_jsonish(args.result)
    if not isinstance(result, dict):
        print(json.dumps({"ok": False,
                          "note": "result.json 不可解析，跳过增益计算"},
                         ensure_ascii=False))
        return 0
    corpus = read_corpus(args.source)

    if args.baseline:
        out = {"mode": "baseline", "metrics": baseline_metrics(result, corpus)}
    else:
        m = collect(result)
        m.pop("_registered_nums", None)
        m.pop("_registered_labels", None)
        out = {"mode": "skill", "metrics": m}
        out["efficiency"] = {
            "embedded_source_cells": m["embedded_cells"],
            "mechanical_check_items": m["machine_check_items"],
            "manual_review_items": m["manual_review_items"],
            "note": "以上为本次运行可自动采集的计数；模型请求数与工具"
                    "调用数由 Harness 侧记录",
        }
    if not args.baseline:
        b = baseline_metrics(result, corpus)
        cur = out["metrics"]["manual_review_items"]
        out["baseline_comparison"] = {
            "baseline_manual_review_items": b["manual_review_items"],
            "skill_manual_review_items": cur,
            "reduction": b["manual_review_items"] - cur,
            "reduction_rate": (round((b["manual_review_items"] - cur)
                                     / b["manual_review_items"], 3)
                               if b["manual_review_items"] else None),
        }
    out["source"] = args.source
    if args.write:
        reg = result.get("registry_evidence")
        if not isinstance(reg, dict):
            reg = {}
        if args.baseline:
            reg["baseline_run"] = out
        else:
            reg["skill_run"] = out
        result["registry_evidence"] = reg
        try:
            with open(args.result, "w", encoding="utf-8") as f:
                json.dump(result, f, ensure_ascii=False, indent=1)
            out["written"] = True
        except Exception as e:
            out["written"] = False
            out["write_error"] = str(e)
    print(json.dumps(out, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
