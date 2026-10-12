#!/usr/bin/env bash
# Checks every built deck in a real browser: page errors, overflow, missing notes,
# and that each Spanish deck has as many slides as its English source.
# usage: talks/tools/check-all.sh [shotdir]   (shotdir: where check.js may write screenshots)
set -euo pipefail
here="$(cd "$(dirname "$0")" && pwd)"
talks="$(dirname "$here")"
shots="${1:-$(mktemp -d)}"
fail=0 checked=0
while IFS=$'\t' read -r nn file _; do
  [[ -z "$nn" || "$nn" == \#* ]] && continue
  declare -A count=()
  for lang in en es; do
    deck="$talks/$file.html"; [[ $lang == es ]] && deck="$talks/es/$file.html"
    out="$(node "$here/check.js" "$deck" "$shots")"
    read -r n e p < <(node -e 'const r=JSON.parse(require("fs").readFileSync(0));console.log(r.slides,r.errors.length,r.problems.length)' <<<"$out")
    count[$lang]=$n
    echo "$lang $file: $n slides, $e errors, $p problems"
    if [[ $n -eq 0 || $e -ne 0 || $p -ne 0 ]]; then echo "$out"; fail=1; fi
    checked=$((checked + 1))
  done
  [[ ${count[en]} -eq ${count[es]} ]] || { echo "slide count differs: en ${count[en]}, es ${count[es]}"; fail=1; }
  unset count
done < "$here/decks.tsv"
# A check that checked nothing reports success and proves nothing.
[[ $checked -gt 0 ]] || { echo "no deck checked" >&2; exit 1; }
exit $fail
