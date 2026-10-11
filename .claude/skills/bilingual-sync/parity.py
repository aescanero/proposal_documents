#!/usr/bin/env python3
"""Structural parity between the English and Spanish copies of every bilingual file.

Compares, per pair: heading levels and section numbers, number of tables and the
rows x columns of each, number of fenced code blocks and their line counts, number
of Mermaid/SVG diagram files, and slide counts for talk sources. Prose is not
compared: the two copies are independent texts with the same skeleton.

usage: parity.py [path ...]   paths may be either language; no path = every pair
exit:  0 parity, 1 differences found, 2 nothing was compared
"""
import pathlib
import re
import subprocess
import sys

ROOT = pathlib.Path(subprocess.check_output(["git", "rev-parse", "--show-toplevel"], text=True).strip())
NUM = re.compile(r"^(§?\d+(?:\.\d+)*|[A-Z]{1,3}\d+)\b")


def partner(p: pathlib.Path):
    r = p.relative_to(ROOT).as_posix()
    for a, b in (("docs/en/", "docs/es/"), ("talks/src/en/", "talks/src/es/")):
        if r.startswith(a):
            return ROOT / (b + r[len(a):])
        if r.startswith(b):
            return ROOT / (a + r[len(b):])
    if r.endswith(".es.md"):
        return ROOT / (r[: -len(".es.md")] + ".md")
    if r.endswith(".md") and (ROOT / (r[:-3] + ".es.md")).exists():
        return ROOT / (r[:-3] + ".es.md")
    return None


def english_first(p, q):
    r = p.relative_to(ROOT).as_posix()
    return (p, q) if ("/en/" in r or not r.endswith(".es.md")) and "/es/" not in r else (q, p)


def skeleton(p: pathlib.Path):
    text = p.read_text()
    if p.suffix == ".html":
        return {"slides": len(re.findall(r'<section class="slide', text)),
                "svg": len(re.findall(r"<svg\b", text)), "pre": len(re.findall(r"<pre\b", text))}
    heads, tables, code, fence, rows, cols = [], [], [], None, 0, None
    for line in text.splitlines():
        if fence is not None:
            if line.startswith("```"):
                code.append(fence); fence = None
            else:
                fence += 1
            continue
        if line.startswith("```"):
            fence = 0
            continue
        m = re.match(r"^(#{1,6})\s+(.*)", line)
        if m:
            n = NUM.match(m.group(2))
            heads.append(f"{len(m.group(1))}:{n.group(1) if n else ''}")
        if line.startswith("|"):
            rows += 1
            cols = cols or line.count("|") - 1
        elif rows:
            tables.append(f"{rows}x{cols}"); rows, cols = 0, None
    if rows:
        tables.append(f"{rows}x{cols}")
    return {"headings": heads, "tables": tables, "code_lines": code}


def diff(a, b):
    out = []
    for k in a:
        if a[k] != b[k]:
            if isinstance(a[k], list):
                i = next((i for i, (x, y) in enumerate(zip(a[k], b[k])) if x != y), min(len(a[k]), len(b[k])))
                out.append(f"  {k}: en {len(a[k])} / es {len(b[k])}; first difference at #{i + 1}: "
                           f"en {a[k][i] if i < len(a[k]) else '—'} / es {b[k][i] if i < len(b[k]) else '—'}")
            else:
                out.append(f"  {k}: en {a[k]} / es {b[k]}")
    return out


def all_files():
    tracked = subprocess.check_output(["git", "ls-files", "--cached", "--others", "--exclude-standard"], cwd=ROOT, text=True)
    yield from (ROOT / f for f in tracked.split("\n") if f)


def main(args):
    files = [ROOT / a if not pathlib.Path(a).is_absolute() else pathlib.Path(a) for a in args] or list(all_files())
    seen, problems, compared = set(), [], 0
    for p in files:
        p = p.resolve()
        q = partner(p)
        if q is None:
            continue
        en, es = english_first(p, q)
        key = (en, es)
        if key in seen:
            continue
        seen.add(key)
        if not en.exists() or not es.exists():
            problems.append(f"{(es if en.exists() else en).relative_to(ROOT)}: missing (its pair exists)")
            continue
        compared += 1
        if en.suffix not in (".md", ".html"):
            continue  # diagrams and generators: their presence in both trees is what is checked
        d = diff(skeleton(en), skeleton(es))
        if d:
            problems.append(f"{en.relative_to(ROOT)} <-> {es.relative_to(ROOT)}\n" + "\n".join(d))
    print("\n".join(problems) or "parity: no structural difference")
    print(f"pairs compared: {compared}")
    if compared == 0:
        print("nothing was compared: a parity check that compared nothing proves nothing", file=sys.stderr)
        return 2
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
