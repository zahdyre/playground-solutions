"""Apply source-cited changes to an existing SVG; audit untouched structure and export this revision."""
import argparse
import hashlib
import io
import json
import os
import re
import sys
import tempfile
import xml.etree.ElementTree as ET
from pathlib import Path


def digest(data):
    return hashlib.sha256(data).hexdigest()


def local(el):
    return el.tag.split("}")[-1] if isinstance(el.tag, str) else ""


def existing_id(root, name):
    matches = [el for el in root.iter() if el.get("id") == name]
    if not name or len(matches) != 1:
        raise ValueError(f"Expected one element with id {name!r}, found {len(matches)}")
    return matches[0]


def snapshot(root):
    return {(i, key): value for i, el in enumerate(root.iter())
            for key, value in [("$tag", el.tag), ("$text", el.text), ("$tail", el.tail),
                               ("$children", len(el)), *el.attrib.items()]}


def apply(root, ops):
    """Return exact field-level allowlist, including descendants when editing grouped text/fill."""
    enumeration = {el: i for i, el in enumerate(root.iter())}
    allowed = set()
    for op in ops:
        el = existing_id(root, op["id"])
        attr, before, after = (op[k] for k in ("attribute", "before", "after"))
        if before == after or not op.get("source"):
            raise ValueError(f"Edit {op['id']} needs a changed value and a source")
        def record(target, field):
            key = enumeration[target], field
            if key in allowed:
                raise ValueError(f"Overlapping edits for {op['id']} {attr}")
            allowed.add(key)
        if attr in ("text", "text_segments"):
            texts = [c for c in el.iter() if local(c) == "text"]
            if len(texts) != 1:
                raise ValueError(f"Expected one text element inside {op['id']}")
            t = texts[0]
            if attr == "text":
                if list(t):
                    raise ValueError("Use text_segments for existing tspans")
                if t.text != before:
                    raise ValueError(f"Text mismatch for {op['id']}")
                record(t, "$text")
                t.text = after
            else:
                parts = list(t.iter())
                if any(local(c) != "tspan" or (c.tail or "").strip() for c in parts[1:]):
                    raise ValueError("Mixed text content requires an explicit manual edit")
                if (not isinstance(after, list) or [c.text or "" for c in parts] != before
                        or len(after) != len(parts)):
                    raise ValueError(f"Segment mismatch for {op['id']}")
                for c, value in zip(parts, after):
                    if (c.text or "") != value:
                        record(c, "$text")
                        c.text = value
        elif attr in ("fill", "stroke"):
            changed = 0
            for sub in el.iter():
                style = sub.get("style", "")
                prop = re.compile(r"(?<![\w-])(" + attr + r"\s*:\s*)([^;]+)")
                m = prop.search(style)
                if m:
                    if m[2].strip().casefold() == str(before).casefold():
                        record(sub, "style")
                        sub.set("style", style[:m.start(2)] + after + style[m.end(2):])
                        changed += 1
                elif sub.get(attr) == before and before is not None:
                    record(sub, attr)
                    sub.set(attr, after)
                    changed += 1
            if not changed:
                raise ValueError(f"{attr} mismatch for {op['id']}")
        else:
            if attr == "id" or el.get(attr) != before:
                raise ValueError(f"{attr} mismatch or unsupported id change for {op['id']}")
            record(el, attr)
            el.set(attr, after)
    return allowed


def parse(data):
    parser = ET.XMLParser(target=ET.TreeBuilder(insert_comments=True, insert_pis=True))
    return ET.fromstring(data, parser=parser)


def write_atomic(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as tmp:
        tmp.write(data)
    os.replace(tmp.name, path)


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("cmd", choices=["apply", "check"])
    ap.add_argument("--in", dest="source", type=Path, required=True)
    ap.add_argument("--ops", type=Path)
    ap.add_argument("--out", type=Path)
    ap.add_argument("--ledger", type=Path)
    ap.add_argument("--quiet", action="store_true")
    ap.add_argument("--preview", action="store_true", help="derive PDF and PNG from the edited SVG")
    ap.add_argument("--dpi", default=600, type=int)
    args = ap.parse_args()
    report = {"status": "failed"}
    try:
        paths = [p.resolve() for p in (args.source, args.out, args.ledger, args.ops) if p]
        if len(set(paths)) != len(paths):
            print("Source, operation list, output and ledger must use distinct paths")
            return
        original = args.source.read_bytes()
        root = parse(original)
        if local(root) != "svg":
            raise ValueError("Source is not an SVG")
        if args.cmd == "check":
            ids = [el.get("id") for el in root.iter() if el.get("id")]
            duplicates = sorted({i for i in ids if ids.count(i) > 1})
            report.update(status="failed" if duplicates else "checked", ids=len(ids),
                          duplicates=duplicates, text_elements=sum(local(el) == "text" for el in root.iter()))
        else:
            for _, (prefix, uri) in ET.iterparse(io.BytesIO(original), events=("start-ns",)):
                if not re.fullmatch("ns[0-9]+", prefix):
                    ET.register_namespace(prefix, uri)
            ops = json.loads(args.ops.read_text("utf-8-sig"))
            if not isinstance(ops, list) or not ops:
                raise ValueError("Supply at least one edit")
            before = snapshot(root)
            allowed = apply(root, ops)
            edited = ET.tostring(root, encoding="utf-8", xml_declaration=True)
            after = snapshot(parse(edited))
            changed = {k for k in before.keys() | after.keys() if before.get(k) != after.get(k)}
            if changed != allowed:
                raise ValueError("Final SVG differs outside declared edits or contains an unapplied edit")
            write_atomic(args.out, edited)
            report.update(status="applied", original=args.source.name, edited=args.out.name,
                          original_sha256=digest(original), edited_sha256=digest(edited), ops=ops,
                          changed_fields=len(changed), structural_diffs_outside_edits=[])
            if args.preview:
                from svg_preview import previews
                report["previews"] = previews(args.out, args.dpi)
                if report["previews"]["status"] != "complete":
                    report["status"] = "partial"
    except Exception as exc:
        report["status"] = "partial" if report["status"] == "applied" else "failed"
        report["error"] = str(exc)
    payload = json.dumps(report, ensure_ascii=False, indent=2)
    if args.ledger:
        write_atomic(args.ledger, payload.encode("utf-8"))
    if not args.quiet:
        print(payload)


if __name__ == "__main__":
    main()
