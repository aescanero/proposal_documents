---
name: bilingual-sync
description: Checks that the English and Spanish copies of every changed bilingual file (docs/en ↔ docs/es, X.md ↔ X.es.md, talks/src/en ↔ talks/src/es) still share one skeleton — headings, section numbers, tables, code blocks, slides, diagram files. Use after editing any document, README, CLAUDE file or talk source, and before every commit.
context: fork
agent: bilingual-checker
background: false
argument-hint: "[paths…]  (default: every file changed against origin/main)"
---

Check bilingual parity for: $ARGUMENTS

If no paths were given, take the changed files from
`git diff --name-only $(git merge-base origin/main HEAD); git ls-files --others --exclude-standard`
and pass them all to `python3 .claude/skills/bilingual-sync/parity.py` (it pairs each file with its other-language copy itself).

Report the exit code and every difference. Exit 2 (nothing compared) is a failure: say which files you passed.
