---
name: leak-sweep
description: Pre-commit sweep of the lines this branch adds — model identifiers, source attribution (a change stated as where it was learned instead of as a fact about the design), client or foreign repository names, whitespace errors and conflict markers. Use before every commit and before updating a pull request.
context: fork
agent: leak-sweeper
background: false
argument-hint: "[base branch]  (default: origin/main)"
---

Run the leak sweep against base `$ARGUMENTS` (empty means `origin/main`):
`.claude/skills/leak-sweep/sweep.sh $ARGUMENTS`

Classify every REVIEW hit as attribution or legitimate, list foreign names, and report the exit code. Any BLOCKING line or attribution means the commit waits.
