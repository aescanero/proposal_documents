#!/usr/bin/env python3
"""Every relative link in the repository's Markdown resolves to a file that exists.

usage: links.py      exit: 0 all resolve, 1 broken links, 2 nothing was checked
Anchors (#…) are not checked; external links (scheme://, mailto:) are skipped.
"""
import pathlib
import re
import subprocess
import sys

root = pathlib.Path(subprocess.check_output(["git", "rev-parse", "--show-toplevel"], text=True).strip())
link = re.compile(r"\[[^\]]*\]\(([^)\s]+)(?:\s+\"[^\"]*\")?\)")
broken, checked = [], 0
for md in subprocess.check_output(["git", "ls-files", "--cached", "--others", "--exclude-standard", "*.md"], cwd=root, text=True).split():
    p = root / md
    fence = False
    for n, line in enumerate(p.read_text().splitlines(), 1):
        if line.startswith("```"):
            fence = not fence
        if fence:
            continue
        for target in link.findall(line):
            if re.match(r"^[a-z][a-z0-9+.-]*:", target) or target.startswith("#"):
                continue
            checked += 1
            path = target.split("#")[0]
            if not (p.parent / path).exists():
                broken.append(f"{md}:{n}: {target}")
print("\n".join(broken) or "links: every relative link resolves")
print(f"relative links checked: {checked}")
sys.exit(2 if checked == 0 else 1 if broken else 0)
