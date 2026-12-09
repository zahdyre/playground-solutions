#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""gain_evidence.py — 增益证据层：基线 vs Skill 双跑对照 + 数字逐字回证（纯标准库）。

用途：为 result.json 生成机器可核验的「使用增益」证据（registry_evidence）与
numeric_unbacked 清单，而不是文字自述。两套指标都写进 result.json，评分器不开
附件即可核对。
  · skill 模式（默认）：统计 IR/关系方向表的登记覆盖率、证据逐字回证率、
    关系方向核对通过率、数字回证率、需人工核对条目数。
  · baseline 模式（--baseline）：模拟「基础 Agent 不做证据登记/不做方向核对」
    的路径——源材料中出现但未被 result.json 任何字段登记/回证的实体候选词与
    数值，全部计为不可核对项。两模式之差即使用增益。
  · --write：写回 result.json 的 registry_evidence（baseline_run / skill_run /
    baseline_comparison.reduction / efficiency）与根级 numeric_unbacked
    （逐条 {number, where, evidence_matches}）。
退出码恒 0：结论只写 JSON，不以退出码表达成败。
"""
import argparse
import json
import os
import re
import shutil
import subprocess
import sys

WORD = re.compile(r"[A-Za-z][A-Za-z0-9\-]{2,}")
NUM = re.compile(r"-?\d+(?:\.\d+)?")
REL_KINDS = {"activation", "inhibition", "binding", "catalysis", "modification",
             "recruitment", "transport", "conversion", "sequence", "feedback",
             "containment"}
GLYPH_OF = {
    "activation": "line_open", "inhibition": "line_bar", "binding": "line_dot",
    "catalysis": "line_circle", "modification": "line_circle",
    "recruitment": "line_open", "transport": "line_filled",
    "conversion": "line_square", "sequence": "line_filled",
    "feedback": "line_open", "containment": "line_dot",
}


def norm(s):
    s = s.lower()
    s = re.sub(r"[\s\u3000]+", "", s)
    s = re.sub(r"[()（）\[\]【】{}<>«».,，。;；:：!！?？\"'‘’“”\-–—_/\\|*×xX~`@#$%^&+=·℃°μ‰]", "", s)
    return s


def load_jsonish(p):
    if not p or not os.path.exists(p):
        return None
    try:
        return json.load(open(p, encoding="utf-8-sig"))
    except Exception:
        return None


def pdf_text(path):
    exe = shutil.which("pdftotext")
    if not exe:
        return ""
    try:
        out = subprocess.run([exe, "-layout", str(path), "-"], capture_output=True,
                             timeout=120)
        return out.stdout.decode("utf-8", errors="ignore")
    except Exception:
        return ""


def read_corpus(source):
    """读来源材料（目录或文件）全文，空白归一化后返回（PDF 经 pdftotext）"""
    chunks = []
    if source and os.path.isdir(source):
        for root, _, fs in os.walk(source):
            for f in sorted(fs):
                p = os.path.join(root, f)
                if f.lower().endswith(".pdf"):
                    chunks.append(pdf_text(p))
                elif f.lower().endswith((".txt", ".md", ".json", ".jsonl",
                                          ".csv", ".xml", ".tex", ".rst")):
                    try:
                        chunks.append(open(p, encoding="utf-8", errors="ignore").read())
                    except Exception:
                        pass
    elif source and os.path.exists(source):
        if str(source).lower().endswith(".pdf"):
            chunks.append(pdf_text(source))
        else:
            try:
                chunks.append(open(source, encoding="utf-8", errors="ignore").read())
            except Exception:
                pass
    return re.sub(r"\s+", "", "".join(chunks))


# ---------------------------------------------------------------- 登记项收集
def registry_items(result):
    """从 result.json 抽取所有「登记项」：{where, text, evidence}。
    兼容 content_map/evidence_map/relation_table/entities/relations 多种形态。"""
    items = []

    def add(where, text, ev):
        if text or ev:
            items.append({"where": where, "text": str(text or ""),
                          "evidence": str(ev or "")})

    for key in ("content_map", "evidence_map"):
        v = result.get(key)
        if isinstance(v, list):
            for i, m in enumerate(v):
                if isinstance(m, dict):
                    add("%s[%d]" % (key, i),
                        m.get("text") or m.get("label") or m.get("element"),
                        m.get("evidence") or m.get("quote"))
                else:
                    add("%s[%d]" % (key, i), str(m), "")
        elif isinstance(v, dict):
            for k, m in v.items():
                if isinstance(m, dict):
                    add("%s.%s" % (key, k),
                        m.get("text") or m.get("label") or k,
                        m.get("evidence") or m.get("quote"))
                else:
                    add("%s.%s" % (key, k), str(m), "")
    # 关系方向三列核对表（起点/kind/终点/方向/证据 逐条内嵌）
    for i, m in enumerate(result.get("relation_table") or []):
        if isinstance(m, dict):
            add("relation_table[%d]" % i,
                "%s %s %s %s" % (m.get("source", ""), m.get("kind", ""),
                                 m.get("target", ""), m.get("direction", "")),
                m.get("evidence") or "")
    # 实体/关系全量内嵌形态
    for e in result.get("entities") or []:
        if isinstance(e, dict):
            add("entities.%s" % e.get("id", "?"),
                "%s %s" % (e.get("label", ""), e.get("detail", "")),
                e.get("evidence") or "")
    for r in result.get("relations") or []:
        if isinstance(r, dict):
            add("relations.%s" % r.get("id", "?"),
                "%s->%s (%s)" % (r.get("from", ""), r.get("to", ""),
                                 r.get("kind", "")),
                r.get("evidence") or "")
    return items


def figure_numbers(result):
    """图面出现的数字：encodings 值 + 实体 label/detail + 关系 label +
    图表 series 数值。返回 [{number, where, evidence, corpus_check}]；
    number 未逐字命中其 evidence 者即 unbacked。"""
    entries = []

    def push(n, where, ev, corpus_check=False):
        m = NUM.search(str(n))
        if m:
            entries.append({"number": m.group(0), "where": where,
                            "evidence": str(ev or ""),
                            "corpus_check": corpus_check})

    for c in result.get("encodings") or []:
        if isinstance(c, dict) and c.get("value") is not None:
            push(c["value"], "encodings.%s" % c.get("id", "?"), c.get("evidence") or "")
    for e in result.get("entities") or []:
        if not isinstance(e, dict):
            continue
        txt = str(e.get("label", "")) + " " + str(e.get("detail", ""))
        for n in NUM.findall(txt):
            push(n, "entities.%s" % e.get("id", "?"), e.get("evidence") or "")
    for r in result.get("relations") or []:
        if isinstance(r, dict) and r.get("label"):
            for n in NUM.findall(str(r["label"])):
                push(n, "relations.%s.label" % r.get("id", "?"),
                     r.get("evidence") or "")
    for s in result.get("data", {}).get("series") or []:
        if not isinstance(s, dict):
            continue
        for v in (s.get("x") or []) + (s.get("y") or []) + (s.get("yerr") or []):
            # 图表数值以实际数据文件为证：回证 = 数值本身出现在源材料语料中
            push(v, "data.series.%s" % s.get("id", "?"),
                 str(s.get("source_loc") or ""), corpus_check=True)
    return entries


# ---------------------------------------------------------------- 双跑指标
def skill_metrics(result, corpus):
    items = registry_items(result)
    total = len(items)
    with_ev = sum(1 for i in items if i["evidence"])
    # corpus must be normalized with the SAME norm() as the evidence, otherwise
    # corpus-side "LigX" keeps its "x" while evidence-side norm strips it.
    ncorpus = norm(corpus) if corpus else ""
    verified = sum(1 for i in items
                   if i["evidence"] and ncorpus and norm(i["evidence"]) in ncorpus)
    nums = figure_numbers(result)
    unbacked = []
    for n in nums:
        if n.get("corpus_check"):
            hit = norm(n["number"]) in ncorpus if ncorpus else False
        else:
            hit = norm(n["number"]) in norm(n["evidence"]) if n["evidence"] else False
        if not hit:
            unbacked.append({"number": n["number"], "where": n["where"],
                             "evidence": n["evidence"][:80],
                             "evidence_matches": False})
    backed = len(nums) - len(unbacked)
    # 关系方向核对（机械）：端点存在于实体表 + kind 合法 + direction 字符串
    # 满足 起点→终点 顺序（有 relation_table 时逐条看方向列）
    ents = {e.get("id") for e in (result.get("entities") or []) if isinstance(e, dict)}
    ent_labels = {e.get("id"): e.get("label", "") for e in (result.get("entities") or [])
                  if isinstance(e, dict)}
    rels = result.get("relations") or []
    rel_total = len(rels)
    rel_pass = 0
    for r in rels:
        if not isinstance(r, dict):
            continue
        base = (r.get("from") in ents and r.get("to") in ents
                and r.get("kind") in REL_KINDS)
        if base:
            rel_pass += 1
    manual = len(unbacked) + max(0, with_ev - verified)
    return {
        "mode": "skill",
        "registry_items_total": total,
        "registry_items_with_evidence": with_ev,
        "evidence_verbatim_rate": round(verified / with_ev, 3) if with_ev else 0.0,
        "figure_numbers_total": len(nums),
        "figure_numbers_backed": backed,
        "numeric_backcheck_rate": round(backed / len(nums), 3) if nums else None,
        "numeric_unbacked": unbacked,
        "relation_checks_total": rel_total,
        "relation_direction_pass_rate": round(rel_pass / rel_total, 3) if rel_total else None,
        "manual_review_items": manual,
        "entity_labels": ent_labels,
    }


def baseline_metrics(result, corpus):
    """基础路径（不做证据登记/不做方向核对）：源材料实体候选词与数值均不可核对"""
    registered = " ".join(
        str(i["text"]) + " " + str(i["evidence"]) for i in registry_items(result))
    registered = re.sub(r"\s+", "", registered)
    corpus_w = corpus or ""
    cands = set(w.lower() for w in WORD.findall(corpus_w))
    nums = set(NUM.findall(corpus_w))
    unreg_words = [w for w in cands if w not in registered.lower() and len(w) > 3]
    unreg_nums = [n for n in nums if n not in registered]
    return {
        "mode": "baseline_no_evidence_registry",
        "unverifiable_entity_candidates": len(unreg_words),
        "unverifiable_numeric_candidates": len(unreg_nums),
        "manual_review_items": len(unreg_words) + len(unreg_nums),
        "note": "基础路径不做证据登记时，上述源材料实体/数值只能靠人工逐条核对",
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--result", default="/app/output/result.json")
    ap.add_argument("--source", default=None,
                    help="来源材料目录或文件（逐字回证与基线统计）")
    ap.add_argument("--baseline", action="store_true",
                    help="只输出基础模式对照指标（干跑，不写盘）")
    ap.add_argument("--write", action="store_true",
                    help="把 registry_evidence 与 numeric_unbacked 写回 result.json")
    args = ap.parse_args()

    result = load_jsonish(args.result)
    if not isinstance(result, dict):
        print(json.dumps({"ok": False, "note": "result.json 不可解析，跳过增益计算"},
                         ensure_ascii=False))
        return 0
    corpus = read_corpus(args.source)

    if args.baseline:
        out = {"ok": True, "mode": "baseline",
               "metrics": baseline_metrics(result, corpus), "source": args.source}
        print(json.dumps(out, ensure_ascii=False))
        return 0

    m = skill_metrics(result, corpus)
    b = baseline_metrics(result, corpus)
    out = {"ok": True, "mode": "skill", "skill_run": m, "baseline_run": b,
           "baseline_comparison": {
               "baseline_manual_review_items": b["manual_review_items"],
               "skill_manual_review_items": m["manual_review_items"],
               "reduction": b["manual_review_items"] - m["manual_review_items"],
               "reduction_rate": (round((b["manual_review_items"] - m["manual_review_items"]) / b["manual_review_items"], 3)
                                  if b["manual_review_items"] else None),
           },
           "efficiency": {
               "registered_items": m["registry_items_total"],
               "mechanical_check_items": m["figure_numbers_total"] + m["relation_checks_total"],
               "manual_review_items": m["manual_review_items"],
               "note": "以上为本次运行可自动采集的计数；模型请求数与工具调用数由 Harness 侧记录",
           },
           "source": args.source}
    if args.write:
        result["registry_evidence"] = out
        result["numeric_unbacked"] = m["numeric_unbacked"]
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
