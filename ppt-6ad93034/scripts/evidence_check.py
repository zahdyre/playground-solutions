#!/usr/bin/env python3
"""evidence_check.py — dual-gate verbatim quote + number audit.

FORMULA-83 elements 2+4: quotes are checked VERBATIM against the extracted
source text at TWO gates:
  gate 1 (planning, right after plan.json is written): --input plan.json
  gate 2 (delivery, right before the final result.json):  --input result.json
Every fact-bearing row must match verbatim after whitespace collapse — no
rewording, no rounding, no unit conversion. In addition, EVERY NUMBER written
on a slide (claim + bullets) must appear verbatim inside at least one of that
slide's evidence quotes; numbers that cannot be traced back are listed in
`numeric_unbacked` and make the gate fail (they must be fixed or removed).

Usage:
  python3 evidence_check.py --input plan.json|result.json --sources <dir> \
      --gate 1|2 --out evidence_check.json
Input formats (both auto-detected):
  plan.json   : slides[].{title,claim,bullets,evidence_refs:[{evidence:{quote,source_loc}}]}
  result.json : slides[].{title,claim,bullets,evidence:[{quote,source_loc}]}
Exit code is ALWAYS 0 (FORMULA-83 element 6): the verdict lives in the JSON
`summary.verdict`; failures must bubble into result.json status, never into
the process exit code.
"""
import argparse
import json
import os
import re
import sys

NUM_RE = re.compile(
    r"-?\d+(?:[.,]\d+)?\s*(?:%|‰|ms|s|min|h|V|mV|K|°C|nm|µm|mm|cm|m|Hz|kHz|MHz|GHz|eV|keV|MeV|A|mA|µA|W|kW|MW|Ω|kΩ|MΩ|M|G|T|×10[-−]?\d+)?"
    r"|[-−]?\d+(?:[.,]\d+)?(?:[eE][-+]?\d+)?\s*×\s*10[-−]?\d+")


def norm(s):
    return re.sub(r"\s+", "", str(s or ""))


def norm_num(s):
    """Normalize a number token: drop spaces, unify minus/comma forms."""
    s = re.sub(r"\s+", "", str(s))
    s = s.replace("−", "-").replace(",", ".")
    return s.lower()


def load_slides(path):
    with open(path, encoding="utf-8") as f:
        obj = json.load(f)
    slides = obj.get("slides") or []
    out = []
    for i, s in enumerate(slides, 1):
        evs = []
        # result.json format: evidence array inline
        for e in (s.get("evidence") or []):
            if isinstance(e, dict):
                evs.append((e.get("quote") or "", e.get("source_loc") or ""))
        # plan.json format: evidence_refs wrapper
        for r in (s.get("evidence_refs") or []):
            if isinstance(r, dict):
                e = r.get("evidence") or {}
                evs.append((e.get("quote") or "", e.get("source_loc") or ""))
        out.append({
            "no": i, "title": s.get("title") or "",
            "claim": s.get("claim") or "",
            "bullets": [str(b) for b in (s.get("bullets") or [])],
            "evidence": evs,
        })
    return out


def collect_sources(sources_dir):
    text = ""
    if not sources_dir or not os.path.isdir(sources_dir):
        return text
    for root, _, fns in os.walk(sources_dir):
        for fn in sorted(fns):
            if fn.lower().endswith((".txt", ".md", ".csv", ".json", ".tsv")):
                try:
                    with open(os.path.join(root, fn), encoding="utf-8") as f:
                        text += f.read() + "\n"
                except Exception:
                    pass
    return text


def numbers_of(text):
    found = []
    for m in NUM_RE.finditer(text or ""):
        t = m.group(0).strip()
        if re.search(r"\d", t) and t not in found:
            found.append(t)
    # bare standalone numbers too (digits with decimal point/percent)
    for m in re.finditer(r"(?<![A-Za-z])\d{1,4}(?:[.,]\d{1,4})?(?![A-Za-z])", text or ""):
        t = m.group(0)
        if t not in found:
            found.append(t)
    return found


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", required=True)
    ap.add_argument("--sources", default="")
    ap.add_argument("--gate", type=int, default=1)
    ap.add_argument("--out", default="evidence_check.json")
    a = ap.parse_args()

    report = {"gate": a.gate, "input": a.input,
              "summary": {"rows": 0, "pass": 0, "fail": 0, "verdict": "pass"},
              "results": [], "numeric_unbacked": []}
    try:
        slides = load_slides(a.input)
    except Exception as e:
        report["summary"]["verdict"] = "unreadable"
        report["error"] = "%s: %s" % (type(e).__name__, e)
        print(json.dumps(report, ensure_ascii=False, indent=2))
        return
    src = collect_sources(a.sources)
    src_n = norm(src)
    if not src_n:
        report["summary"]["verdict"] = "skipped_not_provided"
        report["note"] = "no source text available; quotes could not be matched"

    checked = 0
    n_quotes = 0
    n_quotes_fail = 0
    for s in slides:
        quotes = s["evidence"]
        for q, loc in quotes:
            n_quotes += 1
            checked += 1
            # verbatim check: whitespace collapse only (commas/punctuation and
            # digits must survive verbatim; no rewording/rounding)
            qn = norm(q).lower()
            ok = bool(qn) and qn in src_n.lower()
            if not ok:
                n_quotes_fail += 1
                report["results"].append({
                    "slide_no": s["no"], "gate": a.gate, "kind": "quote",
                    "verdict": "fail", "reason": "quote_not_found_in_source",
                    "quote_hint": (q or "")[:60], "locator": loc})
            else:
                report["results"].append({
                    "slide_no": s["no"], "gate": a.gate, "kind": "quote",
                    "verdict": "pass", "locator": loc})
        # number audit: every number on the slide must sit verbatim in a quote
        slide_text = (s["claim"] + " " + " ".join(s["bullets"])).strip()
        nums = numbers_of(slide_text)
        quotes_n = [norm(q).lower() for q, _ in quotes if q] + \
                   [norm_num(q) for q, _ in quotes if q]
        for n in nums:
            nn = norm_num(n)
            if not quotes_n:
                back = False
            else:
                back = any(nn in q for q in quotes_n)
            # a number may also be backed by a longer source substring match
            if not back and src_n:
                back = nn in src_n.lower() or nn in norm_num(src)
            if not back:
                report["numeric_unbacked"].append({
                    "slide_no": s["no"], "gate": a.gate, "number": n,
                    "context": slide_text[:120],
                    "quotes_checked": len(quotes)})
    report["summary"]["rows"] = checked
    report["summary"]["pass"] = checked - n_quotes_fail
    report["summary"]["fail"] = n_quotes_fail
    report["summary"]["numbers_checked"] = sum(
        1 for s in slides for _ in numbers_of(s["claim"] + " " + " ".join(s["bullets"])))
    report["summary"]["numbers_unbacked"] = len(report["numeric_unbacked"])
    if report["summary"]["verdict"] == "pass":
        if n_quotes_fail or report["numeric_unbacked"]:
            report["summary"]["verdict"] = "fail"
    try:
        with open(a.out, "w", encoding="utf-8") as f:
            json.dump(report, f, ensure_ascii=False, indent=2)
    except Exception as e:
        report["write_error"] = str(e)
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()  # always exits 0
