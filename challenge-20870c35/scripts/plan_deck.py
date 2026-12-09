#!/usr/bin/env python3
"""Deterministic deck planner: content IR + audience/time config -> page plan.

Usage:
  python3 plan_deck.py --ir <content_ir.json> --config <config.json> --out <plan.json> [--md <plan.md>]

The plan allocates slides by audience type and time budget, assigns one claim per
slide, binds figures/evidence, writes speaker notes and anticipated Q&A, and logs
every tradeoff (what was cut and why) so the whole selection is auditable.
Pure deterministic rules; no randomness.
"""
import argparse
import json
import math
import sys
from collections import OrderedDict

STRENGTHS = ("direct", "indirect", "inferred", "unreported")
STRENGTH_LABEL = {
    "direct": "直接证据",
    "indirect": "间接证据",
    "inferred": "推断",
    "unreported": "未报告",
}

# skeleton: section -> weight by audience_type (fractions of content budget)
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


def ev(rec):
    """Return {quote, source_loc} from a record's evidence, or None."""
    e = rec.get("evidence")
    if isinstance(e, dict):
        q = e.get("quote", "")
        loc = e.get("source_loc", "")
        return q, loc
    return "", ""


def claim_strength(rec):
    s = str(rec.get("strength", "")).lower()
    if s in STRENGTHS:
        return s
    # default: material-stated content with a quote is direct evidence
    q, _ = ev(rec)
    return "direct" if q else "unreported"


def best_first(items, key):
    order = {"direct": 0, "indirect": 1, "inferred": 2, "unreported": 3}
    return sorted(items, key=lambda r: (order.get(claim_strength(r), 4), key(r)))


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
    content_budget = max(1, min(max_slides, int(math.floor((time_min - 1.0) / pace))))
    title_slide = 1
    plan = {
        "schema": "deck_plan/1.0",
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

    def new_slide(section, title, claim, strength="direct", bullets=None, notes=None,
                  figure_refs=None, evidence_refs=None, result_ids=None):
        return OrderedDict([
            ("section", section), ("title", title), ("claim", claim),
            ("claim_strength", strength), ("claim_strength_label", STRENGTH_LABEL.get(strength, strength)),
            ("bullets", bullets or []),
            ("figure_refs", figure_refs or []),
            ("evidence_refs", evidence_refs or []),
            ("result_ids", result_ids or []),
            ("speaker_notes", notes or {"takeaway": claim, "strength": strength,
                                        "tell": "", "expect_question": ""}),
        ])

    # ---- title slide
    plan["slides"].append(new_slide(
        "title", ir.get("title", "未命名汇报"),
        goal or "本次汇报的目标陈述（来自配置）",
        "direct", [], {"takeaway": goal or ir.get("title", ""), "strength": "direct",
                       "tell": "开场 30 秒：一句话目标 + 听众相关性", "expect_question": ""},
    ))

    # ---- content items
    objective = ir.get("objective") or {}
    methods = ir.get("methods") or []
    results = ir.get("results") or []
    limits = ir.get("limits") or []
    conclusions = ir.get("conclusions") or []
    figures = {f.get("id"): f for f in (ir.get("figures") or [])}
    terms = ir.get("terms") or []

    # intro slides
    n_intro = max(1, int(round(content_budget * weights.get("intro", 0.15))))
    obj_text = objective.get("text", "")
    plan["slides"].append(new_slide(
        "intro", "研究问题", obj_text,
        claim_strength(objective),
        [short(obj_text, 80)] if obj_text else [],
        {"takeaway": obj_text, "strength": claim_strength(objective),
         "tell": "为什么这个问题值得在座听众关心", "expect_question": "为什么重要 / 与既有工作差别"},
        evidence_refs=[objective] if objective.get("evidence") else [],
    ))
    if prior == "low" and terms and n_intro > 1:
        term_slide = new_slide(
            "intro", "背景与术语", "用听众可理解的语言界定关键概念",
            "direct",
            ["%s：%s" % (t.get("term", ""), t.get("explain", "")) for t in terms[:6]],
            {"takeaway": "只解释理解后续页面必需的概念", "strength": "direct",
             "tell": "每个术语一句话，不要展开", "expect_question": "某术语的精确定义"},
            evidence_refs=terms[:6],
        )
        plan["slides"].append(term_slide)

    # method slides
    n_method = max(1, int(round(content_budget * weights.get("method", 0.30))))
    per_chunk = max(1, int(math.ceil(len(methods) / max(1, n_method))))
    method_chunks = [methods[i:i + per_chunk] for i in range(0, len(methods), per_chunk)] or [[]]
    for ci, chunk in enumerate(method_chunks[:n_method]):
        first = chunk[0] if chunk else {}
        plan["slides"].append(new_slide(
            "method", "方法 %d：%s" % (ci + 1, first.get("label", "设计与流程")),
            first.get("claim") or first.get("detail", ""),
            claim_strength(first),
            [m.get("label", "") + ("：" + m.get("detail", "") if m.get("detail") else "")
             for m in chunk[:4]],
            {"takeaway": first.get("claim") or first.get("detail", ""),
             "strength": claim_strength(first),
             "tell": "讲清'怎么做的'和'为什么这么做'，技术细节留给备用页",
             "expect_question": "方法选择的依据"},
            evidence_refs=chunk,
        ))
    if len(method_chunks) > n_method:
        plan["tradeoffs"].append(OrderedDict(
            [("item", "method 细节 %d-%d" % (n_method + 1, len(method_chunks))),
             ("reason", "time"), ("moved_to", "backup")]))
        for chunk in method_chunks[n_method:]:
            plan["backup_slides"].append(new_slide(
                "backup", "方法细节（备用）",
                "; ".join(m.get("label", "") for m in chunk),
                "direct", [m.get("detail", "") for m in chunk[:4]],
                {"takeaway": "备用页：被追问方法细节时打开", "strength": "direct", "tell": "", "expect_question": ""},
                evidence_refs=chunk,
            ))

    # results slides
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
        figs = top.get("figures") or []
        plan["slides"].append(new_slide(
            "results", "结果 %d：%s" % (ci + 1, short(top.get("claim", ""), 28)),
            top.get("claim", ""),
            claim_strength(top),
            [short(r.get("claim", ""), 60) + (("（%s）" % r.get("value")) if r.get("value") else "")
             for r in chunk[:4]],
            {"takeaway": top.get("claim", ""), "strength": claim_strength(top),
             "tell": "先说结论，再指图表证据；数字必须来自材料",
             "expect_question": "证据强度 / 对照组"},
            figure_refs=figs,
            evidence_refs=chunk,
            result_ids=[r.get("id") for r in chunk if r.get("id")],
        ))
        # figures referenced but not bound anywhere -> bind to next available results slide
    for r in cut:
        plan["tradeoffs"].append(OrderedDict([
            ("item", "结果: %s" % short(r.get("claim", ""), 60)),
            ("reason", "audience" if audience_type == "defense" and claim_strength(r) != "direct" else "time"),
            ("moved_to", "backup")]))
    if cut:
        plan["backup_slides"].append(new_slide(
            "backup", "其余结果（备用）",
            "其余结果按证据强度排列，备答问使用",
            "direct",
            [short(r.get("claim", ""), 70) + ("（%s）" % STRENGTH_LABEL.get(claim_strength(r), ""))
             for r in cut[:6]],
            {"takeaway": "备用页：补充证据", "strength": "direct", "tell": "", "expect_question": ""},
            evidence_refs=cut,
        ))
    # figures not referenced in any slide -> tradeoff note
    used_figs = set()
    for s in plan["slides"]:
        used_figs.update(s.get("figure_refs") or [])
    for fid in figures:
        if fid not in used_figs:
            plan["tradeoffs"].append(OrderedDict(
                [("item", "图 %s（%s）" % (fid, short(figures[fid].get("caption", ""), 40))),
                 ("reason", "time"), ("moved_to", "backup")]))

    # conclusion slides
    n_concl = max(1, int(round(content_budget * weights.get("conclusion", 0.25))))
    top_concl = best_first(conclusions, key=lambda r: 0)[:max(1, n_concl)]
    for ci, c in enumerate(top_concl):
        plan["slides"].append(new_slide(
            "conclusion", "结论 %d" % (ci + 1),
            c.get("claim", ""),
            claim_strength(c),
            _conclusion_bullets(c, audience_type, limits, goal),
            {"takeaway": c.get("claim", ""), "strength": claim_strength(c),
             "tell": "结论强度与证据匹配；明确说清边界",
             "expect_question": "结论的适用范围与限制"},
            # bullets cite limits[0] when limits exist -> bind its evidence too
            evidence_refs=[c] + ([limits[0]] if limits else []),
        ))
    for c in conclusions[len(top_concl):]:
        plan["tradeoffs"].append(OrderedDict(
            [("item", "结论: %s" % short(c.get("claim", ""), 60)),
             ("reason", "redundant"), ("moved_to", "backup")]))
    if conclusions[len(top_concl):]:
        plan["backup_slides"].append(new_slide(
            "backup", "其余结论（备用）",
            "其余结论备用，与主结论口径一致",
            "direct",
            [short(c.get("claim", ""), 70) + "（%s）" % STRENGTH_LABEL.get(claim_strength(c), "")
             for c in conclusions[len(top_concl):]],
            {"takeaway": "备用页：补充结论与证据强度", "strength": "direct", "tell": "", "expect_question": ""},
            evidence_refs=conclusions[len(top_concl):],
        ))

    # qa slide (summary of anticipated questions)
    qa = build_qa(ir, plan, concerns, audience_type)
    plan["qa"] = qa
    if weights.get("qa", 0) > 0 and qa:
        plan["slides"].append(new_slide(
            "qa", "预期问答",
            "预判问答要点：口径与页面证据一致",
            "direct",
            ["Q: %s" % q["question"] for q in qa[:6]],
            {"takeaway": "问答口径与页面一致；被追问细节时打开备用页",
             "strength": "direct",
             "tell": "逐条过一遍答案；答不上的问题明确说'这一点材料未报告'",
             "expect_question": ""},
        ))
    # limits always visible in backup
    if limits:
        plan["backup_slides"].append(new_slide(
            "backup", "局限与边界（备用）",
            "本工作的限制（主动说明边界）",
            "direct",
            [short(l.get("text", ""), 70) for l in limits[:6]],
            {"takeaway": "备用页：主动说明限制是加分项", "strength": "direct", "tell": "", "expect_question": ""},
            evidence_refs=limits,
        ))
    # timing + per-slide rehearsal time (speak_seconds)
    title_min = 0.5
    content_slides = [s for s in plan["slides"] if s["section"] != "title"]
    per = round((time_min - title_min) / max(1, len(content_slides)), 2)
    per_s = int(math.floor((time_min * 60 - title_min * 60) / max(1, len(content_slides))))
    for s in plan["slides"]:
        sec = int(title_min * 60) if s["section"] == "title" else per_s
        s.setdefault("speaker_notes", {})["speak_seconds"] = sec
    plan["timing"] = {"title_minutes": title_min,
                      "per_content_slide": per,
                      "total": round(title_min + per * len(content_slides), 2),
                      "total_seconds": int(title_min * 60) + per_s * len(content_slides),
                      "speak_seconds_per_content": per_s,
                      "backup_minutes": 0}

    # ---- opening 90s / closing 30s spoken scripts (SKILL.md 开场/收尾模板)
    def close_note(t):
        return {"defense": "创新点与边界", "review": "证据强度（弱证据如实标出）"}.get(
            t, "进度与下一步")

    n_pages = len(plan["slides"]) + len(plan["backup_slides"])
    first_concl = (top_concl[0].get("claim", "") if top_concl
                   else (conclusions[0].get("claim", "") if conclusions else ""))
    tour = "接下来 %d 分钟，我用第 1–%d 页支撑这个答案，最后 2 分钟讲%s" % (
        int(time_min), n_pages, close_note(audience_type))
    plan["opening"] = {
        "research_question": obj_text,
        "one_line_answer": first_concl,
        "evidence_tour": tour,
        "template": "开场 90 秒三句：①研究问题「%s」②一句话答案「%s」③证据导览「%s」"
                    % (obj_text, first_concl, tour)}
    boundary_txt = (limits[0].get("text", "") if limits else "（材料未报告的局限，如实说明）")
    plan["closing"] = {
        "conclusion": first_concl,
        "boundary": boundary_txt,
        "next_step": goal,
        "template": "收尾 30 秒三句：①结论「%s」②边界「%s」③下一步「%s。谢谢，请提问」"
                    % (first_concl, boundary_txt, goal)}
    # title slide notes carry the opening script; last conclusion slide carries closing
    plan["slides"][0]["speaker_notes"]["tell"] = plan["opening"]["template"]
    concl_slides = [s for s in plan["slides"] if s["section"] == "conclusion"]
    if concl_slides:
        concl_slides[-1]["speaker_notes"]["tell"] = plan["closing"]["template"]

    with open(a.out, "w", encoding="utf-8") as f:
        json.dump(plan, f, ensure_ascii=False, indent=2)
    print("plan:", a.out, "slides=%d backup=%d qa=%d tradeoffs=%d"
          % (len(plan["slides"]), len(plan["backup_slides"]), len(plan["qa"]), len(plan["tradeoffs"])))
    if a.md:
        write_md(plan, a.md)
    return 0


def short(s, n):
    s = (s or "").replace("\n", " ").strip()
    return s if len(s) <= n else s[:n - 1] + "…"


def _bullet(obj):
    t = short(obj, 80)
    return t if t else ""


def _conclusion_bullets(c, audience_type, limits, goal):
    b = [c.get("claim", "")]
    if audience_type == "defense":
        b.append("创新点与边界：相对已有工作的差别（依据材料）")
    if audience_type == "review":
        b.append("证据强度：" + STRENGTH_LABEL.get(claim_strength(c), claim_strength(c)))
    if limits:
        b.append("主要限制：" + short(limits[0].get("text", ""), 60))
    return [x for x in b if x][:4]


def first_sentence(s):
    """First spoken sentence of an answer (up to the first 。 or ；)."""
    s = (s or "").replace("\n", " ").strip()
    for i, ch in enumerate(s):
        if ch in "。；":
            return s[:i + 1]
    return short(s, 60)


def build_qa(ir, plan, concerns, audience_type):
    """Rule-based anticipated questions with answers grounded in the IR.

    Every entry also gets a 30-second answer skeleton:
    {direct: one-sentence answer, evidence_page: page to point at,
     limit: one-line boundary statement}.
    """
    qa = []
    slide_index = {i: s for i, s in enumerate(plan["slides"])}

    def add(q, ans, ref, limit="以材料原文为准；材料未报告的如实说明"):
        if not qa_contains(qa, q):
            qa.append(OrderedDict([
                ("question", q), ("answer", ans),
                ("page_ref", ref),
                ("skeleton", OrderedDict([
                    ("direct", first_sentence(ans)),
                    ("evidence_page", ref if ref is not None else "备用页"),
                    ("limit", limit),
                ])),
            ]))

    def find_page(pred):
        for i, s in slide_index.items():
            if pred(s):
                return i + 1
        return None

    for i, s in slide_index.items():
        if s["section"] != "results":
            continue
        strength = s.get("claim_strength", "direct")
        if strength in ("indirect", "inferred", "unreported"):
            add("“%s”这条结论的证据强度如何？" % short(s["claim"], 40),
                "该结论标注为%s；依据材料：%s。" % (STRENGTH_LABEL[strength],
                                                    short(_quote_of(s), 120)),
                i + 1,
                "按证据强度标签作答；材料未直接报告的如实说明")
        if s.get("figure_refs"):
            cap = ""
            figs = {f.get("id"): f for f in (ir.get("figures") or [])}
            for fid in s["figure_refs"]:
                if fid in figs:
                    cap = short(figs[fid].get("caption", ""), 80)
                    break
            add("这一页引用的图如何解读？",
                "对照图 %s（%s）与页内结论；数据细节见材料原文。" % (", ".join(s["figure_refs"]), cap),
                i + 1,
                "数据细节以材料原文为准")
    for l in (ir.get("limits") or []):
        add("这个限制对结论有什么影响？",
            short(l.get("text", ""), 150) + "；在台上主动说明边界，不要回避。",
            find_page(lambda s: s["section"] == "conclusion") or find_page(lambda s: s["section"] == "backup"),
            "主动说明边界，不回避")
    for m in (ir.get("methods") or []):
        add("为什么选用这个方法？",
            "方法依据来自材料：%s。" % short(_quote_of(m), 150).rstrip("。"),
            find_page(lambda s: s["section"] == "method"),
            "方法适用边界以材料说明为准")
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
                    find_page(lambda s: s["section"] in ("conclusion", "method", "intro")) or 1,
                    "如材料未报告，如实说明")
    for x in (ir.get("qa_extra") or []):
        ref = x.get("page_ref") if isinstance(x.get("page_ref"), int) \
            and x.get("page_ref") > 0 else len(plan["slides"])
        add(x.get("question", ""), x.get("answer", ""), ref)
    return qa[:14]


def _quote_of(rec):
    """Quote from a slide (evidence_refs) or a bare record (evidence)."""
    if isinstance(rec.get("evidence"), dict) and rec["evidence"].get("quote"):
        return rec["evidence"]["quote"]
    for e in (rec.get("evidence_refs") or []):
        if isinstance(e, dict) and isinstance(e.get("evidence"), dict) and e["evidence"].get("quote"):
            return e["evidence"]["quote"]
    return "（见材料）"


def qa_contains(qa, q):
    return any(x["question"] == q for x in qa)


def write_md(plan, path):
    lines = ["# 页面规划：%s" % plan["title"],
             "- 听众：%s（先验：%s）" % (plan["audience_type"], plan["audience_prior"]),
             "- 时长 %s 分钟 / 上限 %s 页；正页 %d 页 + 备用 %d 页"
             % (plan["time_minutes"], plan["max_slides"], len(plan["slides"]), len(plan["backup_slides"])),
             "- 时间演练：正页讲时合计 %s 秒（预算 %s 秒）"
             % (plan["timing"].get("total_seconds", "?"), int(float(plan["time_minutes"]) * 60)),
             ""]
    for idx, s in enumerate(plan["slides"], start=1):
        notes = s.get("speaker_notes") or {}
        lines.append("## P%d %s｜%s" % (idx, s["title"], s["claim"]))
        lines.append("- 强度：%s；图：%s；讲时：%s 秒" % (s["claim_strength_label"],
                                                     ", ".join(s["figure_refs"]) or "无",
                                                     notes.get("speak_seconds", "?")))
        lines.append("- 讲法：%s" % notes.get("tell", ""))
    if plan.get("opening"):
        lines.append("\n# 开场 90 秒")
        lines.append("- %s" % plan["opening"].get("template", ""))
    if plan.get("closing"):
        lines.append("\n# 收尾 30 秒")
        lines.append("- %s" % plan["closing"].get("template", ""))
    lines.append("\n# 预期问答（每条带 30 秒应答骨架）")
    for q in plan["qa"]:
        lines.append("- Q: %s\n  A: %s（页 %s）" % (q["question"], q["answer"], q["page_ref"]))
        sk = q.get("skeleton") or {}
        if sk:
            lines.append("  骨架：直接答「%s」→ 证据页 %s → 边界「%s」"
                         % (sk.get("direct", ""), sk.get("evidence_page", ""), sk.get("limit", "")))
    lines.append("\n# 取舍记录")
    for t in plan["tradeoffs"]:
        lines.append("- 舍弃：%s（原因 %s，去向 %s）" % (t["item"], t["reason"], t["moved_to"]))
    with open(path, "w", encoding="utf-8") as f:
        f.write("\n".join(lines))
    print("plan md:", path)


if __name__ == "__main__":
    sys.exit(main())
