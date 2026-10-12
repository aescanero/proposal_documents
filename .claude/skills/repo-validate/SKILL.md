---
name: repo-validate
description: Runs the repository's own checks — registry enums against schemas/, every relative Markdown link, bilingual parity over all pairs, and the talk decks. Use before a commit that touches registry/, schemas/, links, file names or diagrams, and as the last check before shipping a pull request.
context: fork
agent: repo-checker
background: false
---

Run each check from the repository root and report each command with its exit code. A check that reports it evaluated nothing (zero values, zero links, zero pairs) is a failure, not a pass.

1. `python3 .github/scripts/check-registry-enums.py` — capabilities, traits and allocatable zones in `registry/` equal the enums in `schemas/`. A difference means the schema was hand-edited or the registry changed without regenerating; report which values differ.
2. `python3 .claude/skills/repo-validate/links.py` — every relative link resolves.
3. `python3 .claude/skills/bilingual-sync/parity.py` — every pair, not just the changed ones.
4. Only if `git diff --name-only $(git merge-base origin/main HEAD)` lists anything under `talks/`: `talks/tools/build-all.sh && git status --short talks/ && talks/tools/check-all.sh`.

Reply with a table: check, exit code, findings.
