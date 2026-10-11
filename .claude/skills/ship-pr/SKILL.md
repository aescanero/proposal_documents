---
name: ship-pr
description: Commit, push and open or update the pull request for the designated branch, following this repository's git rules — attribution trailers, no model identifiers, never force-push, a merged pull request is never reused. Run only when the user asks to commit, push or ship.
disable-model-invocation: true
argument-hint: "[commit subject]"
---

# Ship

Runs in the main session: it writes to GitHub.

1. **Gates first.** `/leak-sweep` and `/bilingual-sync` clean, plus `/repo-validate` when registry, links or talks changed. Do not ship on a report you have not read.
2. **Is the branch's pull request already merged?** `gh api repos/{owner}/{repo}/pulls?head={owner}:{branch}&state=all`. If the last one is merged, follow-up work is a new pull request: `git fetch origin main` and bring it in — `git merge --ff-only origin/main` when the branch has nothing unmerged, otherwise `git merge origin/main`. Never rebase a pushed branch, never force-push.
3. **Commit.** Subject in the imperative, scoped like the history (`docs:`, `proposals/<name>:`, `talks:`, `claude:`); body says what changed and why, as facts about the design. End with exactly the attribution trailers the session supplies (`Co-Authored-By:` and `Claude-Session:`). No model identifier anywhere else in the message.
4. **Push.** `git push -u origin <branch>`; on a network error only, retry after 2, 4, 8 and 16 seconds.
5. **Pull request.** One open pull request per branch: update its title and body if it exists, otherwise create it (only when the user asked for a pull request). The body lists the changes by area and the checks run with their results, and ends with the footer the session supplies. No source attribution, no client identifier, no model identifier.
6. Tell the user the pull request link and what is in it.
