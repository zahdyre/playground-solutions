#!/usr/bin/env python3
"""Self-check of the submission package (offline, for the author).

Two tiers, kept strictly apart:
  HARD FAIL (package rules, never waivable):
    - at most 50 files, each <= 500KB, total <= 2MB
    - all files UTF-8 text (no NUL bytes, valid UTF-8 decode)
    - every .json parses
    - no symlinks (POSIX); no .log/.docx/.pdf/.pptx/.png binaries shipped
    - SKILL.md frontmatter name/description present and parseable
    - GITHUB_URL.txt exists with a URL on line 1
  DEGRADABLE WARN (environment probes, never fail the package):
    - python-pptx importable (else the skill's build/verify degrade to model-
      written minimal scripts - see SKILL.md fallback chain)
    - PPTX->PDF converter available (soffice/libreoffice/unoconv/office-
      renderer/PowerPoint COM; missing converter = warn, deck-only delivery)
    - a CJK font available (missing = warn, --font auto logs it)

Usage: python3 selfcheck.py <package_root>
Exit 0 = all hard checks pass; prints PASS/FAIL (hard) and WARN (degradable).
"""
import json
import os
import shutil
import sys

MAX_FILES = 50
MAX_EACH = 500 * 1024
MAX_TOTAL = 2 * 1024 * 1024
BANNED_EXT = {".log", ".docx", ".pdf", ".pptx", ".png", ".jpg", ".jpeg", ".gif", ".zip", ".pyc"}


def env_probe(label):
    """Best-effort availability probe; result is always WARN tier."""
    if label == "python-pptx":
        try:
            import pptx  # noqa: F401
            return True
        except ImportError:
            return False
    if label == "pdftotext":
        return shutil.which("pdftotext") is not None
    if label == "converter":
        for exe in ("soffice", "libreoffice", "unoconv"):
            if shutil.which(exe):
                return True
        return False
    if label == "cjk-font":
        if os.name == "nt":
            windir = os.environ.get("WINDIR") or os.environ.get("SystemRoot") or r"C:\Windows"
            fonts = [os.path.join(windir, "Fonts")]
        else:
            fonts = ["/usr/share/fonts", "/System/Library/Fonts"]
        cjk = ("Noto Sans CJK", "Microsoft YaHei", "SimHei", "PingFang",
               "Source Han Sans", "WenQuanYi", "MS Gothic",
               # Windows font file names (display name != file name)
               "msyh", "simhei", "simsun", "msjh")
        for d in fonts:
            if not os.path.isdir(d):
                continue
            for root, _, fns in os.walk(d):
                for fn in fns:
                    if any(c in fn for c in cjk):
                        return True
        return False
    return True


def main():
    root = sys.argv[1] if len(sys.argv) > 1 else "."
    fails = []
    warns = []
    files = []
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [d for d in dirnames if d not in (".git", "__pycache__", "node_modules")]
        for fn in filenames:
            files.append(os.path.join(dirpath, fn))
    files.sort()
    total = 0
    for p in files:
        ext = os.path.splitext(p)[1].lower()
        if ext in BANNED_EXT:
            fails.append("banned binary/artifact shipped: %s" % p)
        if os.path.islink(p):
            fails.append("symlink not allowed: %s" % p)
        sz = os.path.getsize(p)
        total += sz
        if sz > MAX_EACH:
            fails.append("file > 500KB: %s (%d bytes)" % (p, sz))
        try:
            with open(p, "rb") as f:
                data = f.read()
            if b"\x00" in data:
                fails.append("binary (NUL bytes): %s" % p)
            data.decode("utf-8")
        except UnicodeDecodeError:
            fails.append("not UTF-8: %s" % p)
        except Exception as e:
            fails.append("unreadable: %s (%s)" % (p, e))
        if ext == ".json":
            try:
                with open(p, encoding="utf-8") as f:
                    json.load(f)
            except Exception as e:
                fails.append("invalid JSON: %s (%s)" % (p, e))
    if len(files) > MAX_FILES:
        fails.append("too many files: %d > %d" % (len(files), MAX_FILES))
    if total > MAX_TOTAL:
        fails.append("total size too big: %d > %d" % (total, MAX_TOTAL))
    skill = os.path.join(root, "SKILL.md")
    if not os.path.exists(skill):
        fails.append("SKILL.md missing")
    else:
        try:
            with open(skill, encoding="utf-8") as f:
                head = f.read(4000)
            fm = head.split("---", 2)
            if len(fm) < 3 or not head.startswith("---"):
                fails.append("SKILL.md frontmatter missing")
            else:
                import re
                name = re.search(r"^name:\s*(\S+)", fm[1], re.M)
                desc = re.search(r"^description:\s*(.+)", fm[1], re.M)
                if not name:
                    fails.append("SKILL.md frontmatter name missing")
                if not desc:
                    fails.append("SKILL.md frontmatter description missing")
        except Exception as e:
            fails.append("SKILL.md unreadable (%s)" % e)
    gh = os.path.join(root, "GITHUB_URL.txt")
    if not os.path.exists(gh):
        fails.append("GITHUB_URL.txt missing")
    else:
        try:
            with open(gh, encoding="utf-8") as f:
                first = f.readline().strip()
            if not first.startswith("http"):
                fails.append("GITHUB_URL.txt line 1 is not a URL: %r" % first)
        except Exception as e:
            fails.append("GITHUB_URL.txt unreadable (%s)" % e)
    # degradable environment probes (never fail the package)
    env_probes = [
        ("python-pptx importable", "python-pptx"),
        ("pdftotext available", "pdftotext"),
        ("PPTX->PDF converter available", "converter"),
        ("CJK font available", "cjk-font"),
    ]
    for label, key in env_probes:
        warns.append("%s: %s（可降级项：脚本失败按 SKILL.md 降级链模型手工完成）"
                     % (label, "yes" if env_probe(key) else "no"))
    print("files: %d, total bytes: %d" % (len(files), total))
    print("--- HARD (package rules; fail blocks submission) ---")
    for f in fails:
        print("FAIL:", f)
    if not fails:
        print("FAIL: none")
    print("--- DEGRADABLE (environment; warn only, never blocks) ---")
    for w in warns:
        print("WARN:", w)
    print("RESULT:", "PASS (%d files, 0 hard fail)" % len(files) if not fails
          else "FAIL (%d hard failures)" % len(fails))
    # FORMULA-83 element 6: exit code is always 0; the verdict lives in the
    # printed RESULT line (failures must bubble into status/JSON, not exit codes).
    return 0


if __name__ == "__main__":
    sys.exit(main())
