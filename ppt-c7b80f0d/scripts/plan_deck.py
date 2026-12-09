#!/usr/bin/env python3
"""Deterministic deck planner: content IR + audience/time config -> page plan.

Usage:
  python3 plan_deck.py --ir <content_ir.json> --config <config.json> \
      --out <plan.json> [--md <plan.md>]

Rules (all deterministic, no randomness, auditable tradeoffs):
  * one claim per slide; every bullet comes from an IR item that carries
    evidence {quote, source_loc};
  * section weights depend on audience type; max_slides is a HARD cap on the
    total deck (title + content + QA); anything cut goes to tradeoffs or
    backup slides;
  * every slide gets speaker notes that do NOT repeat the slide text: takeaway,
    evidence strength, how to tell it, what to point at, the transition from
    the previous slide, the expected question and backup evidence;
  * figure references keep the paper's figure id + caption + source loc so the
    builder can bind real images and the verifier can check 张冠李戴.
"""
import argparse
import json
import math
import sys
from collections import OrderedDict

STRENGTHS = ("direct", "indirect", "inferred", "unreported")
STRENGTH_LABEL = {
    "direct": "直接证据", "indirect": "间接证据",
    "inferred": "推断", "unreported": "未报告",
}

SECTION_WEIGHTS = {
    "group_meeting": OrderedDict([("intro", 0.15), ("method", 0.30), ("results", 0.35),
                                  ("conclusion", 0.10), ("qa", 0.10)]),
    "defense": OrderedDict([("intro", 0.10), ("method", 0.20), ("results", 0.30),
                            ("conclusion", 0.25), ("qa", 0.15)]),
    "review": OrderedDict([("intro", 0.10), ("method", 0.15), ("results", 0.35),
                           ("conclusion", 0.25), ("qa", 0.15)]),
}

SECTION_TITLE = {
    "intro": "研究问题与目标", "method": "方法与设计", "results": "主要结果",
    "conclusion": "结论与意义", "qa": "预期问答", "backup": "备用页",
}


def load(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def short(s, n):
    s = (s or "").replace("\n", " ").strip()
    return s if len(s) <= n else s[:n - 1] + "…"


def ev_of(rec):
    e = rec.get("evidence")
    if isinstance(e, dict):
        return e.get("quote", ""), e.get("source_loc", "")
    return "", ""


def strength_of(rec):
    s = str(rec.get("strength", "")).lower()
    if s in STRENGTHS:
        return s
    q, _ = ev_of(rec)
    return "direct" if q else "unreported"


def best_first(items, key):
    order = {"direct": 0, "indirect": 1, "inferred": 2, "unreported": 3}
    return sorted(items, key=lambda r: (order.get(strength_of(r), 4), key(r)))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--ir", required=True)
    ap.add_argument("--config", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--md")
    a = ap.parse_args()
    ir = load(a.ir)
    cfg = load(a.config)

    audience_type = cfg.get("audience_type", "group_meeting")
    prior = cfg.get("audience_prior", "medium")
    concerns = cfg.get("audience_concerns") or []
    goal = cfg.get("goal", "")
    time_min = float(cfg.get("time_minutes", 15))
    max_slides = int(cfg.get("max_slides", 12))
    pace = float(cfg.get("pace_min_per_slide", 1.4))

    weights = SECTION_WEIGHTS.get(audience_type, SECTION_WEIGHTS["group_meeting"])
    content_budget = max(1, int(math.floor((time_min - 1.0) / pace)))
    content_budget = min(content_budget, max(1, max_slides - 1))  # hard cap

    figures = {f.get("id"): f for f in (ir.get("figures") or [])}
    tables = {t.get("id"): t for t in (ir.get("tables") or [])}

    plan = {
        "schema": "paper2slides_plan/1.0",
        "source_id": ir.get("source_id", ""),
        "title": ir.get("title", ""),
        "goal": goal or (ir.get("objective") or {}).get("text", ""),
        "audience_type": audience_type,
        "audience_prior": prior,
        "audience_concerns": concerns,
        "time_minutes": time_min,
        "max_slides": max_slides,
        "pace_min_per_slide": pace,
        "content_budget": content_budget,
        "narrative": ["title"] + [s for s in weights if weights[s] > 0] + ["backup"],
        "slides": [],
        "backup_slides": [],
        "tradeoffs": [],
        "qa": [],
        "timing": {},
    }
    # limitation is part of the narrative thread: insert after results
    if "limitation" not in plan["narrative"]:
        plan["narrative"].insert(plan["narrative"].index("results") + 1
                                 if "results" in plan["narrative"] else len(plan["narrative"]) - 1,
                                 "limitation")

    def new_slide(section, title, claim, strength="direct", bullets=None, notes=None,
                  figure_refs=None, evidence_refs=None, result_ids=None):
        return OrderedDict([
            ("section", section), ("title", title), ("claim", claim),
            ("claim_strength", strength),
            ("claim_strength_label", STRENGTH_LABEL.get(strength, strength)),
            ("bullets", bullets or []),
            ("figure_refs", figure_refs or []),
            ("figure_notes", []),  # caption + source loc per referenced figure
            ("evidence_refs", evidence_refs or []),
            ("result_ids", result_ids or []),
            ("speaker_notes", notes or {"takeaway": claim, "strength": strength,
                                        "tell": "", "emphasis": "", "transition": "",
                                        "expect_question": "", "backup": ""}),
        ])

    def attach_figures(s):
        for fid in (s.get("figure_refs") or []):
            f = figures.get(fid) or tables.get(fid)
            if f:
                s["figure_notes"].append(OrderedDict([
                    ("id", fid),
                    ("caption", f.get("caption", "")),
                    ("source_loc", f.get("source_loc", "")),
                    ("kind", f.get("kind", "unknown")),
                ]))

    # ---- title slide
    plan["slides"].append(new_slide(
        "title", ir.get("title", "未命名汇报"),
        goal or "本次汇报的目标（来自案例约束）",
        "direct", [],
        {"takeaway": goal or ir.get("title", ""), "strength": "direct",
         "tell": "开场 30 秒：一句话目标 + 对在场听众的相关性",
         "emphasis": "标题页不用读，直接讲目标", "transition": "",
         "expect_question": "", "backup": ""}))

    objective = ir.get("objective") or {}
    methods = ir.get("methods") or []
    results = ir.get("results") or []
    limits = ir.get("limits") or []
    conclusions = ir.get("conclusions") or []
    terms = ir.get("terms") or []

    # ---- intro
    n_intro = max(1, int(round(content_budget * weights.get("intro", 0.15))))
    obj_text = objective.get("text", "")
    plan["slides"].append(new_slide(
        "intro", "研究问题", obj_text,
        strength_of(objective),
        [short(obj_text, 80)] if obj_text else [],
        {"takeaway": obj_text, "strength": strength_of(objective),
         "tell": "为什么这个问题值得在场听众关心；与既有工作的差别只讲一句",
         "emphasis": "把问题与听众关切（%s）挂钩" % "、".join(concerns[:2]) if concerns else "把问题与汇报目标挂钩",
         "transition": "标题页 → 用问题切入，而不是介绍背景",
         "expect_question": "为什么重要 / 与既有工作的差别", "backup": ""},
        evidence_refs=[objective] if objective.get("evidence") else []))
    if prior == "low" and terms and n_intro > 1:
        s = new_slide(
            "intro", "背景与术语", "用听众可理解的语言界定关键概念",
            "direct",
            ["%s：%s" % (t.get("term", ""), t.get("explain", "")) for t in terms[:6]],
            {"takeaway": "只解释理解后续页面必需的概念", "strength": "direct",
             "tell": "每个术语一句话，不展开", "emphasis": "术语解释与后文用词保持一致",
             "transition": "研究问题 → 先对齐术语，避免后文歧义",
             "expect_question": "某术语的精确定义", "backup": ""},
            evidence_refs=terms[:6])
        plan["slides"].append(s)

    # ---- method
    n_method = max(1, int(round(content_budget * weights.get("method", 0.30))))
    per_chunk = max(1, int(math.ceil(len(methods) / max(1, n_method))))
    method_chunks = [methods[i:i + per_chunk] for i in range(0, len(methods), per_chunk)] or [[]]
    prev_title = "研究问题"
    for ci, chunk in enumerate(method_chunks[:n_method]):
        first = chunk[0] if chunk else {}
        plan["slides"].append(new_slide(
            "method", "方法 %d：%s" % (ci + 1, first.get("label", "设计与流程")),
            first.get("claim") or first.get("detail", ""),
            strength_of(first),
            [m.get("label", "") + ("：" + m.get("detail", "") if m.get("detail") else "")
             for m in chunk[:4]],
            {"takeaway": first.get("claim") or first.get("detail", ""),
             "strength": strength_of(first),
             "tell": "讲清'怎么做的'和'为什么这么做'；技术细节留给备用页",
             "emphasis": "指到关键步骤/参数，数字照着材料念",
             "transition": "%s → 用方法说明结论是怎么得到的" % prev_title,
             "expect_question": "方法选择的依据", "backup": ""},
            evidence_refs=chunk))
        prev_title = "方法 %d" % (ci + 1)
    for chunk in method_chunks[n_method:]:
        plan["tradeoffs"].append(OrderedDict(
            [("item", "method 细节 %d-%d" % (n_method + 1, len(method_chunks))),
             ("reason", "time"), ("moved_to", "backup")]))
        plan["backup_slides"].append(new_slide(
            "backup", "方法细节（备用）",
            "; ".join(m.get("label", "") for m in chunk),
            "direct", [m.get("detail", "") for m in chunk[:4]],
            {"takeaway": "备用页：被追问方法细节时打开", "strength": "direct", "tell": "",
             "emphasis": "", "transition": "", "expect_question": "", "backup": ""},
            evidence_refs=chunk))

    # ---- results
    n_results = max(1, int(round(content_budget * weights.get("results", 0.35))))
    ranked = best_first(results, key=lambda r: (-(1 if r.get("value") or r.get("claim") else 0),
                                                -len(r.get("figures") or [])))
    chosen = ranked[:min(len(ranked), n_results * 2)]
    cut = ranked[len(chosen):]
    chunks = [chosen[i::n_results] for i in range(n_results)] if chosen else [[]]
    for ci, chunk in enumerate(chunks):
        if not chunk:
            continue
        top = chunk[0]
        figs = (top.get("figures") or []) + (top.get("tables") or [])
        s = new_slide(
            "results", "结果 %d：%s" % (ci + 1, short(top.get("claim", ""), 26)),
            top.get("claim", ""),
            strength_of(top),
            [short(r.get("claim", ""), 60) + (("（%s）" % r.get("value")) if r.get("value") else "")
             for r in chunk[:4]],
            {"takeaway": top.get("claim", ""), "strength": strength_of(top),
             "tell": "先说结论，再指图表证据；数字必须来自材料原文",
             "emphasis": "指图 %s 的关键数据点，不要念图注" % "、".join(figs) if figs else "指到关键数字",
             "transition": "%s → 用数据回答研究问题" % prev_title,
             "expect_question": "证据强度 / 对照组 / 统计口径", "backup": ""},
            figure_refs=figs, evidence_refs=chunk,
            result_ids=[r.get("id") for r in chunk if r.get("id")])
        attach_figures(s)
        plan["slides"].append(s)
        prev_title = "结果 %d" % (ci + 1)
    for r in cut:
        plan["tradeoffs"].append(OrderedDict([
            ("item", "结果: %s" % short(r.get("claim", ""), 60)),
            ("reason", "audience" if audience_type == "defense" and strength_of(r) != "direct" else "time"),
            ("moved_to", "backup")]))
    if cut:
        plan["backup_slides"].append(new_slide(
            "backup", "其余结果（备用）",
            "其余 %d 条结果按证据强度排列，备答问使用" % len(cut),
            "direct",
            [short(r.get("claim", ""), 70) + "（%s）" % STRENGTH_LABEL.get(strength_of(r), "")
             for r in cut[:6]],
            {"takeaway": "备用页：补充证据", "strength": "direct", "tell": "",
             "emphasis": "", "transition": "", "expect_question": "", "backup": ""},
            evidence_refs=cut))

    # ---- limitation (mainline: 提取研究问题、方法、结果和限制形成主线)
    if limits:
        plan["slides"].append(new_slide(
            "limitation", "局限与边界",
            "本工作的限制（材料原文）：共 %d 条，结论强度不超出这些边界" % len(limits),
            "direct",
            [short(l.get("text", ""), 70) for l in limits[:5]],
            {"takeaway": "限制页不进备用：主动说明边界，结论与限制一起讲",
             "strength": "direct",
             "tell": "逐条念限制并说明每条对结论的影响范围；限制是主线的一部分",
             "emphasis": "限制与结论页口径一致，不夸大",
             "transition": "%s → 先交代边界，再给结论，口径才立得住" % prev_title,
             "expect_question": "某条限制对结论的影响程度", "backup": ""},
            evidence_refs=limits))
        prev_title = "局限与边界"
    for l in limits[5:]:
        plan["backup_slides"].append(new_slide(
            "backup", "其余限制（备用）", short(l.get("text", ""), 60), "direct",
            [short(l.get("text", ""), 70)],
            {"takeaway": "备用页：其余限制细节", "strength": "direct", "tell": "",
             "emphasis": "", "transition": "", "expect_question": "", "backup": ""},
            evidence_refs=[l]))

    # ---- conclusion
    n_concl = max(1, int(round(content_budget * weights.get("conclusion", 0.25))))
    top_concl = best_first(conclusions, key=lambda r: 0)[:max(1, n_concl)]
    for ci, c in enumerate(top_concl):
        plan["slides"].append(new_slide(
            "conclusion", "结论 %d" % (ci + 1),
            c.get("claim", ""),
            strength_of(c),
            _conclusion_bullets(c, audience_type, limits, goal),
            {"takeaway": c.get("claim", ""), "strength": strength_of(c),
             "tell": "结论强度与证据匹配；明确说清边界",
             "emphasis": "结论回到研究问题，形成闭环",
             "transition": "%s → 收敛到结论与边界" % prev_title,
             "expect_question": "结论的适用范围与限制", "backup": ""},
            evidence_refs=[c]))
        prev_title = "结论 %d" % (ci + 1)
    for c in conclusions[len(top_concl):]:
        plan["tradeoffs"].append(OrderedDict(
            [("item", "结论: %s" % short(c.get("claim", ""), 60)),
             ("reason", "redundant"), ("moved_to", "backup")]))
    if conclusions[len(top_concl):]:
        plan["backup_slides"].append(new_slide(
            "backup", "其余结论（备用）",
            "其余 %d 条结论备用，与主结论口径一致" % len(conclusions[len(top_concl):]),
            "direct",
            [short(c.get("claim", ""), 70) + "（%s）" % STRENGTH_LABEL.get(strength_of(c), "")
             for c in conclusions[len(top_concl):]],
            {"takeaway": "备用页：补充结论与证据强度", "strength": "direct", "tell": "",
             "emphasis": "", "transition": "", "expect_question": "", "backup": ""},
            evidence_refs=conclusions[len(top_concl):]))

    # ---- qa
    qa = build_qa(ir, plan, concerns, audience_type)
    plan["qa"] = qa
    if weights.get("qa", 0) > 0 and qa:
        plan["slides"].append(new_slide(
            "qa", "预期问答",
            "预判 %d 个问题，口径与页面证据一致" % min(len(qa), 6),
            "direct",
            ["Q: %s" % q["question"] for q in qa[:6]],
            {"takeaway": "问答口径与页面一致；被追问细节时打开备用页",
             "strength": "direct",
             "tell": "逐条过一遍答案；答不上的问题明确说'这一点材料未报告'",
             "emphasis": "问题来自听众关切：%s" % "、".join(concerns[:3]) if concerns else "问题来自页面证据强度",
             "transition": "%s → 预判问题，收尾" % prev_title,
             "expect_question": "", "backup": ""}))
    # ---- figures never referenced -> tradeoff note
    used_figs = set()
    for s in plan["slides"]:
        used_figs.update(s.get("figure_refs") or [])
    for fid in figures:
        if fid not in used_figs:
            plan["tradeoffs"].append(OrderedDict(
                [("item", "图 %s（%s）" % (fid, short(figures[fid].get("caption", ""), 40))),
                 ("reason", "time"), ("moved_to", "backup")]))

    # ---- hard cap: total slides must never exceed max_slides
    while len(plan["slides"]) > max_slides and len(plan["slides"]) > 1:
        dropped = plan["slides"].pop()
        if dropped["section"] != "title":
            plan["tradeoffs"].append(OrderedDict(
                [("item", "页 %s（%s）" % (dropped.get("title", ""), dropped.get("section", ""))),
                 ("reason", "time"), ("moved_to", "backup")]))
            plan["backup_slides"].insert(0, dropped)

    # ---- timing
    title_min = 0.5
    content_slides = [s for s in plan["slides"] if s["section"] != "title"]
    per = round((time_min - title_min) / max(1, len(content_slides)), 2)
    plan["timing"] = {"title_minutes": title_min, "per_content_slide": per,
                      "total": round(title_min + per * len(content_slides), 2),
                      "backup_minutes": 0}

    with open(a.out, "w", encoding="utf-8") as f:
        json.dump(plan, f, ensure_ascii=False, indent=2)
    print("plan: %s slides=%d backup=%d qa=%d tradeoffs=%d total=%.1fmin (cap %d slides)"
          % (a.out, len(plan["slides"]), len(plan["backup_slides"]),
             len(plan["qa"]), len(plan["tradeoffs"]), plan["timing"]["total"], max_slides))
    if a.md:
        write_md(plan, a.md)
    return 0


def _conclusion_bullets(c, audience_type, limits, goal):
    b = [c.get("claim", "")]
    if audience_type == "defense":
        b.append("创新点与边界：相对已有工作的差别（依据材料）")
    if audience_type == "review":
        b.append("证据强度：" + STRENGTH_LABEL.get(strength_of(c), strength_of(c)))
    # 限制已有主线页（limitation），结论页不复述限制细节（避免数字脱离本页 quote）
    return [x for x in b if x][:4]


def build_qa(ir, plan, concerns, audience_type):
    qa = []

    def add(q, ans, ref):
        if not any(x["question"] == q for x in qa):
            qa.append(OrderedDict([("question", q), ("answer", ans), ("page_ref", ref)]))

    def find_page(pred):
        for i, s in enumerate(plan["slides"]):
            if pred(s):
                return i + 1
        return None

    for i, s in enumerate(plan["slides"]):
        if s["section"] != "results":
            continue
        strength = s.get("claim_strength", "direct")
        if strength in ("indirect", "inferred", "unreported"):
            add("“%s”这条结论的证据强度如何？" % short(s["claim"], 40),
                "该结论标注为%s；依据材料：%s。" % (STRENGTH_LABEL[strength],
                                                    short(_quote_of(s), 120)),
                i + 1)
        if s.get("figure_refs"):
            cap = ""
            figs = {f.get("id"): f for f in (ir.get("figures") or [])}
            for fid in s["figure_refs"]:
                if fid in figs:
                    cap = short(figs[fid].get("caption", ""), 80)
                    break
            add("这一页引用的图如何解读？",
                "对照图 %s（%s）与页内结论；数据细节见材料原文。" % (", ".join(s["figure_refs"]), cap),
                i + 1)
    for l in (ir.get("limits") or []):
        add("这个限制对结论有什么影响？",
            short(l.get("text", ""), 150) + "；在台上主动说明边界，不要回避。",
            find_page(lambda s: s["section"] == "conclusion") or find_page(lambda s: s["section"] == "backup"))
    for m in (ir.get("methods") or []):
        add("为什么选用这个方法？",
            "方法依据来自材料：%s。" % short(_quote_of(m), 150),
            find_page(lambda s: s["section"] == "method"))
    kw_map = {
        "创新": "结论页的创新点与边界表述（口径与材料一致）",
        "风险": "进度风险与限制（见备用页局限）",
        "意义": "研究目标页的动机与意义表述",
        "成本": "方法页的资源/成本说明（如材料未报告，如实说明）",
        "novelty": "结论页的创新点与边界表述（口径与材料一致）",
        "risk": "进度风险与限制（见备用页局限）",
    }
    for c in concerns:
        for kw, ans in kw_map.items():
            if kw.lower() in (c or "").lower():
                add("关于“%s”：" % short(c, 30), ans,
                    find_page(lambda s: s["section"] in ("conclusion", "method", "intro")) or 1)
    for x in (ir.get("qa_extra") or []):
        ref = x.get("page_ref") or "备问"
        add(x.get("question", ""), x.get("answer", ""), ref)
    return qa[:14]


def _quote_of(rec):
    if isinstance(rec.get("evidence"), dict) and rec["evidence"].get("quote"):
        return rec["evidence"]["quote"]
    for e in (rec.get("evidence_refs") or []):
        if isinstance(e, dict) and isinstance(e.get("evidence"), dict) and e["evidence"].get("quote"):
            return e["evidence"]["quote"]
    return "（见材料）"


def write_md(plan, path):
    lines = ["# 页面规划：%s" % plan["title"],
             "- 听众：%s（先验：%s）｜关切：%s" % (plan["audience_type"], plan["audience_prior"],
                                                  "、".join(plan["audience_concerns"]) or "无"),
             "- 时长 %s 分钟 / 上限 %s 页；正页 %d 页 + 备用 %d 页"
             % (plan["time_minutes"], plan["max_slides"], len(plan["slides"]), len(plan["backup_slides"])),
             ""]
    for idx, s in enumerate(plan["slides"], start=1):
        lines.append("## P%d %s｜%s" % (idx, s["title"], s["claim"]))
        lines.append("- 强度：%s；图：%s" % (s["claim_strength_label"],
                                            ", ".join(s["figure_refs"]) or "无"))
        lines.append("- 讲法：%s" % s["speaker_notes"].get("tell", ""))
        lines.append("- 过渡：%s" % s["speaker_notes"].get("transition", ""))
    lines.append("\n# 预期问答")
    for q in plan["qa"]:
        lines.append("- Q: %s\n  A: %s（页 %s）" % (q["question"], q["answer"], q["page_ref"]))
    lines.append("\n# 取舍记录")
    for t in plan["tradeoffs"]:
        lines.append("- 舍弃：%s（原因 %s，去向 %s）" % (t["item"], t["reason"], t["moved_to"]))
    with open(path, "w", encoding="utf-8") as f:
        f.write("\n".join(lines))
    print("plan md:", path)


if __name__ == "__main__":
    sys.exit(main())
