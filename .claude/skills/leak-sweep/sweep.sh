#!/usr/bin/env bash
# Sweeps the lines a branch adds for what must never reach this repository.
# usage: sweep.sh [base]   (default base: origin/main; staged and unstaged changes are included)
# exit:  0 clean, 1 blocking finding, 2 nothing to sweep
#
# BLOCKING  model identifiers and versioned model names; trailing whitespace and conflict markers.
# REVIEW    phrases that attribute a change to where it was learned, instead of stating it as a
#           fact about the design; a person reviews each hit, most are legitimate.
set -uo pipefail
cd "$(git rev-parse --show-toplevel)"
base="${1:-origin/main}"
mb="$(git merge-base "$base" HEAD)"
# Every added line as "<file>:<line>: <text>", untracked files included in full.
added="$(git diff "$mb" -U0 --no-color -- . ':(exclude)*.png' | awk '
  /^\+\+\+ b\// { f = substr($0, 7); next }
  /^@@/ { split($3, a, ","); n = substr(a[1], 2) + 0; next }
  /^\+/ { print f ":" n ": " substr($0, 2); n++ }')"
while IFS= read -r -d '' u; do
  added="$added"$'\n'"$(awk -v f="$u" '{ print f ":" NR ": " $0 }' "$u")"
done < <(git ls-files --others --exclude-standard -z)
files="$(git diff "$mb" --name-only; git ls-files --others --exclude-standard)"
if [[ -z "$files" ]]; then echo "nothing to sweep against $base" >&2; exit 2; fi
fail=0

# Full model ids (claude-<family>-<n>) and family names followed by a version number.
# A bare alias (`haiku`, `sonnet`) in agent frontmatter is configuration, not an identifier.
ids="$(grep -iE 'claude-(opus|sonnet|haiku|fable)-[0-9]|\b(opus|sonnet|haiku|fable)[ -]?[0-9]+(\.[0-9]+)?\b' <<<"$added")"
if [[ -n "$ids" ]]; then echo "BLOCKING model identifier:"; echo "$ids"; fail=1; fi

ws="$(git diff "$mb" --check 2>&1)"
if [[ -n "$ws" ]]; then echo "BLOCKING whitespace / conflict markers:"; echo "$ws"; fail=1; fi

# Attribution: the source of a change is never written down (CLAUDE.md, "What this repository is").
attr='\b(found|learn(ed|t)|seen|reported|observed) (in|at|on|by) (the )?(client|customer|deployment|project|repo(sitory)?)\b|\b(lesson|feedback|finding)s? from\b|\bper (the )?(client|customer)\b|\b(visto|aprendido|detectado|encontrado|reportado) en (el |la )?(cliente|despliegue|proyecto|repositorio)\b|\blecci[oó]n(es)? (de|del)\b|\bseg[uú]n (el )?cliente\b'
hits="$(grep -iE "$attr" <<<"$added")"
if [[ -n "$hits" ]]; then echo "REVIEW possible source attribution (state it as a fact about the design):"; echo "$hits"; fi

echo "swept $(wc -l <<<"$files") files against $base"
[[ $fail -eq 0 ]] && echo "leak-sweep: no blocking finding"
exit $fail
