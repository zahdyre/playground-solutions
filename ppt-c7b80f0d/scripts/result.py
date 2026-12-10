#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""result.py - thin, stdlib-only orchestration around deck.py / make_blank.py.

Why a second script?
--------------------
deck.py is deliberately a pure engine: a missing template, an unknown layout or a
missing image makes build return ok=false.  In a real run that must never stop
delivery.  result.py turns those hard failures into recorded fallbacks and keeps
one machine-readable result.json alive from the first minute to the last.

Subcommands (all exit 0, failures are JSON with ok=false):
  init      --case /input/case.json --out /app/output/result.json
  inspect   --pptx <template-or-start-deck> --out template.json [--result result.json]
  lint      --plan plan.json --inspect template.json [--source paper.txt] [--result result.json]
  build     --template T --plan plan.json -o deck.pptx --report build.json [--result result.json]
  finalize  --case /input/case.json --plan plan.json --deck deck.pptx --template T
            [--build build.json] [--render render.json|preview-dir] [--inspect template.json]
            [--lint lint.json] [--source paper.txt] --out result.json
  check     --result result.json [--case case.json]

The finalize step internally calls deck.verify (the same code as
`deck.py verify --embed-result`), then embeds every planned slide, the page-level
evidence map, template fit, render state and four-state gates into result.json.
"""
import json
import os
import re
import shutil
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)
import deck          # noqa: E402  (same directory, stdlib only)
try:
    import make_blank    # noqa: E402
except Exception:       # make_blank is optional; inspect/build degrade honestly without it
    make_blank = None

VERSION = "1.0.0"
SCHEMA = "paper-to-deck/1.0"
DEFAULT_KEYS = ["case_id", "status", "artifacts", "sources", "evidence",
                "uncertainty", "checks", "deliverable", "render", "verification"]
CONTENT_ROLES = ("content", "question", "background", "method", "result", "evidence",
                 "limitation", "conclusion", "discussion", "implication")
NUM_RE = re.compile(
    r"(?<![\d.])(\d{1,3}(?:,\d{3})+|\d+(?:\.\d+)?)(?![\d])"
    r"(\s*(?:wt%|at%|GHz|MHz|kHz|keV|MeV|eV|µg|μg|ng|mg|kg|mL|ml|nm|µm|μm|mM|µM|μM|"
    r"mol|min|ms|km|cm|mm|kW|mV|mA|Hz|°C|℃|%|‰|L|h|s|V|W|M|g|m|x|×)(?![A-Za-z]))?")


# --------------------------------------------------------------------------- #
# JSON / text helpers
# --------------------------------------------------------------------------- #
def read_json(path, default=None):
    """Read UTF-8 JSON, tolerating a BOM or a leading log line; default on failure."""
    try:
        with open(path, "r", encoding="utf-8-sig", errors="replace") as f:
            text = f.read()
        try:
            return json.loads(text)
        except Exception:
            starts = [i for i in (text.find("{"), text.find("[")) if i >= 0]
            if starts:
                return json.loads(text[min(starts):])
            return default
    except Exception:
        return default


def write_json(path, obj):
    """Atomic UTF-8 JSON write (creates parent directories)."""
    path = os.path.abspath(path)
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, indent=2)
    os.replace(tmp, path)


def norm(s):
    """Collapse whitespace and strip invisible characters."""
    s = "" if s is None else str(s)
    s = s.replace("\u00a0", " ").replace("\u3000", " ").replace("\u200b", "")
    return re.sub(r"\s+", " ", s).strip()


def norm_loose(s):
    """Whitespace-free, case-folded text for verbatim matching."""
    return re.sub(r"\s+", "", norm(s)).casefold()


def as_list(value):
    """str | [str] | [[str]] -> flat list of strings."""
    if value is None:
        return []
    if isinstance(value, str):
        return [x.strip() for x in value.split("\n") if x.strip()]
    out = []
    if isinstance(value, (list, tuple)):
        for item in value:
            if isinstance(item, str):
                out.append(item.strip())
            elif isinstance(item, (list, tuple)):
                out.extend(as_list(item))
            elif item is not None:
                out.append(str(item))
    return [x for x in out if x]


def page_text(page, include_notes=False):
    """All reader-visible text on one plan page."""
    bits = [page.get("title"), page.get("subtitle"), page.get("caption"), page.get("footer")]
    bits += as_list(page.get("body")) + as_list(page.get("body2"))
    if include_notes:
        bits.append(page.get("notes"))
    return "\n".join(str(b) for b in bits if b)


def page_claim_text(page):
    """Body + caption: the text whose numbers must be backed by quotes."""
    bits = [page.get("caption")] + as_list(page.get("body")) + as_list(page.get("body2"))
    return "\n".join(str(b) for b in bits if b)


def page_meta_text(page):
    """Title/subtitle/footer: numbers here only count when they carry a unit/decimal."""
    bits = [page.get("title"), page.get("subtitle"), page.get("footer")]
    return "\n".join(str(b) for b in bits if b)


def page_numbers(page):
    """Claim-carrying numbers on a page, de-duplicated and order-stable."""
    out = nums_in(page_claim_text(page)) + nums_in(page_meta_text(page), years=False)
    return list(dict.fromkeys(out))


def source_text(path):
    """Read a text/markdown file or concatenate a directory of them."""
    if not path:
        return "", "skipped_not_provided"
    if os.path.isdir(path):
        chunks = []
        for root, _dirs, files in os.walk(path):
            for name in sorted(files):
                if name.lower().endswith((".txt", ".md", ".json", ".csv", ".tsv")):
                    try:
                        chunks.append(open(os.path.join(root, name), encoding="utf-8-sig").read())
                    except Exception:
                        continue
        return "\n".join(chunks), ("enforced" if chunks else "not_found")
    if not os.path.isfile(path):
        return "", "not_found"
    if path.lower().endswith((".pdf", ".pptx", ".docx", ".zip")):
        return "", "unreadable"
    try:
        return open(path, encoding="utf-8-sig", errors="replace").read(), "enforced"
    except Exception:
        return "", "unreadable"


def nums_in(text, years=True):
    """Numeric tokens that carry a claim: decimals, groups, >=3 digits or units.

    Bare small integers such as '3 layouts' are structure, not evidence, and are
    ignored; 4-digit calendar years are ignored for titles/metadata.
    """
    out, seen = [], set()
    for m in NUM_RE.finditer(norm(text)):
        core = m.group(1)
        unit = norm(m.group(2) or "")
        if not unit and "." not in core and "," not in core and len(core) < 3:
            continue
        if not years and not unit and not ("," in core or "." in core) and re.fullmatch(r"(?:19|20)\d{2}", core):
            continue
        token = norm(core + unit)
        if token and token not in seen:
            seen.add(token)
            out.append(token)
    return out


def num_supported(token, quotes):
    """True if a page number appears verbatim in at least one quote."""
    target = norm_loose(token)
    for q in quotes:
        hay = norm_loose(q)
        if target and re.search(r"(?<![\d.])" + re.escape(target) + r"(?![\d])", hay):
            return True
    return False


# --------------------------------------------------------------------------- #
# output_contract extraction
# --------------------------------------------------------------------------- #
def find_contract(obj, path="case"):
    """Depth-first search for the first 'output_contract' value."""
    if isinstance(obj, dict):
        if "output_contract" in obj:
            return obj["output_contract"], path + ".output_contract"
        for key, val in obj.items():
            if isinstance(val, (dict, list)):
                got, where = find_contract(val, path + "." + str(key))
                if got is not None:
                    return got, where
    elif isinstance(obj, list):
        for i, val in enumerate(obj):
            if isinstance(val, (dict, list)):
                got, where = find_contract(val, "%s[%d]" % (path, i))
                if got is not None:
                    return got, where
    return None, ""


def contract_keys(contract):
    """Keys required by an output_contract: JSON schema, plain map or string list."""
    keys = []
    if isinstance(contract, dict):
        req = contract.get("required")
        if isinstance(req, list):
            keys.extend(str(k) for k in req)
        props = contract.get("properties")
        if isinstance(props, dict):
            keys.extend(str(k) for k in props.keys())
        if not req and not props:
            keys.extend(str(k) for k in contract.keys())
    elif isinstance(contract, list):
        keys.extend(str(k) for k in contract)
    out = []
    for k in keys:
        if k not in out:
            out.append(k)
    for must in ("case_id", "status"):
        if must not in out:
            out.insert(0, must)
    return out


def case_id_of(case):
    """Best-effort case id from common locations."""
    if isinstance(case, dict):
        for key in ("case_id", "caseId", "id", "slug"):
            if case.get(key):
                return str(case[key])
        if isinstance(case.get("case"), dict) and case["case"].get("id"):
            return str(case["case"]["id"])
        if case.get("name"):
            return str(case["name"])
    stem = os.path.splitext(os.path.basename(str(case.get("_path", "")) if isinstance(case, dict) else ""))[0]
    return stem or "case"


def default_value(key, ctx):
    """Default skeleton value for a contract key (never leave a silent null later)."""
    key_l = key.lower()
    if key_l in ("case_id", "id"):
        return ctx["case_id"]
    if key_l == "status":
        return ctx["status"]
    if key_l in ("artifacts", "outputs", "files", "deliverables"):
        return []
    if key_l in ("sources", "inputs", "materials"):
        return []
    if key_l in ("uncertainty", "uncertainties", "limits", "limitations"):
        return []
    if key_l in ("evidence", "evidence_map", "page_evidence", "data_map", "citations"):
        return []
    if key_l in ("checks", "verification", "qa"):
        return {}
    if key_l in ("change_log", "changelog", "changes"):
        return []
    if key_l in ("preview", "exports", "render", "rendered"):
        return {}
    if key_l in ("deck", "deliverable", "presentation", "slides", "output"):
        return {}
    return None


def build_skeleton(case):
    """result.json skeleton carrying every output_contract key."""
    contract, where = find_contract(case)
    keys = contract_keys(contract) if contract is not None else list(DEFAULT_KEYS)
    cid = case_id_of(case)
    result = {
        "schema_version": SCHEMA,
        "case_id": cid,
        "status": "in_progress",
        "task": (case.get("task") or case.get("title") or case.get("prompt") or "") if isinstance(case, dict) else "",
        "output_contract": contract,
        "output_contract_path": where or None,
        "contract_keys": keys,
        "contract_unresolved": [],
        "deliverable": {"format": "pptx", "path": None, "editable": None, "slide_count": 0, "slides": []},
        "evidence_map": [],
        "template_fit": {"gate": "skipped_not_provided"},
        "render": {"status": "not_run"},
        "verification": None,
        "gates": {},
        "sources": [],
        "artifacts": [],
        "limits": [],
        "uncertainty": [],
        "change_log": [],
        "runtime": {"skill_version": VERSION, "engine": "deckkit " + deck.VERSION,
                    "python": sys.version.split()[0], "platform": sys.platform},
    }
    for key in keys:
        if key not in result:
            result[key] = default_value(key, {"case_id": cid, "status": "in_progress"})
    if "case_id" in result:
        result["case_id"] = cid
    return result


def merge_result(path, patch):
    """Read-modify-write result.json; never loses existing keys."""
    result = read_json(path, {})
    if not isinstance(result, dict):
        result = {}
    for key, val in patch.items():
        if isinstance(val, dict) and isinstance(result.get(key), dict):
            result[key].update(val)
        else:
            result[key] = val
    write_json(path, result)
    return result


# --------------------------------------------------------------------------- #
# init
# --------------------------------------------------------------------------- #
def cmd_init(args):
    case_path, out = args.get("case"), args.get("out")
    case = read_json(case_path, {}) if case_path and os.path.isfile(case_path) else {}
    if not isinstance(case, dict):
        case = {}
    result = build_skeleton(case)
    if not case_path:
        gate = "skipped_not_provided"
        result["limits"].append("case.json was not provided; skeleton created with default contract keys")
    elif not os.path.isfile(case_path):
        gate = "not_found"
        result["limits"].append("case.json was not found (%s); skeleton created with default contract keys" % case_path)
    elif not case:
        gate = "unreadable"
        result["limits"].append("case.json was unreadable (%s); skeleton created with default contract keys" % case_path)
    else:
        gate = "enforced"
    result["gates"]["contract"] = {"gate": gate, "keys": len(result["contract_keys"])}
    result["case_path"] = os.path.abspath(case_path)
    result["change_log"].append({"step": "init", "action": "contract read; skeleton written"})
    write_json(out, result)
    return {"ok": True, "command": "init", "out": os.path.abspath(out), "case_id": result["case_id"],
            "status": result["status"], "contract_keys": result["contract_keys"],
            "contract_path": result["output_contract_path"]}


# --------------------------------------------------------------------------- #
# inspect (template / starting deck, with blank fallback)
# --------------------------------------------------------------------------- #
def summarize_inspect(report):
    """Compact template facts used by later steps."""
    lays = report.get("layouts") or []
    theme = report.get("theme") or {}
    return {
        "slide_size": report.get("slide_size"),
        "masters": report.get("masters"),
        "layout_count": len(lays),
        "layouts": [{"name": l.get("name"), "type": l.get("type"),
                     "placeholders": len(l.get("placeholders") or []),
                     "placeholder_types": [p.get("type") for p in (l.get("placeholders") or [])]}
                    for l in lays],
        "layout_names": [l.get("name") for l in lays],
        "theme": theme,
        "slides_in_source": (report.get("slides") or {}).get("count", 0),
    }


def make_blank_safe(path, title="学术汇报模板"):
    """Generate a blank template; return (ok, report)."""
    if make_blank is None:
        return False, {"ok": False, "error": "make_blank_missing"}
    try:
        report = make_blank.make_blank(path, title)
        return True, report
    except Exception as e:
        return False, {"ok": False, "error": type(e).__name__, "message": str(e)}


def cmd_inspect(args):
    src = args.get("pptx")
    out = args.get("out")
    blank_path = args.get("blank") or (os.path.splitext(out)[0] + "_blank.pptx" if out else "blank.pptx")
    report, gate, source, reason = None, "enforced", "provided", None
    provided_unreadable = False

    if src and os.path.isfile(src):
        report = deck.cmd_inspect({"pptx": src})
        if not report.get("ok"):
            gate, source, reason = "unreadable", "generated_blank", report.get("error")
            provided_unreadable = True
    else:
        gate, source = "skipped_not_provided", "generated_blank"
        reason = "template_not_found" if src else "template_not_provided"

    fallback = None
    if report is None or not report.get("ok"):
        ok, blank = make_blank_safe(blank_path)
        fallback = blank
        if ok:
            report = deck.cmd_inspect({"pptx": blank_path})
            source = "generated_blank"
        else:
            report = {"ok": False, "error": "blank_failed", "detail": blank}

    ok = bool(report.get("ok"))
    summary = summarize_inspect(report) if ok else {}
    result = {
        "ok": ok, "command": "inspect", "version": VERSION,
        "requested": os.path.abspath(src) if src else None,
        "file": os.path.abspath(src) if (src and os.path.isfile(src)) else (os.path.abspath(blank_path) if source == "generated_blank" else None),
        "gate": gate, "template_source": source, "reason": reason,
        "provided_unreadable": provided_unreadable,
        "summary": summary, "inspect": report,
        "blank_fallback": fallback,
        "start_deck": bool(summary.get("slides_in_source")),
    }
    if out:
        write_json(out, result)
    if args.get("result"):
        merge_result(args["result"], {
            "template_fit": {"gate": gate, "source": source, "reason": reason,
                             "provided_unreadable": provided_unreadable, **summary},
            "gates": {"template": {"gate": gate, "source": source, "ok": ok,
                                   "provided_unreadable": provided_unreadable}},
        })
    return result


# --------------------------------------------------------------------------- #
# plan lint (pre-build evidence gate)
# --------------------------------------------------------------------------- #
def layout_map(inspect_report):
    """name -> record and index -> record from an inspect result."""
    rep = inspect_report.get("inspect") if isinstance(inspect_report.get("inspect"), dict) else inspect_report
    lays = rep.get("layouts") or []
    by_name, by_index = {}, {}
    for i, lay in enumerate(lays):
        by_name[norm(lay.get("name")).casefold()] = lay
        by_index[i] = lay
    return by_name, by_index, lays


def role_of(page, index, total):
    """Page role from the plan, with a conservative default."""
    role = norm(page.get("role")).lower()
    if role:
        return role
    if index == 0:
        return "title"
    if index == total - 1:
        return "qa"
    return "content"


def evidence_list(page):
    """Normalise evidence entries into dicts with quote/source_loc/kind."""
    raw = page.get("evidence")
    if raw is None:
        raw = page.get("evidence_map")
    if isinstance(raw, dict):
        raw = [raw]
    out = []
    for item in raw or []:
        if isinstance(item, str):
            out.append({"quote": item, "source_loc": page.get("source_loc") or "", "kind": "quote", "supports": ""})
        elif isinstance(item, dict):
            quote = item.get("quote") or item.get("verbatim") or item.get("text") or ""
            loc = item.get("source_loc") or item.get("locator") or item.get("source") or item.get("page") or ""
            out.append({"quote": str(quote), "source_loc": str(loc),
                        "kind": item.get("kind") or "quote",
                        "supports": item.get("supports") or item.get("claim") or ""})
    return out


def check_layout_slots(page, lay):
    """Return list of (item, detail) for missing placeholders on a layout."""
    phs = lay.get("placeholders") or []
    types = [p.get("type") for p in phs]
    body_n = len([t for t in types if t in ("obj", "body", "tx")])
    out = []
    if page.get("title") and not any(t in ("title", "ctrTitle") for t in types):
        out.append(("title_slot", "layout has no title/ctrTitle placeholder"))
    if page.get("subtitle") and not ("subTitle" in types or body_n):
        out.append(("subtitle_slot", "layout has no subTitle/body placeholder"))
    if page.get("body") is not None and body_n < 1:
        out.append(("body_slot", "layout has no body placeholder"))
    if page.get("body2") is not None and body_n < 2:
        out.append(("body2_slot", "layout has only %d body placeholders" % body_n))
    if page.get("footer") and "ftr" not in types:
        out.append(("footer_slot", "layout has no footer placeholder"))
    if page.get("slide_number") and "sldNum" not in types:
        out.append(("slide_number_slot", "layout has no slide-number placeholder"))
    return out


def lint_plan(plan, inspect_report, src_text, src_gate, max_slides=None):
    """Deterministic pre-build gate: layout fit, density, notes, verbatim quotes, numbers."""
    items = []
    slides = plan.get("slides") if isinstance(plan, dict) else None
    if not isinstance(slides, list) or not slides:
        return {"ok": False, "verdict": "fail", "items": [
            {"item": "slides_array", "match": False, "severity": "error", "detail": "plan.slides must be a non-empty array"}],
            "counts": {"slides": 0, "errors": 1, "warnings": 0}, "gate": "unreadable"}
    by_name, by_index, lays = layout_map(inspect_report)
    has_layouts = bool(lays)
    limit = max_slides or (plan.get("meta") or {}).get("slide_limit") or plan.get("slide_limit")
    if limit and len(slides) > int(limit):
        items.append({"item": "page_limit", "match": False, "severity": "error",
                      "detail": "%d pages > limit %s" % (len(slides), limit)})
    quote_hits = quote_total = 0
    num_total = num_ok = 0
    for i, page in enumerate(slides):
        if not isinstance(page, dict):
            items.append({"item": "slide%d_object" % i, "match": False, "severity": "error",
                          "detail": "slide is not an object"})
            continue
        role = role_of(page, i, len(slides))
        # ---- layout --------------------------------------------------------
        lay = None
        lv = page.get("layout", page.get("layout_index"))
        if not has_layouts:
            lay = None  # no inspect report: layout checks are skipped, not failed
        elif isinstance(lv, bool) or lv is None:
            items.append({"item": "slide%d_layout" % i, "slide": i, "match": False, "severity": "error",
                          "detail": "layout is missing"})
        elif isinstance(lv, int) or (isinstance(lv, str) and lv.strip().isdigit()):
            lay = by_index.get(int(lv))
            if lay is None:
                items.append({"item": "slide%d_layout" % i, "slide": i, "match": False, "severity": "error",
                              "detail": "layout index %s out of range 0..%d" % (lv, len(lays) - 1)})
        else:
            lay = by_name.get(norm(lv).casefold())
            if lay is None:
                items.append({"item": "slide%d_layout" % i, "slide": i, "match": False, "severity": "error",
                              "detail": "layout %r not in %s" % (lv, [x.get("name") for x in lays])})
        if lay:
            for item, detail in check_layout_slots(page, lay):
                items.append({"item": "slide%d_%s" % (i, item), "slide": i, "match": False,
                              "severity": "error", "detail": detail})
        # ---- one claim / density ------------------------------------------
        if not norm(page.get("title")):
            items.append({"item": "slide%d_title" % i, "slide": i, "match": False, "severity": "error",
                          "detail": "title is empty"})
        if role in CONTENT_ROLES and not norm(page.get("claim")):
            items.append({"item": "slide%d_claim" % i, "slide": i, "match": False, "severity": "warn",
                          "detail": "no one-sentence claim"})
        bullets = as_list(page.get("body")) + as_list(page.get("body2"))
        if len(bullets) > 5:
            items.append({"item": "slide%d_bullets" % i, "slide": i, "match": False, "severity": "error",
                          "detail": "%d bullets > 5" % len(bullets)})
        chars = len(page_text(page))
        if chars > 700:
            items.append({"item": "slide%d_density" % i, "slide": i, "match": False, "severity": "error",
                          "detail": "%d chars > 700" % chars})
        elif chars > 500:
            items.append({"item": "slide%d_density" % i, "slide": i, "match": False, "severity": "warn",
                          "detail": "%d chars > 500" % chars})
        # ---- notes ---------------------------------------------------------
        notes = norm(page.get("notes"))
        if not notes:
            items.append({"item": "slide%d_notes" % i, "slide": i, "match": False, "severity": "error",
                          "detail": "speaker notes are empty"})
        else:
            if len(notes) < 30:
                items.append({"item": "slide%d_notes_short" % i, "slide": i, "match": False, "severity": "warn",
                              "detail": "%d chars < 30" % len(notes)})
            if len(notes) > 800:
                items.append({"item": "slide%d_notes_long" % i, "slide": i, "match": False, "severity": "warn",
                              "detail": "%d chars > 800" % len(notes)})
            low = norm_loose(notes)
            for b in [norm(page.get("title"))] + bullets:
                if len(b) >= 12 and norm_loose(b) in low:
                    items.append({"item": "slide%d_notes_repeat" % i, "slide": i, "match": False,
                                  "severity": "error", "detail": "notes repeat page text: %s" % b[:40]})
                    break
        # ---- evidence ------------------------------------------------------
        evs = evidence_list(page)
        if role in CONTENT_ROLES and not evs:
            items.append({"item": "slide%d_evidence" % i, "slide": i, "match": False, "severity": "error",
                          "detail": "content page has no evidence entry"})
        for k, ev in enumerate(evs):
            quote_total += 1
            if not norm(ev.get("quote")):
                items.append({"item": "slide%d_evidence%d_quote" % (i, k), "slide": i, "match": False,
                              "severity": "error", "detail": "empty quote"})
                continue
            if not norm(ev.get("source_loc")):
                items.append({"item": "slide%d_evidence%d_loc" % (i, k), "slide": i, "match": False,
                              "severity": "error", "detail": "empty source_loc"})
            if src_gate == "enforced":
                if norm_loose(ev["quote"]) in norm_loose(src_text):
                    quote_hits += 1
                else:
                    items.append({"item": "slide%d_evidence%d_verbatim" % (i, k), "slide": i, "match": False,
                                  "severity": "error", "detail": "quote not found verbatim: %s" % ev["quote"][:60]})
        quotes = [ev.get("quote", "") for ev in evs]
        numbers = page_numbers(page)
        for token in numbers:
            num_total += 1
            if num_supported(token, quotes):
                num_ok += 1
            else:
                items.append({"item": "slide%d_number" % i, "slide": i, "match": False, "severity": "error",
                              "detail": "number %s not in any quote" % token})
        for k, explicit in enumerate(page.get("numbers") or []):
            val = explicit.get("value") if isinstance(explicit, dict) else str(explicit)
            if val and not num_supported(str(val), quotes):
                num_total += 1
                items.append({"item": "slide%d_number_declared%d" % (i, k), "slide": i, "match": False,
                              "severity": "error", "detail": "declared number %s not in quote" % val})
        # ---- images --------------------------------------------------------
        plan_dir = plan.get("_base_dir") or os.getcwd()
        imgs = []
        if page.get("image"):
            imgs.append(page["image"])
        for im in page.get("images") or []:
            imgs.append(im.get("path") if isinstance(im, dict) else im)
        for im in imgs:
            if not im:
                continue
            p = im if os.path.isabs(im) else os.path.join(plan_dir, im)
            if not os.path.isfile(p):
                items.append({"item": "slide%d_image" % i, "slide": i, "match": False, "severity": "error",
                              "detail": "image not found: %s" % im})
        # ---- figure numbering ---------------------------------------------
        cap = norm(page.get("caption"))
        m = re.search(r"(?:图|表|Figure|Fig\.?|Table)\s*([0-9]+[a-zA-Z]?)", cap, re.I)
        if m:
            num = m.group(1).lower()
            base = re.match(r"\d+", num).group()
            locs = " ".join(norm(ev.get("source_loc")).lower() for ev in evs)
            if locs and not re.search(r"(?:图|表|fig|table)\s*\.?\s*" + re.escape(base) + r"(?![\d])", locs):
                items.append({"item": "slide%d_figure_number" % i, "slide": i, "match": False,
                              "severity": "warn", "detail": "caption %s but evidence locators: %s" % (num, locs[:60])})
        if re.search(r"schematic|示意图|流程图|diagram", cap, re.I):
            kinds = [norm(ev.get("kind")).lower() for ev in evs]
            if not any(k == "schematic" for k in kinds):
                items.append({"item": "slide%d_schematic_label" % i, "slide": i, "match": False,
                              "severity": "warn", "detail": "schematic caption but no kind=schematic evidence"})
    errors = [x for x in items if x.get("severity") == "error"]
    warns = [x for x in items if x.get("severity") == "warn"]
    return {
        "ok": not errors, "verdict": "fail" if errors else "pass", "items": items,
        "counts": {"slides": len(slides), "errors": len(errors), "warnings": len(warns),
                   "quotes": quote_total, "quotes_verbatim": quote_hits,
                   "numbers": num_total, "numbers_supported": num_ok},
        "gate": "enforced" if src_gate == "enforced" else src_gate,
        "source_gate": src_gate,
        "layout_names": [x.get("name") for x in lays],
    }


def cmd_lint(args):
    plan = read_json(args.get("plan"), None)
    if not isinstance(plan, dict):
        return {"ok": False, "command": "lint", "verdict": "fail", "gate": "unreadable",
                "items": [{"item": "plan_readable", "match": False, "severity": "error"}],
                "counts": {"errors": 1, "warnings": 0}}
    plan["_base_dir"] = os.path.dirname(os.path.abspath(args.get("plan")))
    inspect_report = read_json(args.get("inspect"), {}) if args.get("inspect") else {}
    if not inspect_report:
        inspect_report = {"layouts": []}
    text, sgate = source_text(args.get("source"))
    report = lint_plan(plan, inspect_report, text, sgate, args.get("max-slides"))
    report["command"] = "lint"
    report["version"] = VERSION
    report["plan"] = os.path.abspath(args.get("plan"))
    if args.get("out"):
        write_json(args["out"], report)
    if args.get("result"):
        merge_result(args["result"], {"gates": {"plan": {
            "gate": report["gate"], "verdict": report["verdict"], "counts": report["counts"]}}})
    return report


# --------------------------------------------------------------------------- #
# safe build
# --------------------------------------------------------------------------- #
def plan_pages(plan):
    return plan.get("slides") if isinstance(plan, dict) and isinstance(plan.get("slides"), list) else []


def fix_layouts(plan, inspect_report):
    """Map unknown layouts onto the closest available layout; return (plan, mapping)."""
    by_name, by_index, lays = layout_map(inspect_report)
    names = [x.get("name") or "" for x in lays]
    if not names:
        names = ["Title Slide", "Title and Content", "Two Content"]
    mapping = []

    def pick(value, index):
        if isinstance(value, int) and 0 <= value < len(names):
            return value, None
        text = norm(value).casefold()
        if text.isdigit() and 0 <= int(text) < len(names):
            return int(text), None
        for i, name in enumerate(names):
            if norm(name).casefold() == text:
                return i, None
        if any(k in text for k in ("two", "2", "双", "两")):
            for i, name in enumerate(names):
                if any(k in name.casefold() for k in ("two", "2", "双", "两")):
                    return i, "two_content"
        if any(k in text for k in ("title", "cover", "封面", "标题")) and "content" not in text:
            for i, name in enumerate(names):
                if "title" in name.casefold() and "content" not in name.casefold():
                    return i, "title_slide"
        if any(k in text for k in ("content", "body", "正文", "内容")):
            for i, name in enumerate(names):
                if "content" in name.casefold():
                    return i, "title_and_content"
        target = 1 if index > 0 and len(names) > 1 else 0
        return target, "default"

    fixed = json.loads(json.dumps(plan, ensure_ascii=False))
    for i, page in enumerate(plan_pages(fixed)):
        if not isinstance(page, dict):
            continue
        old = page.get("layout", page.get("layout_index"))
        idx, why = pick(old, i)
        body_types = [p.get("type") for p in (lays[idx].get("placeholders") or [])] if lays else []
        body_n = len([t for t in body_types if t in ("obj", "body", "tx")])
        need = 2 if page.get("body2") is not None else (1 if page.get("body") is not None else 0)
        if need > body_n and lays:
            for j, cand in enumerate(lays):
                types = [p.get("type") for p in (cand.get("placeholders") or [])]
                if len([t for t in types if t in ("obj", "body", "tx")]) >= need:
                    idx, why = j, "body_capacity"
                    break
        page["layout"] = names[idx]
        page.pop("layout_index", None)
        if why:
            mapping.append({"slide": i, "from": old, "to": names[idx], "reason": why})
    return fixed, mapping


def strip_images(plan, slide_index=None):
    """Remove image references (missing images must not block a deck)."""
    fixed = json.loads(json.dumps(plan, ensure_ascii=False))
    removed = []
    for i, page in enumerate(plan_pages(fixed)):
        if not isinstance(page, dict):
            continue
        if slide_index is not None and i != slide_index:
            continue
        for key in ("image", "images", "image_box", "image_alt"):
            if key in page:
                val = page.pop(key)
                if val:
                    removed.append({"slide": i, "key": key, "value": val})
    return fixed, removed


def write_variant(plan_path, suffix, plan):
    variant = os.path.splitext(plan_path)[0] + suffix + ".json"
    write_json(variant, plan)
    return variant


def minimal_plan(inspect_report, reason):
    """A one-page deck used only when the plan itself cannot be built."""
    by_name, by_index, lays = layout_map(inspect_report)
    name = (lays[1].get("name") if len(lays) > 1 else (lays[0].get("name") if lays else "Title and Content"))
    return {"font": None, "slides": [{
        "layout": name or "Title and Content",
        "title": "交付受限：计划文件无法构建",
        "body": ["已保留可编辑演示文件与 result.json", "原因：%s" % reason,
                 "请查看 result.json 的 limits 与 build.fallback 字段"],
        "notes": "这是引擎的保底页：计划文件不可用时仍交付一个可打开、可编辑的 PPTX，并在 result.json 中如实记录降级原因。",
        "role": "limitation", "claim": "计划不可用时仍交付可编辑文件",
    }]}


def cmd_build(args):
    template, plan_path, out = args.get("template"), args.get("plan"), args.get("o") or args.get("out")
    report_path = args.get("report")
    blank_path = args.get("blank") or os.path.join(os.path.dirname(os.path.abspath(out or "deck.pptx")), "_blank_template.pptx")
    plan = read_json(plan_path, None)
    attempts, degrade, warnings = [], [], []
    fallback = {"used": False, "template": None, "plan": None, "reason": []}
    inspect_report = None

    def inspect(tpl):
        nonlocal inspect_report
        if inspect_report is None and tpl and os.path.isfile(tpl):
            inspect_report = deck.cmd_inspect({"pptx": tpl})
        return inspect_report or {"layouts": []}

    def note(msg):
        degrade.append(msg)

    if not isinstance(plan, dict):
        note("plan unreadable; a one-page fallback deck will be built")
        if template and os.path.isfile(template):
            inspect(template)
        else:
            ok, blank = make_blank_safe(blank_path)
            inspect_report = deck.cmd_inspect({"pptx": blank_path}) if ok else {"layouts": []}
            if ok:
                template = blank_path
        plan = minimal_plan(inspect_report or {"layouts": []}, "plan_unreadable")
        plan_path = write_variant(args.get("plan") or "plan.json", ".fallback", plan)
        fallback.update(used=True, plan=plan_path, reason=["plan_unreadable"])

    current_template = template
    current_plan_path = plan_path
    current_plan = plan
    result = None
    for attempt in range(1, 7):
        res = deck.cmd_build({"template": current_template, "plan": current_plan_path, "o": out,
                              "keep-existing-slides": bool(args.get("keep-existing-slides"))})
        attempts.append({"attempt": attempt, "template": current_template, "plan": current_plan_path,
                         "ok": bool(res.get("ok")), "error": res.get("error"), "pages": res.get("pages")})
        if res.get("ok"):
            result = res
            break
        err = res.get("error") or "unknown"
        # 1) template problems -> generated blank
        if err in ("template_not_found", "template_unreadable", "template_has_no_layouts", "bad_presentation_xml"):
            if fallback.get("template") and current_template == fallback["template"]:
                note("generated blank template also failed (%s); stopping" % err)
                break
            ok, blank = make_blank_safe(blank_path)
            if not ok:
                note("blank template generation failed: %s" % blank.get("error"))
                break
            fallback.update(used=True, template=blank_path, reason=fallback["reason"] + [err])
            note("template %s -> generated blank template" % err)
            current_template = blank_path
            inspect(current_template)
            continue
        # 2) layout problems -> closest layout
        if err in ("layout_not_found", "layout_missing", "layout_invalid", "layout_index_out_of_range"):
            fixed, mapping = fix_layouts(current_plan, inspect(current_template))
            if not mapping and err != "layout_missing":
                # still rewrite numeric/name mismatch to the first two layouts
                fixed, mapping = fix_layouts(current_plan, {"layouts": [
                    {"name": "Title Slide", "placeholders": []},
                    {"name": "Title and Content", "placeholders": []}]})
            current_plan_path = write_variant(plan_path, ".layoutfix", fixed)
            current_plan = fixed
            note("layout mismatch (%s) remapped: %s" % (err, mapping[:3]))
            notes = "layout_remapped"
            warnings.append({"warning": notes, "mapping": mapping})
            continue
        # 3) image problems -> drop only the offending page's images
        if err in ("image_not_found", "image_invalid", "image_type_unsupported"):
            fixed, removed = strip_images(current_plan, res.get("slide"))
            current_plan_path = write_variant(plan_path, ".noimg", fixed)
            current_plan = fixed
            note("image unavailable (%s) removed: %s" % (err, removed[:3]))
            warnings.append({"warning": "image_removed", "removed": removed})
            continue
        # 4) plan shape problems -> drop non-object slides
        if err == "plan_invalid":
            pages = [p for p in plan_pages(current_plan) if isinstance(p, dict)]
            if pages and len(pages) != len(plan_pages(current_plan)):
                fixed = dict(current_plan)
                fixed["slides"] = pages
                current_plan_path = write_variant(plan_path, ".clean", fixed)
                current_plan = fixed
                note("non-object plan pages dropped")
                continue
        # 5) write failure -> create directory and retry once
        if err == "write_failed":
            try:
                os.makedirs(os.path.dirname(os.path.abspath(out)) or ".", exist_ok=True)
            except Exception:
                pass
            if attempt < 2:
                note("output directory created after write_failed")
                continue
        # 6) anything else -> one-page fallback deck
        note("build failed (%s); one-page fallback deck" % err)
        if fallback["used"] and fallback["template"]:
            blank = fallback["template"]
        else:
            ok, _blank = make_blank_safe(blank_path)
            blank = blank_path if ok else None
        if not blank:
            break
        inspect(blank)
        minp = minimal_plan(inspect_report, err)
        current_plan_path = write_variant(args.get("plan") or "plan.json", ".fallback", minp)
        current_plan = minp
        current_template = blank
        fallback.update(used=True, template=blank, plan=current_plan_path,
                        reason=fallback["reason"] + [err])
        # only one fallback attempt
        res2 = deck.cmd_build({"template": blank, "plan": current_plan_path, "o": out})
        attempts.append({"attempt": attempt + 1, "template": blank, "plan": current_plan_path,
                         "ok": bool(res2.get("ok")), "error": res2.get("error"), "pages": res2.get("pages")})
        if res2.get("ok"):
            result = res2
        break

    build_report = {
        "ok": bool(result), "command": "build", "version": VERSION,
        "template": os.path.abspath(current_template) if current_template else None,
        "plan": os.path.abspath(current_plan_path) if current_plan_path else None,
        "out": os.path.abspath(out) if out else None,
        "attempts": attempts, "degrade_chain": degrade, "fallback": fallback,
        "warnings": warnings,
        "pages": result.get("pages") if result else 0,
        "total_slides": result.get("total_slides") if result else 0,
        "template_preserved": result.get("template_preserved") if result else False,
        "template_preservation": result.get("template_preservation") if result else {},
        "engine_report": result,
    }
    if report_path:
        write_json(report_path, build_report)
    if args.get("result"):
        patch = {"gates": {"build": {"gate": "enforced", "ok": build_report["ok"],
                                     "attempts": len(attempts), "fallback": fallback,
                                     "degrade_chain": degrade}},
                 "deliverable": {"path": os.path.abspath(out) if out and os.path.isfile(out) else None,
                                 "editable": bool(out and os.path.isfile(out)),
                                 "slide_count": build_report["total_slides"] or build_report["pages"],
                                 "format": "pptx"}}
        if degrade:
            patch["limits"] = degrade
        merge_result(args["result"], patch)
    return build_report


# --------------------------------------------------------------------------- #
# render (thin wrapper that always leaves a JSON report)
# --------------------------------------------------------------------------- #
def cmd_render(args):
    pptx, out_dir = args.get("pptx"), args.get("out-dir") or args.get("out_dir")
    if not pptx or not os.path.isfile(pptx):
        report = {"ok": False, "command": "render", "status": "failed", "error": "pptx_not_found",
                  "pptx": pptx, "attempts": []}
    else:
        report = deck.cmd_render({"pptx": pptx, "out-dir": out_dir})
    report["command"] = "render"
    report["version"] = VERSION
    if args.get("out"):
        write_json(args["out"], report)
    if args.get("result"):
        merge_result(args["result"], {"gates": {"render": {
            "gate": "enforced" if report.get("status") == "rendered" else "skipped_not_provided",
            "status": report.get("status"), "pdf_pages": report.get("pages") or report.get("pdf_pages"),
            "png_count": report.get("png_count")}}})
    return report


# --------------------------------------------------------------------------- #
# finalize
# --------------------------------------------------------------------------- #
def normalize_render(value):
    """Accept a render JSON, a preview directory or nothing; return honest state."""
    if value and os.path.isdir(value):
        pdfs = sorted(os.path.join(value, f) for f in os.listdir(value) if f.lower().endswith(".pdf"))
        pngs = sorted(os.path.join(value, f) for f in os.listdir(value) if f.lower().endswith(".png"))
        pdf = pdfs[0] if pdfs else None
        pages = deck.pdf_page_count(pdf) if pdf else 0
        return {"status": "rendered" if pdf else "missing", "ok": bool(pdf),
                "renderer": "inferred_from_artifacts", "pdf": pdf, "pages": pages,
                "pdf_pages": pages, "png_count": len(pngs), "pngs": pngs, "attempts": [],
                "note": "render JSON was not supplied; state inferred from preview files"}
    if value and os.path.isfile(value):
        rep = read_json(value, {})
        if isinstance(rep, dict) and rep:
            rep.setdefault("status", "ok" if rep.get("ok") else "failed")
            rep.setdefault("pdf_pages", rep.get("pages", 0))
            rep.setdefault("png_count", len(rep.get("pngs") or []))
            return rep
    return {"status": "not_run", "ok": False, "renderer": None, "pdf": None,
            "pages": 0, "pdf_pages": 0, "png_count": 0, "pngs": [], "attempts": []}


def verify_check(verification, name):
    """Fetch one {item,...} record from a verify report."""
    for item in (verification or {}).get("checks") or []:
        if item.get("item") == name:
            return item
    return {}


def slide_check_map(verification):
    """page index -> True/False using the slideN_* plan sub-checks."""
    out = {}
    for item in (verification or {}).get("plan_checks") or []:
        m = re.match(r"slide(\d+)_", item.get("item") or "")
        if not m:
            continue
        i = int(m.group(1))
        out[i] = out.get(i, True) and bool(item.get("match"))
    return out


def source_for_plan(plan, explicit):
    """Locate source text from CLI or plan fields."""
    if explicit:
        return explicit
    if isinstance(plan, dict):
        for key in ("source_text", "source_txt", "paper_text"):
            if plan.get(key):
                return plan[key]
        src = plan.get("source") or {}
        if isinstance(src, dict):
            for key in ("text_path", "txt", "text", "paper", "materials"):
                if isinstance(src.get(key), str):
                    return src[key]
        meta = plan.get("meta") or {}
        if isinstance(meta, dict) and meta.get("source"):
            return meta["source"]
    return None


def evidence_audit(plan, src_text, src_gate):
    """Per-page evidence/number audit used in the final result."""
    pages = plan_pages(plan)
    rows, quotes_total, quotes_ok, nums_total, nums_ok = [], 0, 0, 0, 0
    for i, page in enumerate(pages):
        if not isinstance(page, dict):
            continue
        evs = evidence_list(page)
        quotes = [e.get("quote", "") for e in evs]
        qrows = []
        for e in evs:
            verbatim = None
            if src_gate == "enforced" and norm(e.get("quote")):
                verbatim = norm_loose(e["quote"]) in norm_loose(src_text)
                quotes_total += 1
                quotes_ok += 1 if verbatim else 0
            qrows.append({"quote": e.get("quote"), "source_loc": e.get("source_loc"),
                          "kind": e.get("kind"), "supports": e.get("supports"),
                          "verbatim": verbatim})
        nrows = []
        for token in page_numbers(page):
            supported = num_supported(token, quotes)
            nums_total += 1
            nums_ok += 1 if supported else 0
            nrows.append({"value": token, "supported": supported})
        rows.append({"page": i + 1, "index": i, "title": page.get("title"),
                     "claim": page.get("claim"), "role": role_of(page, i, len(pages)),
                     "quotes": qrows, "numbers": nrows})
    return rows, {"pages_total": len(pages),
                  "pages_with_evidence": sum(1 for r in rows if r["quotes"]),
                  "quotes": quotes_total, "quotes_verbatim": quotes_ok,
                  "numbers": nums_total, "numbers_supported": nums_ok,
                  "gate": src_gate}


def embed_slides(plan, verification, src_text, src_gate):
    """The fully embedded per-page deliverable (title/claim/bullets/notes/evidence)."""
    pages = plan_pages(plan)
    ok_map = slide_check_map(verification)
    out = []
    for i, page in enumerate(pages):
        if not isinstance(page, dict):
            continue
        status = "verified" if ok_map.get(i) else ("built" if verification else "planned")
        out.append({
            "index": i, "role": role_of(page, i, len(pages)),
            "layout": page.get("layout", page.get("layout_index")),
            "title": page.get("title"), "claim": page.get("claim"),
            "bullets": as_list(page.get("body")), "bullets_right": as_list(page.get("body2")),
            "caption": page.get("caption"), "footer": page.get("footer"),
            "slide_number": bool(page.get("slide_number")),
            "notes": page.get("notes"),
            "image": page.get("image") or page.get("images"),
            "evidence": evidence_list(page),
            "status": status,
        })
    return out


def cmd_finalize(args):
    case_path = args.get("case")
    case = read_json(case_path, {}) if case_path and os.path.isfile(case_path) else {}
    case_gate = ("enforced" if case else "unreadable") if case_path and os.path.isfile(case_path) else (
        "not_found" if case_path else "skipped_not_provided")
    out = args.get("out") or args.get("result")
    if not out:
        return {"ok": False, "command": "finalize", "error": "out_required"}
    result_path = out
    if os.path.isfile(result_path):
        result = read_json(result_path, {})
        if not isinstance(result, dict):
            result = build_skeleton(case)
    else:
        result = build_skeleton(case)
    for key, default in build_skeleton(case).items():
        if key not in result:
            result[key] = default

    plan = read_json(args.get("plan"), {}) if args.get("plan") else {}
    if not isinstance(plan, dict):
        plan = {}
    build = read_json(args.get("build"), {}) if args.get("build") else {}
    if not isinstance(build, dict):
        build = {}
    render_in = args.get("render")
    render = normalize_render(render_in)
    inspect_report = read_json(args.get("inspect"), {}) if args.get("inspect") else {}
    lint_report = read_json(args.get("lint"), {}) if args.get("lint") else {}
    deck_path = args.get("deck")
    template = args.get("template")
    if not template and build.get("template"):
        template = build["template"]

    # ---- verification: the same code path as `deck.py verify --embed-result` --
    verify_args = {"pptx": deck_path, "template": template}
    plan_in_sync = bool(plan_pages(plan)) and (
        not build.get("total_slides") or build.get("total_slides") == len(plan_pages(plan)))
    if plan_in_sync:
        verify_args["plan"] = args.get("plan")
    verify_args["embed-result"] = result_path
    verification = deck.cmd_verify(verify_args)
    if not plan_in_sync:
        verification["plan_gate"] = "skipped_not_provided"
        verification["plan_gate_note"] = "plan pages do not match the kept starting-deck pages"

    # ---- template fit ------------------------------------------------------
    tcheck = verify_check(verification, "template_parts_unchanged")
    tsum = (inspect_report or {}).get("summary") or {}
    if not tsum:
        insp = (inspect_report or {}).get("inspect") or {}
        tsum = summarize_inspect(insp) if insp.get("ok") else {}
    provided_unreadable = bool((inspect_report or {}).get("provided_unreadable"))
    requested_template = (inspect_report or {}).get("requested")
    template_fit = {
        "gate": (inspect_report or {}).get("gate") or ("enforced" if template else "skipped_not_provided"),
        "source": ("provided_unreadable" if provided_unreadable else
                   ((inspect_report or {}).get("template_source") or ("provided" if template else "not_provided"))),
        "provided_unreadable": provided_unreadable,
        "requested": requested_template,
        "reason": (inspect_report or {}).get("reason"),
        "masters": tsum.get("masters"),
        "layout_count": tsum.get("layout_count"),
        "layouts": [{"name": x.get("name"), "placeholders": x.get("placeholders")} for x in (tsum.get("layouts") or [])],
        "theme": tsum.get("theme"),
        "footer_placeholder": any("ftr" in (x.get("placeholder_types") or []) for x in (tsum.get("layouts") or [])),
        "slide_number_placeholder": any("sldNum" in (x.get("placeholder_types") or []) for x in (tsum.get("layouts") or [])),
        "template_parts_unchanged": tcheck.get("match"),
        "parts_checked": tcheck.get("template_value"),
        "detail": tcheck.get("detail"),
    }

    # ---- evidence + slides -------------------------------------------------
    src_path = source_for_plan(plan, args.get("source"))
    if src_path and not os.path.isabs(src_path) and args.get("plan"):
        candidate = os.path.join(os.path.dirname(os.path.abspath(args["plan"])), src_path)
        if os.path.exists(candidate):
            src_path = candidate
    text, sgate = source_text(src_path)
    evidence_map, coverage = evidence_audit(plan, text, sgate)
    slides = embed_slides(plan, verification, text, sgate)

    # ---- render reconciliation --------------------------------------------
    slide_count = verification.get("slide_count") or build.get("total_slides") or len(slides)
    render.setdefault("pdf", None)
    render.setdefault("pngs", [])
    render.setdefault("attempts", [])
    render["slide_count"] = slide_count
    render["pdf_pages"] = render.get("pdf_pages") or render.get("pages") or 0
    render["matches_slides"] = bool(render.get("pdf_pages")) and render["pdf_pages"] == slide_count
    if render.get("status") in ("ok", "rendered"):
        if render.get("pdf") and os.path.isfile(str(render.get("pdf"))):
            render["status"] = "rendered"
        else:
            render["status"] = "failed"
            render["reason"] = "renderer reported success but no PDF exists"
    elif render.get("status") == "no_renderer":
        render["status"] = "no_renderer"
    elif render.get("status") not in ("rendered",):
        render["status"] = "not_run" if not render.get("status") else render.get("status")

    # ---- artifacts / sources ----------------------------------------------
    artifacts = []
    if deck_path and os.path.isfile(deck_path):
        artifacts.append(os.path.abspath(deck_path))
    if render.get("pdf") and os.path.isfile(str(render["pdf"])):
        artifacts.append(os.path.abspath(render["pdf"]))
    for p in (render.get("pngs") or [])[:30]:
        if p and os.path.isfile(str(p)):
            artifacts.append(os.path.abspath(p))
    sources = []
    if isinstance(case, dict):
        for m in case.get("materials") or []:
            if isinstance(m, dict):
                sources.append(m.get("filename") or m.get("name") or m.get("path") or "")
            elif isinstance(m, str):
                sources.append(m)
    if src_path:
        sources.append(src_path)
    sources = [s for s in dict.fromkeys(sources) if s]

    # ---- limits / uncertainty / change log ---------------------------------
    limits, uncertainty, changes = [], [], []
    if case_gate != "enforced":
        limits.append("case.json was %s; default contract keys were used" % case_gate)
    if build.get("degrade_chain"):
        limits.extend(build["degrade_chain"])
    if build.get("fallback", {}).get("used"):
        limits.append("build used a fallback: %s" % ", ".join(build["fallback"].get("reason") or []))
    if template_fit["source"] == "generated_blank":
        limits.append("no readable template was provided; a stdlib-generated blank template was used")
        uncertainty.append("template compliance cannot be asserted against an organiser master")
    if template_fit["source"] == "provided_unreadable":
        limits.append("the provided template was unreadable; a generated blank template was used")
    if tcheck.get("match") is False:
        limits.append("template master/layout/theme parts changed during build")
    if render["status"] == "no_renderer":
        limits.append("no PDF/PNG renderer was available; preview is absent, deck.pptx is still editable")
        uncertainty.append("rendering was not visually verified")
    elif render["status"] == "not_run":
        limits.append("render step was not run")
    elif render.get("pdf") and not render.get("matches_slides"):
        limits.append("rendered PDF page count %s != deck slide count %s" % (render.get("pdf_pages"), slide_count))
    if lint_report.get("verdict") == "fail":
        limits.append("plan gate failed: %s" % (lint_report.get("counts") or {}))
    if coverage["gate"] == "enforced" and coverage["quotes"] != coverage["quotes_verbatim"]:
        limits.append("%d quote(s) were not found verbatim in the extracted source" % (coverage["quotes"] - coverage["quotes_verbatim"]))
        uncertainty.append("some page evidence could not be machine-verified against the extracted text")
    elif coverage["gate"] != "enforced":
        uncertainty.append("source text was not available; verbatim quote checking was skipped")
    if coverage["gate"] == "enforced" and coverage["numbers"] != coverage["numbers_supported"]:
        limits.append("%d page number(s) lack a verbatim quote" % (coverage["numbers"] - coverage["numbers_supported"]))
    if not slides:
        limits.append("no plan slides were embedded")
    if not verification.get("checks"):
        limits.append("verification could not read the deck")

    # ---- contract fields ---------------------------------------------------
    missing_keys = []
    for key in result.get("contract_keys") or contract_keys(result.get("output_contract")):
        cur = result.get(key)
        if cur not in (None, [], {}, ""):
            continue
        kl = key.lower()
        if kl in ("case_id", "id"):
            result[key] = case_id_of(case)
        elif kl == "status":
            result[key] = result.get("status")
        elif kl in ("artifacts", "outputs", "files", "deliverables"):
            result[key] = artifacts
        elif kl in ("sources", "inputs", "materials"):
            result[key] = sources
        elif kl in ("evidence", "evidence_map", "page_evidence", "data_map", "citations"):
            result[key] = evidence_map
        elif kl in ("uncertainty", "uncertainties", "limits", "limitations"):
            result[key] = uncertainty if "uncertain" in kl else limits
        elif kl in ("checks", "verification", "qa"):
            result[key] = verification.get("summary") or {}
        elif kl in ("change_log", "changelog", "changes"):
            result[key] = changes
        elif kl in ("preview", "exports", "render", "rendered"):
            result[key] = {"status": render.get("status"), "pdf": render.get("pdf"),
                           "png_count": render.get("png_count")}
        elif kl in ("deck", "deliverable", "presentation", "slides", "output"):
            result[key] = {"format": "pptx", "path": os.path.abspath(deck_path) if deck_path else None,
                           "editable": bool(deck_path and os.path.isfile(deck_path)),
                           "slide_count": len(slides), "slides": slides}
        elif kl == "task":
            result[key] = result.get("task")
        else:
            missing_keys.append(key)
            result[key] = None

    # ---- status ------------------------------------------------------------
    deck_ok = bool(deck_path and os.path.isfile(deck_path) and (verification.get("slide_count") or 0) > 0)
    verify_pass = verification.get("verdict") == "pass"
    contract_missing = [k for k in (result.get("contract_keys") or []) if result.get(k) is None]
    partial_reasons = []
    if not deck_ok:
        partial_reasons.append("no readable deck")
    if deck_ok and not verify_pass:
        partial_reasons.append("verification did not pass")
    if template_fit["source"] in ("provided_unreadable",):
        partial_reasons.append("provided template unreadable")
    if template_fit["source"] == "generated_blank" and template_fit.get("requested"):
        partial_reasons.append("requested template was missing")
    if lint_report.get("verdict") == "fail":
        partial_reasons.append("plan gate failed")
    if not lint_report:
        partial_reasons.append("plan gate was not run")
    if case_gate != "enforced":
        partial_reasons.append("output contract was not read (%s)" % case_gate)
    if contract_missing:
        partial_reasons.append("contract keys unresolved: %s" % contract_missing)
    if render.get("status") in ("failed", "missing"):
        partial_reasons.append("renderer failed or preview missing")
    if render.get("status") == "not_run":
        partial_reasons.append("render step was not run")
    if render.get("pdf") and not render.get("matches_slides"):
        partial_reasons.append("rendered PDF page count does not match the deck")
    if coverage["gate"] == "enforced" and coverage["quotes"] != coverage["quotes_verbatim"]:
        partial_reasons.append("unverified quotes")
    if coverage["gate"] != "enforced":
        partial_reasons.append("source text unavailable; quotes were not verbatim-verified")
    if not slides:
        partial_reasons.append("no embedded slides")
    if not deck_ok:
        status = "failed"
    elif partial_reasons:
        status = "partial"
    else:
        status = "complete"
    if deck_ok and not partial_reasons and render.get("status") == "no_renderer":
        limits.append("status complete: renderer absence is recorded, not treated as failure")
    if status == "complete":
        limits = [x for x in limits if x]

    changes.extend([
        {"step": "inspect", "action": "template/layouts read", "source": template_fit["source"]},
        {"step": "plan", "action": "%d pages planned" % len(slides), "gate": lint_report.get("verdict", "not_run")},
        {"step": "build", "action": "editable pptx built", "attempts": len(build.get("attempts") or [])},
        {"step": "render", "action": render.get("status"), "pdf_pages": render.get("pdf_pages")},
        {"step": "verify", "action": verification.get("verdict"), "checks": (verification.get("summary") or {}).get("total")},
    ])

    # ---- final assembly ----------------------------------------------------
    result.update({
        "schema_version": SCHEMA,
        "case_id": case_id_of(case) if case else result.get("case_id"),
        "status": status,
        "status_reason": "; ".join(partial_reasons) if partial_reasons else "all gates passed (or only a renderer was unavailable)",
        "task": result.get("task") or (case.get("task") if isinstance(case, dict) else ""),
        "deliverable": {
            "format": "pptx",
            "path": os.path.abspath(deck_path) if deck_path and os.path.isfile(deck_path) else None,
            "editable": bool(deck_path and os.path.isfile(deck_path)),
            "slide_count": len(slides),
            "slides": slides,
            "source_plan": os.path.abspath(args.get("plan")) if args.get("plan") else None,
            "page_limit_ok": not any(x.get("item") == "page_limit" for x in (lint_report.get("items") or [])),
        },
        "evidence_map": evidence_map,
        "evidence_coverage": coverage,
        "template_fit": template_fit,
        "render": render,
        "verification": verification,
        "gates": {
            "contract": {"gate": case_gate, "keys": len(result.get("contract_keys") or []),
                         "unresolved": contract_missing},
            "template": {"gate": template_fit["gate"], "source": template_fit["source"]},
            "plan": {"gate": lint_report.get("gate", "skipped_not_provided"),
                     "verdict": lint_report.get("verdict", "not_run"),
                     "counts": lint_report.get("counts", {})},
            "build": {"gate": "enforced", "ok": bool(build.get("ok")),
                      "attempts": len(build.get("attempts") or []),
                      "fallback": build.get("fallback", {})},
            "render": {"gate": "enforced" if render.get("status") == "rendered" else "skipped_not_provided",
                       "status": render.get("status")},
            "verify": {"gate": "enforced", "verdict": verification.get("verdict"),
                       "failed": (verification.get("summary") or {}).get("failed")},
        },
        "sources": sources,
        "artifacts": artifacts,
        "limits": list(dict.fromkeys([x for x in limits if x])),
        "uncertainty": list(dict.fromkeys([x for x in uncertainty if x] + [x for x in result.get("uncertainty") or [] if isinstance(x, str)])),
        "change_log": changes,
        "contract_unresolved": contract_missing,
        "output_contract": result.get("output_contract"),
    })
    # known top-level mirrors for callers that read short field names
    result["deck"] = result["deliverable"]
    result["preview"] = {"status": render.get("status"), "pdf": render.get("pdf"),
                         "pdf_pages": render.get("pdf_pages"), "png_count": render.get("png_count")}
    write_json(result_path, result)
    return {"ok": status in ("complete", "partial"), "command": "finalize", "out": result_path,
            "status": status, "status_reason": result["status_reason"],
            "slide_count": len(slides), "verify": verification.get("verdict"),
            "render": render.get("status"), "contract_unresolved": contract_missing,
            "limits": result["limits"], "artifacts": artifacts}


# --------------------------------------------------------------------------- #
# check
# --------------------------------------------------------------------------- #
def cmd_check(args):
    path = args.get("result")
    result = read_json(path, None)
    if not isinstance(result, dict):
        return {"ok": False, "command": "check", "errors": ["result.json unreadable"], "warnings": []}
    errors, warnings = [], []
    if result.get("schema_version") != SCHEMA:
        warnings.append("schema_version is %r" % result.get("schema_version"))
    if not result.get("case_id"):
        errors.append("case_id missing")
    if result.get("status") not in ("complete", "partial", "failed"):
        errors.append("status invalid: %r" % result.get("status"))
    keys = result.get("contract_keys") or []
    for key in keys:
        if key not in result:
            errors.append("contract key missing at root: %s" % key)
        elif result.get(key) is None:
            warnings.append("contract key is null: %s" % key)
    slides = (result.get("deliverable") or {}).get("slides") or []
    if result.get("status") == "complete" and not slides:
        errors.append("complete status but no embedded slides")
    if result.get("status") in ("complete", "partial") and not (result.get("deliverable") or {}).get("path"):
        warnings.append("deliverable.path is null")
    if not result.get("verification"):
        warnings.append("verification block missing")
    else:
        if result["verification"].get("verdict") != "pass":
            warnings.append("verification verdict: %s" % result["verification"].get("verdict"))
    for key in ("artifacts", "sources", "uncertainty", "evidence_map"):
        if not isinstance(result.get(key), list):
            warnings.append("%s should be a list" % key)
    if args.get("case"):
        case = read_json(args["case"], {})
        if case and result.get("case_id") != case_id_of(case):
            errors.append("case_id does not match case.json")
    return {"ok": not errors, "command": "check", "result": os.path.abspath(path),
            "status": result.get("status"), "slides": len(slides),
            "contract_keys": len(keys), "errors": errors, "warnings": warnings}


# --------------------------------------------------------------------------- #
# CLI
# --------------------------------------------------------------------------- #
def parse_args(argv):
    args, i = {}, 0
    flags = {"--keep-existing-slides"}
    while i < len(argv):
        a = argv[i]
        if a in ("--help", "-h"):
            args["help"] = True
            i += 1
        elif a in flags:
            args[a.lstrip("-")] = True
            i += 1
        elif a == "-o" and i + 1 < len(argv):
            args["o"] = argv[i + 1]
            i += 2
        elif a.startswith("--") and i + 1 < len(argv):
            args[a.lstrip("-")] = argv[i + 1]
            i += 2
        else:
            i += 1
    return args


HELP = """result.py %s - orchestration for paper-to-deck
  init     --case /input/case.json --out /app/output/result.json
  inspect  --pptx TEMPLATE --out template.json [--result result.json] [--blank blank.pptx]
  lint     --plan plan.json --inspect template.json [--source paper.txt] [--result result.json]
  build    --template T --plan plan.json -o deck.pptx --report build.json [--result result.json]
  render   --pptx deck.pptx --out-dir preview/ --out render.json [--result result.json]
  finalize --case case.json --plan plan.json --deck deck.pptx --template T
           [--build build.json] [--render render.json|preview-dir] [--inspect template.json]
           [--lint lint.json] [--source paper.txt] --out result.json
  check    --result result.json [--case case.json]
All commands exit 0. Failures are JSON: {"ok": false, ...}.
""" % VERSION


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    if not argv or argv[0] in ("--help", "-h", "help"):
        print(HELP)
        return 0
    cmd, rest = argv[0], argv[1:]
    args = parse_args(rest)
    table = {"init": cmd_init, "inspect": cmd_inspect, "lint": cmd_lint,
             "build": cmd_build, "render": cmd_render, "finalize": cmd_finalize, "check": cmd_check}
    fn = table.get(cmd)
    if not fn:
        print(json.dumps({"ok": False, "error": "unknown_command", "command": cmd,
                          "commands": sorted(table)}, ensure_ascii=False))
        return 0
    try:
        report = fn(args)
    except Exception as e:
        import traceback
        report = {"ok": False, "command": cmd, "error": type(e).__name__, "message": str(e),
                  "trace": traceback.format_exc()[-1200:]}
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
