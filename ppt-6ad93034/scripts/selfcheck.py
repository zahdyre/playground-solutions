#!/usr/bin/env python3
"""Self-check of the submission package (offline, for the author).

Checks the Harbor/playground package rules:
  - at most 50 files, each <= 500KB, total <= 2MB
  - all files UTF-8 text (no NUL bytes, valid UTF-8 decode)
  - every .json parses
  - no symlinks (POSIX); no .log/.docx/.pdf/.pptx/.png binaries shipped
  - SKILL.md frontmatter name/description present and parseable
  - GITHUB_URL.txt exists with a URL on line 1

Usage: python3 selfcheck.py <package_root>
Exit 0 = all pass; prints a PASS/FAIL list and a summary.
"""
import json
import os
import sys

MAX_FILES = 50
MAX_EACH = 500 * 1024
MAX_TOTAL = 2 * 1024 * 1024
BANNED_EXT = {".log", ".docx", ".pdf", ".pptx", ".png", ".jpg", ".jpeg", ".gif", ".zip", ".pyc"}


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
    print("files: %d, total bytes: %d" % (len(files), total))
    for f in fails:
        print("FAIL:", f)
    for w in warns:
        print("WARN:", w)
    print("RESULT:", "PASS (%d files, 0 fail)" % len(files) if not fails
          else "FAIL (%d failures)" % len(fails))
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
